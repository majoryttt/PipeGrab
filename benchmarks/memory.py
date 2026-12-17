"""Offline Linux RSS and SQLite benchmark. Run with python -m benchmarks.memory."""

import asyncio
import gc
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter


def snapshot(stage: str) -> None:
    fields = {}
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith(("VmRSS:", "RssAnon:", "VmSwap:")):
            key, value = line.split(":")
            fields[key] = int(value.split()[0]) / 1024
    descriptors = len(os.listdir("/proc/self/fd"))
    print(
        f"{stage}: rss_mib={fields['VmRSS']:.1f} anon_mib={fields['RssAnon']:.1f} "
        f"swap_mib={fields['VmSwap']:.1f} fds={descriptors}",
        flush=True,
    )


async def benchmark() -> None:
    from importlib import import_module

    snapshot("python")
    for module in ("aiogram", "yt_dlp", "bot.main"):
        import_module(module)
        snapshot(module)

    from bot.services.cache_service import cache_service
    from bot.services.stats_service import stats_service
    from bot.services.user_settings_service import user_settings_service

    gc.collect()
    snapshot("before workload")
    for batch in range(1, 4):
        times = []
        for _ in range(100):
            start = perf_counter()
            await cache_service.get_cached("https://example.org/a", "video")
            await user_settings_service.is_inline_no_caption(1)
            await stats_service.record_download(1, "example", "video")
            times.append((perf_counter() - start) * 1000)
        snapshot(f"{batch * 100} cycles")
        print(f"median_ms={median(times):.2f} p95_ms={sorted(times)[94]:.2f}")
    gc.collect()
    snapshot("after GC")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        os.environ.update(
            DOWNLOADS_DIR=tmp,
            COOKIES_FILE=f"{tmp}/cookies.txt",
            STATS_DB_PATH=f"{tmp}/stats.db",
            CACHE_DB_PATH=f"{tmp}/cache.db",
            USER_SETTINGS_DB_PATH=f"{tmp}/settings.db",
        )
        asyncio.run(benchmark())
