"""Embedded image preview popup, and Esc closing popups."""
import zipfile

import pytest

from test_editor_advanced import ready_app

docx = pytest.importorskip("docx")
Image = pytest.importorskip("PIL.Image")


def _doc_with_image(tmp_path):
    img = tmp_path / "dot.png"
    Image.new("RGB", (40, 30), (200, 20, 20)).save(img)
    path = tmp_path / "image.docx"
    d = docx.Document()
    d.add_paragraph("Intro prose.")
    d.add_picture(str(img))
    d.add_paragraph("Outro prose.")
    d.save(str(path))
    return path


def _image_row(app):
    return next(i for i, row in enumerate(app.rows) if row[2])


def _escape(widget):
    assert widget.bind("<Escape>"), "no Escape binding"
    widget._on_escape()          # the bound callback; avoids Tk focus crashes in the full suite
    widget.update()


def _tops(app):
    import tkinter as tk
    return [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]


def test_image_paragraph_is_flagged_and_popup_shows_it(tmp_path):
    app = ready_app(tmp_path)
    app.doc_var.set(str(_doc_with_image(tmp_path)))
    app.refresh()
    top = app.open_image_preview(_image_row(app))
    assert top is not None
    assert getattr(top, "_photo", None) is not None
    assert top.winfo_exists()
    app.destroy()


def test_escape_closes_the_image_popup(tmp_path):
    app = ready_app(tmp_path)
    app.doc_var.set(str(_doc_with_image(tmp_path)))
    app.refresh()
    top = app.open_image_preview(_image_row(app))
    _escape(top)
    assert not top.winfo_exists()
    app.destroy()


@pytest.mark.parametrize("opener", ["show_about", "show_help", "show_editor_settings",
                                    "show_log", "preview_colors"])
def test_escape_closes_other_popups(tmp_path, opener):
    app = ready_app(tmp_path)
    if opener == "preview_colors":
        app.code_text.insert("1.0", "x = 1\n")
    before = set(_tops(app))
    getattr(app, opener)()
    app.update()
    new = [t for t in _tops(app) if t not in before]
    assert new, opener
    top = new[-1]
    _escape(top)
    assert not top.winfo_exists(), opener
    app.destroy()


def test_clicking_an_image_row_opens_the_popup(tmp_path):
    app = ready_app(tmp_path)
    app.doc_var.set(str(_doc_with_image(tmp_path)))
    app.refresh()
    idx = _image_row(app)
    app.rebuild_preview()
    line = app.display_rows.index(idx) + 1

    class Event:
        x = 5
        y = 5

    app.preview.index = lambda *a, **k: "%d.0" % line
    app.on_preview_click(Event())
    app.update()
    assert any(getattr(t, "_photo", None) is not None for t in _tops(app))
    app.destroy()


def test_missing_image_part_reports_without_crashing(tmp_path):
    app = ready_app(tmp_path)
    doc = _doc_with_image(tmp_path)
    with zipfile.ZipFile(doc) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    media = [n for n in parts if n.startswith("word/media/")]
    assert media
    for n in media:
        parts.pop(n)
    with zipfile.ZipFile(doc, "w") as z:
        for n, b in parts.items():
            z.writestr(n, b)
    app.doc_var.set(str(doc))
    app.refresh()
    assert app.open_image_preview(_image_row(app)) is None
    app.destroy()
