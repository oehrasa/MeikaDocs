"""The product is called MeikaDocs (window, About, settings folder, README)."""
import os

import insert_code_gui as gui
from test_editor_advanced import ready_app


def test_window_title_is_meikadocs(tmp_path):
    app = ready_app(tmp_path)
    try:
        assert app.title() == "MeikaDocs"
    finally:
        app.destroy()


def test_about_dialog_uses_the_new_name(tmp_path):
    import tkinter as tk
    app = ready_app(tmp_path)
    try:
        before = {w for w in app.winfo_children() if isinstance(w, tk.Toplevel)}
        app.show_about()
        app.update()
        new = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel) and w not in before]
        text = new[-1].about_text.get("1.0", "end")
        assert "MeikaDocs" in text
        assert gui.VERSION in text
        assert "Insert Highlighted" not in text
    finally:
        app.destroy()


def test_settings_folder_is_meikadocs(tmp_path):
    old = os.environ.get("XDG_CONFIG_HOME")
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    try:
        assert gui.config_path().endswith(os.path.join("meikadocs", "settings.json"))
    finally:
        if old is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = old


def test_readme_uses_the_new_name():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    readme = open(os.path.join(root, "README.md"), encoding="utf-8").read()
    assert "\n# MeikaDocs\n" in readme
    assert "oehrasa/MeikaDocs" in readme
    assert "docx-code-insert" not in readme
