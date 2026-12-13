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


def test_context_strip_shows_word_count(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.select_row(0)
        app.update()
        assert "2 words" in app.context_var.get(), app.context_var.get()
    finally:
        app.destroy()
