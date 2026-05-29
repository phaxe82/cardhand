import struct
from pathlib import Path

from cardhand.core import audio_match
from cardhand.core.audio_match import TcRange


def test_overlap_seconds():
    assert TcRange(0, 10).overlap_s(TcRange(5, 20)) == 5
    assert TcRange(0, 5).overlap_s(TcRange(10, 20)) == 0
    assert TcRange(0, 10).overlap_s(TcRange(2, 4)) == 2


def test_pair_picks_greatest_overlap():
    vids = {Path("v1"): TcRange(0, 10)}
    auds = {Path("a1"): TcRange(0, 3), Path("a2"): TcRange(0, 9)}
    assert audio_match.pair_video_to_audio(vids, auds) == {Path("v1"): Path("a2")}


def test_pair_respects_min_overlap():
    vids = {Path("v"): TcRange(0, 10)}
    auds = {Path("a"): TcRange(9.5, 20)}  # only 0.5s overlap, below the 1.0s default
    assert audio_match.pair_video_to_audio(vids, auds) == {}


def test_pair_one_audio_to_many_videos():
    vids = {Path("v1"): TcRange(0, 10), Path("v2"): TcRange(10, 20)}
    auds = {Path("roll"): TcRange(0, 30)}
    out = audio_match.pair_video_to_audio(vids, auds)
    assert out == {Path("v1"): Path("roll"), Path("v2"): Path("roll")}


def _build_bwf(path: Path, sample_rate: int, block_align: int, time_ref: int, data_size: int) -> None:
    """Write a minimal BWF WAV with fmt + bext + data chunks."""
    fmt = struct.pack(
        "<HHIIHH", 1, 2, sample_rate, sample_rate * block_align, block_align, 16
    )
    bext = bytearray(346)
    struct.pack_into("<II", bext, 338, time_ref & 0xFFFFFFFF, time_ref >> 32)
    data = b"\x00" * data_size
    chunks = b"".join(
        [
            b"fmt " + struct.pack("<I", len(fmt)) + fmt,
            b"bext" + struct.pack("<I", len(bext)) + bytes(bext),
            b"data" + struct.pack("<I", len(data)) + data,
        ]
    )
    path.write_bytes(b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks)


def test_read_bwf_range(tmp_path):
    p = tmp_path / "rec.wav"
    sample_rate, block_align = 48000, 4
    time_ref = sample_rate * 3600  # start at 01:00:00
    data_size = sample_rate * block_align * 10  # 10 seconds
    _build_bwf(p, sample_rate, block_align, time_ref, data_size)

    r = audio_match.read_bwf_range(p)
    assert r is not None
    assert abs(r.start_s - 3600.0) < 1e-6
    assert abs((r.end_s - r.start_s) - 10.0) < 1e-6


def test_read_bwf_non_bwf_returns_none(tmp_path):
    p = tmp_path / "plain.wav"
    fmt = struct.pack("<HHIIHH", 1, 2, 48000, 48000 * 4, 4, 16)
    data = b"\x00" * 16
    chunks = (
        b"fmt " + struct.pack("<I", len(fmt)) + fmt
        + b"data" + struct.pack("<I", len(data)) + data
    )
    p.write_bytes(b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks)
    assert audio_match.read_bwf_range(p) is None


def test_read_bwf_not_a_wav(tmp_path):
    p = tmp_path / "nope.bin"
    p.write_bytes(b"not a riff file at all")
    assert audio_match.read_bwf_range(p) is None
