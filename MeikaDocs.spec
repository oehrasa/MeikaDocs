# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: an onedir MeikaDocs bundle.

Build on each target OS (PyInstaller cannot cross-compile):
    .venv/bin/python -m PyInstaller --noconfirm --clean MeikaDocs.spec        # Linux/macOS
    .venv\\Scripts\\python -m PyInstaller --noconfirm --clean MeikaDocs.spec  # Windows
or use build_bundle.sh / build_bundle.bat, which also handle optional signing.
"""
import sys

from PyInstaller.utils.hooks import collect_data_files

datas = [("meikadocs/icon.png", ".")]
datas += collect_data_files("tkinterdnd2")          # tkdnd binaries the drag & drop needs

a = Analysis(
    ["insert_code_gui.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    # imported lazily inside functions, so list them explicitly
    hiddenimports=["meikadocs.engine.document", "meikadocs.engine.pdf",
                    "meikadocs.engine.markdown", "meikadocs.engine.repair",
                    "PIL._tkinter_finder"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MeikaDocs",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="meikadocs/icon.png" if sys.platform in ("win32", "darwin") else None,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="MeikaDocs")

if sys.platform == "darwin":
    app = BUNDLE(coll, name="MeikaDocs.app", icon="meikadocs/icon.png",
                 bundle_identifier="com.oehrasa.meikadocs")
