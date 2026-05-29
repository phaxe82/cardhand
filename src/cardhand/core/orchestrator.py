"""End-to-end ingest workflow.

The `Orchestrator` is a QObject that emits signals consumed by the UI. The
actual work runs in a background `threading.Thread` so the UI thread stays
responsive. The Resolve Python API does not require main-thread affinity in
practice, so we call it directly from the worker thread.

Pipeline stages:
    1. Validate     — Resolve reachable, destination writable
    2. Folders      — create the seven editorial subfolders
    3. Copy         — copy each source clip into 01_Footage/<camera>/
    4. Project      — create the Resolve project, save into 04_Resolve_Project/
    5. Bins         — mirror the seven folders as bins in the Media Pool
    6. Import       — import copied clips into the right bins
    7. Proxies      — transcode in parallel, link each as it completes
    8. Save         — save the project
"""

from __future__ import annotations

import shutil
import threading
from concurrent.futures import as_completed
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ..proxies.ffmpeg import (
    FFmpegNotFoundError,
    ProxyJob,
    locate_ffmpeg,
    probe_media,
    proxy_destination_for,
)
from ..proxies.queue import ProxyQueue, ProxyResult
from ..resolve import media as resolve_media
from ..resolve import project as resolve_project
from ..resolve.connection import connect
from . import audio_match, camera_detect, folders


class ClipStatus(Enum):
    PENDING = "pending"
    COPYING = "copying"
    COPIED = "copied"
    IMPORTED = "imported"
    TRANSCODING = "transcoding"
    LINKED = "linked"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class ClipRecord:
    source: Path
    media_kind: camera_detect.MediaKind
    camera_bucket: str
    copied: Path | None = None
    proxy: Path | None = None
    media_pool_item: object | None = None
    status: ClipStatus = ClipStatus.PENDING
    error: str | None = None
    tc_range: audio_match.TcRange | None = None
    paired_audio_source: Path | None = None
    duration_ms: int | None = None


class IngestMode(Enum):
    CREATE = "create"
    ADD = "add"


@dataclass
class IngestRequest:
    project_name: str
    destination: Path
    sources: list[Path]
    mode: IngestMode = IngestMode.CREATE
    workers: int = 4


@dataclass
class IngestSummary:
    project_paths: folders.ProjectPaths
    clips: list[ClipRecord]
    cancelled: bool = False

    @property
    def num_linked(self) -> int:
        return sum(1 for c in self.clips if c.status == ClipStatus.LINKED)

    @property
    def num_failed(self) -> int:
        return sum(1 for c in self.clips if c.status == ClipStatus.FAILED)


