#!/usr/bin/env bash
#
# Package the built Cardhand.app into a compressed, shareable .dmg with the
# usual drag-to-Applications layout.
#
# Run packaging/build_app.sh first to produce dist/Cardhand.app.
#
# Usage:  packaging/make_dmg.sh
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

APP="dist/Cardhand.app"
VOLNAME="Cardhand"
DMG="dist/Cardhand.dmg"

[ -d "$APP" ] || { echo "No $APP — run packaging/build_app.sh first." >&2; exit 1; }

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

echo "==> Staging bundle"
# ditto preserves the code signature, symlinks, and exec bits; cp -R does not.
ditto "$APP" "$STAGE/Cardhand.app"
ln -s /Applications "$STAGE/Applications"

echo "==> Creating compressed DMG"
rm -f "$DMG"
hdiutil create \
  -volname "$VOLNAME" \
  -srcfolder "$STAGE" \
  -ov \
  -format UDZO \
  -imagekey zlib-level=9 \
  "$DMG" >/dev/null

echo "==> Verifying"
hdiutil verify "$DMG" >/dev/null && echo "dmg: valid"
echo -n "dmg size: "; du -sh "$DMG" | cut -f1
echo "==> Built $DMG"
