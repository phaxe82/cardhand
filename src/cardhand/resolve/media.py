"""Import media into Resolve bins and link externally-transcoded proxies."""

from __future__ import annotations

from pathlib import Path

from .connection import connect
from .project import media_pool


class ResolveMediaError(RuntimeError):
    pass


def import_into_bin(bin_obj, paths: list[Path]) -> list:
    """Import a list of file paths into the given bin.

    Returns the resulting MediaPoolItem objects, in the same order as input
    paths where possible. Resolve doesn't guarantee order, so callers that
    need a path → item mapping should match by GetClipProperty('File Path').
    """
    if not paths:
        return []
    pool = media_pool()
    pool.SetCurrentFolder(bin_obj)
    storage = connect().GetMediaStorage()
    items = storage.AddItemListToMediaPool([str(p) for p in paths])
    if items is None:
        raise ResolveMediaError(
            f"Could not import {len(paths)} clip(s) into bin '{bin_obj.GetName()}'."
        )
    return items


def index_by_source_path(items: list) -> dict[str, object]:
    """Build a dict of source absolute path -> MediaPoolItem.

    Resolve stores the resolved absolute path under the 'File Path' clip property.
    """
    out: dict[str, object] = {}
    for it in items:
        path = it.GetClipProperty("File Path")
        if path:
            out[path] = it
    return out


def link_proxy(clip, proxy_path: Path) -> None:
    """Attach an external proxy file to a media pool item."""
    ok = clip.LinkProxyMedia(str(proxy_path))
    if not ok:
        raise ResolveMediaError(
            f"LinkProxyMedia failed for clip '{clip.GetName()}' -> {proxy_path}"
        )


def set_comment(clip, text: str) -> bool:
    """Write to the 'Comments' column. Returns True on success.

    Resolve's SetClipProperty returns False on failure; some property names
    differ between versions, so we don't raise.
    """
    try:
        return bool(clip.SetClipProperty("Comments", text))
    except Exception:
        return False
