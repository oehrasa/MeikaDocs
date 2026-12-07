"""The document preview follows the selected theme (it used to stay light)."""
import insert_highlighted_code as engine
from test_engine import make_docx
from test_gui_editor_undo import ready_app


def _app(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "doc.docx")
    engine.insert_code(doc, "def a():\n    return 1\n", 0, backup=False, language="python")
    app.doc_var.set(str(doc))
    app.refresh()
    app.update()
    return app


def test_dark_theme_recolors_the_preview(tmp_path):
    app = _app(tmp_path)
    try:
        app.code_text.configure(bg="#ff0000")       # marker: make sure it is not used for the preview
        light = app.preview.cget("background")
        app.theme_var.set("Dark")
        app.update()
        dark = app.preview.cget("background")
        assert dark.upper() == "#1E1E1E", dark
        assert dark != light
        token_tags = [t for t in app.preview.tag_names() if t.startswith("ptok_")]
        assert token_tags, "preview code is not tagged with preview token colours"
        app.theme_var.set("Editor (Geany-like)")
        app.update()
        assert app.preview.cget("background").upper() in ("#FFFFFF", "WHITE")
    finally:
        app.destroy()


def test_preview_token_colours_come_from_the_theme(tmp_path):
    app = _app(tmp_path)
    try:
        app.theme_var.set("Dark")
        app.update()
        dark_keyword = app.preview.tag_cget("ptok_Keyword", "foreground").upper()
        app.theme_var.set("Editor (Geany-like)")
        app.update()
        light_keyword = app.preview.tag_cget("ptok_Keyword", "foreground").upper()
        assert dark_keyword != light_keyword, (dark_keyword, light_keyword)
    finally:
        app.destroy()
