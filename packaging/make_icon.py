"""Render an SVG into a macOS .icns at all required resolutions.

Uses Qt's SVG renderer (already a dependency via PySide6), so there's no extra
toolchain to install. Run offscreen so it needs no display:

    .venv/bin/python packaging/make_icon.py [source.svg] [output.icns]

Defaults: packaging/icon.svg -> src/cardhand/resources/icon.icns
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

# (iconset filename, pixel size). These names are what `iconutil` expects.
_RENDITIONS: list[tuple[str, int]] = [
    ("icon_16x16.png", 16),
    ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32),
    ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128),
    ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256),
    ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512),
    ("icon_512x512@2x.png", 1024),
]


def _render_png(renderer: QSvgRenderer, size: int, dest: Path) -> None:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    if not image.save(str(dest), "PNG"):
        raise RuntimeError(f"Failed to write {dest}")


def make_icns(svg_path: Path, icns_path: Path) -> None:
    if not svg_path.is_file():
        raise FileNotFoundError(svg_path)
    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise ValueError(f"Qt could not parse the SVG: {svg_path}")

    icns_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "icon.iconset"
        iconset.mkdir()
        for name, size in _RENDITIONS:
            _render_png(renderer, size, iconset / name)
        subprocess.run(
            ["iconutil", "--convert", "icns", "--output", str(icns_path), str(iconset)],
            check=True,
        )
    print(f"Wrote {icns_path}")


def main(argv: list[str]) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    svg = Path(argv[1]) if len(argv) > 1 else repo_root / "packaging" / "icon.svg"
    icns = Path(argv[2]) if len(argv) > 2 else repo_root / "src" / "cardhand" / "resources" / "icon.icns"
    app = QGuiApplication(argv)  # noqa: F841 - required for QImage/QPainter
    make_icns(svg, icns)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
