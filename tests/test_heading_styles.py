"""Heading style resolution: basedOn chains and theme fonts feed follow mode."""
import zipfile

from meikadocs.engine import document as engine
from test_engine import make_docx
from test_editor_advanced import ready_app

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = 'xmlns:w="%s"' % W

STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:styles %s>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
    '<w:name w:val="Normal"/><w:rPr>'
    '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="24"/>'
    '</w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading1">'
    '<w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:rPr>'
    '<w:sz w:val="32"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading2">'
    '<w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:rPr>'
    '<w:rFonts w:asciiTheme="majorHAnsi" w:hAnsiTheme="majorHAnsi"/>'
    '</w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading3">'
    '<w:name w:val="heading 3"/><w:basedOn w:val="Heading2"/><w:rPr>'
    '<w:sz w:val="28"/></w:rPr></w:style>'
    '</w:styles>' % NS)

THEME = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
    '<a:themeElements><a:fontScheme name="Office">'
    '<a:majorFont><a:latin typeface="Cambria"/></a:majorFont>'
    '<a:minorFont><a:latin typeface="Calibri"/></a:minorFont>'
    '</a:fontScheme></a:themeElements></a:theme>')

DOCUMENT = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:document %s><w:body>'
    '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Top</w:t></w:r></w:p>'
    '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Middle</w:t></w:r></w:p>'
    '<w:p><w:pPr><w:pStyle w:val="Heading3"/></w:pPr><w:r><w:t>Low</w:t></w:r></w:p>'
    '<w:p><w:r><w:t>Body.</w:t></w:r></w:p>'
    '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
    '</w:body></w:document>' % NS)


def _styled_doc(tmp_path):
    doc = make_docx(tmp_path / "styled.docx")
    _infos, data = engine.load(str(doc))
    data["word/document.xml"] = DOCUMENT.encode("UTF-8")
    data["word/styles.xml"] = STYLES.encode("UTF-8")
    data["word/theme/theme1.xml"] = THEME.encode("UTF-8")
    with zipfile.ZipFile(str(doc), "w", zipfile.ZIP_DEFLATED) as z:
        for name, payload in data.items():
            z.writestr(name, payload)
    return doc


def test_heading_para_info_resolves_style_font_and_size(tmp_path):
    doc = _styled_doc(tmp_path)
    _rows, info, _flags = engine.read_document(str(doc))
    assert info[0]["style_font"] == "Calibri"   # inherited from Normal via basedOn
    assert info[0]["style_size"] == 16          # 32 half-points
    assert info[1]["style_font"] == "Cambria"   # asciiTheme -> theme major font
    assert info[1]["style_size"] == 12          # inherited 24 half-points
    assert info[2]["style_font"] == "Cambria"   # chain Heading3 -> Heading2 theme
    assert info[2]["style_size"] == 14


def test_theme_font_takes_precedence_over_direct_font(tmp_path):
    doc = _styled_doc(tmp_path)
    _infos, data = engine.load(str(doc))
    styles = data["word/styles.xml"].decode("utf-8").replace(
        '<w:rFonts w:asciiTheme="majorHAnsi" w:hAnsiTheme="majorHAnsi"/>',
        '<w:rFonts w:ascii="Consolas" w:asciiTheme="majorHAnsi"/>')
    data["word/styles.xml"] = styles.encode("utf-8")
    fonts = engine.read_style_fonts(data)
    assert fonts["Heading2"][0] == "Cambria"  # theme wins over direct ascii


def test_read_style_fonts_resolves_chains_and_theme(tmp_path):
    doc = _styled_doc(tmp_path)
    _infos, data = engine.load(str(doc))
    fonts = engine.read_style_fonts(data)
    assert fonts["Heading1"] == ("Calibri", 32)
    assert fonts["Heading2"] == ("Cambria", 24)
    assert fonts["Heading3"] == ("Cambria", 28)


def _pf_size(widget, app, text):
    import re

    line = next(k for k, idx in enumerate(app.display_rows, 1)
                if app.para_info.get(idx, {}).get("text") == text)
    for col in range(0, 10):
        tags = [t for t in widget.tag_names("%d.%d" % (line, col)) if t.startswith("pf_")]
        if tags:
            numbers = [int(n) for n in re.findall(r"\d+", str(widget.tag_cget(tags[0], "font")))]
            return numbers[-1] if numbers else 0
    raise AssertionError("no pf tag on %r line" % text)


def test_follow_mode_uses_resolved_heading_sizes(tmp_path):
    doc = _styled_doc(tmp_path)
    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(doc))
        app.refresh()
        app.update()
        assert app.preview_font_var.get() == "follow"
        s1 = _pf_size(app.preview, app, "Top")
        s2 = _pf_size(app.preview, app, "Middle")
        s3 = _pf_size(app.preview, app, "Low")
        assert s1 > s3 > s2, (s1, s2, s3)
    finally:
        app.destroy()


def test_fix_heading_lists_unifies_lists_from_the_gui(tmp_path):
    """The Fix heads button must work (it once crashed on a stray kwarg)."""
    doc = make_docx(tmp_path / "report.docx")
    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(doc))
        app.refresh()
        app.fix_heading_lists()
        assert "Fixed 1 headings" in app.status.get(), app.status.get()
        work = app._current_document_path()
        info = engine.describe_paragraphs(engine.load(work)[1])
        assert info[1]["num_id"] == info[2]["num_id"]
    finally:
        app.destroy()
