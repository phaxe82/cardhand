"""Match external audio recordings to video clips by overlapping timecode.

Audio ranges come from the BWF `bext` chunk (start = TimeReference samples /
sample rate; duration = data-chunk size / block align / sample rate), read by
`read_bwf_range`. Video ranges are supplied by the caller (the orchestrator
derives them from `ffmpeg.probe_media`).

A pairing is recorded when a video clip's TC range overlaps at least
`min_overlap_s` seconds with an audio file's TC range. Each video is matched
to the audio with the greatest overlap; one audio file may pair with many
clips (a rolling lav recording covering multiple takes).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TcRange:
    start_s: float
    end_s: float

    def overlap_s(self, other: TcRange) -> float:
        lo = max(self.start_s, other.start_s)
        hi = min(self.end_s, other.end_s)
        return max(0.0, hi - lo)


def read_bwf_range(path: Path) -> TcRange | None:
    """Return start/end seconds for a BWF WAV file, or None if not BWF.

    A non-BWF WAV (no `bext` chunk) returns None — we treat it as a clip
    without embedded timecode and skip pairing.
    """
    try:
        with path.open("rb") as f:
            header = f.read(12)
            if len(header) < 12 or header[0:4] != b"RIFF" or header[8:12] != b"WAVE":
                return None
            sample_rate: int | None = None
            block_align: int | None = None
            time_ref: int | None = None
            data_size: int | None = None
            while True:
                hdr = f.read(8)
                if len(hdr) < 8:
                    break
                cid = hdr[:4]
                csize = struct.unpack("<I", hdr[4:8])[0]
                start = f.tell()
                if cid == b"fmt ":
                    fmt = f.read(min(csize, 16))
                    if len(fmt) >= 14:
                        sample_rate = struct.unpack("<I", fmt[4:8])[0]
                        block_align = struct.unpack("<H", fmt[12:14])[0]
                elif cid == b"bext" and csize >= 346:
                    # bext header is fixed-width strings up to TimeReference:
                    # 256 (Description) + 32 (Originator) + 32 (OrigRef)
                    # + 10 (OrigDate) + 8 (OrigTime) = 338 bytes.
                    f.seek(338, 1)
                    lo, hi = struct.unpack("<II", f.read(8))
                    time_ref = (hi << 32) | lo
                elif cid == b"data":
                    data_size = csize
                # RIFF chunks are word-aligned.
                f.seek(start + csize + (csize & 1))
            if not sample_rate or not block_align or time_ref is None:
                return None
            start_s = time_ref / sample_rate
            if data_size is None:
                return TcRange(start_s, start_s)
            samples = data_size // block_align
            return TcRange(start_s, start_s + samples / sample_rate)
    except (OSError, struct.error):
        return None


def pair_video_to_audio(
    video_ranges: dict[Path, TcRange],
    audio_ranges: dict[Path, TcRange],
    *,
    min_overlap_s: float = 1.0,
) -> dict[Path, Path]:
    """For each video path, pick the audio path with greatest TC overlap."""
    out: dict[Path, Path] = {}
    for vid, vr in video_ranges.items():
        best: tuple[Path, float] | None = None
        for aud, ar in audio_ranges.items():
            ov = vr.overlap_s(ar)
            if ov >= min_overlap_s and (best is None or ov > best[1]):
                best = (aud, ov)
        if best is not None:
            out[vid] = best[0]
    return out
