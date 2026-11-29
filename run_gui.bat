@echo off
cd /d "%~dp0"
python insert_code_gui.py
if errorlevel 1 (
  echo.
  echo If Python was not found, try: py -3 insert_code_gui.py
  echo Make sure lxml and Pygments are installed: python -m pip install -r requirements.txt
  pause
)
