"""ffmpeg wrapper: ProRes Proxy command builder + subprocess with progress.

ffmpeg is located in this order:
  1. Bundled binary at `<package>/resources/ffmpeg` (used inside the .app).
  2. System `ffmpeg` on PATH (handy during dev before we've downloaded a copy).

The transcode command produces a 1920-wide ProRes Proxy .mov, preserving the
source aspect ratio, with audio passed through unchanged.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


class FFmpegNotFoundError(RuntimeError):
    pass


class FFmpegError(RuntimeError):
    def __init__(self, message: str, returncode: int, log_tail: str):
        super().__init__(message)
        self.returncode = returncode
        self.log_tail = log_tail


@dataclass(frozen=True)
class ProxyJob:
    source: Path
    destination: Path
    duration_ms: int | None = None

    @property
    def name(self) -> str:
        return self.source.name


def locate_ffmpeg() -> Path:
    # Inside a py2app bundle, resources are unpacked to Contents/Resources and
    # py2app exposes that directory via the RESOURCEPATH env var. Check there
    # first so the shipped universal binary is always preferred.
    resource_path = os.environ.get("RESOURCEPATH")
    if resource_path:
        in_bundle = Path(resource_path) / "ffmpeg"
        if in_bundle.is_file() and os.access(in_bundle, os.X_OK):
            return in_bundle
    # Running from source (resources/ sits next to the package).
    local = Path(__file__).resolve().parent.parent / "resources" / "ffmpeg"
    if local.is_file() and os.access(local, os.X_OK):
        return local
    system = shutil.which("ffmpeg")
    if system:
        return Path(system)
    # Finder-launched .apps inherit a minimal PATH (no /opt/homebrew or /usr/local).
    for candidate in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        p = Path(candidate)
        if p.is_file() and os.access(p, os.X_OK):
            return p
    raise FFmpegNotFoundError(
        "ffmpeg not found. Expected a bundled binary in the app's Resources, "
        f"at {local}, or ffmpeg on the system PATH."
    )


def prores_proxy_1080p_command(ffmpeg: Path, job: ProxyJob) -> list[str]:
    """Build the ffmpeg arg list for a ProRes Proxy 1080p (1920w) transcode."""
    return [
        str(ffmpeg),
        "-hide_banner",
        "-loglevel", "error",
        "-y",                       # overwrite — orchestrator picks unique names
        "-i", str(job.source),
        "-c:v", "prores_ks",
        "-profile:v", "0",          # 0 = ProRes Proxy
        "-vendor", "apl0",          # Apple-compatible
        "-pix_fmt", "yuv422p10le",
        "-vf", "scale=1920:-2",     # 1920w, even height, preserve AR
        "-c:a", "copy",
        "-progress", "pipe:1",
        "-nostdin",
        str(job.destination),
    ]


_PROGRESS_RE = re.compile(r"^out_time_ms=(\d+)$", re.MULTILINE)
_DURATION_RE = re.compile(r"Duration:\s+(\d+):(\d+):(\d+\.\d+)")
_TIMECODE_RE = re.compile(r"timecode\s*:\s*(\d+):(\d+):(\d+)[:;](\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class MediaProbe:
    duration_ms: int | None
    timecode_s: float | None


def _parse_duration_ms(probe_output: str) -> int | None:
    m = _DURATION_RE.search(probe_output)
    if not m:
        return None
    h, mi, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return int((h * 3600 + mi * 60 + s) * 1000)


def _parse_timecode_s(probe_output: str) -> float | None:
    m = _TIMECODE_RE.search(probe_output)
    if not m:
        return None
    h, mi, s, _f = (int(x) for x in m.groups())
    # Frame portion ignored — second precision is enough for overlap matching.
    return float(h * 3600 + mi * 60 + s)


def probe_media(ffmpeg: Path, source: Path) -> MediaProbe:
    """Read duration and embedded start timecode from one `ffmpeg -i` probe.

    Avoids a separate ffprobe dependency by parsing ffmpeg's stderr. Either
    field is None when it can't be found.
    """
    try:
        proc = subprocess.run(
            [str(ffmpeg), "-hide_banner", "-i", str(source)],
            capture_output=True, text=True,
        )
    except OSError:
        return MediaProbe(None, None)
    return MediaProbe(_parse_duration_ms(proc.stderr), _parse_timecode_s(proc.stderr))


def probe_duration_ms(ffmpeg: Path, source: Path) -> int | None:
    """Best-effort duration in milliseconds. Returns None if unparseable."""
    return probe_media(ffmpeg, source).duration_ms


def transcode(
    job: ProxyJob,
    *,
    ffmpeg: Path | None = None,
    on_progress: Callable[[float], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> Path:
    """Run a ProRes Proxy transcode. Returns the destination path on success.

    Args:
        on_progress: called with 0.0..1.0 as the job advances.
        cancelled: polled between progress reads; if it returns True the
            subprocess is terminated and CancelledError is raised.
    """
    ffmpeg = ffmpeg or locate_ffmpeg()
    duration_ms = (
        job.duration_ms if job.duration_ms is not None else probe_duration_ms(ffmpeg, job.source)
    )
    job.destination.parent.mkdir(parents=True, exist_ok=True)

    cmd = prores_proxy_1080p_command(ffmpeg, job)
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    log_tail: list[str] = []
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            log_tail.append(line)
            if len(log_tail) > 200:
                log_tail.pop(0)
            if cancelled and cancelled():
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise CancelledError(f"Transcode of {job.name} cancelled")
            if on_progress and duration_ms:
                m = _PROGRESS_RE.match(line.strip())
                if m:
                    elapsed_ms = int(m.group(1)) / 1000  # microseconds -> ms
                    pct = max(0.0, min(1.0, elapsed_ms / duration_ms))
                    on_progress(pct)
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()

    if proc.returncode != 0:
        stderr = proc.stderr.read() if proc.stderr else ""
        raise FFmpegError(
            f"ffmpeg failed for {job.name} (exit {proc.returncode})",
            proc.returncode,
            stderr or "".join(log_tail),
        )
    if on_progress:
        on_progress(1.0)
    return job.destination


class CancelledError(RuntimeError):
    """Raised when a job is cancelled mid-flight."""


def proxy_destination_for(source: Path, proxies_dir: Path) -> Path:
    """Mirror the original filename with `_proxy.mov` next to peers in 03_Proxies/."""
    return proxies_dir / f"{source.stem}_proxy.mov"


__all__ = [
    "ProxyJob",
    "FFmpegError",
    "FFmpegNotFoundError",
    "CancelledError",
    "locate_ffmpeg",
    "prores_proxy_1080p_command",
    "MediaProbe",
    "probe_media",
    "probe_duration_ms",
    "transcode",
    "proxy_destination_for",
]


if __name__ == "__main__":  # pragma: no cover - manual usage
    if len(sys.argv) != 3:
        print("Usage: python -m cardhand.proxies.ffmpeg <source> <destination>")
        sys.exit(2)
    src, dst = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    transcode(ProxyJob(src, dst), on_progress=lambda p: print(f"{p:.1%}", end="\r"))
    print(f"\nDone: {dst}")
