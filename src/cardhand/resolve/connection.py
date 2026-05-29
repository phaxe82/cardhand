"""High-level wrapper around the Resolve scripting connection.

Use `connect()` to acquire the live Resolve application object. It retries
briefly because `scriptapp('Resolve')` can return None for a few moments after
Resolve launches before the scripting interface is exposed.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .bootstrap import ResolveBootstrapError, dvr_script


class ResolveNotRunningError(RuntimeError):
    """Resolve isn't running, or external scripting is disabled in Preferences."""


@dataclass(frozen=True)
class ResolveInfo:
    product_name: str
    version: str


def connect(*, retries: int = 5, retry_delay_s: float = 0.6):
    """Return the live Resolve object, retrying briefly on startup races.

    Raises:
        ResolveNotRunningError: Resolve isn't running or scripting is disabled.
        ResolveBootstrapError: scripting environment couldn't be prepared.
    """
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            resolve = dvr_script.scriptapp("Resolve")
        except Exception as exc:  # pragma: no cover - defensive
            last_err = exc
            resolve = None
        if resolve is not None:
            return resolve
        if attempt < retries - 1:
            time.sleep(retry_delay_s)
    raise ResolveNotRunningError(
        "Could not reach DaVinci Resolve. Make sure Resolve Studio is running and that "
        "Preferences → System → General → External scripting using is set to Local."
    ) from last_err


def info(resolve=None) -> ResolveInfo:
    resolve = resolve or connect()
    return ResolveInfo(
        product_name=resolve.GetProductName(),
        version=resolve.GetVersionString(),
    )


__all__ = [
    "ResolveBootstrapError",
    "ResolveNotRunningError",
    "ResolveInfo",
    "connect",
    "info",
]
