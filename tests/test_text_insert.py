"""Insert plain text paragraphs (mirror of code/image insertion)."""
import os

import pytest

from meikadocs.engine import document as engine
from test_preview_ux import _docx_with_code

docx = pytest.importorskip("docx")
from lxml import etree  # noqa: E402


def _plain_doc(tmp_path):
    path = tmp_path / "plain.docx"
    d = docx.Document()
    d.add_heading("Title", level=1)
    d.add_paragraph("After.")
    d.save(str(path))
    return path


def _texts(path):
    _infos, data = engine.load(str(path))
    body = etree.fromstring(data["word/document.xml"]).find("{%s}body" % engine.W)
    out = []
    for el in body:
        if el.tag == "{%s}p" % engine.W:
            out.append("".join(t.text or "" for t in el.iter("{%s}t" % engine.W)))
    return out


def test_insert_text_after_and_before(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.insert_text(str(doc), "Inserted one\n\n  indented line", 0,
                       backup=False, position="after")
    assert _texts(doc) == ["Title", "Inserted one", "", "  indented line", "After."], _texts(doc)
    engine.insert_text(str(doc), "Front", 0, backup=False, position="before")
    assert _texts(doc)[0] == "Front", _texts(doc)


def test_insert_text_paragraphs_are_plain_not_code(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.insert_text(str(doc), "plain prose", 0, backup=False)
    _infos, data = engine.load(str(doc))
    body = etree.fromstring(data["word/document.xml"]).find("{%s}body" % engine.W)
    inserted = list(body)[1]
    assert inserted.find("{%s}pPr/{%s}pStyle" % (engine.W, engine.W)) is None
    assert inserted.find("{%s}pPr/{%s}shd" % (engine.W, engine.W)) is None


def test_insert_text_replace_keeps_first_paragraph_style(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.insert_text(str(doc), "New title", 0, backup=False, position="replace")
    texts = _texts(doc)
    assert texts == ["New title", "After."], texts
    _infos, data = engine.load(str(doc))
    body = etree.fromstring(data["word/document.xml"]).find("{%s}body" % engine.W)
    style = list(body)[0].find("{%s}pPr/{%s}pStyle" % (engine.W, engine.W))
    assert style is not None and style.get("{%s}val" % engine.W) == "Heading1"


def test_gui_insert_caption_numbers_figures(tmp_path):
    from PIL import Image as PILImage
    from test_engine import make_docx
    from test_editor_advanced import ready_app

    doc = make_docx(tmp_path / "cap.docx")
    img = tmp_path / "fig.png"
    PILImage.new("RGB", (100, 60), (10, 10, 200)).save(str(img))
    engine.insert_image(str(doc), str(img), 0, backup=False)
    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(doc))
        app.refresh()
        app.update()
        image_idx = next(i for i, _t, im in app.rows if im)
        app.select_row(image_idx)
        app.insert_caption()
        app.update()
        texts = [t for _i, t, _im in app.rows]
        pos = texts.index("Figure 1")
        assert app.rows[pos - 1][0] == image_idx
        assert app.selected == app.rows[pos][0]
        engine.insert_image(str(doc), str(img), app.rows[pos][0], backup=False)
        app.refresh()
        app.update()
        second_image = [i for i, _t, im in app.rows if im][-1]
        app.select_row(second_image)
        app.insert_caption()
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Figure 2" in texts, texts
    finally:
        app.destroy()


def test_caption_number_uses_largest_existing(tmp_path):
    from PIL import Image as PILImage
    from test_engine import make_docx
    from test_editor_advanced import ready_app

    doc = make_docx(tmp_path / "cap2.docx")
    engine.insert_text(str(doc), "Figure 1\nFigure 3", 0, backup=False)
    img = tmp_path / "fig.png"
    PILImage.new("RGB", (100, 60), (10, 10, 200)).save(str(img))
    engine.insert_image(str(doc), str(img), 0, backup=False)
    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(doc))
        app.refresh()
        app.update()
        image_idx = next(i for i, _t, im in app.rows if im)
        app.select_row(image_idx)
        app.insert_caption()
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Figure 4" in texts, texts
    finally:
        app.destroy()


def test_caption_follows_ui_language_and_counts_all_prefixes(tmp_path):
    from meikadocs import i18n
    from PIL import Image as PILImage
    from test_engine import make_docx
    from test_editor_advanced import ready_app

    doc = make_docx(tmp_path / "cap3.docx")
    engine.insert_text(str(doc), "Figure 1", 0, backup=False)
    img = tmp_path / "fig.png"
    PILImage.new("RGB", (100, 60), (10, 10, 200)).save(str(img))
    engine.insert_image(str(doc), str(img), 0, backup=False)
    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(doc))
        app.refresh()
        app.update()
        i18n.set_language("id")
        image_idx = next(i for i, _t, im in app.rows if im)
        app.select_row(image_idx)
        app.insert_caption()
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Gambar 2" in texts, texts
    finally:
        i18n.set_language("en")
        app.destroy()


def test_insert_text_clears_manual_marks(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app._manual_code_idx = {1}
        app._manual_not_code_idx = {2}
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "Inserted prose.")
        app.select_row(app.rows[0][0])
        app.place_var.set("before")
        app.insert_text_dialog()
        app.update()
        assert app._manual_code_idx == set()
        assert app._manual_not_code_idx == set()
    finally:
        app.destroy()


def test_finish_write_timestamped_false_skips_timestamped_copy(tmp_path):
    doc = _plain_doc(tmp_path)
    backups_dir = tmp_path / "backups"
    engine.insert_text(str(doc), "One.", 0, backup=True, timestamped=False)
    assert (tmp_path / "plain.docx.bak").exists()
    stamped = list(backups_dir.glob("*.bak-*")) if backups_dir.exists() else []
    assert stamped == [], stamped
    engine.insert_text(str(doc), "Two.", 0, backup=True, timestamped=True)
    stamped = list(backups_dir.glob("*.bak-*"))
    assert len(stamped) == 1
    # .bak is a hardlink to the timestamped copy (same inode)
    assert os.stat(stamped[0]).st_ino == os.stat(tmp_path / "plain.docx.bak").st_ino


def test_gui_insert_text_from_code_box(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "A prose paragraph.\nSecond line.")
        app.select_row(app.rows[0][0])
        app.place_var.set("after")
        app.insert_text_dialog()
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "A prose paragraph." in texts, texts
        second = texts.index("A prose paragraph.")
        assert texts[second + 1] == "Second line."
    finally:
        app.destroy()
