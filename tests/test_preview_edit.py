"""Edit-mode toggle on the preview: DOCX/MD commit, PDF refusal, draft undo."""
import pytest

from meikadocs.engine import document as engine
from meikadocs.engine import markdown as md_code
from test_preview_ux import _docx_with_code

docx = pytest.importorskip("docx")


def _plain_doc(tmp_path):
    path = tmp_path / "plain.docx"
    d = docx.Document()
    d.add_heading("Title one", level=1)
    d.add_paragraph("Alpha beta.")
    d.add_paragraph("Gamma.")
    d.save(str(path))
    return path


def test_rewrite_paragraphs_batch(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.rewrite_paragraphs(str(doc), {1: "Alpha changed.", 2: ""}, backup=False)
    rows, para_info, _flags = engine.read_document(str(doc))
    texts = [t for _i, t, _im in rows]
    assert texts[1] == "Alpha changed." and texts[2] == "", texts
    assert para_info[0]["style"] is not None  # untouched heading keeps style


def test_markdown_items_carry_line_spans():
    items = md_code.parse_markdown("# Head\n\nPara one\ncontinued.\n\n```python\nx = 1\n```\n")
    text_items = [i for i in items if i["kind"] == "text"]
    heading = [i for i in items if i["kind"] == "heading"][0]
    assert (heading["line_start"], heading["line_end"]) == (1, 1), items
    assert text_items[0]["line_start"] == 3 and text_items[0]["line_end"] == 4, items
    code = [i for i in items if i["kind"] == "code"][0]
    assert code["line_start"] == 7 and code["line_end"] == 7, code


def test_gui_edit_mode_roundtrip_docx(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        target = next(i for i, t, _im in app.rows if t == "Hello world")
        app.set_preview_edit(True)
        app.update()
        row = next(k for k, snap in enumerate(app._edit_snapshot) if snap["index"] == target)
        app.preview.delete("%d.0" % (row + 1), "%d.end" % (row + 1))
        app.preview.insert("%d.0" % (row + 1), "Hello edited world")
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Hello edited world" in texts, texts
        assert app.preview_edit_var.get() is False
    finally:
        app.destroy()


def test_gui_edit_mode_insert_line_applies(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        app.preview.insert("1.0", "extra line\n")
        app.set_preview_edit(False)
        app.update()
        assert app.preview_edit_var.get() is False
        texts = [t for _i, t, _im in app.rows]
        assert texts[0] == "extra line", texts
        assert "Hello world" in texts
    finally:
        app.destroy()


def test_gui_edit_mode_delete_blank_line(tmp_path):
    from meikadocs.engine import document as engine

    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        engine.insert_text(doc, "", 0, backup=False, position="after")
        app.refresh()
        app.update()
        blank_idx = next(i for i, t, _im in app.rows if t == "")
        app.set_preview_edit(True)
        app.update()
        line_no = app.display_rows.index(blank_idx) + 1
        app.preview.delete("%d.0" % line_no, "%d.0+1l" % line_no)
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "" not in texts, texts
    finally:
        app.destroy()


def test_gui_edit_mode_draft_undo(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        app.preview.mark_set("insert", "1.0")
        app.preview.insert("insert", "X")
        app.preview.event_generate("<<Undo>>")
        app.update()
        assert not app.preview.get("1.0", "end-1c").startswith("X")
    finally:
        app.set_preview_edit(False)
        app.destroy()


def test_gui_edit_mode_markdown_commit(tmp_path):
    from test_editor_advanced import ready_app

    md = tmp_path / "note.md"
    md.write_text("# Title\n\n<!-- keep me -->\n\nOriginal paragraph.\n", encoding="utf-8")
    app = ready_app(tmp_path)
    try:
        assert app.open_pdf_source(str(md))
        app.update()
        app.set_preview_edit(True)
        app.update()
        lines = app.preview.get("1.0", "end-1c").split("\n")
        para_row = next(k for k, ln in enumerate(lines) if "Original paragraph" in ln)
        app.preview.delete("%d.0" % (para_row + 1), "%d.end" % (para_row + 1))
        app.preview.insert("%d.0" % (para_row + 1), "Edited paragraph.")
        app.set_preview_edit(False)
        app.update()
        saved = md.read_text(encoding="utf-8")
        assert "Edited paragraph." in saved and "<!-- keep me -->" in saved, saved
        assert "Original paragraph." not in saved
    finally:
        app.destroy()


def test_markdown_span_ends_at_last_contributing_line():
    items = md_code.parse_markdown("First <!--\nhidden\n--> second\nthird\n")
    text_items = [i for i in items if i["kind"] == "text"]
    assert text_items and text_items[0]["line_end"] == 4, items


def test_failed_commit_keeps_draft_and_restores_document(tmp_path, monkeypatch):
    from meikadocs.engine import document as _engine

    app = _docx_with_code(tmp_path)
    try:
        original = app.rows[0][1]
        app.set_preview_edit(True)
        app.update()
        app.preview.delete("1.0", "1.end")
        app.preview.insert("1.0", "Hello edited world")
        code_row = next(k for k, s in enumerate(app._edit_snapshot) if s["kind"] == "code")
        app.preview.delete("%d.0" % (code_row + 1), "%d.end" % (code_row + 1))
        app.preview.insert("%d.0" % (code_row + 1), "def changed():")

        def boom(*a, **kw):
            raise RuntimeError("simulated write failure")

        monkeypatch.setattr(_engine, "apply_preview_edits", boom)
        app.set_preview_edit(False)
        app.update()
        # draft retained, still editing
        assert app.preview_edit_var.get() is True
        assert "Hello edited world" in app.preview.get("1.0", "end-1c")
        # disk unchanged (plain rewrite was rolled back)
        rows, _info, _flags = _engine.read_document(app.doc_var.get())
        assert rows[0][1] == original, rows[:2]
        monkeypatch.undo()
        app.set_preview_edit(False)
        app.update()
        assert app.preview_edit_var.get() is False
        texts = [t for _i, t, _im in app.rows]
        assert "Hello edited world" in texts, texts
    finally:
        app.destroy()


def test_gui_edit_mode_refuses_pdf_source(tmp_path):
    fitz = pytest.importorskip("fitz")
    from test_editor_advanced import ready_app

    pdf = tmp_path / "doc.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Hello from PDF")
    doc.save(str(pdf))
    doc.close()
    app = ready_app(tmp_path)
    try:
        assert app.open_pdf_source(str(pdf))
        app.update()
        app.set_preview_edit(True)
        app.update()
        assert app.preview_edit_var.get() is False
    finally:
        app.destroy()
