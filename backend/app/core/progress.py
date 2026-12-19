"""Progress of one analysis, as the flow really goes (TODO item 4).

The nodes report what they start (`stage`), what they learn about the video (`video`)
and, in the Map step, every chunk that is accepted (`chunk_done`). The job page shows
exactly this: no invented percentages. The only count is chunks done out of chunks
total, both real.

Best effort: a progress error never stops an analysis. Thread safe: the worker writes,
the API threads read `snapshot()`.
"""

import logging
import threading
from datetime import UTC, datetime
from typing import Literal

logger = logging.getLogger(__name__)

Stage = Literal["metadata", "transcript", "summarize", "map", "combine", "save"]
STAGES: tuple[Stage, ...] = ("metadata", "transcript", "summarize", "map", "combine", "save")


class Progress:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.steps: list[tuple[Stage, datetime]] = []  # stages in order, with their start
        self.chunks_total: int | None = None
        self.chunks_done = 0
        self.video: dict | None = None  # title, channel, duration_seconds

    @property
    def stage(self) -> Stage | None:
        return self.steps[-1][0] if self.steps else None

    def start(self, stage: Stage, *, chunks_total: int | None = None) -> None:
        with self._lock:
            if self.steps and self.steps[-1][0] == stage:  # a retried node
                return
            self.steps.append((stage, datetime.now(UTC)))
            if chunks_total is not None:
                self.chunks_total, self.chunks_done = chunks_total, 0

    def chunk_done(self) -> None:
        with self._lock:
            self.chunks_done += 1

    def set_video(self, title: str, channel: str | None, duration_seconds: int | None) -> None:
        with self._lock:
            self.video = {"title": title, "channel": channel, "duration_seconds": duration_seconds}

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "stage": self.stage,
                "steps": [{"stage": s, "started_at": t} for s, t in self.steps],
                "chunks_total": self.chunks_total,
                "chunks_done": self.chunks_done,
                "video": dict(self.video) if self.video else None,
            }


def report(progress: "Progress | None", method: str, *args, **kwargs) -> None:
    """Calls `progress.<method>` if there is a tracker; never raises."""
    if progress is None:
        return
    try:
        getattr(progress, method)(*args, **kwargs)
    except Exception:  # progress is best effort
        logger.warning("Progress update %s failed", method, exc_info=True)
