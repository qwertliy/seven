from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator


@dataclass
class ProgressReporter:
    """Print realtime progress, throughput and ETA for long-running sync loops."""

    label: str
    total: int
    interval_seconds: float = 2.0

    def __post_init__(self) -> None:
        """Initialize timers and render the start line."""
        self.current = 0
        self.started_at = time.monotonic()
        self.last_rendered_at = 0.0
        self.last_rendered_current = -1
        self.render(force=True)

    def advance(self, step: int = 1) -> None:
        """Advance processed count and render when the reporting interval is reached."""
        self.current += step
        self.render()

    def render(self, *, force: bool = False) -> None:
        """Render one progress line."""
        now = time.monotonic()
        if self.total and self.current >= self.total and self.last_rendered_current >= self.total:
            return
        if not force and now - self.last_rendered_at < self.interval_seconds and self.current < self.total:
            return
        self.last_rendered_at = now
        self.last_rendered_current = self.current
        elapsed = max(now - self.started_at, 0.001)
        speed = self.current / elapsed
        percent = (self.current / self.total * 100) if self.total else 100
        remaining = max(self.total - self.current, 0)
        eta_seconds = remaining / speed if speed > 0 else 0
        print(
            f"[progress] {self.label}: {self.current}/{self.total} "
            f"({percent:.1f}%) speed={speed:.1f}/s eta={_format_seconds(eta_seconds)}",
            flush=True,
        )

    def finish(self) -> None:
        """Render the final progress line."""
        self.current = min(self.current, self.total) if self.total else self.current
        self.render(force=True)


@contextmanager
def sync_stage(label: str) -> Iterator[None]:
    """Print start and end timing for one sync stage."""
    started_at = time.monotonic()
    print(f"[stage] {label} started", flush=True)
    try:
        yield
    finally:
        elapsed = time.monotonic() - started_at
        print(f"[stage] {label} finished in {_format_seconds(elapsed)}", flush=True)


def progress_enabled(value: bool | None = None) -> bool:
    """Return whether realtime progress should be printed."""
    if value is not None:
        return value
    return sys.stdout.isatty()


def _format_seconds(seconds: float) -> str:
    """Format seconds into a compact duration string."""
    seconds = max(int(seconds), 0)
    minutes, second = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    if hours:
        return f"{hours}h{minute:02d}m{second:02d}s"
    if minute:
        return f"{minute}m{second:02d}s"
    return f"{second}s"
