from pathlib import Path

from cardhand.core import camera_detect as cd


def test_classify_media_video():
    assert cd.classify_media(Path("clip.mov")) is cd.MediaKind.VIDEO
    assert cd.classify_media(Path("CLIP.MXF")) is cd.MediaKind.VIDEO
    assert cd.classify_media(Path("a.braw")) is cd.MediaKind.VIDEO


def test_classify_media_audio():
    assert cd.classify_media(Path("scene.wav")) is cd.MediaKind.AUDIO
    assert cd.classify_media(Path("take.AIF")) is cd.MediaKind.AUDIO


def test_classify_media_other():
    assert cd.classify_media(Path("notes.txt")) is cd.MediaKind.OTHER
    assert cd.classify_media(Path("noext")) is cd.MediaKind.OTHER


def test_camera_bucket_gopro():
    assert cd.camera_bucket(Path("GX010023.MP4")) == "B_Cam"
    assert cd.camera_bucket(Path("GOPR0123.MP4")) == "B_Cam"
    assert cd.camera_bucket(Path("GH010001.mp4")) == "B_Cam"


def test_camera_bucket_dji():
    assert cd.camera_bucket(Path("DJI_0001.MP4")) == "C_Cam"


def test_camera_bucket_default():
    assert cd.camera_bucket(Path("A001C001_220101.mov")) == "A_Cam"
    assert cd.camera_bucket(Path("random.mov")) == "A_Cam"
