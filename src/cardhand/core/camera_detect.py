"""Classify dropped files: video vs audio, and which camera bucket.

v1 keeps this simple. The buckets are extension- and filename-prefix-based.
Future iterations can read camera metadata (ExifTool, mediainfo) for exact
camera IDs and group by reel.
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path

VIDEO_EXTS = frozenset({
    ".mov", ".mp4", ".m4v", ".mxf", ".braw", ".r3d", ".ari", ".arx",
    ".avi", ".mkv", ".mts", ".m2ts", ".dpx", ".exr",
})
AUDIO_EXTS = frozenset({
    ".wav", ".aif", ".aiff", ".mp3", ".flac", ".m4a", ".caf",
})


class MediaKind(Enum):
    VIDEO = "video"
    AUDIO = "audio"
    OTHER = "other"


def classify_media(path: Path) -> MediaKind:
    ext = path.suffix.lower()
    if ext in VIDEO_EXTS:
        return MediaKind.VIDEO
    if ext in AUDIO_EXTS:
        return MediaKind.AUDIO
    return MediaKind.OTHER


# Filename-prefix heuristics. Add more as you encounter new cameras in the wild.
_PREFIX_BUCKETS = {
    "B_Cam": ("GX", "GH", "GP", "GOPR"),   # GoPro
    "C_Cam": ("DJI_",),                     # DJI drones
    # Sony, Canon, Blackmagic all use 'C', 'A', 'BMP' prefixes that aren't unique
    # enough to disambiguate without metadata — they fall into A_Cam by default.
}


def camera_bucket(path: Path) -> str:
    """Return the camera subfolder name for a video clip (e.g. 'A_Cam')."""
    name = path.name.upper()
    for bucket, prefixes in _PREFIX_BUCKETS.items():
        if any(name.startswith(p) for p in prefixes):
            return bucket
    return "A_Cam"
