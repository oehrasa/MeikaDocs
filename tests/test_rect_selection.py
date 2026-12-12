"""Alt+drag rectangular selection: copy, cut, delete and typing replace."""
from test_gui_editor_undo import ready_app


def _app(tmp_path, text="abcd\nefgh\nijkl\n"):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", text)
    return app


def test_rectangle_copy_and_replace(tmp_path):
    app = _app(tmp_path)
    try:
        app._rect_start_at(1, 1)
        app._rect_drag_to(3, 3)
        assert app.code_text.tag_ranges("rectsel")
        assert app._rect_copy() == "bcd\nfgh\njkl"
        assert app.clipboard_get() == "bcd\nfgh\njkl"
        app._rect_start_at(1, 1)
        app._rect_drag_to(3, 3)
        app._rect_replace("X")
        assert app.code_text.get("1.0", "end-1c") == "aX\neX\niX\n"
        assert not app.code_text.tag_ranges("rectsel")
    finally:
        app.destroy()


def test_rectangle_delete_and_cut(tmp_path):
    app = _app(tmp_path)
    try:
        app._rect_start_at(2, 0)
        app._rect_drag_to(3, 2)
        app._rect_delete()
        assert app.code_text.get("1.0", "end-1c") == "abcd\nh\nl\n"
        app._rect_start_at(1, 0)
        app._rect_drag_to(1, 2)
        assert app._rect_cut() == "abc"
        assert app.code_text.get("1.0", "end-1c") == "d\nh\nl\n"
    finally:
        app.destroy()


def test_a_rectangle_never_runs_past_a_short_line(tmp_path):
    app = _app(tmp_path, "abcdef\nx\nabcdef\n")
    try:
        app._rect_start_at(1, 2)
        app._rect_drag_to(3, 4)
        assert app._rect_copy() == "cde\n\ncde"
    finally:
        app.destroy()
