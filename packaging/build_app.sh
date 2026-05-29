#!/usr/bin/env bash
#
# Build a universal, self-contained Cardhand.app and ad-hoc sign it.
#
# Ad-hoc signing needs no Apple Developer account. The app runs anywhere, but
# the first time someone opens it on another Mac they must right-click -> Open
# (or run: xattr -dr com.apple.quarantine /path/to/Cardhand.app) because it is
# not notarized.
#
# Usage:  packaging/build_app.sh
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"
PY="${PYTHON:-.venv/bin/python}"
APP="dist/Cardhand.app"

# 1. Make sure the universal ffmpeg is bundled.
if [ ! -f src/cardhand/resources/ffmpeg ]; then
  echo "==> Bundled ffmpeg missing; fetching a universal build first"
  packaging/make_universal_ffmpeg.sh
fi

# 2. Clean previous output.
echo "==> Cleaning build/ and dist/"
rm -rf build dist

# 3. Build the universal .app.
echo "==> Running py2app"
"$PY" setup_py2app.py py2app

# 4. Strip the ~800 MB of Qt frameworks the app never uses (WebEngine, QML, 3D…).
echo "==> Pruning unused Qt frameworks"
packaging/prune_qt.sh "$APP"

# 5. ffmpeg must stay executable, then ad-hoc deep-sign the whole bundle.
#    Sign AFTER pruning so the code seal matches what actually ships.
chmod +x "$APP/Contents/Resources/ffmpeg" 2>/dev/null || true
echo "==> Ad-hoc signing"
codesign --force --deep --sign - "$APP"

# 6. Launch smoke test: a too-aggressive prune fails here instead of shipping.
#    Set SKIP_LAUNCH_TEST=1 to skip (e.g. headless CI).
if [ "${SKIP_LAUNCH_TEST:-0}" != "1" ]; then
  echo "==> Launch smoke test"
  ERRLOG="$(mktemp)"
  "$APP/Contents/MacOS/Cardhand" >"$ERRLOG" 2>&1 &
  PID=$!
  sleep 4
  if kill -0 "$PID" 2>/dev/null; then
    echo "launch: OK"
    kill "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
  else
    echo "ERROR: app exited during launch test:" >&2
    cat "$ERRLOG" >&2
    rm -f "$ERRLOG"
    exit 1
  fi
  rm -f "$ERRLOG"
fi

# 7. Verify the things that actually break distribution.
echo "==> Verifying"
echo -n "app arch:    "; lipo -archs "$APP/Contents/MacOS/Cardhand"
echo -n "ffmpeg arch: "; lipo -archs "$APP/Contents/Resources/ffmpeg"
codesign --verify --verbose "$APP" 2>&1 | tail -2
echo -n "bundle size: "; du -sh "$APP" | cut -f1

echo "==> Built $APP"
