import pytest

from cardhand.core import folders


def test_create_structure(tmp_path):
    paths = folders.create_structure(tmp_path, "Shoot")
    root = tmp_path / "Shoot"
    assert root.is_dir()
    for name in folders.EDITORIAL_FOLDERS:
        assert (root / name).is_dir()
    assert paths.footage == root / folders.FOOTAGE
    assert paths.proxies == root / folders.PROXIES


def test_create_structure_idempotent(tmp_path):
    folders.create_structure(tmp_path, "Shoot")
    # A second call must not raise even though the folders already exist.
    folders.create_structure(tmp_path, "Shoot")


def test_unique_destination_no_collision(tmp_path):
    dst = tmp_path / "clip.mov"
    assert folders.unique_destination(dst) == dst


def test_unique_destination_collisions(tmp_path):
    (tmp_path / "clip.mov").write_bytes(b"x")
    assert folders.unique_destination(tmp_path / "clip.mov") == tmp_path / "clip_2.mov"
    (tmp_path / "clip_2.mov").write_bytes(b"x")
    assert folders.unique_destination(tmp_path / "clip.mov") == tmp_path / "clip_3.mov"


def test_copy_file_verifies_and_preserves_content(tmp_path):
    src = tmp_path / "src.bin"
    data = b"hello world" * 5000
    src.write_bytes(data)
    dst = tmp_path / "out" / "dst.bin"

    seen: list[tuple[int, int]] = []
    result = folders.copy_file(src, dst, on_progress=lambda d, t: seen.append((d, t)))

    assert result == dst
    assert dst.read_bytes() == data
    # Progress spans copy + verify and reaches 100%.
    assert seen and seen[-1][0] == seen[-1][1]


def test_copy_file_skip_verify(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"abc" * 100)
    dst = tmp_path / "dst.bin"
    folders.copy_file(src, dst, verify=False)
    assert dst.read_bytes() == b"abc" * 100


def test_copy_file_detects_corruption(tmp_path, monkeypatch):
    src = tmp_path / "src.bin"
    src.write_bytes(b"data" * 100)
    dst = tmp_path / "dst.bin"

    # Force the source and destination digests to differ deterministically.
    counter = {"n": 0}

    class _FakeHash:
        def __init__(self, marker: int) -> None:
            self._marker = marker

        def update(self, _chunk: bytes) -> None:
            pass

        def digest(self) -> bytes:
            return bytes([self._marker])

    def _fake_blake2b():
        counter["n"] += 1
        return _FakeHash(counter["n"])

    monkeypatch.setattr(folders.hashlib, "blake2b", _fake_blake2b)

    with pytest.raises(folders.CopyVerificationError):
        folders.copy_file(src, dst)
    # The corrupt copy is removed.
    assert not dst.exists()
