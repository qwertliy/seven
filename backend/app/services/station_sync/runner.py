from __future__ import annotations

import asyncio
import threading
from collections.abc import Coroutine
from typing import Any, TypeVar

from app.services.station_sync.browser import get_station_browser_manager


T = TypeVar("T")


class StationSyncAsyncRunner:
    """Run station sync coroutines on one long-lived event loop."""

    def __init__(self) -> None:
        """Initialize the runner state."""
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None

    def run(self, coro: Coroutine[Any, Any, T]) -> T:
        """Run one coroutine on the station sync loop and return its result."""
        loop = self._ensure_loop()
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        return future.result()

    def run_many(self, coros: list[Coroutine[Any, Any, T]], *, concurrency: int) -> list[T | BaseException]:
        """Run many coroutines on the station sync loop with limited concurrency."""
        loop = self._ensure_loop()
        future = asyncio.run_coroutine_threadsafe(
            self._gather_limited(coros, concurrency=max(1, concurrency)),
            loop,
        )
        return future.result()

    def stop(self) -> None:
        """Stop the station sync loop and close shared browser resources."""
        with self._lock:
            loop = self._loop
            thread = self._thread
            self._loop = None
            self._thread = None
        if loop is None:
            return
        if loop.is_running():
            close_future = asyncio.run_coroutine_threadsafe(
                get_station_browser_manager().stop(),
                loop,
            )
            close_future.result(timeout=10)
            loop.call_soon_threadsafe(loop.stop)
        if thread is not None:
            thread.join(timeout=10)

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        """Return the long-lived station sync event loop."""
        with self._lock:
            if self._loop is not None and self._loop.is_running():
                return self._loop
            ready = threading.Event()
            loop_holder: dict[str, asyncio.AbstractEventLoop] = {}

            def run_loop() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop_holder["loop"] = loop
                ready.set()
                loop.run_forever()
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                loop.close()

            thread = threading.Thread(
                target=run_loop,
                name="station-sync-async-runner",
                daemon=True,
            )
            thread.start()
            ready.wait()
            self._loop = loop_holder["loop"]
            self._thread = thread
            return self._loop

    async def _gather_limited(self, coros: list[Coroutine[Any, Any, T]], *, concurrency: int) -> list[T | BaseException]:
        """Gather coroutines while limiting concurrent upstream browser work."""
        semaphore = asyncio.Semaphore(max(1, concurrency))

        async def run_one(coro: Coroutine[Any, Any, T]) -> T | BaseException:
            async with semaphore:
                try:
                    return await coro
                except BaseException as exc:
                    return exc

        return await asyncio.gather(*(run_one(coro) for coro in coros))


_RUNNER: StationSyncAsyncRunner | None = None


def get_station_sync_async_runner() -> StationSyncAsyncRunner:
    """Return the singleton station sync async runner."""
    global _RUNNER
    if _RUNNER is None:
        _RUNNER = StationSyncAsyncRunner()
    return _RUNNER


def run_station_sync_coroutine(coro: Coroutine[Any, Any, T]) -> T:
    """Run one station sync coroutine on the shared runner."""
    return get_station_sync_async_runner().run(coro)


def run_station_sync_coroutines(coros: list[Coroutine[Any, Any, T]], *, concurrency: int) -> list[T | BaseException]:
    """Run many station sync coroutines on the shared runner."""
    return get_station_sync_async_runner().run_many(coros, concurrency=concurrency)


def stop_station_sync_async_runner() -> None:
    """Stop the shared station sync async runner."""
    if _RUNNER is not None:
        _RUNNER.stop()
