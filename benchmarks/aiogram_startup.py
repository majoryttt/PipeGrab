"""Linux benchmark. Run with python -m benchmarks.aiogram_startup [--defer]."""

import os
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter, process_time


def rss() -> float:
    return (
        int(Path("/proc/self/statm").read_text().split()[1])
        * os.sysconf("SC_PAGE_SIZE")
        / 2**20
    )


def benchmark(defer: bool) -> None:
    start = perf_counter()
    cpu = process_time()
    if defer:
        from bot.aiogram_startup import prepare_aiogram

        if not prepare_aiogram():
            raise RuntimeError(
                "Unverified dependency versions or aiogram already loaded"
            )

    from aiogram.methods import GetUpdates, SendVideo
    from aiogram.methods.base import Response

    from bot import main

    bot = main.build_bot()
    dp = main.Dispatcher()
    for router in (main.base_router, main.download_router, main.inline_router):
        dp.include_router(router)

    poll = Response[GetUpdates.__returning__]
    poll.model_validate({"ok": True, "result": []})
    message = {
        "message_id": 1,
        "date": 1700000000,
        "chat": {"type": "private", "id": 1},
        "from": {"id": 1, "is_bot": False, "first_name": "Test"},
        "text": "https://example.org/video",
    }
    data = {"ok": True, "result": [{"update_id": 1, "message": message}]}
    context = {"bot": bot}
    print(
        f"defer={defer} ready_s={perf_counter() - start:.3f} cpu_s={process_time() - cpu:.3f} rss_mib={rss():.1f}",
        flush=True,
    )

    def cycle():
        update = poll.model_validate(data, context=context).result[0]
        request = SendVideo(
            chat_id=update.message.chat.id, video="cached", supports_streaming=True
        )
        return request.model_dump(exclude_none=True)

    start = process_time()
    payload = cycle()
    first = process_time() - start
    assert payload["video"] == "cached" and payload["chat_id"] == 1
    samples = []
    for _ in range(20):
        start = process_time()
        for _ in range(500):
            cycle()
        samples.append((process_time() - start) * 1e6 / 500)
    print(
        f"first_cpu_us={first * 1e6:.1f} median_cpu_us={median(samples):.2f} rss_mib={rss():.1f}",
        flush=True,
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        os.environ.update(
            BOT_TOKEN="123456:fake",
            LOCAL_BOT_API_URL="",
            TELEGRAM_PROXY="",
            DOWNLOADS_DIR=tmp,
            COOKIES_FILE=f"{tmp}/cookies.txt",
            STATS_DB_PATH=f"{tmp}/stats.db",
            CACHE_DB_PATH=f"{tmp}/cache.db",
            USER_SETTINGS_DB_PATH=f"{tmp}/settings.db",
        )
        benchmark("--defer" in sys.argv)
