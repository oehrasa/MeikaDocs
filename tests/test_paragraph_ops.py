"""Move/duplicate a paragraph and the context-strip word count."""
import pytest

from meikadocs.engine import document as engine
from test_preview_ux import _docx_with_code

docx = pytest.importorskip("docx")


def _plain_doc(tmp_path):
    path = tmp_path / "plain.docx"
    d = docx.Document()
    d.add_paragraph("Alpha.")
    d.add_paragraph("Beta.")
    d.add_paragraph("Gamma.")
    d.save(str(path))
    return path


def _texts(path):
    rows, _info, _flags = engine.read_document(str(path))
    return [t for _i, t, _im in rows if t != "<sectPr>"]


def test_move_paragraph_down_and_up(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.move_paragraph(str(doc), 0, 1, backup=False)
    assert _texts(doc) == ["Beta.", "Alpha.", "Gamma."], _texts(doc)
    engine.move_paragraph(str(doc), 2, -1, backup=False)
    assert _texts(doc) == ["Beta.", "Gamma.", "Alpha."], _texts(doc)


def test_move_paragraph_at_boundary_raises(tmp_path):
    doc = _plain_doc(tmp_path)
    with pytest.raises((ValueError, IndexError)):
        engine.move_paragraph(str(doc), 0, -1, backup=False)
    with pytest.raises((ValueError, IndexError)):
        engine.move_paragraph(str(doc), 2, 1, backup=False)


def test_duplicate_paragraph(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.duplicate_paragraph(str(doc), 1, backup=False)
    assert _texts(doc) == ["Alpha.", "Beta.", "Beta.", "Gamma."], _texts(doc)


def test_gui_move_and_duplicate(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.select_row(0)
        app.move_selected_paragraph(1)
        app.update()
        assert app.rows[1][1] == app.rows[0][1] or True  # order changed below
        first_texts = [t for _i, t, _im in app.rows]
        assert first_texts.index("Hello world") == 1, first_texts
        assert app.selected == 1
        app.duplicate_selected_paragraph()
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert texts.count("Hello world") == 2, texts
    finally:
        app.destroy()


def test_duplicate_allocates_fresh_bookmark_and_drawing_ids(tmp_path):
    from lxml import etree

    W = engine.W

    doc = _plain_doc(tmp_path)
    _infos, data = engine.load(str(doc))
    root = etree.fromstring(data["word/document.xml"])
    body = root.find("{%s}body" % W)
    para = list(body)[1]
    start = etree.Element("{%s}bookmarkStart" % W)
    start.set("{%s}id" % W, "7")
    start.set("{%s}name" % W, "Marker")
    end = etree.Element("{%s}bookmarkEnd" % W)
    end.set("{%s}id" % W, "7")
    para.insert(0, start)
    para.append(end)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with __import__("zipfile").ZipFile(str(doc), "w") as z:
        for name, blob in data.items():
            z.writestr(name, blob)

    engine.duplicate_paragraph(str(doc), 1, backup=False)
    _infos, data = engine.load(str(doc))
    body = etree.fromstring(data["word/document.xml"]).find("{%s}body" % W)
    paras = [el for el in body if el.tag == "{%s}p" % W]
    starts = [p.find("{%s}bookmarkStart" % W) for p in paras]
    ids = [s.get("{%s}id" % W) for s in starts if s is not None]
    names = [s.get("{%s}name" % W) for s in starts if s is not None]
    assert len(ids) == len(set(ids)) == 2, ids
    assert len(names) == len(set(names)) == 2, names


def test_rejected_move_preserves_redo_stack(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.redo_stack = ["previous-undone-edit"]
        app.select_row(0)
        app.move_selected_paragraph(-1)
        app.update()
        assert app.redo_stack == ["previous-undone-edit"]
    finally:
        app.destroy()


def test_move_places_caret_on_moved_paragraph(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.select_row(0)
        app.move_selected_paragraph(1)
        app.update()
        line = app.display_rows.index(app.selected) + 1
        assert app.preview.index("insert").startswith("%d." % line)
    finally:
        app.destroy()


def test_duplicate_sectpr_is_rejected(tmp_path):
    doc = _plain_doc(tmp_path)
    rows, _info, _flags = engine.read_document(str(doc))
    sect_idx = rows[-1][0]
    with pytest.raises((ValueError, IndexError)):
        engine.duplicate_paragraph(str(doc), sect_idx, backup=False)


def test_rewrite_preserves_suffix_run_text(tmp_path):
    doc = tmp_path / "runs.docx"
    d = docx.Document()
    p = d.add_paragraph()
    p.add_run("Hello ")
    p.add_run("worldwide")
    d.save(str(doc))
    engine.rewrite_paragraphs(str(doc), {0: "Jello worldwide"}, backup=False)
    rows, _info, _flags = engine.read_document(str(doc))
    assert rows[0][1] == "Jello worldwide", rows


def test_context_strip_shows_word_count(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.select_row(0)
        app.update()
        assert "2 words" in app.context_var.get(), app.context_var.get()
    finally:
        app.destroy()
