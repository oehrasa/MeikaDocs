"""Session-only per-block language overrides: set, clear, precedence, remap."""
import time
import tkinter as tk
from pathlib import Path

from meikadocs.engine import document as engine
from test_preview_ux import _docx_with_code


def _code_start(app):
    pos = next(k for k, row in enumerate(app.rows) if row[0] in app.code_flags)
    return app.rows[pos][0]


def _wait_for(app, predicate, timeout=4):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.update()
        if predicate():
            return True
        time.sleep(0.1)
    return predicate()


def test_block_language_default_keybind_registered(tmp_path):
    from meikadocs.text_utils import KEYBIND_DEFAULTS

    assert KEYBIND_DEFAULTS["block_language"] == "<Control-Shift-L>"
    app = _docx_with_code(tmp_path)
    try:
        assert app._keybinds["block_language"] == "<Control-Shift-L>"
    finally:
        app.destroy()


def _stub_popup(app):
    # tk_popup grabs the display (and blocks on Windows); stub it out so
    # tests can post-fill and invoke deterministically on every platform.
    menu = tk.Menu(app, tearoff=0)
    menu.tk_popup = lambda *a, **k: None
    app.caret_lang_menu = menu
    return menu


def test_keyboard_chord_menu_applies_language(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = _code_start(app)
        app.select_row(start)
        menu = _stub_popup(app)
        app._show_block_language_menu_at_caret()
        app.update()
        labels = []
        for i in range(menu.index("end")):
            try:
                labels.append(menu.entrycget(i, "label"))
            except Exception:
                labels.append("")  # separator entry
        assert "bash" in labels
        menu.invoke(labels.index("bash"))
        app.update()
        assert app._scan_code_blocks()[2][start] == "bash"
    finally:
        app.destroy()


def test_language_menu_dismissal_changes_nothing(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = _code_start(app)
        app.select_row(start)
        work = app._current_document_path()
        before = Path(work).read_bytes()
        assert not app._is_dirty()
        _stub_popup(app)
        app._show_block_language_menu_at_caret()
        app.update()
        app.caret_lang_menu.unpost()  # Esc / click-away semantics: no choice made
        app.update()
        assert Path(work).read_bytes() == before
        assert not app._is_dirty()
        assert app._scan_code_blocks()[2][start] == "python"
    finally:
        app.destroy()


def test_session_set_language_keeps_scroll_position(tmp_path):
    from test_block_language_persist import _open_md

    app, md = _open_md(tmp_path, "# T\n\n" + "\n\n".join(
        "Filler paragraph %d with enough text to scroll." % i for i in range(120))
        + "\n\n    x = 1\n")
    try:
        pos = next(k for k, row in enumerate(app.rows) if row[1] == "x = 1")
        app.select_row(app.rows[pos][0])
        app.preview.yview_moveto(0.6)
        app.update()
        top_line = int(app.preview.index("@0,0").split(".")[0])
        anchor = app.display_rows[top_line - 1]
        app._set_selected_block_language("bash")  # indented MD: session path
        app.update()
        top_line = int(app.preview.index("@0,0").split(".")[0])
        assert app.display_rows[top_line - 1] == anchor
    finally:
        app.destroy()


def test_session_override_changes_scan_language_and_label(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = _code_start(app)
        app.select_row(app.rows[2][0])  # second line of the block: resolution walks back
        app._set_selected_block_language("bash")
        app.update()
        _tokens, block_lang, block_language, _likely = app._scan_code_blocks()
        assert block_language[start] == "bash"
        assert block_lang[start] == "bash"
        # clearing returns to the guessed language
        app._set_selected_block_language(None)
        app.update()
        _tokens, _block_lang, block_language, _likely = app._scan_code_blocks()
        assert block_language[start] == "python"
        assert app._lang_overrides() == {}
    finally:
        app.destroy()


def test_override_ignored_when_first_line_no_longer_matches(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = _code_start(app)
        # session override (the persisted path intentionally survives text edits)
        app._set_block_language_override(start, "bash", "def a():")
        # external edit changes the block's first line; fingerprint must guard
        engine.rewrite_paragraphs(app._current_document_path(), {start: "def renamed():"}, backup=False)
        app.refresh()
        app.update()
        _tokens, _block_lang, block_language, _likely = app._scan_code_blocks()
        assert block_language[start] != "bash"
    finally:
        app.destroy()


def test_override_wins_over_edit_mode_reguess(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = _code_start(app)
        app.select_row(start)
        app._set_selected_block_language("javascript")
        app.set_preview_edit(True)
        app.update()
        assert app._edit_blocks[0]["language"] == "javascript"
        code_row = next(k for k, s in enumerate(app._edit_snapshot) if s["kind"] == "code")
        app.preview_edit_text.delete("%d.0" % (code_row + 1), "%d.end" % (code_row + 1))
        app.preview_edit_text.insert("%d.0" % (code_row + 1), "deploy() {")
        app.preview_edit_text.event_generate("<KeyRelease>", keysym="e")
        assert _wait_for(app, lambda: app._edit_blocks[0]["language"] == "javascript")
        app.set_preview_edit(False)
    finally:
        app.destroy()


def test_override_remapped_after_edit_commit_inserts_above(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = _code_start(app)
        app.select_row(start)
        app._set_selected_block_language("bash")
        app.set_preview_edit(True)
        app.update()
        app.preview_edit_text.insert("1.end", "\nInserted plain.")
        app.preview_edit_text.event_generate("<KeyRelease>", keysym="e")
        app.set_preview_edit(False)
        app.update()
        new_start = _code_start(app)
        assert new_start == start + 1
        _tokens, _block_lang, block_language, _likely = app._scan_code_blocks()
        assert block_language[new_start] == "bash"
    finally:
        app.destroy()


def test_override_cleared_on_document_switch(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        start = _code_start(app)
        app.select_row(start)
        app._set_selected_block_language("bash")
        # DOCX markers persist in the working copy, not the session dict;
        # reopening rebuilds the working copy from the untouched original.
        app._open_document(app.doc_var.get())
        app.update()
        assert app._lang_overrides() == {}
        assert app._scan_code_blocks()[2][start] == "python"
    finally:
        app.destroy()
