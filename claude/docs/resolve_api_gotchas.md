# DaVinci Resolve scripting API — gotchas encountered

Notes from real failures hit during Cardhand development. Tested against Resolve Studio 21.0.0b.28.

## 1. Modal dialogs silently block all mutating scripting calls

When *any* modal is on screen in Resolve (`Save changes?`, Project Manager, License, First-Run welcome, missing-media warning, etc.), every mutating API call returns `None` without raising. `AddSubFolder`, `SetCurrentFolder`, `CreateProject`, `ImportMedia` — all of them. Read-only calls still work, which makes this very confusing to debug.

**Mitigation:** `resolve/project.py:verify_writable()` runs at the top of every ingest. It probes by creating then deleting a sentinel sub-folder; if that fails it raises with a clear "dismiss any dialog" message.

## 2. CreateProject can pop its own modal mid-ingest

`ProjectManager.CreateProject(name)` will trigger a "Save changes to <previous project>?" dialog if the current project has unsaved changes. That dialog then blocks every subsequent scripting call in the same ingest.

**Mitigation:** `resolve/project.py:create_project()` calls `pm.SaveProject()` on the current project *before* CreateProject so no prompt can appear.

## 3. Folder references go stale across worker threads after a project switch

This one took the longest to find. Symptoms:
- `pool.AddSubFolder(root, "01_Footage")` returns a Folder ref `F`.
- Later (still on the same worker thread, after `CreateProject` has run), `pool.AddSubFolder(F, "C_Cam")` returns `None`.
- The exact same call from the main thread works fine.
- `F.GetSubFolderList()` and `F.GetName()` still work on `F` — only *mutating* calls on `F` fail.
- Re-fetching `F` by walking `pool.GetRootFolder().GetSubFolderList()` gives a fresh ref that works.

**Mitigation:** never hold Folder references across operations on a worker thread. Always resolve bins by name path immediately before use. See `resolve/project.py:find_bin_by_path()` and `ensure_bin_path()`. The orchestrator uses `bin_path` tuples like `("01_Footage", "C_Cam")` and resolves them just-in-time inside `_import_all`.

## 4. No "generate proxies" API

There is no scripting call to trigger Resolve's built-in proxy generation. Only `MediaPoolItem.LinkProxyMedia(path)` to attach an externally-transcoded file. We use ffmpeg for transcoding and link afterwards.

## 5. Resolve Studio required

The free Resolve does not expose the Scripting API at all. `scriptapp("Resolve")` returns `None`. Studio is required.

## 6. External Scripting preference

Even on Studio, the user must set Preferences → System → General → "External scripting using" to **Local** (or higher). The default in fresh installs is sometimes **None**, which silently rejects all script connections.
