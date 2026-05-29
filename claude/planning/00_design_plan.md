# Cardhand — DaVinci Resolve Edit-Assistant Mac App

## Context

Tom is a producer/composer who wants to automate the work an edit assistant normally does at the start of a project: take raw footage off a card, lay down a standard editorial folder structure on disk, create a DaVinci Resolve project with matching bins, import the footage, generate playback-friendly proxies, and link those proxies back to the source clips. Today that's a 30–60 minute manual ritual per shoot. The target is a simple, elegant Mac app: drop footage on the window, pick a destination, hit Go, and walk away.

The app is for personal use first, but built so it can later be signed, notarized, and sold without code rewrites.

## Architecture decision: Scripting API direct (not MCP)

The DaVinci Resolve **Scripting API** is the right backend, not the davinci-resolve MCP server. The MCP is a thin wrapper around the same Python API, designed for AI agents driving Resolve interactively over stdio. For a user-facing app this would add a separate process, JSON marshalling, and a runtime dependency for zero functional gain. Every production ingest tool (Hedge, ShotPut Pro, Silverstack) calls the Scripting API directly. We do the same.

**Key API constraint:** Resolve's API has *no* "generate proxies" call — only `LinkProxyMedia(path)` / `UnlinkProxyMedia()` to attach externally-transcoded files. Proxies must be generated outside Resolve (ffmpeg) and then linked back. This shapes the architecture.

**Requires:** DaVinci Resolve **Studio** (already installed at `/Applications/DaVinci Resolve/`). External scripting must be enabled in Resolve Preferences → System → General → "External scripting using" set to **Local** (or higher).

## Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.11+ |
| UI | PySide6 (Qt 6 for Mac) |
| Resolve integration | `DaVinciResolveScript` module from `/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/Modules/` |
| Proxy transcoding | ffmpeg (bundled inside the .app) → ProRes Proxy 1080p |
| Packaging | `py2app` → `Cardhand.app` |
| Settings storage | `~/Library/Application Support/Cardhand/settings.json` |

## Folder structure on disk (standard editorial)

```
<ProjectName>/
  01_Footage/
    A_Cam/         ← original media copied here
    B_Cam/
  02_Audio/
  03_Proxies/      ← ffmpeg output (ProRes Proxy .mov)
  04_Resolve_Project/   ← Resolve .drp save lives here
  05_Exports/
  06_Graphics/
  07_Documents/
```

Resolve bin structure mirrors this — same names, nested under the project root bin.

## Project layout

```
cardhand/
├── pyproject.toml
├── README.md
├── setup_py2app.py                 ← .app builder
├── src/cardhand/
│   ├── __main__.py                 ← `python -m cardhand` entry
│   ├── app.py                      ← QApplication bootstrap
│   ├── ui/
│   │   ├── main_window.py          ← drop area + state
│   │   ├── drop_area.py            ← QWidget with dragEnter/dropEvent
│   │   ├── project_dialog.py       ← name + destination picker
│   │   └── progress_view.py        ← per-clip + overall progress
│   ├── resolve/
│   │   ├── bootstrap.py            ← sets RESOLVE_SCRIPT_API/LIB + imports module
│   │   ├── connection.py           ← GetResolve() wrapper, retries, error surface
│   │   ├── project.py              ← CreateProject, bin creation
│   │   └── media.py                ← ImportMedia, LinkProxyMedia
│   ├── proxies/
│   │   ├── ffmpeg.py               ← command builder, subprocess + progress parse
│   │   └── queue.py                ← QThreadPool of transcode jobs
│   ├── core/
│   │   ├── orchestrator.py         ← end-to-end ingest workflow (signals UI)
│   │   ├── folders.py              ← disk folder creation, copy with progress
│   │   ├── camera_detect.py        ← classify A_Cam/B_Cam from filename/metadata
│   │   └── settings.py             ← load/save to ~/Library/Application Support/Cardhand
│   └── resources/
│       ├── ffmpeg                  ← bundled binary (Apple Silicon + Intel universal)
│       └── icon.icns
└── claude/
    ├── docs/                       ← Resolve API notes, gotchas as discovered
    └── planning/                   ← any working notes
```

## Workflow (the user's experience)

