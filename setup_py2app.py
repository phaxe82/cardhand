"""Build a standalone Cardhand.app bundle.

Usage:
    python setup_py2app.py py2app        # full build -> dist/Cardhand.app
    python setup_py2app.py py2app -A     # alias build (dev only, not portable)
"""

from pathlib import Path

from setuptools import setup
from py2app.build_app import py2app as _Py2AppCmd


class Py2App(_Py2AppCmd):
    """py2app rejects any `install_requires`, but setuptools auto-populates it
    from pyproject.toml's [project.dependencies]. Strip it before py2app's
    check fires."""

    def finalize_options(self):
        self.distribution.install_requires = None
        return super().finalize_options()


_HERE = Path(__file__).resolve().parent
_FFMPEG = _HERE / "src" / "cardhand" / "resources" / "ffmpeg"
_ICON = _HERE / "src" / "cardhand" / "resources" / "icon.icns"

_resources: list[str] = []
if _FFMPEG.is_file():
    _resources.append(str(_FFMPEG))
else:
    print(
        f"WARNING: bundled ffmpeg not found at {_FFMPEG}.\n"
        "         Run packaging/make_universal_ffmpeg.sh to fetch it, or the\n"
        "         shipped app will depend on a system ffmpeg being installed."
    )


APP = ["app_main.py"]

OPTIONS = {
    "argv_emulation": False,  # PySide6 + argv_emulation = broken event loop
    "arch": "universal2",     # require a fat x86_64 + arm64 build
    "packages": ["cardhand", "PySide6"],
    "includes": ["shiboken6"],
    "resources": _resources,  # universal ffmpeg -> Contents/Resources/ffmpeg
    "plist": {
        "CFBundleName": "Cardhand",
        "CFBundleDisplayName": "Cardhand",
        "CFBundleIdentifier": "com.mediamap.cardhand",
        "CFBundleShortVersionString": "0.1.0",
        "CFBundleVersion": "0.1.0",
        "NSHumanReadableCopyright": "© Tom Andrews",
        "LSMinimumSystemVersion": "11.0",
        "NSHighResolutionCapable": True,
    },
}

if _ICON.is_file():
    OPTIONS["iconfile"] = str(_ICON)

setup(
    app=APP,
    options={"py2app": OPTIONS},
    cmdclass={"py2app": Py2App},
)
