import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from bot.config import settings
from bot.handlers import download
from bot.services.cache_service import CachedMedia
from bot.services.delivery import video_upload
from bot.services.downloader import MediaInfo, Platform
from bot.services.queue_manager import QueueManager

URL = "https://www.tiktok.com/@demo/video/456"


@pytest.fixture
def delivery(monkeypatch):
    monkeypatch.setattr(settings, "max_concurrent_downloads", 1)
    queue = QueueManager()
    monkeypatch.setattr(download, "queue_manager", queue)
    cached = CachedMedia(
        "", URL, "saved", None, "TikTok", "video", "demo", 42, 10, 720, 1280, None, True
    )
    lookup = AsyncMock(return_value=cached)
    fetch = AsyncMock()
    monkeypatch.setattr(download.cache_service, "get_cached", lookup)
    monkeypatch.setattr(download.downloader_service, "download_media", fetch)
    monkeypatch.setattr(download.stats_service, "record_download", AsyncMock())
    status = AsyncMock(message_id=7)
    status.bot.send_video.return_value = SimpleNamespace(video=None)
    return queue, status, lookup, fetch


@pytest.mark.asyncio
async def test_cached_while_busy(delivery, caplog):
    queue, status, _, fetch = delivery
    caplog.set_level(logging.INFO, logger="bot.services.delivery")
    async with queue.acquire(1):
        await asyncio.wait_for(download.run_download_task(2, 2, URL, status, False), 2)
    sent = status.bot.send_video.await_args.kwargs
    assert sent["video"] == "saved" and sent["has_spoiler"]
    assert sent["width"] == 720 and sent["height"] == 1280
    fetch.assert_not_awaited()
    assert "cached=1 bytes=42" in caplog.text
    assert "queue_ms=0.00 download_ms=0.00" in caplog.text
    assert URL not in caplog.text


@pytest.mark.asyncio
async def test_cache_filled_while_waiting(delivery):
    queue, status, lookup, fetch = delivery
    missed = asyncio.Event()
    cached = lookup.return_value

    async def lookup_after_wait(url, media_type):
        if lookup.await_count == 2:
            missed.set()
        return cached if lookup.await_count > 2 else None

    lookup.side_effect = lookup_after_wait
    async with queue.acquire(1):
        task = asyncio.create_task(download.run_download_task(2, 2, URL, status, False))
        await asyncio.wait_for(missed.wait(), 2)
        assert not await queue.can_user_download(2)
        fetch.assert_not_awaited()
    await asyncio.wait_for(task, 2)
    fetch.assert_not_awaited()
    assert status.bot.send_video.await_args.kwargs["video"] == "saved"
    assert await queue.can_user_download(2)


@pytest.mark.asyncio
async def test_rejected_cache_upload_overlaps_status(delivery, tmp_path, caplog):
    queue, status, _, fetch = delivery
    path = tmp_path / "demo.mp4"
    path.write_bytes(b"demo")
    fetch.return_value = MediaInfo(
        "demo", 10, "demo", False, 0, Platform.TIKTOK, URL, file_path=path, file_size=4
    )
    editing = asyncio.Event()
    ended = asyncio.Event()

    async def edit(*args, **kwargs):
        editing.set()
        try:
            await asyncio.Event().wait()
        finally:
            ended.set()

    async def send(*, video, **kwargs):
        if video == "saved":
            raise RuntimeError("expired")
        await editing.wait()
        return SimpleNamespace(video=None)

    status.edit_text.side_effect = edit
    status.bot.send_video.side_effect = send
    caplog.set_level(logging.INFO, logger="bot.services.delivery")
    await asyncio.wait_for(download.run_download_task(2, 2, URL, status, False), 2)
    await asyncio.wait_for(ended.wait(), 2)
    fetch.assert_awaited_once()
    assert status.bot.send_video.await_count == 2
    assert not path.exists()
    assert await queue.can_user_download(2)
    assert "cached=0 bytes=4" in caplog.text


@pytest.mark.asyncio
async def test_video_upload_preserves_bytes(tmp_path):
    path = tmp_path / "test.mp4"
    data = bytes(range(256)) * 4096 + b"tail"
    path.write_bytes(data)
    chunks = [chunk async for chunk in video_upload(path).read(AsyncMock())]
    assert len(chunks) == 3
    assert b"".join(chunks) == data