1. **Launch** `Cardhand.app`. Window opens with a single large drop zone: *"Drop footage here"*.
2. **Drop** one or many clips, or a folder of clips, onto the zone. The zone highlights on `dragEnter`.
3. A **modal sheet** slides down asking:
   - **Project name** (pre-filled from the dropped folder name or first clip's reel/date metadata)
   - **Destination** (NSOpenPanel — defaults to last-used parent directory from settings)
   - **Proxy codec** (defaults to ProRes Proxy 1080p — exposed for future flexibility but locked to this for v1)
   - *Start* / *Cancel*
4. On *Start*, the **progress view** takes over the window and shows:
   - Stage indicator: Folders → Copy → Resolve project → Import → Proxies → Link
   - Per-clip rows with status icon + filename + current stage
   - Overall progress bar + ETA
   - *Cancel* (kills ffmpeg jobs, leaves disk state intact for resume later)
5. On completion the window shows a summary with *Reveal in Finder* and *Open in Resolve* buttons.

## Orchestrator pipeline (`core/orchestrator.py`)

Each step emits Qt signals so the UI updates live. Steps run sequentially except proxy transcoding which is parallelized.

1. **Validate** — Resolve is running and reachable; destination is writable; at least one clip dropped.
2. **Create disk folders** — `folders.create_structure(dest, project_name)` makes all seven subfolders.
3. **Copy footage** — copy source clips into `01_Footage/<camera>/` using `shutil.copy2` with progress reporting. Camera bucket determined by `camera_detect.classify(path)` (Sony XAVC → A_Cam, GoPro → B_Cam, etc.; falls back to single `A_Cam/` bucket).
4. **Create Resolve project** — `ProjectManager.CreateProject(name, mediaLocationPath=<dest>)`. Save location set to `04_Resolve_Project/`.
5. **Create bins** — recursively mirror the seven editorial folders as Media Pool bins.
6. **Import clips into bins** — `MediaStorage.AddItemListToMediaPool([paths])` after `MediaPool.SetCurrentFolder(<camera bin>)`. Store the returned `MediaPoolItem` references keyed by source path.
7. **Transcode proxies** — `proxies/queue.py` runs `QThreadPool` with N workers (default `os.cpu_count() // 2`). Each job calls ffmpeg:
   ```
   ffmpeg -i <source> -c:v prores_ks -profile:v 0 -vendor apl0 \
          -vf scale=1920:-2 -c:a copy <dest>/03_Proxies/<name>_proxy.mov
   ```
8. **Link proxies** — as each transcode finishes, call `MediaPoolItem.LinkProxyMedia(<proxy_path>)` on the matching clip and mark the row complete.
9. **Save project** — `Project.Save()` and `ProjectManager.SaveProject()`.

## Critical files to build (in priority order)

1. `src/cardhand/resolve/bootstrap.py` — **most fragile piece.** Must set the env vars and `sys.path` for `DaVinciResolveScript` so the import works whether running from source or from inside the `.app` bundle. Get this right first; everything else is just code.
2. `src/cardhand/resolve/connection.py` — `GetResolve()` with a retry loop (Resolve takes a moment to expose the scripting interface after launch).
3. `src/cardhand/core/orchestrator.py` — the workflow, with one signal per stage for UI binding.
4. `src/cardhand/proxies/ffmpeg.py` — robust subprocess handling, stderr progress parsing (ffmpeg writes `frame=...` lines), cancellation.
5. `src/cardhand/ui/main_window.py` + `drop_area.py` — drag-drop surface and state machine.
6. `setup_py2app.py` — bundle Python, PySide6, ffmpeg, icon into `Cardhand.app`.

## Future-proofing baked in from day 1 (so personal → shareable is painless)

- Settings live in `~/Library/Application Support/Cardhand/settings.json`, never in the app bundle.
- ffmpeg is **bundled** inside `Contents/Resources/`, located at runtime via `sys._MEIPASS`-style resolution — no Homebrew dependency.
- **No hardcoded user paths.** All paths derive from `Path.home()`, the user-picked destination, or settings.
- UI and engine are cleanly separated (`ui/` vs `core/` + `resolve/` + `proxies/`). Engine has no Qt imports, so swapping to SwiftUI later is mechanically possible.
- ffmpeg invocation is centralized in one file so changing codec/preset is one edit.

## Open implementation questions (resolve during build)

- **Resume after crash:** v1 leaves partial state; v2 could detect existing structure and pick up. Decide once we hit the first crash in real use.
- **Multi-card / unioning:** if two cards are dropped at once with overlapping filenames, append `_2`. Confirm with first real test.
- **Audio-only files:** route to `02_Audio/`, skip proxy generation. Auto-detected via container/codec inspection in `camera_detect.classify`.

## Verification (how we know it works end-to-end)

1. **Smoke test the Resolve link first.** Before any UI, run `python -m cardhand.resolve.bootstrap` and confirm `GetResolve().GetProductName()` returns `"DaVinci Resolve Studio"`. If this fails, nothing else matters — fix env/path setup.
2. **Manual run from source:** `python -m cardhand` from project root with Resolve running.
3. **Drop a small test set** (5–10 clips, ~2GB) onto the window. Verify in order:
   - Disk: `<dest>/<ProjectName>/` with all seven subfolders, footage in `01_Footage/A_Cam/`, proxies in `03_Proxies/`.
   - Resolve: project appears with the chosen name, save location is `04_Resolve_Project/`, bins match folder structure, clips are imported in the right bins.
   - Proxy link: in Resolve, **Playback → Proxy Handling → Prefer Proxies**. Toggle and confirm clips switch to the linked proxy file (check **File Path** in clip attributes — should point to `03_Proxies/`).
4. **Cancel mid-transcode** and confirm ffmpeg processes are killed (no orphaned `ffmpeg` in Activity Monitor) and disk state is intact.
5. **Build and run packaged app:** `python setup_py2app.py py2app`, then launch `dist/Cardhand.app` from Finder. Repeat the drop test — confirms bundled ffmpeg and bundled `DaVinciResolveScript` import both work.
6. **Settings persistence:** quit and relaunch; the destination picker should default to the last-used parent directory.

## Out of scope for v1

- Code signing, notarization, DMG installer (kept easy to add later — see future-proofing above).
- Auto-update, crash reporting, license keys.
- Multiple proxy codec presets exposed in UI (locked to ProRes Proxy 1080p; the architecture supports swapping but the UI dropdown ships in v2).
- Editing/customizing the folder template (locked to standard editorial; template file support is v2).
- Card offload verification (MHL/xxHash checksumming — major feature for v2 if this app evolves into a Hedge competitor).
