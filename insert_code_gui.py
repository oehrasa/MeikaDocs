"""Compatibility facade for the MeikaDocs GUI.

The implementation lives in the meikadocs package; this module re-exports it so
existing launchers, tests and scripts keep working unchanged.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import meikadocs.app as _app  # noqa: E402

# re-export the public API without a star import (pyflakes can follow this)
__all__ = list(_app.__all__)
globals().update({_name: getattr(_app, _name) for _name in __all__})
main = _app.main          # explicit for pyflakes and for `python insert_code_gui.py`

if __name__ == "__main__":
    main()
