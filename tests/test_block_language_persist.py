"""Persisted per-block language markers (hidden bookmarks) in DOCX files."""
import shutil
import subprocess
from pathlib import Path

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


def test_insert_code_marks_block_with_chosen_language(tmp_path):
    doc = make_docx(tmp_path / "ins.docx")
    engine.insert_code(doc, "ls -la\n", 0, backup=False, language="bash")
    assert _marker(doc, 1) == "bash"
    engine.insert_code(doc, "plain words here\n", 0, backup=False, language="text")
    assert _marker(doc, 1) is None


def test_gui_insert_marks_block_with_pane_language(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.lang_var.set("bash")
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "echo hello\n")
        app.select_row(app.rows[0][0])
        app.place_var.set("after")
        app.insert()
        app.update()
        starts = [i for i, t, _im in app.rows if t == "echo hello"]
        assert starts and _marker(app._current_document_path(), starts[0]) == "bash"
    finally:
        app.destroy()


def _open_md(tmp_path, text):
    from test_editor_advanced import ready_app

    md = tmp_path / "note.md"
    md.write_text(text, encoding="utf-8")
    app = ready_app(tmp_path)
    assert app.open_pdf_source(str(md))
    app.update()
    return app, md


def test_gui_markdown_set_language_persists_fence_through_save(tmp_path):
    app, md = _open_md(tmp_path, "# T\n\n```python\nx = 1\n```\n")
    try:
        pos = next(k for k, row in enumerate(app.rows) if row[1] == "x = 1")
        app.select_row(app.rows[pos][0])
        app._set_selected_block_language("bash")
        app.update()
        work = Path(app._md_work_path).read_text(encoding="utf-8")
        assert "```bash" in work
        assert "```bash" not in md.read_text(encoding="utf-8")  # until Save
        app.save()
        app.update()
        assert "```bash" in md.read_text(encoding="utf-8")
        # clearing restores the bare fence the same way
        app.select_row(app.rows[pos][0])
        app._set_selected_block_language(None)
        app.update()
        app.save()
        app.update()
        assert "```bash" not in md.read_text(encoding="utf-8")
    finally:
        app.destroy()


def test_gui_markdown_indented_block_language_is_session_only(tmp_path):
    app, md = _open_md(tmp_path, "# T\n\nPara.\n\n    x = 1\n")
    try:
        pos = next(k for k, row in enumerate(app.rows) if row[1] == "x = 1")
        app.select_row(app.rows[pos][0])
        app._set_selected_block_language("bash")
        app.update()
        assert app._scan_code_blocks()[2][app.rows[pos][0]] == "bash"
        app.save()
        app.update()
        assert "```bash" not in md.read_text(encoding="utf-8")  # nowhere to store it
    finally:
        app.destroy()


def test_set_same_language_or_clear_absent_is_noop(tmp_path):
    doc, start = _code_doc(tmp_path)
    engine.set_block_language(doc, start, "bash", backup=False)
    before = doc.read_bytes()
    engine.set_block_language(doc, start, "bash", backup=False)
    assert doc.read_bytes() == before
    engine.set_block_language(doc, start, None, backup=False)
    cleared = doc.read_bytes()
    assert cleared != before
    engine.set_block_language(doc, start, None, backup=False)
    assert doc.read_bytes() == cleared


def test_replace_code_block_explicit_language_remarks(tmp_path):
    doc, start = _code_doc(tmp_path)  # auto-marked python at insert
    assert _marker(doc, start) == "python"
    engine.replace_code_block(doc, start, 2, "echo hi\n", backup=False, language="bash")
    assert _marker(doc, start) == "bash"
    # omitted language: tokenizes as python (legacy default) but preserves marker
    engine.replace_code_block(doc, start, 1, "return 2\n", backup=False)
    assert _marker(doc, start) == "bash"


def test_gui_markdown_edit_language_defers_until_commit(tmp_path, monkeypatch):
    app, md = _open_md(tmp_path, "# T\n\n```python\nx = 1\n```\n")
    try:
        app.set_preview_edit(True)
        app.update()
        pos = next(k for k, e in enumerate(app._edit_snapshot) if e["text"] == "x = 1")
        app._set_edit_block_language("bash", pos)
        app.update()
        # deferred: working copy fence untouched until commit
        assert "```python" in Path(app._md_work_path).read_text(encoding="utf-8")
        from tkinter import messagebox

        monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
        app.preview_edit_text.event_generate("<KeyPress-Escape>")
        app.update()
        assert "```python" in Path(app._md_work_path).read_text(encoding="utf-8")
        # set again and commit for real
        app.set_preview_edit(True)
        app.update()
        pos = next(k for k, e in enumerate(app._edit_snapshot) if e["text"] == "x = 1")
        app._set_edit_block_language("bash", pos)
        app.set_preview_edit(False)
        app.update()
        assert "```bash" in Path(app._md_work_path).read_text(encoding="utf-8")
    finally:
        app.destroy()


def test_set_block_language_out_path_written_even_when_noop(tmp_path):
    doc, start = _code_doc(tmp_path)
    engine.set_block_language(doc, start, "bash", backup=False)
    dest = tmp_path / "dest.docx"
    engine.set_block_language(doc, start, "bash", out=dest, backup=False)
    assert dest.is_file()
    assert _marker(dest, start) == "bash"
    # clearing an unmarked paragraph with out= also writes the destination
    dest2 = tmp_path / "dest2.docx"
    engine.set_block_language(doc, start, None, out=dest2, backup=False)
    assert dest2.is_file()
    assert _marker(dest2, start) is None


def test_inserted_block_bookmark_names_are_unique(tmp_path):
    import zipfile
    from lxml import etree

    doc = make_docx(tmp_path / "two.docx")
    engine.insert_code(doc, "x = 1\n", 0, backup=False, language="python")
    engine.insert_code(doc, "y = 2\n", 0, backup=False, language="python")
    with zipfile.ZipFile(str(doc)) as z:
        root = etree.fromstring(z.read("word/document.xml"))
    names = [el.get(engine.qn("w:name")) for el in root.iter(engine.qn("w:bookmarkStart"))
             if (el.get(engine.qn("w:name")) or "").startswith("_MeikaDocsLang_")]
    assert len(names) == 2 and len(set(names)) == 2, names
    _rows, info, _flags = engine.read_document(str(doc))
    marked = [i for i, v in info.items() if v.get("block_language") == "python"]
    assert len(marked) == 2, info


def test_gui_markdown_adjacent_fences_set_language_on_correct_block(tmp_path):
    app, md = _open_md(tmp_path, "# T\n\n```python\na = 1\n```\n```python\nb = 2\n```\n")
    try:
        app.set_preview_edit(True)
        app.update()
        pos = next(k for k, e in enumerate(app._edit_snapshot) if e["text"] == "b = 2")
        app._set_edit_block_language("bash", pos)
        app.set_preview_edit(False)
        app.update()
        work = Path(app._md_work_path).read_text(encoding="utf-8")
        assert work.count("```bash") == 1
        assert work.index("```bash") > work.index("a = 1")  # second block only
    finally:
        app.destroy()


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
        # the fixture block was auto-marked "python" at insert time: undo
        # restores that marker, removing only the bash override
        assert _marker(app._current_document_path(), start) == "python"
        assert start not in app._lang_overrides()
    finally:
        app.destroy()
