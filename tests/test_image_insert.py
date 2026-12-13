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
    # bound derived from the fixture's own section geometry
    sect = body.find("{%s}sectPr" % engine.W)
    pg_sz = sect.find("{%s}pgSz" % engine.W)
    pg_mar = sect.find("{%s}pgMar" % engine.W)
    text_twips = (int(pg_sz.get("{%s}w" % engine.W))
                  - int(pg_mar.get("{%s}left" % engine.W))
                  - int(pg_mar.get("{%s}right" % engine.W)))
    assert cx <= text_twips * 635, (cx, cy)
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
    # the extension list lives inside a:blip, with the registered SVG uri
    blip = body.find(".//{%s}blip" % A)
    ext_lst = blip.find("{%s}extLst" % A)
    assert ext_lst is not None
    ext = ext_lst.find("{%s}ext" % A)
    assert ext.get("uri") == "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"
    rels = etree.fromstring(parts["word/_rels/document.xml.rels"])
    targets = {r.get("Id"): r.get("Target") for r in rels}
    svg_rid = svg_blips[0].get("{%s}embed" % R)
    assert targets[svg_rid].endswith(".svg")


def test_text_width_uses_section_at_insertion_point():
    body = etree.fromstring(
        '<w:document xmlns:w="%s"><w:body>' % engine.W
        + '<w:p/>'
        + '<w:sectPr><w:pgSz w:w="12240"/><w:pgMar w:left="1440" w:right="1440"/></w:sectPr>'
        + '<w:p/>'
        + '<w:sectPr><w:pgSz w:w="15840"/><w:pgMar w:left="720" w:right="720"/></w:sectPr>'
        + '</w:body></w:document>').find("{%s}body" % engine.W)
    assert engine._text_width_emu(body, 0) == (12240 - 2880) * 635
    assert engine._text_width_emu(body) == (15840 - 1440) * 635


def test_insert_image_creates_rels_part_when_missing(tmp_path):
    doc = _plain_doc(tmp_path)
    parts = _parts(doc)
    del parts["word/_rels/document.xml.rels"]
    with zipfile.ZipFile(str(doc), "w") as z:
        for name, data in parts.items():
            z.writestr(name, data)
    img = _png(tmp_path / "fig.png", (100, 50))
    engine.insert_image(str(doc), str(img), 0, backup=False)
    out = _parts(doc)
    assert "word/_rels/document.xml.rels" in out, sorted(out)
    rels = etree.fromstring(out["word/_rels/document.xml.rels"])
    assert any(r.get("Target", "").endswith("image1.png") for r in rels)


def _anchored_doc(tmp_path):
    """A document whose picture is anchored (floating), built by rewriting inline XML."""
    import copy as _copy

    doc = _plain_doc(tmp_path)
    img = _png(tmp_path / "anchored.png", (200, 100))
    engine.insert_image(str(doc), str(img), 0, backup=False)
    parts = _parts(doc)
    root = etree.fromstring(parts["word/document.xml"])
    inline = root.find(".//{%s}inline" % WP)
    parent = inline.getparent()
    anchor = etree.Element("{%s}anchor" % WP)
    for attr in ("distT", "distB", "distL", "distR"):
        anchor.set(attr, "0")
    for tag, attrs in (("simplePos", {"x": "0", "y": "0"}),
                       ("positionH", {"relativeFrom": "column"}),
                       ("positionV", {"relativeFrom": "paragraph"})):
        el = etree.SubElement(anchor, "{%s}%s" % (WP, tag))
        for k, v in attrs.items():
            el.set(k, v)
        if tag == "positionH":
            etree.SubElement(el, "{%s}align" % WP).text = "left"
        elif tag == "positionV":
            etree.SubElement(el, "{%s}posOffset" % WP).text = "0"
    anchor.set("simplePos", "0")
    for child in list(inline):
        anchor.append(_copy.deepcopy(child))
    wrap = etree.Element("{%s}wrapSquare" % WP)
    wrap.set("wrapText", "bothSides")
    # schema order: ... extent, effectExtent, wrapSquare, docPr, ...
    graphic = anchor.find("{%s}graphic" % A)
    anchor.insert(list(anchor).index(graphic) - 2, wrap)
    parent.replace(inline, anchor)
    parts["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(str(doc), "w") as z:
        for name, data in parts.items():
            z.writestr(name, data)
    return doc


def test_make_anchored_image_inline(tmp_path):
    doc = _anchored_doc(tmp_path)
    _rows, para_info, _flags = engine.read_document(str(doc))
    assert para_info[1]["image_anchor"] is True
    engine.make_image_inline(str(doc), 1, backup=False)
    _rows, para_info, _flags = engine.read_document(str(doc))
    assert para_info[1]["image_anchor"] is False
    body = _body(doc)
    assert body.findall(".//{%s}anchor" % WP) == []
    inline = body.findall(".//{%s}inline" % WP)
    assert len(inline) == 1
    extent = inline[0].find("{%s}extent" % WP)
    assert int(extent.get("cx")) == 200 * 9525


def test_make_image_inline_refuses_unanchored(tmp_path):
    doc = _plain_doc(tmp_path)
    with pytest.raises(ValueError):
        engine.make_image_inline(str(doc), 0, backup=False)


def test_gui_make_image_inline(tmp_path):
    from test_editor_advanced import ready_app

    doc = _anchored_doc(tmp_path)
    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(doc))
        app.refresh()
        app.update()
        image_idx = next(i for i, _t, im in app.rows if im)
        assert app.para_info[image_idx]["image_anchor"] is True
        app.select_row(image_idx)
        app.make_selected_image_inline()
        app.update()
        assert app.para_info[image_idx]["image_anchor"] is False
    finally:
        app.destroy()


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
