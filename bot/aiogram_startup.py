"""Limit eager Telegram schema compilation to the models PipeGrab uses."""

import sys
import threading
from importlib.metadata import version
from typing import Any
from unittest.mock import patch

from pydantic import BaseModel

# The aiogram import loop and Pydantic's forward-reference handling are version
# dependent. Keep the upstream initialization path for untested combinations.
_TESTED = {("3.31.0", "2.13.5"), ("3.34.0", "2.14.4")}
_EAGER = frozenset(
    [
        "Update",
        "Message",
        "CallbackQuery",
        "InlineQuery",
        "ChosenInlineResult",
        "ErrorEvent",
        "User",
        "Chat",
        "File",
        "MessageEntity",
        "Video",
        "VideoNote",
        "PhotoSize",
        "Audio",
        "Animation",
        "Document",
        "BotCommand",
        "BotCommandScopeChat",
        "BotCommandScopeDefault",
        "InlineKeyboardButton",
        "InlineKeyboardMarkup",
        "InputTextMessageContent",
        "InlineQueryResultArticle",
        "InlineQueryResultCachedVideo",
        "InlineQueryResultCachedAudio",
        "InlineQueryResultCachedPhoto",
        "InputMediaVideo",
        "InputMediaPhoto",
        "InputMediaAudio",
        "InputMediaDocument",
        "InputMediaLivePhoto",
    ]
)


def prepare_aiogram() -> bool:
    """Run once in the single-threaded entry point, before importing aiogram."""
    if "aiogram" in sys.modules or threading.active_count() != 1:
        return False
    if (version("aiogram"), version("pydantic")) not in _TESTED:
        return False

    namespace = None
    rebuild = vars(BaseModel)["model_rebuild"].__func__

    def prepare(cls: type[BaseModel], **kwargs: Any) -> bool | None:
        nonlocal namespace
        names = kwargs.get("_types_namespace")
        if (
            names
            and cls.__module__.startswith("aiogram.types.")
            and cls.model_config.get("defer_build")
            and not cls.__pydantic_parent_namespace__
            and cls.__name__ not in _EAGER
        ):
            # aiogram supplies all forward references here, then drops the
            # namespace. Retain one shared mapping for Pydantic's lazy rebuild.
            namespace = names
            cls.__pydantic_parent_namespace__ = names
            return None
        return rebuild(cls, **kwargs)

    # Restore the original descriptor even if import fails. No hooks remain
    # during polling, and importing bot.main as a library never patches Pydantic.
    with patch.object(BaseModel, "model_rebuild", classmethod(prepare)):
        from aiogram import methods

    if namespace is None:
        return False
    # Nested request types can reference deferred Telegram objects. Resolve
    # these up front so the first send has no schema compilation penalty.
    for name in methods.__all__:
        method = getattr(methods, name)
        if not getattr(method, "__pydantic_complete__", True):
            method.model_rebuild(_types_namespace=namespace)
    return True
