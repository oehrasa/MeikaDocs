@echo off
rem Build a standalone MeikaDocs bundle (onedir) with PyInstaller on Windows.
rem Optional signing: set WINDOWS_CERT_FILE (and WINDOWS_CERT_PASSWORD) to a
rem code-signing .pfx; signtool must be on PATH.
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

%PY% -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo PyInstaller is missing. Install it with:
  echo   %PY% -m pip install pyinstaller
  exit /b 1
)

%PY% -m PyInstaller --noconfirm --clean MeikaDocs.spec
if errorlevel 1 exit /b 1

if defined WINDOWS_CERT_FILE (
  where signtool >nul 2>&1
  if errorlevel 1 (
    echo signtool not found: install the Windows SDK or sign manually.
    exit /b 1
  )
  signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 ^
    /f "%WINDOWS_CERT_FILE%" /p "%WINDOWS_CERT_PASSWORD%" "dist\MeikaDocs\MeikaDocs.exe"
  if errorlevel 1 exit /b 1
  echo Signed dist\MeikaDocs\MeikaDocs.exe
) else (
  echo WINDOWS_CERT_FILE not set: the executable is unsigned.
)

echo Bundle: dist\MeikaDocs\
