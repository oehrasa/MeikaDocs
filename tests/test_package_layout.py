"""The GUI lives in the meikadocs package; insert_code_gui.py is only a launcher."""
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_meikadocs_package_imports_without_tkinter():
    code = ("import meikadocs, sys; "
            "assert 'tkinter' not in sys.modules, 'package import must stay headless'; "
            "print(meikadocs.VERSION)")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=REPO)
    assert result.returncode == 0, result.stderr


def test_launcher_only_exposes_main():
    import insert_code_gui as launcher
    import meikadocs.app as app
    assert launcher.main is app.main
    assert not hasattr(launcher, "App"), "insert_code_gui must stay a launcher, not the API"


def test_python_dash_m_entry_point():
    code = "import meikadocs.__main__ as m; assert callable(m.main)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=REPO)
    assert result.returncode == 0, result.stderr
