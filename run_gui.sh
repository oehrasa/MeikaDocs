#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
if [ -x .venv/bin/python ]; then
    exec .venv/bin/python insert_code_gui.py
fi
exec python3 insert_code_gui.py