class Orchestrator(QObject):
    # UI-facing signals
    stage_changed = Signal(str)                       # human-readable stage label
    clip_added = Signal(str, str)                     # clip_id (source path), display name
    clip_status = Signal(str, str, float)             # clip_id, status name, 0..1 progress
    clip_paired = Signal(str, str)                    # clip_id, paired audio filename
    overall_progress = Signal(float)                  # 0..1
    finished = Signal(object)                         # IngestSummary
    failed = Signal(str)                              # top-level error message

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._queue: ProxyQueue | None = None

    # ------------------------- public API -------------------------

    def start(self, request: IngestRequest) -> None:
        if self._thread and self._thread.is_alive():
            raise RuntimeError("An ingest is already in progress.")
        self._cancel.clear()
        self._thread = threading.Thread(
            target=self._run_safe, args=(request,), daemon=True, name="ingest-orchestrator"
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancel.set()
        if self._queue:
            self._queue.cancel_all()

    # ------------------------- worker thread -------------------------

    def _run_safe(self, request: IngestRequest) -> None:
        try:
            self._run(request)
        except Exception as exc:  # noqa: BLE001 - last resort guard
            self.failed.emit(f"{type(exc).__name__}: {exc}")

    def _run(self, req: IngestRequest) -> None:
        # 1) Validate
        self.stage_changed.emit("Preparing")
        connect()  # raises if Resolve not reachable
        resolve_project.verify_writable()  # raises if a modal blocks scripting
        if not req.destination.exists():
            req.destination.mkdir(parents=True, exist_ok=True)

        clips = _discover_clips(req.sources)
        if not clips:
            self.failed.emit("No media files found in the dropped items.")
            return
        for c in clips:
            self.clip_added.emit(str(c.source), c.source.name)

        # Bail early if the destination volume clearly can't hold footage + proxies.
        # The 1.25x leaves rough headroom for the ProRes proxies written alongside.
        required = int(sum(_safe_size(c.source) for c in clips) * 1.25)
        free = shutil.disk_usage(req.destination).free
        if free < required:
            self.failed.emit(
                f"Not enough free space at {req.destination}: need about "
                f"{_human_bytes(required)} (footage plus proxies), but only "
                f"{_human_bytes(free)} is available."
            )
            return

        # 2) Folders
        self.stage_changed.emit("Creating folders")
        paths = folders.create_structure(req.destination, req.project_name)

        # 3) Copy
        self.stage_changed.emit("Copying footage")
        self._copy_all(clips, paths)
        if self._cancel.is_set():
            self.finished.emit(IngestSummary(paths, clips, cancelled=True))
            return

        # 3.5) Match external audio to video via BWF timecode + container TC.
        self.stage_changed.emit("Matching external audio")
        self._pair_external_audio(clips)
        if self._cancel.is_set():
            self.finished.emit(IngestSummary(paths, clips, cancelled=True))
            return

        # 4) Project — create new, or load an existing one to add to.
        if req.mode == IngestMode.CREATE:
            self.stage_changed.emit("Creating Resolve project")
            resolve_project.create_project(req.project_name, paths.resolve_project)
        else:
            self.stage_changed.emit("Loading Resolve project")
            resolve_project.load_project(req.project_name)

        # 5) Bins
        self.stage_changed.emit("Creating bins")
        resolve_project.create_bins(list(folders.EDITORIAL_FOLDERS))

        # 6) Import
        self.stage_changed.emit("Importing into Resolve")
        self._import_all(clips, paths)

        # 7) Proxies (parallel) + link as each finishes
        self.stage_changed.emit("Generating proxies")
        self._transcode_and_link(clips, paths, req.workers)
        if self._cancel.is_set():
            self.finished.emit(IngestSummary(paths, clips, cancelled=True))
            return

        # 8) Save
        self.stage_changed.emit("Saving project")
        resolve_project.save_project()
        self._emit_overall(clips)
        self.finished.emit(IngestSummary(paths, clips))

    # ------------------------- stages -------------------------

    def _copy_all(self, clips: list[ClipRecord], paths: folders.ProjectPaths) -> None:
        total = len(clips)
        for i, clip in enumerate(clips):
            if self._cancel.is_set():
                return
            if clip.media_kind == camera_detect.MediaKind.AUDIO:
                dest_dir = paths.audio
            elif clip.media_kind == camera_detect.MediaKind.VIDEO:
                dest_dir = paths.footage / clip.camera_bucket
            else:
                dest_dir = paths.footage / "Other"
            dest = folders.unique_destination(dest_dir / clip.source.name)
            self._set_status(clip, ClipStatus.COPYING, 0.0)
            try:
                folders.copy_file(
                    clip.source,
                    dest,
                    on_progress=lambda done, tot, c=clip: self._set_status(
                        c, ClipStatus.COPYING, done / tot if tot else 0.0
                    ),
                )
                clip.copied = dest
                self._set_status(clip, ClipStatus.COPIED, 1.0)
            except Exception as exc:
                clip.error = f"copy failed: {exc}"
                self._set_status(clip, ClipStatus.FAILED, 0.0)
            self.overall_progress.emit((i + 1) / total * 0.3)  # copy is ~30% of total

    def _pair_external_audio(self, clips: list[ClipRecord]) -> None:
        try:
            ffmpeg = locate_ffmpeg()
        except FFmpegNotFoundError:
            return  # No ffmpeg -> can't read video TC; leave clips unpaired.

        video_ranges: dict[Path, audio_match.TcRange] = {}
        audio_ranges: dict[Path, audio_match.TcRange] = {}
        by_copied: dict[Path, ClipRecord] = {}

        for clip in clips:
            if self._cancel.is_set() or clip.copied is None:
                continue
            by_copied[clip.copied] = clip
            if clip.media_kind == camera_detect.MediaKind.AUDIO:
                r = audio_match.read_bwf_range(clip.copied)
                if r is not None:
                    audio_ranges[clip.copied] = r
                    clip.tc_range = r
            elif clip.media_kind == camera_detect.MediaKind.VIDEO:
                probe = probe_media(ffmpeg, clip.copied)
                clip.duration_ms = probe.duration_ms
                if probe.timecode_s is not None and probe.duration_ms is not None:
                    r = audio_match.TcRange(
                        probe.timecode_s, probe.timecode_s + probe.duration_ms / 1000
                    )
                    video_ranges[clip.copied] = r
                    clip.tc_range = r

        if not video_ranges or not audio_ranges:
            return
        pairings = audio_match.pair_video_to_audio(video_ranges, audio_ranges)
        for vid_path, aud_path in pairings.items():
            vid_clip = by_copied.get(vid_path)
            aud_clip = by_copied.get(aud_path)
            if vid_clip is None or aud_clip is None:
                continue
            vid_clip.paired_audio_source = aud_clip.source
            self.clip_paired.emit(str(vid_clip.source), aud_clip.source.name)

    def _import_all(
        self,
        clips: list[ClipRecord],
        paths: folders.ProjectPaths,
    ) -> None:
        # Group clips by *bin path* (a tuple of folder names from root), not by
        # Folder reference — Resolve's Folder objects go stale across mutations.
        groups: dict[tuple[str, ...], list[ClipRecord]] = {}
        for clip in clips:
            if clip.status == ClipStatus.FAILED or clip.copied is None:
                continue
            if clip.media_kind == camera_detect.MediaKind.AUDIO:
                bin_path = (folders.AUDIO,)
            else:
                bin_path = (folders.FOOTAGE, clip.camera_bucket)
            groups.setdefault(bin_path, []).append(clip)

        for bin_path, group in groups.items():
            # Resolve a fresh Folder reference right before we use it.
            target_bin = resolve_project.ensure_bin_path(*bin_path)
            paths_list = [c.copied for c in group if c.copied is not None]
            items = resolve_media.import_into_bin(target_bin, paths_list)
            index = resolve_media.index_by_source_path(items)
            for clip in group:
                if clip.copied is None:
                    continue
                item = index.get(str(clip.copied))
                if item is None:
                    clip.error = "Resolve did not return a MediaPoolItem for this clip"
                    self._set_status(clip, ClipStatus.FAILED, 0.0)
                    continue
                clip.media_pool_item = item
                if clip.paired_audio_source is not None:
                    resolve_media.set_comment(
                        item, f"Paired audio: {clip.paired_audio_source.name}"
                    )
                self._set_status(clip, ClipStatus.IMPORTED, 1.0)
        self.overall_progress.emit(0.45)

    def _transcode_and_link(
        self,
        clips: list[ClipRecord],
        paths: folders.ProjectPaths,
        workers: int,
    ) -> None:
        targets = [
            c for c in clips
            if c.status == ClipStatus.IMPORTED
            and c.media_kind == camera_detect.MediaKind.VIDEO
            and c.copied is not None
        ]
        # Audio clips don't need proxies — mark them linked-equivalent (skipped).
        for c in clips:
            if c.media_kind == camera_detect.MediaKind.AUDIO and c.status == ClipStatus.IMPORTED:
                self._set_status(c, ClipStatus.SKIPPED, 1.0)

        if not targets:
            self.overall_progress.emit(1.0)
            return

        self._queue = ProxyQueue(max_workers=workers)
        try:
            future_to_clip = {}
            for clip in targets:
                assert clip.copied is not None
                job = ProxyJob(
                    source=clip.copied,
                    destination=proxy_destination_for(clip.copied, paths.proxies),
                    duration_ms=clip.duration_ms,
                )
                self._set_status(clip, ClipStatus.TRANSCODING, 0.0)
                fut = self._queue.submit(
                    job,
                    on_progress=lambda src, p, c=clip: self._set_status(
                        c, ClipStatus.TRANSCODING, p
                    ),
                )
                future_to_clip[fut] = clip

            total = len(future_to_clip)
            done = 0
            for fut in as_completed(future_to_clip):
                clip = future_to_clip[fut]
                result: ProxyResult = fut.result()
                if result.cancelled:
                    clip.error = "cancelled"
                    self._set_status(clip, ClipStatus.FAILED, 0.0)
                elif result.error:
                    clip.error = result.error
                    self._set_status(clip, ClipStatus.FAILED, 0.0)
                else:
                    clip.proxy = result.destination
                    # Link on this thread — the Resolve API tolerates it.
                    try:
                        resolve_media.link_proxy(clip.media_pool_item, result.destination)
                        self._set_status(clip, ClipStatus.LINKED, 1.0)
                    except Exception as exc:
                        clip.error = f"link failed: {exc}"
                        self._set_status(clip, ClipStatus.FAILED, 0.0)
                done += 1
                self.overall_progress.emit(0.45 + 0.55 * (done / total))
        finally:
            self._queue.shutdown(wait=False)
            self._queue = None

    # ------------------------- helpers -------------------------

    def _set_status(self, clip: ClipRecord, status: ClipStatus, progress: float) -> None:
        clip.status = status
        self.clip_status.emit(str(clip.source), status.value, progress)

    def _emit_overall(self, clips: list[ClipRecord]) -> None:
        self.overall_progress.emit(1.0)


def _safe_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _human_bytes(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} TB"


def _discover_clips(sources: list[Path]) -> list[ClipRecord]:
    """Walk dropped paths and return a flat list of media files."""
    out: list[ClipRecord] = []
    seen: set[Path] = set()

    def visit(p: Path) -> None:
        if p in seen:
            return
        seen.add(p)
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if child.name.startswith("."):
                    continue
                visit(child)
            return
        if not p.is_file():
            return
        kind = camera_detect.classify_media(p)
        if kind == camera_detect.MediaKind.OTHER:
            return
        out.append(
            ClipRecord(
                source=p,
                media_kind=kind,
                camera_bucket=camera_detect.camera_bucket(p),
            )
        )

    for s in sources:
        visit(s.resolve())
    return out
