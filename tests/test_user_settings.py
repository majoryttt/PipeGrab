from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import CallbackQuery, Message, User

from bot.handlers.base import cmd_settings, handle_toggle_inline_no_caption
from bot.services.user_settings_service import (
    UserSettingsService,
    user_settings_service,
)


@pytest.fixture
def temp_settings_service(tmp_path: Path) -> UserSettingsService:
    return UserSettingsService(db_path=tmp_path / "test_user_settings.db")


@pytest.fixture
def isolated_global_settings(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "global_user_settings.db"
    monkeypatch.setattr(user_settings_service, "db_path", test_db)
    user_settings_service._init_db()


@pytest.mark.asyncio
async def test_default_inline_no_caption_is_true(temp_settings_service: UserSettingsService):
    assert await temp_settings_service.is_inline_no_caption(1001) is True


@pytest.mark.asyncio
async def test_set_and_toggle_inline_no_caption(temp_settings_service: UserSettingsService):
    user_a = 1001
    user_b = 1002

    assert await temp_settings_service.set_inline_no_caption(user_a, False) is False
    assert await temp_settings_service.is_inline_no_caption(user_a) is False
    # Other users remain at default True
    assert await temp_settings_service.is_inline_no_caption(user_b) is True

    assert await temp_settings_service.toggle_inline_no_caption(user_a) is True
    assert await temp_settings_service.is_inline_no_caption(user_a) is True

    assert await temp_settings_service.toggle_inline_no_caption(user_b) is False
    assert await temp_settings_service.is_inline_no_caption(user_b) is False


@pytest.mark.asyncio
async def test_cmd_settings_and_toggle_callback(isolated_global_settings):
    user = MagicMock(spec=User)
    user.id = 555

    message = MagicMock(spec=Message)
    message.from_user = user
    message.answer = AsyncMock()

    await cmd_settings(message)
    message.answer.assert_called_once()
    text = message.answer.call_args.args[0]
    kb = message.answer.call_args.kwargs["reply_markup"]
    assert "Включено" in text
    assert "Вкл" in kb.inline_keyboard[0][0].text

    callback = MagicMock(spec=CallbackQuery)
    callback.from_user = user
    callback.data = "settings:toggle:inline_no_caption"
    callback.message = MagicMock(spec=Message)
    callback.message.edit_text = AsyncMock()
    callback.answer = AsyncMock()

    await handle_toggle_inline_no_caption(callback)
    callback.message.edit_text.assert_called_once()
    edited_text = callback.message.edit_text.call_args.args[0]
    edited_kb = callback.message.edit_text.call_args.kwargs["reply_markup"]
    assert "Выключено" in edited_text
    assert "Выкл" in edited_kb.inline_keyboard[0][0].text
    callback.answer.assert_called_once()
    assert await user_settings_service.is_inline_no_caption(555) is False
