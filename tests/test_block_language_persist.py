"""Persisted per-block language markers (hidden bookmarks) in DOCX files."""
import shutil
import subprocess

import pytest

from meikadocs.engine import document as engine
from test_engine import make_docx
from test_preview_ux import _docx_with_code


def _code_doc(tmp_path):
    doc = make_docx(tmp_path / "lang.docx")
    engine.insert_code(doc, "def a():\n    return 1\n", 0, backup=False, language="python")
    rows, _info, flags = engine.read_document(str(doc))
    start = min(i for i, _t, _im in rows if i in flags)
    return doc, start


def _marker(doc, index):
    _rows, info, _flags = engine.read_document(str(doc))
    return info.get(index, {}).get("block_language")


def test_set_and_clear_block_language(tmp_path):
    doc, start = _code_doc(tmp_path)
    engine.set_block_language(doc, start, "bash", backup=False)
    assert _marker(doc, start) == "bash"
    engine.set_block_language(doc, start, None, backup=False)
    assert _marker(doc, start) is None


def test_objective_c_name_roundtrips(tmp_path):
    doc, start = _code_doc(tmp_path)
    engine.set_block_language(doc, start, "objective-c", backup=False)
    assert _marker(doc, start) == "objective-c"


def test_duplicate_paragraph_keeps_language_marker(tmp_path):
    doc, start = _code_doc(tmp_path)
    engine.set_block_language(doc, start, "bash", backup=False)
    engine.duplicate_paragraph(doc, start, backup=False)
    assert _marker(doc, start) == "bash"
    assert _marker(doc, start + 1) == "bash"  # the copy (renamed _copy bookmark)


def test_move_paragraph_keeps_language_marker(tmp_path):
    doc, start = _code_doc(tmp_path)
    engine.set_block_language(doc, start, "bash", backup=False)
    engine.move_paragraph(doc, start, 1, backup=False)
    rows, info, _flags = engine.read_document(str(doc))
    assert info[start + 1].get("block_language") == "bash"
    assert info[start].get("block_language") is None


def test_code_replacement_preserves_language_marker(tmp_path):
    doc, start = _code_doc(tmp_path)
    engine.set_block_language(doc, start, "bash", backup=False)
    engine.apply_preview_edits(
        doc, code_replacements=[(start, 2, "def b():\n    return 2", "python",
                                 "Editor (Geany-like)", "Consolas", 20, "F7F7F7")],
        backup=False, timestamped=False)
    assert _marker(doc, start) == "bash"


def test_libreoffice_roundtrip_keeps_marker(tmp_path):
    if not shutil.which("soffice"):
        pytest.skip("LibreOffice not available")
    doc, start = _code_doc(tmp_path)
    engine.set_block_language(doc, start, "bash", backup=False)
    outdir = tmp_path / "lo"
    outdir.mkdir()
    subprocess.run(["soffice", "--headless", "--norestore", "--convert-to", "docx",
                    "--outdir", str(outdir), str(doc)],
                   check=True, timeout=180, capture_output=True)
    assert _marker(outdir / doc.name, start) == "bash"


def test_gui_set_block_language_persists_through_save(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = min(i for i, _t, _im in app.rows if i in app.code_flags)
        app.select_row(start)
        app._set_selected_block_language("bash")
        app.update()
        assert _marker(app._current_document_path(), start) == "bash"
        assert app._is_dirty()  # working copy changed; Save makes it permanent
        app.save()
        app.update()
        assert _marker(app.doc_var.get(), start) == "bash"
        # persisted marker beats the guesser in a fresh scan
        app._scan_cache = None
        assert app._scan_code_blocks()[2][start] == "bash"
        # and there is no session override left behind for this block
        assert start not in app._lang_overrides()
    finally:
        app.destroy()


def test_gui_clear_block_language_removes_marker(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = min(i for i, _t, _im in app.rows if i in app.code_flags)
        engine.set_block_language(app._current_document_path(), start, "bash", backup=False)
        app.refresh()
        app.update()
        app.select_row(start)
        app._set_selected_block_language(None)
        app.update()
        assert _marker(app._current_document_path(), start) is None
    finally:
        app.destroy()


def test_gui_undo_after_set_language_removes_marker(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = min(i for i, _t, _im in app.rows if i in app.code_flags)
        app.select_row(start)
        app._set_selected_block_language("bash")
        app.update()
        assert _marker(app._current_document_path(), start) == "bash"
        app.undo()
        app.update()
        assert _marker(app._current_document_path(), start) is None
        assert start not in app._lang_overrides()
    finally:
        app.destroy()
