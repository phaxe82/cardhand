#!/usr/bin/env bash
#
# Build a universal (arm64 + x86_64) static ffmpeg and install it into the
# app's bundled resources at src/cardhand/resources/ffmpeg.
#
# Source: eugeneware/ffmpeg-static GitHub releases — self-contained static
# builds with no external dylib dependencies, which is what makes them safe to
# drop inside a .app and ship to any Mac.
#
# Usage:
#   packaging/make_universal_ffmpeg.sh [release-tag]   # default: b6.1.1
#
set -euo pipefail

TAG="${1:-b6.1.1}"
BASE="https://github.com/eugeneware/ffmpeg-static/releases/download/${TAG}"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${REPO_ROOT}/src/cardhand/resources/ffmpeg"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "==> Downloading ffmpeg ${TAG} (arm64 + x86_64)"
curl -fL --retry 3 -o "$TMP/ffmpeg-arm64" "${BASE}/ffmpeg-darwin-arm64"
curl -fL --retry 3 -o "$TMP/ffmpeg-x64"   "${BASE}/ffmpeg-darwin-x64"

echo "==> Verifying each slice links only against system libraries"
for f in "$TMP/ffmpeg-arm64" "$TMP/ffmpeg-x64"; do
  chmod +x "$f"
  # Line 1 of otool -L is the binary's own path; skip it. Anything not under
  # /usr/lib or /System would be a non-bundleable runtime dependency.
  if otool -L "$f" | tail -n +2 | grep -vqE '^[[:space:]]*(/usr/lib/|/System/)'; then
    echo "ERROR: $f has non-system dynamic dependencies:" >&2
    otool -L "$f" >&2
    exit 1
  fi
done

echo "==> Combining into a universal binary"
mkdir -p "$(dirname "$DEST")"
lipo -create -output "$DEST" "$TMP/ffmpeg-arm64" "$TMP/ffmpeg-x64"
chmod +x "$DEST"

echo "==> Verifying result"
echo -n "architectures: "; lipo -archs "$DEST"
"$DEST" -hide_banner -version | head -1
if "$DEST" -hide_banner -encoders 2>/dev/null | grep -q 'prores_ks'; then
  echo "prores_ks encoder: present"
else
  echo "ERROR: prores_ks encoder missing from this build" >&2
  exit 1
fi

echo "==> Installed universal ffmpeg -> $DEST"
