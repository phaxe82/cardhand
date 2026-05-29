"""Parallel proxy transcode queue using `concurrent.futures.ThreadPoolExecutor`.

This is a thin wrapper that exposes a future-per-job API. The orchestrator
submits all jobs, then consumes them via `as_completed()` and calls
`LinkProxyMedia` on each successful one.

Cancellation is cooperative: `cancel_all()` sets a threading.Event that each
running transcode polls between progress reads, terminating its ffmpeg
subprocess.
"""

from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .ffmpeg import (
    CancelledError,
    FFmpegError,
    ProxyJob,
    locate_ffmpeg,
    transcode,
)


@dataclass
class ProxyResult:
    source: Path
    destination: Path
    error: str | None = None
    cancelled: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and not self.cancelled


ProgressCallback = Callable[[Path, float], None]


class ProxyQueue:
    def __init__(self, max_workers: int):
        self.max_workers = max(1, max_workers)
        self._executor = ThreadPoolExecutor(
            max_workers=self.max_workers,
            thread_name_prefix="ingest-proxy",
        )
        self._cancel = threading.Event()
        self._ffmpeg = locate_ffmpeg()

    def submit(
        self,
        job: ProxyJob,
        on_progress: ProgressCallback | None = None,
    ) -> Future[ProxyResult]:
        return self._executor.submit(self._run, job, on_progress)

    def cancel_all(self) -> None:
        self._cancel.set()

    def shutdown(self, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait, cancel_futures=True)

    def _run(self, job: ProxyJob, on_progress: ProgressCallback | None) -> ProxyResult:
        src = job.source
        try:
            transcode(
                job,
                ffmpeg=self._ffmpeg,
                on_progress=(lambda p: on_progress(src, p)) if on_progress else None,
                cancelled=self._cancel.is_set,
            )
            return ProxyResult(source=src, destination=job.destination)
        except CancelledError:
            return ProxyResult(source=src, destination=job.destination, cancelled=True)
        except FFmpegError as exc:
            tail = (exc.log_tail or "").strip().splitlines()[-3:]
            msg = f"ffmpeg exit {exc.returncode}: {' | '.join(tail) or str(exc)}"
            return ProxyResult(source=src, destination=job.destination, error=msg)
        except Exception as exc:  # pragma: no cover - defensive
            return ProxyResult(
                source=src,
                destination=job.destination,
                error=f"{type(exc).__name__}: {exc}",
            )
