"""Nothing selected -> a one-line context strip (bigger preview); selecting restores it; several ways to deselect."""
from test_editor_advanced import ready_app
from test_engine import make_docx


class _Event:
    def __init__(self, x, y, state=0):
        self.x, self.y, self.state = x, y, state


def _open(app, tmp_path):
    path = str(tmp_path / "d.docx")
    make_docx(path)
    app.doc_var.set(path)
    app.refresh()
    app.update()
    return path


def _height(app):
    app.update()
    return app.context_frame.winfo_height()


def test_strip_is_short_without_selection_and_tall_with_one(tmp_path):
    app = ready_app(tmp_path)
    _open(app, tmp_path)
    short = _height(app)
    app.select_row(1)
    tall = _height(app)
    assert tall > short
    preview_with = app.preview.winfo_height()
    app.deselect()
    assert app.selected is None
    assert _height(app) == short
    assert app.preview.winfo_height() > preview_with           # the preview got the freed height
    assert app.context_var.get().startswith("No paragraph selected")
    app.destroy()


def test_escape_and_blank_click_and_menu_all_deselect(tmp_path):
    app = ready_app(tmp_path)
    _open(app, tmp_path)
    app.select_row(0)
    app.preview.focus_force()
    app.update()
    app.preview.event_generate("<Escape>")
    app.update()
    assert app.selected is None

    app.select_row(1)
    last = app.preview.bbox("end-1c")
    assert app.on_preview_click(_Event(10, last[1] + last[3] + 25)) is None
    assert app.selected is None

    app.select_row(1)
    app.multi_selection.add(2)
    app.deselect()
    assert app.selected is None and not app.multi_selection
    assert not app.preview.tag_ranges("current") and not app.preview.tag_ranges("multi")
    app.destroy()


def test_clicking_a_paragraph_still_selects_it(tmp_path):
    app = ready_app(tmp_path)
    _open(app, tmp_path)
    x, y, w, h = app.preview.bbox("1.8")
    app.on_preview_click(_Event(x + 2, y + 2))
    assert app.selected == app.display_rows[0]
    app.update()
    assert "Selected #" in app.context_var.get()
    app.destroy()


def test_deselect_cancels_a_block_edit_and_is_safe_when_nothing_is_selected(tmp_path):
    app = ready_app(tmp_path)
    _open(app, tmp_path)
    assert app.deselect() == "break"                            # nothing selected: no error
    app.select_row(1)
    app.code_block_target = (1, 1)
    app.deselect()
    assert app.code_block_target is None
    app.destroy()
