#!/usr/bin/env bash
# Build a single-file Linux AppImage from the PyInstaller onedir bundle.
# Needs the bundle first: ./build_bundle.sh
set -euo pipefail
cd "$(dirname "$0")/../.."                    # project root
BUNDLE=dist/MeikaDocs
[ -x "$BUNDLE/MeikaDocs" ] || { echo "Build the bundle first: ./build_bundle.sh" >&2; exit 1; }

APPDIR=dist/MeikaDocs.AppDir
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin"
cp -a "$BUNDLE/." "$APPDIR/usr/bin/"
install -m 755 packaging/appimage/AppRun "$APPDIR/AppRun"
install -m 644 packaging/appimage/MeikaDocs.desktop "$APPDIR/MeikaDocs.desktop"
install -m 644 meikadocs/icon.png "$APPDIR/meikadocs.png"

TOOL="${APPIMAGETOOL:-/tmp/appimagetool-x86_64.AppImage}"
if [ ! -x "$TOOL" ]; then
  curl -L --fail -o "$TOOL" \
    https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" "$APPDIR" "dist/MeikaDocs-x86_64.AppImage"
echo "AppImage: dist/MeikaDocs-x86_64.AppImage"
