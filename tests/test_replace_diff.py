"""Replacing an edited code block shows a diff and asks before writing."""
import meikadocs.app as gui
import insert_highlighted_code as engine
from test_engine import make_docx
from test_gui_editor_undo import ready_app


def _setup(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "diff.docx")
    engine.insert_code(doc, "def a():\n    return 1\n", 0, backup=False)
    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(sorted(app.code_flags)[0])
    app.edit_code_block()
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "def a():\n    return 2\n")
    app.backup_var.set(False)
    return app, doc


def test_replace_shows_a_diff_and_can_be_cancelled(tmp_path, monkeypatch):
    app, doc = _setup(tmp_path)
    try:
        before = engine.load(doc)[1]["word/document.xml"]
        asked = []
        monkeypatch.setattr(gui.messagebox, "askyesno",
                            lambda title, text, **k: asked.append(text) or False)
        app.insert()
        assert asked, "no confirmation before replacing"
        diff = asked[0]
        assert "return 1" in diff and "return 2" in diff and "-" in diff and "+" in diff
        assert engine.load(doc)[1]["word/document.xml"] == before
        assert app.code_block_target is not None       # still editing, nothing was lost
    finally:
        app.destroy()


def test_replace_writes_when_confirmed(tmp_path, monkeypatch):
    app, doc = _setup(tmp_path)
    try:
        monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: True)
        app.insert()
        app.save()
        root = engine.etree.fromstring(engine.load(doc)[1]["word/document.xml"])
        text = "".join(t.text or "" for t in root.iter(engine.qn("w:t")))
        assert "return 2" in text and "return 1" not in text
    finally:
        app.destroy()


def test_no_diff_means_no_question(tmp_path, monkeypatch):
    app, doc = _setup(tmp_path)
    try:
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "def a():\n    return 1\n")   # unchanged
        asked = []
        monkeypatch.setattr(gui.messagebox, "askyesno",
                            lambda *a, **k: asked.append(a) or True)
        app.insert()
        assert not asked
    finally:
        app.destroy()
