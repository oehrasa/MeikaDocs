"""Working-copy save model: edits stay unsaved until Save; close prompts."""
import os
from pathlib import Path

from meikadocs.engine import document as engine
from test_preview_ux import _docx_with_code


def _disk_texts(path):
    rows, _info, _flags = engine.read_document(str(path))
    return [t for _i, t, _im in rows]


def _insert_prose(app, text="Unsaved prose."):
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", text)
    app.select_row(app.rows[0][0])
    app.place_var.set("after")
    app.insert_text_dialog()
    app.update()


def test_edits_stay_in_working_copy_until_save(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        _insert_prose(app)
        assert "Unsaved prose." in [t for _i, t, _im in app.rows]
        assert "Unsaved prose." not in _disk_texts(doc)
        app.save()
        app.update()
        assert "Unsaved prose." in _disk_texts(doc)
    finally:
        app.destroy()


def test_close_discard_keeps_original(tmp_path, monkeypatch):
    from tkinter import messagebox

    app = _docx_with_code(tmp_path)
    doc = app.doc_var.get()
    _insert_prose(app)
    monkeypatch.setattr(messagebox, "askyesnocancel", lambda *a, **k: False)
    app._on_close()
    assert "Unsaved prose." not in _disk_texts(doc)


def test_close_cancel_aborts(tmp_path, monkeypatch):
    from tkinter import messagebox

    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        _insert_prose(app)
        monkeypatch.setattr(messagebox, "askyesnocancel", lambda *a, **k: None)
        app._on_close()
        app.update()
        assert app.winfo_exists()
        assert "Unsaved prose." not in _disk_texts(doc)
    finally:
        app.destroy()


def test_close_save_writes_original(tmp_path, monkeypatch):
    from tkinter import messagebox

    app = _docx_with_code(tmp_path)
    doc = app.doc_var.get()
    _insert_prose(app)
    monkeypatch.setattr(messagebox, "askyesnocancel", lambda *a, **k: True)
    app._on_close()
    assert "Unsaved prose." in _disk_texts(doc)


def _external_edit(doc):
    engine.rewrite_paragraphs(doc, {0: "Hello world external."}, backup=False)


def test_refresh_reloads_external_edits_from_original(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        _external_edit(doc)
        app.reload_document()
        app.update()
        assert [t for _i, t, _im in app.rows][0] == "Hello world external."
        assert app.doc_var.get() == doc
        assert app._doc_original == doc
    finally:
        app.destroy()


def test_save_prompts_when_original_changed_externally(tmp_path, monkeypatch):
    from tkinter import messagebox

    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        _insert_prose(app)
        _external_edit(doc)
        seen = []
        monkeypatch.setattr(messagebox, "askyesnocancel",
                            lambda *a, **k: seen.append(a) or None)  # Cancel
        app.save()
        app.update()
        assert seen, "no external-change prompt was shown"
        assert "Hello world external." in _disk_texts(doc)
        assert "Unsaved prose." not in _disk_texts(doc)
    finally:
        app.destroy()


def test_save_overwrite_when_user_confirms(tmp_path, monkeypatch):
    from tkinter import messagebox

    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        _insert_prose(app)
        _external_edit(doc)
        monkeypatch.setattr(messagebox, "askyesnocancel", lambda *a, **k: True)
        app.save()
        app.update()
        assert "Unsaved prose." in _disk_texts(doc)
    finally:
        app.destroy()


def test_save_reloads_when_user_declines_overwrite(tmp_path, monkeypatch):
    from tkinter import messagebox

    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        _insert_prose(app)
        _external_edit(doc)
        monkeypatch.setattr(messagebox, "askyesnocancel", lambda *a, **k: False)
        app.save()
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Hello world external." in texts
        assert "Unsaved prose." not in texts
        assert "Hello world external." in _disk_texts(doc)
    finally:
        app.destroy()


def test_markdown_save_prompts_when_changed_externally(tmp_path, monkeypatch):
    from tkinter import messagebox
    from test_editor_advanced import ready_app

    md = tmp_path / "note.md"
    md.write_text("# Title\n\nOriginal paragraph.\n", encoding="utf-8")
    app = ready_app(tmp_path)
    try:
        assert app.open_pdf_source(str(md))
        app.update()
        app.set_preview_edit(True)
        app.update()
        lines = app.preview_edit_text.get("1.0", "end-1c").split("\n")
        row = next(k for k, ln in enumerate(lines) if "Original paragraph" in ln)
        app.preview_edit_text.delete("%d.0" % (row + 1), "%d.end" % (row + 1))
        app.preview_edit_text.insert("%d.0" % (row + 1), "Edited in working copy.")
        app.set_preview_edit(False)
        app.update()
        md.write_text("# Title\n\nExternal edit.\n", encoding="utf-8")
        monkeypatch.setattr(messagebox, "askyesnocancel", lambda *a, **k: None)  # Cancel
        app.save()
        app.update()
        assert md.read_text(encoding="utf-8") == "# Title\n\nExternal edit.\n"
    finally:
        app.destroy()


def test_save_creates_single_rolling_bak_only_on_change(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        bak = doc + ".bak"
        _insert_prose(app)
        app.save()
        app.update()
        assert os.path.isfile(bak)
        assert "Unsaved prose." not in _disk_texts(bak)  # pre-save original
        bak_bytes = Path(bak).read_bytes()
        backups_dir = Path(doc).parent / "backups"
        count_before = len(list(backups_dir.glob("*"))) if backups_dir.is_dir() else 0
        app.save()  # nothing changed since: no new backup churn
        app.update()
        assert Path(bak).read_bytes() == bak_bytes
        count_after = len(list(backups_dir.glob("*"))) if backups_dir.is_dir() else 0
        assert count_after == count_before
    finally:
        app.destroy()


def test_save_without_backup_setting_creates_no_bak(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        app.backup_var.set(False)
        _insert_prose(app)
        app.save()
        app.update()
        assert not os.path.isfile(doc + ".bak")
        assert "Unsaved prose." in _disk_texts(doc)
    finally:
        app.destroy()


def test_save_prompts_when_file_locked_elsewhere(tmp_path, monkeypatch):
    from tkinter import messagebox

    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        _insert_prose(app)
        Path(doc).parent.joinpath(".~lock." + Path(doc).name + "#").write_text("")
        seen = []
        monkeypatch.setattr(messagebox, "askyesno",
                            lambda *a, **k: seen.append(a) or False)  # No: abort
        app.save()
        app.update()
        assert seen, "no lock prompt was shown"
        assert "Unsaved prose." not in _disk_texts(doc)
        monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
        app.save()
        app.update()
        assert "Unsaved prose." in _disk_texts(doc)
    finally:
        app.destroy()


def test_markdown_edits_unsaved_until_save(tmp_path):
    from test_editor_advanced import ready_app

    md = tmp_path / "note.md"
    md.write_text("# Title\n\nOriginal paragraph.\n", encoding="utf-8")
    app = ready_app(tmp_path)
    try:
        assert app.open_pdf_source(str(md))
        app.update()
        app.set_preview_edit(True)
        app.update()
        lines = app.preview_edit_text.get("1.0", "end-1c").split("\n")
        row = next(k for k, ln in enumerate(lines) if "Original paragraph" in ln)
        app.preview_edit_text.delete("%d.0" % (row + 1), "%d.end" % (row + 1))
        app.preview_edit_text.insert("%d.0" % (row + 1), "Edited in working copy.")
        app.set_preview_edit(False)
        app.update()
        assert "Edited in working copy." not in md.read_text(encoding="utf-8")
        app.save()
        app.update()
        assert "Edited in working copy." in md.read_text(encoding="utf-8")
    finally:
        app.destroy()
