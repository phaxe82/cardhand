"""Set up the environment so `DaVinciResolveScript` can be imported.

The Resolve scripting module is shipped *outside* normal Python import paths.
On macOS it lives at:

    /Library/Application Support/Blackmagic Design/DaVinci Resolve/
        Developer/Scripting/Modules/DaVinciResolveScript.py

and it requires two environment variables to find the native library:

    RESOLVE_SCRIPT_API  ->  .../Developer/Scripting
    RESOLVE_SCRIPT_LIB  ->  /Applications/DaVinci Resolve/DaVinci Resolve.app/
                            Contents/Libraries/Fusion/fusionscript.so

Importing this module is a side-effect: it sets env vars, extends `sys.path`,
then exposes `dvr_script` (the imported module).

Run this file directly to verify connectivity:

    python -m cardhand.resolve.bootstrap
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path


class ResolveBootstrapError(RuntimeError):
    """Raised when the Resolve scripting environment can't be prepared."""


# Standard install locations on macOS. If the user ever installs Resolve to a
# non-default path, override these by setting the env vars before launch.
_DEFAULT_SCRIPT_API = Path(
    "/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting"
)
_DEFAULT_SCRIPT_LIB = Path(
    "/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Libraries/Fusion/fusionscript.so"
)


def _resolve_paths() -> tuple[Path, Path]:
    api = Path(os.environ.get("RESOLVE_SCRIPT_API", _DEFAULT_SCRIPT_API))
    lib = Path(os.environ.get("RESOLVE_SCRIPT_LIB", _DEFAULT_SCRIPT_LIB))
    if not api.is_dir():
        raise ResolveBootstrapError(
            f"Resolve scripting API folder not found at {api}. "
            "Is DaVinci Resolve Studio installed?"
        )
    if not lib.is_file():
        raise ResolveBootstrapError(
            f"Resolve scripting library not found at {lib}. "
            "Is DaVinci Resolve Studio installed?"
        )
    return api, lib


def _prepare_environment() -> Path:
    api, lib = _resolve_paths()
    os.environ["RESOLVE_SCRIPT_API"] = str(api)
    os.environ["RESOLVE_SCRIPT_LIB"] = str(lib)
    modules_dir = api / "Modules"
    if str(modules_dir) not in sys.path:
        sys.path.insert(0, str(modules_dir))
    return modules_dir


def load_dvr_script():
    """Prepare the environment and return the imported DaVinciResolveScript module."""
    _prepare_environment()
    try:
        return importlib.import_module("DaVinciResolveScript")
    except ImportError as exc:  # pragma: no cover - environmental
        raise ResolveBootstrapError(
            "Failed to import DaVinciResolveScript even after setting RESOLVE_SCRIPT_API/LIB. "
            "Ensure DaVinci Resolve Studio is installed and you are on a supported macOS."
        ) from exc


# Eager-load on module import so callers can do `from ...bootstrap import dvr_script`.
dvr_script = load_dvr_script()


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    resolve = dvr_script.scriptapp("Resolve")
    if resolve is None:
        print("scriptapp('Resolve') returned None.")
        print("Is DaVinci Resolve running, and is External Scripting set to Local in Preferences?")
        sys.exit(1)
    print(f"Connected to: {resolve.GetProductName()} {resolve.GetVersionString()}")
    pm = resolve.GetProjectManager()
    print(f"Current project: {pm.GetCurrentProject().GetName()}")
