"""Offline delivery benchmark. Run with python -m benchmarks.delivery."""

import asyncio
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch


async def benchmark(root: Path):
    from bot.handlers import download as handler
    from bot.services.cache_service import CachedMedia
    from bot.services.downloader import MediaInfo, Platform
    from bot.services.queue_manager import QueueManager

    url = "https://www.tiktok.com/@demo/video/123"
    size = 32 * 1024**2
    source = root / "source.mp4"
    source.write_bytes(bytes(range(256)) * (size // 256))
    path = root / "video.mp4"
    media = MediaInfo(
        "demo",
        10,
        "demo",
        False,
        0,
        Platform.TIKTOK,
        url,
        file_path=path,
        file_size=size,
    )
    cached = CachedMedia(
        "", url, "cached", None, "TikTok", "video", "demo", size, 10, 0, 0, None
    )
    queue = QueueManager()
    status = AsyncMock(message_id=1)

    async def edit(*args, **kwargs):
        await asyncio.sleep(0.08)

    status.edit_text.side_effect = edit
    chunks = 0
    delivered = 0.0

    async def send_video(*, video, **kwargs):
        nonlocal chunks, delivered
        if isinstance(video, str):
            assert video == "cached"
        else:
            count = 0
            async for chunk in video.read(status.bot):
                count += len(chunk)
                chunks += 1
            assert count == size
        delivered = perf_counter()
        return SimpleNamespace(video=None)

    status.bot.send_video.side_effect = send_video

    async def busy_slot(ready):
        async with queue.acquire(2):
            ready.set()
            await asyncio.sleep(0.2)

    with (
        patch.object(handler, "queue_manager", queue),
        patch.object(handler.cache_service, "get_cached", AsyncMock()) as lookup,
        patch.object(
            handler.downloader_service, "download_media", AsyncMock(return_value=media)
        ),
        patch.object(handler.stats_service, "record_download", AsyncMock()),
    ):
        for scenario in ("upload", "cached", "cached_busy"):
            lookup.return_value = None if scenario == "upload" else cached
            times = []
            for _ in range(11):
                chunks = 0
                if scenario == "upload":
                    path.hardlink_to(source)
                if scenario == "cached_busy":
                    ready = asyncio.Event()
                    task = asyncio.create_task(busy_slot(ready))
                    await ready.wait()
                start = perf_counter()
                await handler.run_download_task(1, 1, url, status, False)
                assert delivered >= start
                times.append((delivered - start) * 1000)
                if scenario == "cached_busy":
                    await task
                await asyncio.sleep(0)
            print(f"{scenario}: median_ms={median(times[1:]):.2f} chunks={chunks}")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        os.environ.update(
            MAX_CONCURRENT_DOWNLOADS="1",
            MAX_FILE_SIZE_MB="50",
            DOWNLOADS_DIR=tmp,
            COOKIES_FILE=f"{tmp}/cookies.txt",
            STATS_DB_PATH=f"{tmp}/stats.db",
            CACHE_DB_PATH=f"{tmp}/cache.db",
            USER_SETTINGS_DB_PATH=f"{tmp}/settings.db",
        )
        asyncio.run(benchmark(Path(tmp)))
