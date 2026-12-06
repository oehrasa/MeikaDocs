"""Code toolbar: every control stays visible at the default and the minimum window size."""
from test_editor_advanced import ready_app


def _controls(app):
    return {"lang": app.lang_combo, "load": app.load_btn, "pdf": app.pdf_code_btn,
            "clear": app.clear_btn, "run": app.run_btn}


def test_code_toolbar_controls_are_visible_at_default_and_minimum_size(tmp_path):
    for size in ("1120x680", "900x560"):
        app = ready_app(tmp_path)
        app.geometry(size)
        app.update()
        for name, widget in _controls(app).items():
            assert widget.winfo_ismapped(), (size, name)
            assert widget.winfo_width() > 20, (size, name, widget.winfo_width())
        assert app.lang_combo.winfo_width() > 40, (size, app.lang_combo.winfo_width())
        app.destroy()


def test_run_button_hides_when_run_code_is_disabled(tmp_path):
    app = ready_app(tmp_path)
    app.update()
    assert app.run_btn.winfo_ismapped()
    app.editor_run_var.set(False)
    app._apply_editor_settings()
    app.update()
    assert not app.run_btn.winfo_ismapped()
    app.destroy()


def test_clear_stays_reachable_from_the_code_menu(tmp_path):
    app = ready_app(tmp_path)
    labels = [app.code_menu.entrycget(i, "label")
              for i in range(app.code_menu.index("end") + 1)
              if app.code_menu.type(i) != "separator"]
    assert "Clear code box" in labels
    app.destroy()
