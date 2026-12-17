"""Use a fresh interpreter because pytest plugins may already import aiogram."""

import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from pydantic import BaseModel, ValidationError

from bot.aiogram_startup import _EAGER, _TESTED, prepare_aiogram


def test_unknown_versions_use_normal_import():
    with (
        patch("bot.aiogram_startup.version", return_value="0"),
        patch.dict(sys.modules),
    ):
        sys.modules.pop("aiogram", None)
        assert not prepare_aiogram()


def test_deferred_startup():
    subprocess.run(
        [sys.executable, "-m", "tests.test_aiogram_startup"],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=120,
    )


def check_models():
    original = vars(BaseModel)["model_rebuild"]
    enabled = prepare_aiogram()
    assert enabled == ((version("aiogram"), version("pydantic")) in _TESTED)
    assert vars(BaseModel)["model_rebuild"] is original
    from aiogram import methods, types
    from aiogram.methods.base import Response

    if enabled:
        assert not types.Location.__pydantic_complete__
        assert all(getattr(types, name).__pydantic_complete__ for name in _EAGER)
    assert not prepare_aiogram()
    assert all(
        getattr(getattr(methods, name), "__pydantic_complete__", True)
        for name in methods.__all__
    )
    message = {
        "message_id": 1,
        "date": 1700000000,
        "chat": {"type": "private", "id": 1},
        "video": {
            "file_id": "video",
            "file_unique_id": "unique",
            "width": 720,
            "height": 1280,
            "duration": 12,
        },
    }
    context = {"bot": object()}
    response = Response[methods.GetUpdates.__returning__].model_validate(
        {"ok": True, "result": [{"update_id": 1, "message": message}]}, context=context
    )
    received = response.result[0].message
    assert received.bot is context["bot"]
    assert received.video.file_id == "video"
    assert received.model_dump(exclude_none=True)["video"] == message["video"]
    request = methods.SendVideo(chat_id=1, video="video", supports_streaming=True)
    assert request.model_dump()["video"] == "video"
    album = methods.SendMediaGroup(
        chat_id=1, media=[types.InputMediaVideo(media="video")]
    )
    assert album.model_dump()["media"][0]["media"] == "video"
    inline = methods.AnswerInlineQuery(
        inline_query_id="1",
        results=[
            types.InlineQueryResultCachedVideo(
                id="1", video_file_id="video", title="sample"
            )
        ],
    )
    assert inline.model_dump()["results"][0]["video_file_id"] == "video"
    try:
        types.Message.model_validate({**message, "video": {}})
    except ValidationError:
        pass
    else:
        raise AssertionError("Invalid nested video passed validation")
    assert types.Location(latitude=1, longitude=2).latitude == 1
    for name in types.__all__:
        model = getattr(types, name)
        if not getattr(model, "__pydantic_complete__", True):
            model.model_rebuild()
            assert model.__pydantic_complete__, name


if __name__ == "__main__":
    check_models()
