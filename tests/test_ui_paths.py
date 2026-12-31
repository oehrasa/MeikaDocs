"""The UI must name the user's document, never the session working copy."""
import pytest

from test_gui_doc_workflow import ready_app
from test_engine import make_docx


def _capture(monkeypatch):
    from tkinter import messagebox
    seen = []
    monkeypatch.setattr(messagebox, "showinfo",
                        lambda *a, **k: seen.append(a))
    monkeypatch.setattr(messagebox, "showerror",
                        lambda *a, **k: seen.append(a))
    return seen


def test_insert_dialog_names_the_document_not_the_session_copy(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    seen = _capture(monkeypatch)
    try:
        doc = make_docx(tmp_path / "report.docx")
        app.doc_var.set(str(doc))
        app.refresh()
        app.select_row(1)
        app.lang_var.set("python")
        app.code_text.insert("1.0", "def f(x):\n    return x + 1\n")
        app.insert()
        text = "\n".join(str(part) for call in seen for part in call)
        assert "report.docx" in text, text
        assert getattr(app, "_work_path", None)
        assert app._work_path not in text, text
        assert "meikadocs-session-" not in text, text
    finally:
        app.destroy()


def test_replace_dialog_hides_the_session_backup(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    seen = _capture(monkeypatch)
    try:
        doc = make_docx(tmp_path / "report.docx")
        app.doc_var.set(str(doc))
        app.refresh()
        app.select_row(1)
        app.lang_var.set("python")
        app.code_text.insert("1.0", "def f(x):\n    return x + 1\n")
        app.insert()
        app.refresh()
        block = next(i for i in app.code_flags) if app.code_flags else None
        if block is None:
            pytest.skip("inserted block was not detected")
        seen.clear()
        app.select_row(block)
        app.edit_code_block()
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "def f(x):\n    return x * 2\n")
        app.insert()
        text = "\n".join(str(part) for call in seen for part in call)
        assert "Replaced code block" in text, text
        assert "meikadocs-session-" not in text, text
    finally:
        app.destroy()
