"""Insert a bordered table (rows x columns, optional header row)."""
import pytest
from lxml import etree

from meikadocs.engine import document as engine
from test_preview_ux import _docx_with_code

docx = pytest.importorskip("docx")
W = engine.W


def _plain_doc(tmp_path):
    path = tmp_path / "plain.docx"
    d = docx.Document()
    d.add_paragraph("Before.")
    d.add_paragraph("After.")
    d.save(str(path))
    return path


def _body_tables(path):
    _infos, data = engine.load(str(path))
    body = etree.fromstring(data["word/document.xml"]).find("{%s}body" % W)
    return body, [el for el in body if el.tag == "{%s}tbl" % W]


def test_insert_table_structure(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.insert_table(str(doc), 3, 2, 0, backup=False, header=True)
    body, tables = _body_tables(doc)
    assert len(tables) == 1
    tbl = tables[0]
    assert list(body).index(tbl) == 1  # after "Before."
    rows = tbl.findall("{%s}tr" % W)
    assert len(rows) == 3
    assert all(len(r.findall("{%s}tc" % W)) == 2 for r in rows)
    borders = tbl.find("{%s}tblPr/{%s}tblBorders" % (W, W))
    assert borders is not None
    # schema order inside tblPr: tblW precedes tblBorders and tblLayout
    prop_names = [etree.QName(c).localname for c in tbl.find("{%s}tblPr" % W)]
    assert prop_names.index("tblW") < prop_names.index("tblBorders"), prop_names
    assert prop_names.index("tblW") < prop_names.index("tblLayout"), prop_names
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = borders.find("{%s}%s" % (W, side))
        assert el is not None and el.get("{%s}val" % W) == "single", side
    grid = tbl.find("{%s}tblGrid" % W)
    widths = [int(c.get("{%s}w" % W)) for c in grid.findall("{%s}gridCol" % W)]
    assert len(widths) == 2 and widths[0] > 0
    # header row shaded, body rows not
    def shaded(row):
        cell = row.find("{%s}tc" % W)
        return cell.find("{%s}tcPr/{%s}shd" % (W, W)) is not None
    assert shaded(rows[0]) and not shaded(rows[1])


def test_insert_table_before_and_validation(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.insert_table(str(doc), 1, 1, 1, backup=False, position="before", header=False)
    body, tables = _body_tables(doc)
    assert list(body).index(tables[0]) == 1
    with pytest.raises(ValueError):
        engine.insert_table(str(doc), 0, 2, 0, backup=False)


def test_gui_insert_table(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.select_row(app.rows[0][0])
        app._insert_table(2, 3, header=True)
        app.update()
        tables = [r for r in app.rows if r[1] == "[TABLE]"]
        assert tables, app.rows
    finally:
        app.destroy()
