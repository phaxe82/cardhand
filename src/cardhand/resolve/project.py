"""Resolve project creation and bin (Media Pool folder) management."""

from __future__ import annotations

from pathlib import Path

from .connection import connect


class ResolveProjectError(RuntimeError):
    pass


def create_project(name: str, media_location: Path | None = None):
    """Create a new project with the given name. Fails if it already exists.

    Saves the current project first so Resolve doesn't pop a "Save changes?"
    modal when we switch projects — that modal silently blocks all subsequent
    scripting writes.
    """
    pm = connect().GetProjectManager()
    if pm.GetCurrentProject() is not None:
        try:
            pm.SaveProject()
        except Exception:
            pass
    project = (
        pm.CreateProject(name, str(media_location))
        if media_location is not None
        else pm.CreateProject(name)
    )
    if project is None:
        raise ResolveProjectError(
            f"Could not create Resolve project '{name}'. "
            "A project with that name may already exist — pick another name "
            "or use Add to existing project."
        )
    return project


def load_project(name: str):
    """Load an existing project by name; raises if it's not found."""
    pm = connect().GetProjectManager()
    if pm.GetCurrentProject() is not None:
        try:
            pm.SaveProject()
        except Exception:
            pass
    project = pm.LoadProject(name)
    if project is None:
        raise ResolveProjectError(
            f"Could not load Resolve project '{name}'. "
            "It may live in a different Project Library folder."
        )
    return project


def list_projects() -> list[str]:
    """Names of projects in Resolve's currently-selected Project Library folder."""
    pm = connect().GetProjectManager()
    names = pm.GetProjectListInCurrentFolder()
    return list(names or [])


def project_exists(name: str) -> bool:
    return name in list_projects()


def current_project():
    project = connect().GetProjectManager().GetCurrentProject()
    if project is None:
        raise ResolveProjectError("No current project. Create one first.")
    return project


def media_pool():
    return current_project().GetMediaPool()


def create_bins(folder_names: list[str]) -> list[str]:
    """Create top-level bins under the project's Media Pool root.

    Returns the list of names that exist after this call. We deliberately do
    *not* return Folder references: Resolve's scripting API returns Folder
    objects that go stale across worker-thread + project-switch boundaries
    (mutating operations on them silently return None). Always re-fetch fresh
    references via `find_bin_by_path()` right before each use.
    """
    pool = media_pool()
    root = pool.GetRootFolder()
    existing = {f.GetName() for f in root.GetSubFolderList()}
    for name in folder_names:
        if name in existing:
            continue
        _add_subfolder(pool, root, name)
    return list(folder_names)


def find_bin_by_path(*names: str):
    """Walk from the Media Pool root, returning the Folder at the named path.

    Returns None if any segment is missing. Always returns a freshly-fetched
    Folder reference — safe to use for mutating calls.
    """
    pool = media_pool()
    current = pool.GetRootFolder()
    for name in names:
        match = next(
            (c for c in current.GetSubFolderList() if c.GetName() == name),
            None,
        )
        if match is None:
            return None
        current = match
    return current


def ensure_bin_path(*names: str):
    """Same as `find_bin_by_path` but creates any missing segments along the way."""
    pool = media_pool()
    current = pool.GetRootFolder()
    for name in names:
        match = next(
            (c for c in current.GetSubFolderList() if c.GetName() == name),
            None,
        )
        if match is None:
            match = _add_subfolder(pool, current, name)
        current = match
    return current


def _add_subfolder(pool, parent, name: str):
    sub = pool.AddSubFolder(parent, name)
    if sub is None:
        raise ResolveProjectError(_locked_api_message(f"add sub-folder '{name}'"))
    return sub


def _locked_api_message(action: str) -> str:
    return (
        f"Resolve refused to {action}. The scripting API silently blocks "
        "mutations when a modal dialog (Save changes?, Project Manager, License, "
        "First-Run welcome) is open in Resolve. Dismiss any open dialog and try again."
    )


def verify_writable() -> None:
    """Raise if Resolve's Media Pool isn't accepting writes right now.

    Detects the 'modal dialog blocks all mutations' state by trying a no-op
    write (creating then immediately deleting a sentinel sub-folder). Cheap
    and reliable — much friendlier than letting the orchestrator fail half-way.
    """
    pool = media_pool()
    root = pool.GetRootFolder()
    sentinel_name = "__ingest_write_check__"
    # Clean up a stale sentinel from a previous crashed run.
    for f in root.GetSubFolderList():
        if f.GetName() == sentinel_name:
            pool.DeleteFolders([f])
            break
    probe = pool.AddSubFolder(root, sentinel_name)
    if probe is None:
        raise ResolveProjectError(_locked_api_message("write to the Media Pool"))
    pool.DeleteFolders([probe])


def save_project() -> None:
    pm = connect().GetProjectManager()
    pm.SaveProject()
