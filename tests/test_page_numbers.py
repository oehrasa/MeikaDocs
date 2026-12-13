"""Page numbers from stored breaks: assignment logic and preview badges."""
import zipfile

import pytest
from lxml import etree

docx = pytest.importorskip("docx")

from meikadocs.engine import document as engine
from test_engine import make_docx
from test_preview_ux import _docx_with_code

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def _body(xml):
    return etree.fromstring(xml).find("{%s}body" % W)


def _para(xml):
    return etree.fromstring(xml)


def test_page_assignment_from_stored_breaks():
    body = _body(
        '<w:document xmlns:w="%s"><w:body>' % W
        + '<w:p><w:r><w:t>one</w:t></w:r></w:p>'
        + '<w:p><w:pPr><w:pageBreakBefore/></w:pPr><w:r><w:t>two</w:t></w:r></w:p>'
        + '<w:p><w:r><w:t>three</w:t><w:lastRenderedPageBreak/><w:t>continued</w:t></w:r></w:p>'
        + '<w:p><w:r><w:t>four</w:t></w:r></w:p>'
        + '<w:p><w:r><w:br w:type="page"/><w:t>five</w:t></w:r></w:p>'
        + '<w:p><w:r><w:t>six</w:t></w:r></w:p>'
        + '</w:body></w:document>')
    para_info = {i: {} for i in range(6)}
    engine._assign_page_numbers(body, para_info)
    pages = [(para_info[i]["page"], para_info[i]["page_start"]) for i in range(6)]
    assert pages == [(1, True), (2, True), (2, False), (3, True), (3, False), (4, True)], pages


def test_page_assignment_respects_false_values_and_continuous_sections():
    body = _body(
        '<w:document xmlns:w="%s"><w:body>' % W
        + '<w:p><w:r><w:t>one</w:t></w:r></w:p>'
        + '<w:p><w:pPr><w:pageBreakBefore w:val="0"/></w:pPr><w:r><w:t>two</w:t></w:r></w:p>'
        + '<w:p><w:pPr><w:sectPr><w:type w:val="continuous"/></w:sectPr></w:pPr>'
          '<w:r><w:t>three</w:t></w:r></w:p>'
        + '<w:p><w:r><w:t>four</w:t></w:r></w:p>'
        + '</w:body></w:document>')
    para_info = {i: {} for i in range(4)}
    engine._assign_page_numbers(body, para_info)
    pages = [(para_info[i]["page"], para_info[i].get("page_break_before")) for i in range(4)]
    assert pages == [(1, False), (1, False), (1, False), (1, False)], pages


def test_match_pages_to_paragraphs_pure():
    pages = [
        "Alpha one two three four five six seven eight nine ten eleven twelve\nBeta follows here now.",
        "Gamma starts page two with several words of text to wrap around here.",
    ]
    paras = ["Alpha one two three four", "Beta follows here now.",
             "Gamma starts page two with several words", "[TABLE]", "Missing entirely"]
    assert engine._match_pages_to_paragraphs(pages, paras) == [1, 1, 2, 2, 2]


def _doc_with_breaks(tmp_path):
    doc = make_docx(tmp_path / "pages.docx")
    with zipfile.ZipFile(str(doc)) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    root = etree.fromstring(parts["word/document.xml"])
    body = root.find("{%s}body" % W)
    paras = [el for el in body if el.tag == "{%s}p" % W]
    assert len(paras) >= 3
    ppr = paras[1].find("{%s}pPr" % W)
    assert ppr is not None
    etree.SubElement(ppr, "{%s}pageBreakBefore" % W)
    run = etree.SubElement(paras[2], "{%s}r" % W)
    etree.SubElement(run, "{%s}lastRenderedPageBreak" % W)
    parts["word/document.xml"] = etree.tostring(root, xml_declaration=True,
                                                encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(str(doc), "w") as z:
        for name, data in parts.items():
            z.writestr(name, data)
    return doc


def test_page_badge_on_code_block_start(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        code_start = next(i for i, _t, _im in app.rows if i in app.code_flags)
        engine.set_page_break_before(app.doc_var.get(), code_start, True, backup=False)
        app.refresh()
        app.show_page_numbers_var.set(True)
        app.rebuild_preview()
        app.update()
        text = app.preview.get("1.0", "end")
        assert "[Page 2]" in text, text
    finally:
        app.destroy()


def test_rendered_pages_from_libreoffice(tmp_path):
    import shutil
    if not (shutil.which("soffice") or shutil.which("libreoffice")):
        pytest.skip("LibreOffice not available")
    doc = tmp_path / "long.docx"
    d = docx.Document()
    for i in range(80):
        d.add_paragraph("Paragraph number %d with some reasonably long text to fill "
                        "lines in the document for pagination testing purposes here." % i)
    d.save(str(doc))
    pages = engine.rendered_page_numbers(str(doc))
    assert pages, "no rendered pages"
    values = [pages[i] for i in sorted(pages)]
    assert values == sorted(values), values  # monotonic
    assert max(values) >= 2, values


def test_preview_page_badge_follows_setting(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        doc = _doc_with_breaks(tmp_path)
        app.doc_var.set(str(doc))
        app.refresh()
        app.update()
        assert "[Page 2]" not in app.preview.get("1.0", "end")
        app.show_page_numbers_var.set(True)
        app.rebuild_preview()
        app.update()
        text = app.preview.get("1.0", "end")
        assert "[Page 2]" in text, text
        assert "[p.2]" not in text
        assert app.preview.tag_ranges("pagebadge"), "page badge has no distinct tag"
        badge_line = next(ln for ln in text.splitlines() if "[Page 2]" in ln)
        assert badge_line.index("[Page 2]") < len(badge_line) - len("[Page 2]")
        app.show_page_numbers_var.set(False)
        app.rebuild_preview()
        app.update()
        assert "[Page 2]" not in app.preview.get("1.0", "end")
    finally:
        app.destroy()
