@echo off
rem Experimental Nuitka standalone build on Windows (alternative to PyInstaller).
rem Optional signing: WINDOWS_CERT_FILE (+ WINDOWS_CERT_PASSWORD) for signtool.
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

%PY% -m nuitka --version >nul 2>&1
if errorlevel 1 (
  echo Nuitka is missing. Install it with:
  echo   %PY% -m pip install nuitka ordered-set zstandard
  exit /b 1
)

%PY% -m nuitka --standalone --assume-yes-for-downloads --enable-plugin=tk-inter ^
  --include-package-data=tkinterdnd2 ^
  --include-data-file=meikadocs/icon.png=. ^
  --include-module=md_code --include-module=pdf_code --include-module=code_repair ^
  --include-package=pygments.lexers ^
  --nofollow-import-to=tests ^
  --output-dir=dist-nuitka ^
  --windows-console-mode=disable --windows-icon-from-ico=icon.ico ^
  --company-name=oehrasa --product-name=MeikaDocs ^
  --file-version=1.15.0 --product-version=1.15.0 ^
  insert_code_gui.py
if errorlevel 1 exit /b 1

if defined WINDOWS_CERT_FILE (
  where signtool >nul 2>&1
  if errorlevel 1 (
    echo signtool not found: install the Windows SDK or sign manually.
    exit /b 1
  )
  signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 ^
    /f "%WINDOWS_CERT_FILE%" /p "%WINDOWS_CERT_PASSWORD%" "dist-nuitka\insert_code_gui.dist\insert_code_gui.exe"
  if errorlevel 1 exit /b 1
) else (
  echo WINDOWS_CERT_FILE not set: the executable is unsigned.
)

echo Bundle: dist-nuitka\insert_code_gui.dist\
