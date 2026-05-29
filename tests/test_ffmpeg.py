from pathlib import Path

from cardhand.proxies import ffmpeg
from cardhand.proxies.ffmpeg import ProxyJob


def test_command_drops_stats_to_avoid_stderr_deadlock():
    cmd = ffmpeg.prores_proxy_1080p_command(
        Path("/bin/ffmpeg"), ProxyJob(Path("a.mov"), Path("b.mov"))
    )
    # -stats writes to stderr, which transcode() never drains -> deadlock on long clips.
    assert "-stats" not in cmd
    assert "prores_ks" in cmd
    assert "-progress" in cmd
    assert "pipe:1" in cmd


def test_progress_regex():
    assert ffmpeg._PROGRESS_RE.match("out_time_ms=123456").group(1) == "123456"
    assert ffmpeg._PROGRESS_RE.match("frame=10") is None


def test_parse_duration_ms():
    assert ffmpeg._parse_duration_ms("  Duration: 00:01:02.50, start: 0.0") == 62500
    assert ffmpeg._parse_duration_ms("no duration here") is None


def test_parse_timecode_s():
    assert ffmpeg._parse_timecode_s("    timecode      : 01:00:00:00") == 3600.0
    # Drop-frame separator is accepted too.
    assert ffmpeg._parse_timecode_s("timecode: 00:00:30;12") == 30.0
    assert ffmpeg._parse_timecode_s("no timecode") is None


def test_probe_media_handles_missing_ffmpeg():
    probe = ffmpeg.probe_media(Path("/definitely/not/ffmpeg"), Path("clip.mov"))
    assert probe.duration_ms is None
    assert probe.timecode_s is None


def test_proxy_destination_for(tmp_path):
    assert ffmpeg.proxy_destination_for(Path("/x/Clip.mov"), tmp_path) == tmp_path / "Clip_proxy.mov"


def test_proxyjob_duration_defaults_none():
    assert ProxyJob(Path("a"), Path("b")).duration_ms is None
