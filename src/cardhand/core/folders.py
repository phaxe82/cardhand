"""Standard editorial folder structure on disk, plus chunked file copy.

Layout produced by `create_structure()`:

    <ProjectName>/
      01_Footage/
      02_Audio/
      03_Proxies/
      04_Resolve_Project/
      05_Exports/
      06_Graphics/
      07_Documents/
"""

from __future__ import annotations

import hashlib
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# Ordered so the index numbers stay stable.
FOOTAGE = "01_Footage"
AUDIO = "02_Audio"
PROXIES = "03_Proxies"
RESOLVE_PROJECT = "04_Resolve_Project"
EXPORTS = "05_Exports"
GRAPHICS = "06_Graphics"
DOCUMENTS = "07_Documents"

EDITORIAL_FOLDERS: tuple[str, ...] = (
    FOOTAGE,
    AUDIO,
    PROXIES,
    RESOLVE_PROJECT,
    EXPORTS,
    GRAPHICS,
    DOCUMENTS,
)


@dataclass(frozen=True)
class ProjectPaths:
    root: Path
    footage: Path
    audio: Path
    proxies: Path
    resolve_project: Path
    exports: Path
    graphics: Path
    documents: Path

    @classmethod
    def for_root(cls, root: Path) -> ProjectPaths:
        return cls(
            root=root,
            footage=root / FOOTAGE,
            audio=root / AUDIO,
            proxies=root / PROXIES,
            resolve_project=root / RESOLVE_PROJECT,
            exports=root / EXPORTS,
            graphics=root / GRAPHICS,
            documents=root / DOCUMENTS,
        )


def create_structure(parent_dir: Path, project_name: str) -> ProjectPaths:
    """Create <parent_dir>/<project_name>/ with the seven editorial subfolders.

    Idempotent — existing folders are left alone.
    """
    root = parent_dir / project_name
    root.mkdir(parents=True, exist_ok=True)
    for name in EDITORIAL_FOLDERS:
        (root / name).mkdir(exist_ok=True)
    return ProjectPaths.for_root(root)


CHUNK = 1024 * 1024  # 1 MiB


class CopyVerificationError(RuntimeError):
    """Raised when a copied file's checksum doesn't match its source."""


def copy_file(
    src: Path,
    dst: Path,
    on_progress: Callable[[int, int], None] | None = None,
    *,
    verify: bool = True,
) -> Path:
    """Copy a single file, hashing as we go and reading the copy back to verify.

    Preserves mtime so cards retain their original timestamps. With ``verify``
    (the default) the destination is re-read and compared by digest — the one
    safety net that matters when the source card may be wiped afterwards. The
    progress callback (bytes_done, bytes_total) spans both the copy and the
    verify pass so the bar keeps moving. On a mismatch the bad copy is removed
    and CopyVerificationError is raised.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    total = src.stat().st_size
    work_total = total * 2 if verify else total
    src_digest = hashlib.blake2b()
    copied = 0
    with src.open("rb") as r, dst.open("wb") as w:
        while True:
            chunk = r.read(CHUNK)
            if not chunk:
                break
            w.write(chunk)
            src_digest.update(chunk)
            copied += len(chunk)
            if on_progress:
                on_progress(copied, work_total)
    shutil.copystat(src, dst, follow_symlinks=True)
    if verify:
        dst_digest = hashlib.blake2b()
        verified = 0
        with dst.open("rb") as r:
            while True:
                chunk = r.read(CHUNK)
                if not chunk:
                    break
                dst_digest.update(chunk)
                verified += len(chunk)
                if on_progress:
                    on_progress(total + verified, work_total)
        if src_digest.digest() != dst_digest.digest():
            dst.unlink(missing_ok=True)
            raise CopyVerificationError(
                f"Copy verification failed for {src.name}: "
                "destination checksum does not match the source."
            )
    return dst


def unique_destination(dst: Path) -> Path:
    """If `dst` exists, append `_2`, `_3`, ... before the extension."""
    if not dst.exists():
        return dst
    stem, suffix, parent = dst.stem, dst.suffix, dst.parent
    n = 2
    while True:
        candidate = parent / f"{stem}_{n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1
