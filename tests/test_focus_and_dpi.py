"""Visible focus rings and Windows DPI awareness."""
import platform

import insert_code_gui as gui
from test_engine import make_docx
from test_gui_editor_undo import ready_app


def test_windows_dpi_awareness_is_a_noop_elsewhere():
    if platform.system() == "Windows":
        assert gui._enable_windows_dpi_awareness() is True
    else:
        assert gui._enable_windows_dpi_awareness() is False


def test_text_widgets_have_a_visible_focus_ring(tmp_path):
    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(make_docx(tmp_path / "doc.docx")))
        app.refresh()
        app.update()
        for widget in (app.code_text, app.preview):
            assert int(widget.cget("highlightthickness")) >= 1
            assert widget.cget("highlightbackground")
            assert widget.cget("highlightcolor")
        app.theme_var.set("Dark")
        app.update()
        assert app.preview.cget("highlightcolor").upper() == "#6CB6FF"
        app.theme_var.set("Editor (Geany-like)")
        app.update()
        assert app.preview.cget("highlightcolor").upper() == "#1A5FB4"
    finally:
        app.destroy()
