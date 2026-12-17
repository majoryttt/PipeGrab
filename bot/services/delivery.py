import logging
from pathlib import Path
from time import perf_counter

from aiogram.types import FSInputFile

logger = logging.getLogger(__name__)


def video_upload(path: Path | str) -> FSInputFile:
    # Each aiogram file read dispatches work to the thread pool.
    return FSInputFile(path, chunk_size=512 * 1024)


class DeliveryTimer:
    """Track one chat delivery until Telegram acknowledges the primary media."""

    def __init__(self) -> None:
        self.started = self.last = perf_counter()
        self.stage = "cache"
        self.elapsed = dict.fromkeys(("cache", "queue", "download", "send"), 0.0)

    def switch(self, stage: str) -> None:
        now = perf_counter()
        self.elapsed[self.stage] += (now - self.last) * 1000
        self.last = now
        self.stage = stage

    def delivered(self, platform: str, kind: str, size: int, *, cached: bool) -> None:
        self.switch("done")
        logger.info(
            "delivery platform=%s type=%s cached=%d bytes=%d cache_ms=%.2f "
            "queue_ms=%.2f download_ms=%.2f send_ms=%.2f total_ms=%.2f",
            platform,
            kind,
            cached,
            size,
            self.elapsed["cache"],
            self.elapsed["queue"],
            self.elapsed["download"],
            self.elapsed["send"],
            (self.last - self.started) * 1000,
        )
