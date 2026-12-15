#!/bin/bash
# Build the self-contained Mac app and a disk image to carry it on a flash drive.
#
#   tools/build_app.sh          (from the project root, or anywhere)
#
# Output: dist/fNIRS Experiment.app and dist/fNIRS Experiment.dmg.
# The disk image is what goes on the flash drive: one file, so the app's
# internal links and signature survive drives formatted FAT32/exFAT, which
# cannot store them.
#
# The build on GitHub (.github/workflows/package.yml) runs this same script.
#
# The app only runs on Macs of the same kind as the one that built it
# (Apple silicon here) and needs PyInstaller in this Python.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-/usr/local/bin/python3.11}"   # the build on GitHub sets its own
NAME="fNIRS Experiment"
APP="$ROOT/dist/$NAME.app"
DMG="$ROOT/dist/$NAME.dmg"

cd "$ROOT"
"$PYTHON" -c "import PyInstaller" 2>/dev/null || {
    echo "PyInstaller is not installed for $PYTHON."; exit 1; }

echo "== Building the app"
"$PYTHON" -m PyInstaller --noconfirm --clean --log-level WARN \
    --distpath "$ROOT/dist" --workpath "$ROOT/build" tools/fnirs_experiment.spec

echo "== Checking the built app"
# A throwaway home folder, so the check's test save does not create
# ~/fNIRS Experiment on the build machine.
CHECK_HOME="$(mktemp -d)"
trap 'rm -rf "$CHECK_HOME"' EXIT
HOME="$CHECK_HOME" "$APP/Contents/MacOS/$NAME" --program check

echo "== Making the disk image"
STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"   # drag-to-install target
rm -f "$DMG"
hdiutil create -quiet -volname "$NAME" -srcfolder "$STAGE" -format UDZO "$DMG"
rm -rf "$STAGE"

echo
echo "Built: $DMG ($(du -h "$DMG" | cut -f1))"
