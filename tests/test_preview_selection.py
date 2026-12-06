"""The preview is read-only but selectable; the caret follows the paragraph; status shows a selection."""
from test_engine import make_docx
from test_gui_editor_undo import ready_app


class _Event:
    def __init__(self, keysym, state=0, char=""):
        self.keysym = keysym
        self.state = state
        self.char = char


def _app(tmp_path):
    app = ready_app(tmp_path)
    app.doc_var.set(str(make_docx(tmp_path / "doc.docx")))
    app.refresh()
    app.update()
    return app


def test_preview_is_read_only_but_selectable(tmp_path):
    app = _app(tmp_path)
    try:
        assert app.preview.cget("state") == "normal"
        before = app.preview.get("1.0", "end")
        for key in ("a", "BackSpace", "Delete", "Return", "Tab"):
            assert app._preview_readonly_key(_Event(key, char=key)) == "break", key
        for key in ("Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next"):
            assert app._preview_readonly_key(_Event(key)) is None, key
        assert app.preview.get("1.0", "end") == before
    finally:
        app.destroy()


def test_ctrl_a_selects_all_and_ctrl_c_copies(tmp_path):
    app = _app(tmp_path)
    try:
        assert app._preview_readonly_key(_Event("a", state=0x4)) == "break"
        assert app.preview.tag_ranges("sel")
        app._preview_readonly_key(_Event("c", state=0x4))
        assert app.clipboard_get() == app.preview.get("1.0", "end-1c")
    finally:
        app.destroy()


def test_paste_and_cut_are_blocked(tmp_path):
    app = _app(tmp_path)
    try:
        before = app.preview.get("1.0", "end")
        assert app._preview_block_edit() == "break"
        assert app.preview.bind("<<Paste>>") and app.preview.bind("<<Cut>>")
        assert app.preview.get("1.0", "end") == before
    finally:
        app.destroy()


def test_caret_motion_selects_the_matching_paragraph(tmp_path):
    app = _app(tmp_path)
    try:
        app.preview.mark_set("insert", "2.0")
        app._on_preview_motion(_Event("Down"))
        assert app.selected == app.display_rows[1]
    finally:
        app.destroy()


def test_selection_length_is_shown(tmp_path):
    app = _app(tmp_path)
    try:
        app.preview.tag_add("sel", "1.0", "1.4")
        app._update_preview_selection_status()
        assert "selected" in app.context_full[0]
        app.code_text.insert("1.0", "print(1)")
        app.code_text.tag_add("sel", "1.0", "1.5")
        app._update_current_line()
        assert "selected" in app.code_position_var.get()
    finally:
        app.destroy()


def test_preview_selection_has_a_distinct_highlight(tmp_path):
    app = _app(tmp_path)
    try:
        background = app.preview.tag_cget("sel", "background")
        assert background
        assert background != app.preview.tag_cget("current", "background")
        assert background != app.preview.tag_cget("match", "background")
        assert app.preview.cget("inactiveselectbackground")
        names = list(app.preview.tag_names())          # lowest priority first
        assert names.index("sel") > names.index("current")
        assert names.index("sel") > names.index("match")
    finally:
        app.destroy()


def test_code_editor_selection_is_visible_over_syntax_colours(tmp_path):
    app = _app(tmp_path)
    try:
        app.code_text.insert("1.0", "def f():\n    return 1\n")
        app._highlight_code()
        background = app.code_text.tag_cget("sel", "background")
        assert background
        assert app.code_text.cget("inactiveselectbackground")
        names = list(app.code_text.tag_names())      # lowest priority first
        assert names.index("sel") > names.index("tok_Keyword")
    finally:
        app.destroy()
