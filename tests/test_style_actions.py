"""Quick heading/style actions and the page-break toggle."""
import pytest

from meikadocs.engine import document as engine
from test_preview_ux import _docx_with_code

docx = pytest.importorskip("docx")


def _plain_doc(tmp_path):
    path = tmp_path / "plain.docx"
    d = docx.Document()
    d.add_paragraph("Alpha.")
    d.add_paragraph("Beta.")
    d.save(str(path))
    return path


def test_set_paragraph_style_only_touches_pstyle(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.set_paragraph_style(str(doc), 1, "Heading2", backup=False)
    _infos, data = engine.load(str(doc))
    info = engine.paragraph_info(data, 1)
    assert info["style"] == "Heading2"
    assert info["text"] == "Beta."
    engine.set_paragraph_style(str(doc), 1, None, backup=False)
    _infos, data = engine.load(str(doc))
    assert engine.paragraph_info(data, 1)["style"] is None


def test_set_page_break_before_toggles_and_repages(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.set_page_break_before(str(doc), 1, True, backup=False)
    _rows, para_info, _flags = engine.read_document(str(doc))
    assert para_info[1]["page_break_before"] is True
    assert para_info[1]["page"] == 2 and para_info[1]["page_start"] is True
    engine.set_page_break_before(str(doc), 1, False, backup=False)
    _rows, para_info, _flags = engine.read_document(str(doc))
    assert para_info[1]["page_break_before"] is False
    assert para_info[1]["page"] == 1


def test_gui_set_style_promote_demote(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.select_row(0)
        app.set_selected_style("Heading2")
        app.update()
        assert app.para_info[0]["style"] == "Heading2"
        app.promote_selected()
        app.update()
        assert app.para_info[0]["style"] == "Heading1"
        app.promote_selected()
        app.update()
        assert app.para_info[0]["style"] is None
        app.demote_selected()
        app.update()
        assert app.para_info[0]["style"] == "Heading1"
    finally:
        app.destroy()


def test_gui_page_break_toggle(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.select_row(1)
        app._page_break_var.set(True)
        app._toggle_page_break()
        app.update()
        assert app.para_info[1]["page_break_before"] is True
        app._page_break_var.set(False)
        app._toggle_page_break()
        app.update()
        assert app.para_info[1]["page_break_before"] is False
    finally:
        app.destroy()
