"""Startup recovery of unsaved working copies left by a crashed instance."""
import os

import pytest

from meikadocs import sessions
from meikadocs.engine import document as engine
from test_engine import make_docx

gui = pytest.importorskip("meikadocs.app")
from tkinter import messagebox  # noqa: E402


def _crashed_docx(tmp_path, changed=True):
    doc = make_docx(tmp_path / "crashed.docx")
    session = sessions.SessionStore().create(str(doc), kind="docx")
    if changed:
        engine.insert_text(str(session.work_path), "Crash prose.", 1, backup=False)
    session.release()  # the owning process died: lock gone, folder left
    return doc, session


def _app(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    try:
        return gui.App()
    except Exception as exc:
        pytest.skip("Tk unavailable: %s" % exc)


def test_recovery_prompt_adopts_unsaved_docx(tmp_path, monkeypatch):
    doc, session = _crashed_docx(tmp_path)
    prompts = []
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: prompts.append(a) or True)
    app = _app(tmp_path)
    try:
        assert prompts, "no recovery prompt"
        texts = [t for _i, t, _im in app.rows]
        assert "Crash prose." in texts
        assert app.doc_var.get() == str(doc)
        assert str(session.folder) in app._work_sessions
    finally:
        app.destroy()


def test_recovery_declined_removes_session(tmp_path, monkeypatch):
    _doc, session = _crashed_docx(tmp_path)
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: False)
    app = _app(tmp_path)
    try:
        assert not session.folder.exists()
        assert not app.rows or all("Crash prose." not in t for _i, t, _im in app.rows)
    finally:
        app.destroy()


def test_saved_session_is_not_offered(tmp_path, monkeypatch):
    _doc, session = _crashed_docx(tmp_path)
    session.update_saved_hash(sessions.file_hash(str(session.work_path)))
    session.release()
    prompts = []
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: prompts.append(a) or True)
    app = _app(tmp_path)
    try:
        assert not prompts, "saved session was offered for recovery"
    finally:
        app.destroy()


def test_normal_close_leaves_no_session(tmp_path):
    app = _app(tmp_path)
    doc = make_docx(tmp_path / "normal.docx")
    try:
        app._open_document(str(doc))
        app.update()
        app._cleanup_work()
        assert sessions.SessionStore().scan_stale() == []
    finally:
        app.destroy()
