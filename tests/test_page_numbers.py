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
        app._open_document(app.doc_var.get())  # reopen: external edit replaces the working copy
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


def test_para_info_carries_dominant_run_font(tmp_path):
    path = tmp_path / "fonts.docx"
    d = docx.Document()
    p = d.add_paragraph()
    run = p.add_run("Styled run text")
    run.font.name = "Consolas"
    run.font.size = docx.shared.Pt(14)
    run.bold = True
    d.save(str(path))
    _rows, para_info, _flags = engine.read_document(str(path))
    assert para_info[0]["font"] == "Consolas", para_info[0]
    assert para_info[0]["size"] == 14, para_info[0]
    assert para_info[0]["bold"] is True


def test_preview_font_follow_and_ui_modes(tmp_path):
    from meikadocs.settings import load_settings

    path = tmp_path / "fonts.docx"
    d = docx.Document()
    p = d.add_paragraph()
    run = p.add_run("Styled run text")
    run.font.name = "Consolas"
    run.font.size = docx.shared.Pt(14)
    d.save(str(path))
    from test_editor_advanced import ready_app

    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(path))
        app.refresh()
        app.update()
        pf_tags = [t for t in app.preview.tag_names() if t.startswith("pf_")]
        assert pf_tags, app.preview.tag_names()
        fonts = [str(app.preview.tag_cget(t, "font")) for t in pf_tags]
        assert any("Consolas" in f for f in fonts), fonts
        app.preview_font_var.set("ui")
        app._sync_preview_font_display()
        app.rebuild_preview()
        app.update()
        assert app.preview_font_var.get() == "ui"
        app.save_settings()
        assert load_settings().get("preview_font_mode") == "ui"
    finally:
        app.destroy()


def test_page_badge_excluded_from_document_font_tag(tmp_path):
    from test_editor_advanced import ready_app

    path = tmp_path / "badge.docx"
    d = docx.Document()
    p = d.add_paragraph()
    run = p.add_run("Styled first paragraph")
    run.font.name = "Consolas"
    run.font.size = docx.shared.Pt(14)
    d.add_paragraph("Second paragraph.")
    d.save(str(path))
    engine.set_page_break_before(str(path), 1, True, backup=False)
    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(path))
        app.refresh()
        app.show_page_numbers_var.set(True)
        app.rebuild_preview()
        app.update()
        line = app.preview.get("1.0", "1.end")
        assert "[Page 1]" in line, line
        badge_end = line.index("[Page 1]") + len("[Page 1]")
        for tag in app.preview.tag_names():
            if not tag.startswith("pf_"):
                continue
            for start, _end in zip(app.preview.tag_ranges(tag)[::2],
                                   app.preview.tag_ranges(tag)[1::2]):
                if str(start).startswith("1."):
                    col = int(str(start).split(".")[1])
                    assert col >= badge_end, (tag, start, line)
    finally:
        app.destroy()


def test_font_switch_keeps_scroll_anchor(tmp_path):
    from test_preview_ux import _docx_with_code

    app = _docx_with_code(tmp_path)
    try:
        from helpers import engine as _e

        _e.insert_text(app.doc_var.get(),
                       "\n".join("Filler line %d" % i for i in range(200)),
                       len(app.rows) - 1, backup=False)
        app.refresh()
        app.update()
        app.preview.yview_moveto(0.5)
        app.update()
        top_before = app.preview.index("@0,0")
        top_line_before = int(top_before.split(".")[0])
        app.preview_font_name_var.set("UI font")
        app._on_preview_font_selected()
        app.update()
        top_line_after = int(app.preview.index("@0,0").split(".")[0])
        assert abs(top_line_after - top_line_before) <= 1, (top_line_before, top_line_after)
    finally:
        app.destroy()


def test_rendered_pages_apply_asynchronously(tmp_path, monkeypatch):
    import time

    app = _docx_with_code(tmp_path)
    try:
        rows = app.rows
        fake = {rows[0][0]: 1, rows[3][0]: 2}
        monkeypatch.setattr(engine, "rendered_page_numbers",
                            lambda path, rows_arg=None: dict(fake))
        # the async path first checks for a LibreOffice install (absent on
        # Windows CI): pretend one exists so the mocked render runs
        monkeypatch.setattr(engine, "find_libreoffice", lambda: "soffice")
        app.show_page_numbers_var.set(True)
        app._start_rendered_pages(app.doc_var.get())
        app.rebuild_preview()
        app.update()
        deadline = time.time() + 5
        while time.time() < deadline and "[Page 2]" not in app.preview.get("1.0", "end"):
            app.update()
            time.sleep(0.05)
        assert "[Page 2]" in app.preview.get("1.0", "end")
    finally:
        app.destroy()


def _deep_app(tmp_path):
    app = _docx_with_code(tmp_path)
    engine.insert_text(app.doc_var.get(),
                       "\n".join("Filler %d." % i for i in range(120)),
                       len(app.rows) - 1, backup=False)
    app._open_document(app.doc_var.get())
    app.update()
    return app


def _top_idx(app):
    line = int(app.preview.index("@0,0").split(".")[0])
    return app.display_rows[line - 1]


def test_async_rendered_poll_keeps_scroll_position(tmp_path, monkeypatch):
    import time

    app = _deep_app(tmp_path)
    try:
        def slow(path, rows_arg=None):
            time.sleep(0.4)
            return {rows_arg[0][0]: 1}

        monkeypatch.setattr(engine, "rendered_page_numbers", slow)
        monkeypatch.setattr(engine, "find_libreoffice", lambda: "soffice")
        app.show_page_numbers_var.set(True)
        app._start_rendered_pages(app._current_document_path())
        app.preview.yview_moveto(0.6)
        app.update()
        anchor = _top_idx(app)
        assert anchor > 50, anchor
        deadline = time.time() + 6
        while time.time() < deadline and not getattr(app, "_rendered_pages_cache", None):
            app.update()
            time.sleep(0.05)
        assert getattr(app, "_rendered_pages_cache", None), "poll never applied"
        app.update()
        assert _top_idx(app) == anchor
    finally:
        app.destroy()


def test_page_numbers_toggle_keeps_scroll_position(tmp_path):
    app = _deep_app(tmp_path)
    try:
        app.preview.yview_moveto(0.6)
        app.update()
        anchor = _top_idx(app)
        assert anchor > 50, anchor
        app.show_page_numbers_var.set(True)
        app._on_page_numbers_toggled()
        app.update()
        assert _top_idx(app) == anchor
    finally:
        app.destroy()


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
