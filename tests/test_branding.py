"""The product is called MeikaDocs (window, About, settings folder, README)."""
import os

import meikadocs.app as gui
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


def test_resource_path_uses_the_bundle_dir_when_frozen(tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert gui._resource_path("icon.png") == str(tmp_path / "icon.png")
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    assert gui._resource_path("icon.png").endswith("icon.png")


def test_icon_is_inside_the_package_so_pip_installs_get_it():
    import meikadocs
    assert os.path.isfile(os.path.join(os.path.dirname(meikadocs.__file__), "icon.png"))
