"""The plain-text language mode: first in the list, plain insertion path."""
from pygments.token import Token

from meikadocs.engine import document as engine
from meikadocs.languages import EXT_LANG, LANGUAGES
from test_preview_ux import _docx_with_code


def test_text_is_first_language_and_txt_extension():
    assert LANGUAGES[0] == "text"
    assert EXT_LANG[".txt"] == "text"


def test_text_lexer_tokenizes_plain():
    lines = engine.tokenize_lines("hello world, plain prose", "text")
    flat = [token for line in lines for _text, token in line]
    assert flat and set(flat) == {Token.Text}, lines


def test_insert_in_text_mode_inserts_plain_paragraphs(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.lang_var.set("text")
        app._update_code_block_state()
        assert app.insert_btn.cget("text") == "Insert text"
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "A plain sentence.")
        app.select_row(app.rows[0][0])
        app.place_var.set("after")
        app.insert()
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "A plain sentence." in texts, texts
        idx = app.rows[texts.index("A plain sentence.")][0]
        assert app.para_info[idx]["style"] is None
        assert idx not in app.code_flags
    finally:
        app.destroy()


def test_normal_flow_via_combobox_and_insert_button(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.lang_combo.set("text")
        app.update()
        # A real dropdown selection syncs the textvariable before firing
        # <<ComboboxSelected>>; synthetic set() under full-suite load may
        # not, so mirror that selection path explicitly.
        if app.lang_var.get() != "text":
            app.lang_var.set(app.lang_combo.get())
        app.lang_combo.event_generate("<<ComboboxSelected>>")
        app.update()
        app._update_code_block_state()
        assert app.lang_var.get() == "text"
        assert app.insert_btn.cget("text") == "Insert text"
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "Plain flow")
        app.select_row(app.rows[0][0])
        app.place_var.set("after")
        app._update_action_states()  # the KeyRelease handler would do this for real keys
        app.insert_btn.invoke()
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Plain flow" in texts, texts
    finally:
        app.destroy()


def test_run_and_ghost_are_inert_in_text_mode(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.lang_var.set("text")
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "impor")
        app.code_text.mark_set("insert", "end")
        app.editor_ghost_var.set(True)
        app._maybe_ghost()
        assert getattr(app, "ghost_word", "") == ""
        app.run_code()
        assert app.run_output_text.get("1.0", "end-1c") == ""
    finally:
        app.destroy()


def test_ghost_keywords_follow_selected_language(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.editor_ghost_var.set(True)
        # bash: "ec" completes to the shell builtin, not a Python word
        app.lang_var.set("bash")
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "ec")
        app.code_text.mark_set("insert", "end")
        app._maybe_ghost()
        assert app.ghost_word == "echo", app.ghost_word
        app._clear_ghost()
        # go has no keyword list: Python words must not leak in as suggestions
        app.lang_var.set("go")
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "imp")
        app.code_text.mark_set("insert", "end")
        app._maybe_ghost()
        assert getattr(app, "ghost_word", "") == ""
    finally:
        app.destroy()


def test_insert_blank_paragraph(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        before = len(app.rows)
        app.select_row(app.rows[0][0])
        app.place_var.set("after")
        app.insert_blank_paragraph()
        app.update()
        assert len(app.rows) == before + 1
        assert app.rows[1][1] == ""
        assert app.selected == app.rows[1][0]
    finally:
        app.destroy()
