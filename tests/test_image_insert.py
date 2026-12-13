"""Insert image (inline, own paragraph) and SVG dual-embed support."""
import zipfile

import pytest
from lxml import etree

from meikadocs.engine import document as engine
from test_preview_ux import _docx_with_code

docx = pytest.importorskip("docx")
Image = pytest.importorskip("PIL.Image")

WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"


def _plain_doc(tmp_path):
    path = tmp_path / "plain.docx"
    d = docx.Document()
    d.add_paragraph("Before.")
    d.add_paragraph("After.")
    d.save(str(path))
    return path


def _parts(path):
    with zipfile.ZipFile(str(path)) as z:
        return {n: z.read(n) for n in z.namelist()}


def _body(path):
    return etree.fromstring(_parts(path)["word/document.xml"]).find(
        "{%s}body" % engine.W)


def _png(path, size=(800, 400)):
    Image.new("RGB", size, (20, 120, 200)).save(str(path))
    return path


def test_insert_png_inline_fitted_with_backup(tmp_path):
    doc = _plain_doc(tmp_path)
    img = _png(tmp_path / "fig.png", (2400, 1200))  # wider than text width
    _backup, svg_only = engine.insert_image(str(doc), str(img), 0, backup=True)
    assert svg_only is False
    assert (tmp_path / "plain.docx.bak").exists()
    parts = _parts(doc)
    media = [n for n in parts if n.startswith("word/media/")]
    assert media and parts[media[0]] == img.read_bytes()
    body = _body(doc)
    paras = [el for el in body if el.tag == "{%s}p" % engine.W]
    assert len(paras) == 3
    drawing = paras[1].find(".//{%s}drawing" % engine.W)
    assert drawing is not None
    assert drawing.find("{%s}anchor" % WP) is None
    inline = drawing.find("{%s}inline" % WP)
    assert inline is not None
    extent = inline.find("{%s}extent" % WP)
    cx, cy = int(extent.get("cx")), int(extent.get("cy"))
    # python-docx default: letter 8.5in, 1in margins -> 6.5in text width
    assert cx <= round(6.5 * 914400), (cx, cy)
    assert abs(cx / cy - 2.0) < 0.01
    rels = etree.fromstring(parts["word/_rels/document.xml.rels"])
    targets = {r.get("Id"): r.get("Target") for r in rels}
    blip = paras[1].find(".//{%s}blip" % A)
    rid = blip.get("{%s}embed" % R)
    assert targets[rid] == media[0].removeprefix("word/")
    types = etree.fromstring(parts["[Content_Types].xml"])
    defaults = {d.get("Extension") for d in types.iter("{%s}Default" % CT_NS)}
    assert "png" in defaults


def test_insert_image_before_position(tmp_path):
    doc = _plain_doc(tmp_path)
    img = _png(tmp_path / "small.png", (100, 50))
    engine.insert_image(str(doc), str(img), 1, backup=False, position="before")
    body = _body(doc)
    texts = []
    for el in body:
        if el.tag != "{%s}p" % engine.W:
            continue
        has_img = el.find(".//{%s}drawing" % engine.W) is not None
        texts.append("IMG" if has_img else "".join(t.text or "" for t in el.iter("{%s}t" % engine.W)))
    assert texts == ["Before.", "IMG", "After."], texts


def test_insert_svg_dual_embed(tmp_path):
    doc = _plain_doc(tmp_path)
    svg = tmp_path / "chart.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" '
        'viewBox="0 0 200 100"><rect width="200" height="100" fill="red"/></svg>',
        encoding="utf-8")
    _backup, _svg_only = engine.insert_image(str(doc), str(svg), 0, backup=False)
    parts = _parts(doc)
    media = sorted(n for n in parts if n.startswith("word/media/"))
    assert any(n.endswith(".svg") for n in media), media
    body = _body(doc)
    pic = body.find(".//{%s}pic" % "http://schemas.openxmlformats.org/drawingml/2006/picture")
    assert pic is not None
    extents = body.findall(".//{%s}extent" % WP)
    assert extents and int(extents[0].get("cx")) == 200 * 9525
    svg_blips = body.findall(".//{%s}svgBlip" % "http://schemas.microsoft.com/office/drawing/2016/SVG/main")
    assert svg_blips, "svgBlip extension missing"
    rels = etree.fromstring(parts["word/_rels/document.xml.rels"])
    targets = {r.get("Id"): r.get("Target") for r in rels}
    svg_rid = svg_blips[0].get("{%s}embed" % R)
    assert targets[svg_rid].endswith(".svg")


def test_gui_insert_image_flow(tmp_path, monkeypatch):
    app = _docx_with_code(tmp_path)
    try:
        from meikadocs import preview as preview_mod
        img = _png(tmp_path / "gui.png", (120, 80))
        monkeypatch.setattr(preview_mod.filedialog, "askopenfilename",
                            lambda **kw: str(img))
        app.select_row(app.rows[0][0])
        app.insert_image_dialog()
        app.update()
        image_rows = [r for r in app.rows if r[2]]
        assert image_rows, app.rows
        assert app.selected == image_rows[0][0]
    finally:
        app.destroy()
