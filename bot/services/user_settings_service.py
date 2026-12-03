import asyncio
import logging
import sqlite3
from pathlib import Path

from bot.config import settings

logger = logging.getLogger(__name__)


class UserSettingsService:
    """SQLite-backed storage for per-user bot preferences."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or settings.user_settings_db_path
        self._init_db()

    def _init_db(self) -> None:
        """Initialize SQLite user_settings table."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path, timeout=5.0) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA busy_timeout=5000;")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_settings (
                    user_id INTEGER PRIMARY KEY,
                    inline_no_caption INTEGER NOT NULL DEFAULT 1,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.commit()

    async def is_inline_no_caption(self, user_id: int) -> bool:
        """Return whether inline media captions are disabled for this user (default: True)."""
        def _sync_get() -> bool:
            with sqlite3.connect(self.db_path, timeout=5.0) as conn:
                cursor = conn.cursor()
                cursor.execute("PRAGMA busy_timeout=5000;")
                cursor.execute(
                    "SELECT inline_no_caption FROM user_settings WHERE user_id = ?;",
                    (user_id,),
                )
                row = cursor.fetchone()
                if row is None:
                    return True
                return bool(row[0])

        try:
            return await asyncio.to_thread(_sync_get)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to read user settings for {user_id}: {e}")
            return True

    async def set_inline_no_caption(self, user_id: int, enabled: bool) -> bool:
        """Persist the inline_no_caption setting for a user and return the stored value."""
        val = 1 if enabled else 0

        def _sync_set() -> bool:
            with sqlite3.connect(self.db_path, timeout=5.0) as conn:
                cursor = conn.cursor()
                cursor.execute("PRAGMA busy_timeout=5000;")
                cursor.execute(
                    """
                    INSERT INTO user_settings (user_id, inline_no_caption, updated_at)
                    VALUES (?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id) DO UPDATE SET
                        inline_no_caption = excluded.inline_no_caption,
                        updated_at = CURRENT_TIMESTAMP;
                    """,
                    (user_id, val),
                )
                conn.commit()
            return bool(val)

        try:
            return await asyncio.to_thread(_sync_set)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to save user settings for {user_id}: {e}")
            return enabled

    async def toggle_inline_no_caption(self, user_id: int) -> bool:
        """Atomically toggle inline_no_caption for a user and return the new value."""
        def _sync_toggle() -> bool:
            with sqlite3.connect(self.db_path, timeout=5.0) as conn:
                cursor = conn.cursor()
                cursor.execute("PRAGMA busy_timeout=5000;")
                cursor.execute(
                    "SELECT inline_no_caption FROM user_settings WHERE user_id = ?;",
                    (user_id,),
                )
                row = cursor.fetchone()
                current = True if row is None else bool(row[0])
                new_val = 0 if current else 1
                cursor.execute(
                    """
                    INSERT INTO user_settings (user_id, inline_no_caption, updated_at)
                    VALUES (?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id) DO UPDATE SET
                        inline_no_caption = excluded.inline_no_caption,
                        updated_at = CURRENT_TIMESTAMP;
                    """,
                    (user_id, new_val),
                )
                conn.commit()
                return bool(new_val)

        try:
            return await asyncio.to_thread(_sync_toggle)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to toggle user settings for {user_id}: {e}")
            return True


user_settings_service = UserSettingsService()
