"""The GUI is being split into the meikadocs package; the old module stays a facade."""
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


def test_facade_reexports_the_settings_api():
    import insert_code_gui as gui
    import meikadocs
    assert gui.VERSION == meikadocs.VERSION
    assert gui.config_path is meikadocs.config_path
    import meikadocs.app as app
    assert gui.App is app.App
    assert set(app.__all__) <= set(dir(gui))
    assert gui._resource_path("icon.png").endswith("icon.png")
