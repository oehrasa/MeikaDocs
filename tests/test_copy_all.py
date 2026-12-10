"""Select-all and copy-all in the code box."""
from test_gui_editor_undo import ready_app


def test_ctrl_a_selects_all_and_copy_all_copies_everything(tmp_path):
    app = ready_app(tmp_path)
    try:
        app.code_text.insert("1.0", "x = 1\ny = 2\n")
        assert app.code_text.bind("<Control-a>")
        app._select_all_code()
        assert app.code_text.get("sel.first", "sel.last") == "x = 1\ny = 2\n"
        assert app._copy_all_code() is True
        assert app.clipboard_get() == "x = 1\ny = 2\n"
    finally:
        app.destroy()


def test_copy_all_on_an_empty_box_is_a_no_op(tmp_path):
    app = ready_app(tmp_path)
    try:
        assert app._copy_all_code() is False
    finally:
        app.destroy()
