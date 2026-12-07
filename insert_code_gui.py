"""Launcher for the MeikaDocs GUI.

The implementation lives in the meikadocs package. Run:
    python insert_code_gui.py      (this launcher)
    python -m meikadocs           (the same, modern form)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from meikadocs.app import main  # noqa: E402

if __name__ == "__main__":
    main()
