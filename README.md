# Cardhand

![Platform](https://img.shields.io/badge/platform-macOS%2011%2B-lightgrey?logo=apple)
![Architecture](https://img.shields.io/badge/arch-universal2%20(arm64%20%2B%20x86__64)-success)
![Release](https://img.shields.io/github/v/release/phaxe82/cardhand)
![License](https://img.shields.io/badge/license-All%20Rights%20Reserved-red)

![Cardhand — drop footage to ingest into DaVinci Resolve](docs/screenshot.png)

A Mac app that does the work of an edit assistant at the start of a DaVinci Resolve project:

- Drop footage on the window.
- Pick a destination and project name.
- The app creates a standard editorial folder structure, copies the footage, creates a Resolve project with matching bins, generates ProRes Proxy media with ffmpeg, and links the proxies back to the source clips.

## Requirements

- macOS (Apple Silicon or Intel)
- DaVinci Resolve **Studio** installed (the free version does not expose the Scripting API)
- External scripting enabled in Resolve: Preferences → System → General → "External scripting using" → **Local**
- Python 3.11+ (only needed for running from source)

## Run from source

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m cardhand
```

Resolve must be running before you launch the app.

## Build a distributable .app

The app ships as a **universal** (Apple Silicon + Intel) bundle with a
self-contained **ffmpeg** binary inside it, so it runs on any modern Mac with
no Homebrew or extra installs.

```bash
# One-time: fetch and lipo a universal static ffmpeg into resources/
packaging/make_universal_ffmpeg.sh

# Build dist/Cardhand.app (universal2) and ad-hoc sign it
packaging/build_app.sh
```

`build_app.sh` fetches ffmpeg automatically if it's missing, so the first
command is optional.

To produce a compressed, shareable disk image (`dist/Cardhand.dmg`, ~210 MB)
with a drag-to-Applications layout:

```bash
packaging/make_dmg.sh
```

### Opening it on another Mac

The bundle is **ad-hoc signed, not notarized** (no Apple Developer account
required). The first time someone opens it on a Mac it wasn't built on,
Gatekeeper will block a plain double-click. They need to either:

- **right-click the app → Open**, then confirm in the dialog, or
- strip the quarantine flag: `xattr -dr com.apple.quarantine /path/to/Cardhand.app`

After that first launch it opens normally.

## Project layout

```
src/cardhand/
  ui/         PySide6 widgets — drop area, project dialog, progress view
  resolve/    DaVinci Resolve scripting bootstrap and high-level helpers
  proxies/    ffmpeg wrapper and parallel transcode queue
  core/       Engine — folders, settings, camera detection, orchestrator
  resources/  Bundled ffmpeg binary, icon
```

See `claude/planning/` for the design plan and `claude/docs/` for Resolve API gotchas as they're discovered.
