#!/usr/bin/env bash
# Experimental Nuitka standalone build (alternative to PyInstaller).
# Run on the target OS. On Linux, patchelf must be on PATH (pip install patchelf works).
# Optional signing: APPLE_SIGN_IDENTITY (+ APPLE_NOTARY_PROFILE) on macOS; Linux gets a SHA256.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-.venv/bin/python}"
export PATH="$(pwd)/.venv/bin:$PATH"          # patchelf installed by pip
if ! "$PY" -m nuitka --version >/dev/null 2>&1; then
    echo "Nuitka is missing. Install it with:" >&2
    echo "  $PY -m pip install nuitka ordered-set zstandard patchelf" >&2
    exit 1
fi

EXTRA=""
case "$(uname -s)" in
  Darwin) EXTRA="--macos-create-app-bundle --macos-app-icon=icon.png" ;;
esac

"$PY" -m nuitka --standalone --assume-yes-for-downloads --enable-plugin=tk-inter \
  --include-package-data=tkinterdnd2 \
  --include-data-file=meikadocs/icon.png=. \
  --include-module=md_code --include-module=pdf_code --include-module=code_repair \
  --include-package=pygments.lexers \
  --nofollow-import-to=tests \
  --output-dir=dist-nuitka \
  --company-name=oehrasa --product-name=MeikaDocs \
  --file-version=1.15.0 --product-version=1.15.0 \
  $EXTRA ${NUITKA_EXTRA_ARGS:-} insert_code_gui.py

case "$(uname -s)" in
  Darwin)
    if [ -n "${APPLE_SIGN_IDENTITY:-}" ]; then
        codesign --deep --force --options runtime --sign "$APPLE_SIGN_IDENTITY" "dist-nuitka/insert_code_gui.app"
        if [ -n "${APPLE_NOTARY_PROFILE:-}" ]; then
            ditto -c -k --keepParent "dist-nuitka/insert_code_gui.app" "dist-nuitka/MeikaDocs.zip"
            xcrun notarytool submit "dist-nuitka/MeikaDocs.zip" --keychain-profile "$APPLE_NOTARY_PROFILE" --wait
            xcrun stapler staple "dist-nuitka/insert_code_gui.app"
        fi
    else
        echo "APPLE_SIGN_IDENTITY not set: the bundle is unsigned."
    fi ;;
  Linux)
    (cd dist-nuitka && sha256sum -b insert_code_gui.dist/insert_code_gui > MeikaDocs.sha256 && cat MeikaDocs.sha256)
    [ -n "${GPG_KEY:-}" ] && gpg --detach-sign --armor -u "$GPG_KEY" dist-nuitka/MeikaDocs.sha256
    ;;
esac

echo "Bundle: dist-nuitka/insert_code_gui.dist/"
