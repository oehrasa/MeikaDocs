#!/usr/bin/env bash
# Build a standalone MeikaDocs bundle (onedir) with PyInstaller.
# Run on the target OS: PyInstaller cannot cross-compile.
# Optional signing:
#   macOS  APPLE_SIGN_IDENTITY="Developer ID Application: ..." [APPLE_NOTARY_PROFILE=...] ./build_bundle.sh
# Linux has no OS-level signing; a SHA256 (and optional GPG signature) is written instead.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-.venv/bin/python}"
if ! "$PY" -m PyInstaller --version >/dev/null 2>&1; then
    echo "PyInstaller is missing. Install it with:" >&2
    echo "  $PY -m pip install pyinstaller" >&2
    exit 1
fi

"$PY" -m PyInstaller --noconfirm --clean MeikaDocs.spec

case "$(uname -s)" in
  Darwin)
    if [ -n "${APPLE_SIGN_IDENTITY:-}" ]; then
        codesign --deep --force --options runtime --sign "$APPLE_SIGN_IDENTITY" "dist/MeikaDocs.app"
        if [ -n "${APPLE_NOTARY_PROFILE:-}" ]; then
            ditto -c -k --keepParent "dist/MeikaDocs.app" "dist/MeikaDocs.zip"
            xcrun notarytool submit "dist/MeikaDocs.zip" --keychain-profile "$APPLE_NOTARY_PROFILE" --wait
            xcrun stapler staple "dist/MeikaDocs.app"
        fi
    else
        echo "APPLE_SIGN_IDENTITY not set: the bundle is unsigned (Gatekeeper will warn)."
    fi
    ;;
  Linux)
    echo "Linux bundles are not code-signed; publishing a checksum:"
    (cd dist && sha256sum -b MeikaDocs/MeikaDocs > MeikaDocs.sha256 && cat MeikaDocs.sha256)
    if [ -n "${GPG_KEY:-}" ]; then
        gpg --detach-sign --armor -u "$GPG_KEY" dist/MeikaDocs.sha256
    fi
    ;;
esac

echo "Bundle: dist/MeikaDocs/"
