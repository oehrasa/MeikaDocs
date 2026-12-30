"""Edit-mode toggle on the preview: DOCX/MD commit, PDF refusal, draft undo."""
import pytest

from meikadocs.engine import document as engine
from meikadocs.engine import markdown as md_code
from test_preview_ux import _docx_with_code
from test_editor_advanced import ready_app
from test_engine import make_docx

docx = pytest.importorskip("docx")


def _plain_doc(tmp_path):
    path = tmp_path / "plain.docx"
    d = docx.Document()
    d.add_heading("Title one", level=1)
    d.add_paragraph("Alpha beta.")
    d.add_paragraph("Gamma.")
    d.save(str(path))
    return path


def test_editing_a_non_python_block_sets_the_language(tmp_path):
    """Replacing a pseudocode block must not be checked as Python just because the
    dropdown still says python (reported as a false syntax warning)."""
    app = ready_app(tmp_path)
    try:
        doc = make_docx(tmp_path / "pseudo.docx")
        engine.insert_code(doc, "function buat_objek(form):\n    return form\n", 0,
                           backup=False, language="text")
        app.doc_var.set(str(doc))
        app.refresh()
        app.update()
        app.selected = next(i for i, t, _im in app.rows if "buat_objek" in t)
        app.edit_code_block()
        app.update()
        assert app.lang_var.get() != "python", app.lang_var.get()
        assert "error" not in app.syntax_var.get().lower(), app.syntax_var.get()
    finally:
        app.destroy()


def test_rewrite_paragraphs_batch(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.rewrite_paragraphs(str(doc), {1: "Alpha changed.", 2: ""}, backup=False)
    rows, para_info, _flags = engine.read_document(str(doc))
    texts = [t for _i, t, _im in rows]
    assert texts[1] == "Alpha changed." and texts[2] == "", texts
    assert para_info[0]["style"] is not None  # untouched heading keeps style


def test_markdown_items_carry_line_spans():
    items = md_code.parse_markdown("# Head\n\nPara one\ncontinued.\n\n```python\nx = 1\n```\n")
    text_items = [i for i in items if i["kind"] == "text"]
    heading = [i for i in items if i["kind"] == "heading"][0]
    assert (heading["line_start"], heading["line_end"]) == (1, 1), items
    assert text_items[0]["line_start"] == 3 and text_items[0]["line_end"] == 4, items
    code = [i for i in items if i["kind"] == "code"][0]
    assert code["line_start"] == 7 and code["line_end"] == 7, code


def test_gui_edit_mode_roundtrip_docx(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        target = next(i for i, t, _im in app.rows if t == "Hello world")
        app.set_preview_edit(True)
        app.update()
        # v3: separate gutter + editor widgets replace the normal preview
        assert app.preview_edit_text.winfo_manager() == "pack"
        assert app.preview.winfo_manager() == ""
        assert "0" in app.preview_gutter.get("1.0", "end-1c")
        row = next(k for k, snap in enumerate(app._edit_snapshot) if snap["index"] == target)
        app.preview_edit_text.delete("%d.0" % (row + 1), "%d.end" % (row + 1))
        app.preview_edit_text.insert("%d.0" % (row + 1), "Hello edited world")
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Hello edited world" in texts, texts
        assert app.preview_edit_var.get() is False
        assert app.preview.winfo_manager() == "pack"
    finally:
        app.destroy()


def test_gui_edit_mode_insert_line_applies(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        app.preview_edit_text.insert("1.0", "extra line\n")
        app.set_preview_edit(False)
        app.update()
        assert app.preview_edit_var.get() is False
        texts = [t for _i, t, _im in app.rows]
        assert texts[0] == "extra line", texts
        assert "Hello world" in texts
    finally:
        app.destroy()


def test_gui_edit_mode_delete_blank_line(tmp_path):
    from meikadocs.engine import document as engine

    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        engine.insert_text(doc, "", 0, backup=False, position="after")
        app._open_document(doc)  # reopen so the working copy picks up the external edit
        app.update()
        blank_idx = next(i for i, t, _im in app.rows if t == "")
        app.set_preview_edit(True)
        app.update()
        row = next(k for k, s in enumerate(app._edit_snapshot) if s["index"] == blank_idx)
        app.preview_edit_text.delete("%d.0" % (row + 1), "%d.0+1l" % (row + 1))
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "" not in texts, texts
    finally:
        app.destroy()


def test_gui_edit_mode_draft_undo(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        app.preview.mark_set("insert", "1.0")
        app.preview.insert("insert", "X")
        app.preview.event_generate("<<Undo>>")
        app.update()
        assert not app.preview.get("1.0", "end-1c").startswith("X")
    finally:
        app.set_preview_edit(False)
        app.destroy()


def test_gui_edit_mode_markdown_commit(tmp_path):
    from test_editor_advanced import ready_app

    md = tmp_path / "note.md"
    md.write_text("# Title\n\n<!-- keep me -->\n\nOriginal paragraph.\n", encoding="utf-8")
    app = ready_app(tmp_path)
    try:
        assert app.open_pdf_source(str(md))
        app.update()
        app.set_preview_edit(True)
        app.update()
        lines = app.preview_edit_text.get("1.0", "end-1c").split("\n")
        para_row = next(k for k, ln in enumerate(lines) if "Original paragraph" in ln)
        app.preview_edit_text.delete("%d.0" % (para_row + 1), "%d.end" % (para_row + 1))
        app.preview_edit_text.insert("%d.0" % (para_row + 1), "Edited paragraph.")
        app.set_preview_edit(False)
        app.update()
        assert "Edited paragraph." not in md.read_text(encoding="utf-8")  # working copy only
        app.save()
        app.update()
        saved = md.read_text(encoding="utf-8")
        assert "Edited paragraph." in saved and "<!-- keep me -->" in saved, saved
        assert "Original paragraph." not in saved
    finally:
        app.destroy()


def test_markdown_span_ends_at_last_contributing_line():
    items = md_code.parse_markdown("First <!--\nhidden\n--> second\nthird\n")
    text_items = [i for i in items if i["kind"] == "text"]
    assert text_items and text_items[0]["line_end"] == 4, items


def test_failed_commit_keeps_draft_and_restores_document(tmp_path, monkeypatch):
    from meikadocs.engine import document as _engine

    app = _docx_with_code(tmp_path)
    try:
        original = app.rows[0][1]
        app.set_preview_edit(True)
        app.update()
        app.preview_edit_text.delete("1.0", "1.end")
        app.preview_edit_text.insert("1.0", "Hello edited world")
        code_row = next(k for k, s in enumerate(app._edit_snapshot) if s["kind"] == "code")
        app.preview_edit_text.delete("%d.0" % (code_row + 1), "%d.end" % (code_row + 1))
        app.preview_edit_text.insert("%d.0" % (code_row + 1), "def changed():")

        def boom(*a, **kw):
            raise RuntimeError("simulated write failure")

        monkeypatch.setattr(_engine, "apply_preview_edits", boom)
        app.set_preview_edit(False)
        app.update()
        # draft retained, still editing
        assert app.preview_edit_var.get() is True
        assert "Hello edited world" in app.preview_edit_text.get("1.0", "end-1c")
        # disk unchanged (plain rewrite was rolled back)
        rows, _info, _flags = _engine.read_document(app.doc_var.get())
        assert rows[0][1] == original, rows[:2]
        monkeypatch.undo()
        app.set_preview_edit(False)
        app.update()
        assert app.preview_edit_var.get() is False
        texts = [t for _i, t, _im in app.rows]
        assert "Hello edited world" in texts, texts
    finally:
        app.destroy()


def test_edit_mode_allows_real_typing(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        row = next(k for k, s in enumerate(app._edit_snapshot) if s["text"] == "Hello world")
        app.preview_edit_text.mark_set("insert", "%d.end" % (row + 1))
        app.preview_edit_text.focus_force()
        _key(app.preview_edit_text, "<KeyPress>", keysym="x")
        assert "Hello worldx" in app.preview_edit_text.get("%d.0" % (row + 1), "%d.end" % (row + 1))
        _key(app.preview_edit_text, "<BackSpace>")
        assert "Hello worldx" not in app.preview_edit_text.get("%d.0" % (row + 1), "%d.end" % (row + 1))
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Hello world" in texts
    finally:
        app.destroy()


def test_typing_blocked_when_edit_mode_off(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        before = app.preview.get("1.0", "end-1c")
        app.preview.mark_set("insert", "1.0")
        app.preview.focus_force()
        _key(app.preview, "<KeyPress>", keysym="x")
        assert app.preview.get("1.0", "end-1c") == before
    finally:
        app.destroy()


def test_edit_mode_paste_and_draft_ctrl_z(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        row = next(k for k, s in enumerate(app._edit_snapshot) if s["text"] == "Hello world")
        app.preview_edit_text.mark_set("insert", "%d.end" % (row + 1))
        app.clipboard_clear()
        app.clipboard_append(" pasted")
        app.preview_edit_text.focus_force()
        app.preview_edit_text.event_generate("<<Paste>>")
        app.update()
        line = app.preview_edit_text.get("%d.0" % (row + 1), "%d.end" % (row + 1))
        assert "pasted" in line, line
        _key(app.preview_edit_text, "<Control-z>")
        app.update()
        line = app.preview_edit_text.get("%d.0" % (row + 1), "%d.end" % (row + 1))
        assert "pasted" not in line, line
        app.set_preview_edit(False)
    finally:
        app.destroy()


def test_edit_mode_enter_creates_paragraph(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        row = next(k for k, s in enumerate(app._edit_snapshot) if s["text"] == "Hello world")
        app.preview_edit_text.mark_set("insert", "%d.end" % (row + 1))
        app.preview_edit_text.focus_force()
        _key(app.preview_edit_text, "<KeyPress-Return>")
        app.update()
        assert app.preview_edit_text.get("%d.0" % (row + 1), "%d.end" % (row + 1)) == "Hello world"
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Hello world" in texts and "" in texts, texts
    finally:
        app.destroy()


def test_draft_ctrl_z_does_not_consume_document_history(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        app.history.append(("dummy-snapshot", "previous edit"))
        app.set_preview_edit(True)
        app.update()
        app.preview_edit_text.mark_set("insert", "1.0")
        app.preview_edit_text.focus_force()
        _key(app.preview_edit_text, "<KeyPress>", keysym="z")
        _key(app.preview_edit_text, "<Control-z>")
        app.update()
        assert app.history == [("dummy-snapshot", "previous edit")]
        assert not app.preview_edit_text.get("1.0", "end-1c").startswith("z")
        app.set_preview_edit(False)
    finally:
        app.destroy()


def test_keybind_helpers_pure():
    from meikadocs.text_utils import _chord_display, _chord_sequence

    assert _chord_sequence(0x4 | 0x1, "E") == "<Control-Shift-E>"
    assert _chord_sequence(0x4, "e") == "<Control-e>"
    assert _chord_sequence(0x20000, "F5") == "<Alt-F5>"
    assert _chord_display("<Control-Shift-E>") == "Ctrl+Shift+E"
    assert _chord_display("") == ""


def test_custom_keybind_toggles_edit_mode(tmp_path):
    from helpers import _key
    from meikadocs.settings import load_settings

    app = _docx_with_code(tmp_path)
    try:
        assert app._set_keybind("edit_mode", "<Control-Shift-E>") is True
        assert app._set_keybind("edit_mode", "<Control-s>") is False  # reserved
        _key(app.preview, "<Control-Shift-E>")
        app.update()
        assert app.preview_edit_var.get() is True
        app._set_keybind("edit_mode", "<Control-Shift-E>")
        _key(app.preview, "<Control-Shift-E>")
        app.update()
        assert app.preview_edit_var.get() is False
        app.save_settings()
        assert load_settings()["keybinds"]["edit_mode"] == "<Control-Shift-E>"
    finally:
        app.destroy()


def test_edit_mode_gutter_is_separate_and_survives_editing(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        gutter_before = app.preview_gutter.get("1.0", "end-1c")
        assert str(app.preview.cget("state")) == "normal"
        app.preview_edit_text.mark_set("insert", "1.0")
        app.preview_edit_text.focus_force()
        for _ in range(3):
            _key(app.preview_edit_text, "<BackSpace>")
        app.update()
        # backspace at the very first character cannot reach into the gutter
        assert app.preview_gutter.get("1.0", "end-1c") == gutter_before
        app.preview_edit_text.insert("1.0", "X")
        app.update()
        assert app.preview_gutter.get("1.0", "end-1c") == gutter_before
        app.set_preview_edit(False)
    finally:
        app.destroy()


def test_edit_mode_blank_line_is_plain_empty(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        row = next(k for k, s in enumerate(app._edit_snapshot) if s["text"] == "Hello world")
        app.preview_edit_text.mark_set("insert", "%d.0" % (row + 1))
        app.preview_edit_text.tag_add("sel", "%d.0" % (row + 1), "%d.end" % (row + 1))
        app.preview_edit_text.focus_force()
        _key(app.preview_edit_text, "<BackSpace>")
        app.update()
        assert app.preview_edit_text.get("%d.0" % (row + 1), "%d.end" % (row + 1)) == ""
        assert app.preview_gutter.get("%d.0" % (row + 1), "%d.end" % (row + 1)).strip() != ""
        _key(app.preview_edit_text, "<KeyPress>", keysym="x")
        app.update()
        assert app.preview_edit_text.get("%d.0" % (row + 1), "%d.end" % (row + 1)) == "x"
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "x" in texts, texts
    finally:
        app.destroy()


def test_edit_mode_delete_whole_line_including_gutter(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        app.preview_edit_text.mark_set("insert", "1.0")
        app.preview_edit_text.focus_force()
        _key(app.preview_edit_text, "<Shift-Down>")
        _key(app.preview_edit_text, "<Delete>")
        app.update()
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Hello world" not in texts, texts
        assert texts[0] == "def a():", texts
    finally:
        app.destroy()


def test_edit_mode_syntax_highlighting_and_rehighlight(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        code_row = next(k for k, s in enumerate(app._edit_snapshot) if s["kind"] == "code")
        token_tags = [t for t in app.preview_edit_text.tag_names() if t.startswith("ptok_")]
        assert token_tags, app.preview_edit_text.tag_names()
        assert any(app.preview_edit_text.tag_ranges(t) for t in token_tags)
        # edit the return line: keyword highlighting follows after debounce
        app.preview_edit_text.delete("%d.0" % (code_row + 2), "%d.end" % (code_row + 2))
        app.preview_edit_text.insert("%d.0" % (code_row + 2), "    return True")
        app.preview_edit_text.event_generate("<KeyRelease>", keysym="e")  # schedules re-highlight
        import time

        deadline = time.time() + 4
        highlighted = False
        while time.time() < deadline and not highlighted:
            app.update()
            time.sleep(0.1)
            keyword_tag = "ptok_Keyword"
            ranges = app.preview_edit_text.tag_ranges(keyword_tag) \
                if keyword_tag in app.preview_edit_text.tag_names() else ()
            highlighted = any(str(r).startswith("%d." % (code_row + 2)) for r in ranges)
        assert highlighted
        app.set_preview_edit(False)
    finally:
        app.destroy()


def _wait_for(app, predicate, timeout=4):
    import time

    deadline = time.time() + timeout
    while time.time() < deadline:
        app.update()
        if predicate():
            return True
        time.sleep(0.1)
    return predicate()


def _line_has_token_tags(app, display_line):
    for tag in app.preview_edit_text.tag_names():
        if tag.startswith("ptok_"):
            if any(str(r).startswith("%d." % display_line)
                   for r in app.preview_edit_text.tag_ranges(tag)):
                return True
    return False


BASH_LINES = ["deploy() {", "  local env=$1", '  rsync -av dist/ "$env:/srv/app"', "}"]


def test_edit_mode_bash_block_language_follows_rewrite(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        # the insert was auto-marked "python" (persisted): clearing it is
        # what allows draft re-detection to follow the rewrite below
        start = next(i for i, _t, _im in app.rows if i in app.code_flags)
        app.select_row(start)
        app._set_selected_block_language(None)
        app.update()
        app.set_preview_edit(True)
        app.update()
        code_row = next(k for k, s in enumerate(app._edit_snapshot) if s["kind"] == "code")
        assert app._edit_blocks[0]["language"] == "python"
        # rewrite the python block into bash: re-highlight must re-guess
        for off in range(2):
            app.preview_edit_text.delete("%d.0" % (code_row + 1 + off),
                                         "%d.end" % (code_row + 1 + off))
            app.preview_edit_text.insert("%d.0" % (code_row + 1 + off), BASH_LINES[off])
        app.preview_edit_text.event_generate("<KeyRelease>", keysym="e")
        assert _wait_for(app, lambda: app._edit_blocks[0]["language"] == "bash")
        assert _line_has_token_tags(app, code_row + 2)  # the "local env=$1" line
        app.set_preview_edit(False)
    finally:
        app.destroy()


def test_edit_mode_new_pasted_bash_block_is_highlighted(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        # paste a bash block as new lines after the first plain paragraph
        app.preview_edit_text.insert("1.end", "\n" + "\n".join(BASH_LINES[:3]))
        app.preview_edit_text.event_generate("<KeyRelease>", keysym="e")
        # "local env=$1" is now display line 3
        assert _wait_for(app, lambda: _line_has_token_tags(app, 3))
        app.set_preview_edit(False)
    finally:
        app.destroy()


def test_edit_toggle_preserves_scroll_position(tmp_path):
    from helpers import engine

    app = _docx_with_code(tmp_path)
    try:
        engine.insert_text(app.doc_var.get(),
                           "\n".join("Filler line %d" % i for i in range(200)),
                           len(app.rows) - 1, backup=False)
        app._open_document(app.doc_var.get())
        app.update()
        app.preview.yview_moveto(0.5)
        app.update()
        before = app.preview.yview()[0]
        app.set_preview_edit(True)
        app.update()
        during = app.preview_edit_text.yview()[0]
        assert abs(during - before) < 0.08, (before, during)
        app.set_preview_edit(False)
        app.update()
        after = app.preview.yview()[0]
        assert abs(after - before) < 0.08, (before, after)
    finally:
        app.destroy()


def _top_body_index(widget, app):
    line = int(widget.index("@0,0").split(".")[0])
    return app.display_rows[line - 1]


def _deep_doc_app(tmp_path):
    from helpers import engine as _engine

    app = _docx_with_code(tmp_path)
    _engine.insert_text(app.doc_var.get(),
                        "\n".join("Filler line %d" % i for i in range(200)),
                        len(app.rows) - 1, backup=False)
    app._open_document(app.doc_var.get())
    app.update()
    return app


def test_edit_commit_from_deep_scroll_keeps_viewport_anchor(tmp_path):
    app = _deep_doc_app(tmp_path)
    try:
        app.select_row(0)  # stale selection near the top, as after opening
        app.preview.yview_moveto(0.6)
        app.update()
        anchor = _top_body_index(app.preview, app)
        assert anchor > 50, anchor
        app.set_preview_edit(True)
        app.update()
        assert _top_body_index(app.preview_edit_text, app) == anchor
        code_pos = next(k for k, s in enumerate(app._edit_snapshot) if s["text"] == "    return 1")
        app.preview_edit_text.delete("%d.0" % (code_pos + 1), "%d.end" % (code_pos + 1))
        app.preview_edit_text.insert("%d.0" % (code_pos + 1), "    return 2")
        app.set_preview_edit(False)  # code-only commit: must not snap to paragraph 0
        app.update()
        assert _top_body_index(app.preview, app) == anchor
    finally:
        app.destroy()


def test_edit_discard_from_deep_scroll_keeps_viewport_anchor(tmp_path, monkeypatch):
    app = _deep_doc_app(tmp_path)
    try:
        app.select_row(0)
        app.preview.yview_moveto(0.6)
        app.update()
        anchor = _top_body_index(app.preview, app)
        app.set_preview_edit(True)
        app.update()
        app.preview_edit_text.insert("insert", "junk")
        monkeypatch.setattr("tkinter.messagebox.askyesno", lambda *a, **k: True)
        app.preview_edit_text.event_generate("<KeyPress-Escape>")
        app.update()
        assert app.preview_edit_var.get() is False
        assert _top_body_index(app.preview, app) == anchor
    finally:
        app.destroy()


def test_gutter_click_places_caret_and_escape_discards(tmp_path, monkeypatch):
    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        box = app.preview_gutter.bbox("3.0")
        assert box, "gutter line 3 has no bbox"
        app.preview_gutter.event_generate("<Button-1>", x=box[0] + 5, y=box[1] + 2)
        app.preview_gutter.event_generate("<ButtonRelease-1>", x=box[0] + 5, y=box[1] + 2)
        app.update()
        assert app.preview_edit_text.index("insert").startswith("3.")
        # dirty draft + Escape -> confirm discard -> back to normal view, doc untouched
        app.preview_edit_text.insert("insert", "X")
        app.update()
        monkeypatch.setattr("tkinter.messagebox.askyesno", lambda *a, **k: True)
        app.preview_edit_text.event_generate("<KeyPress-Escape>")
        app.update()
        assert app.preview_edit_var.get() is False
        assert app.preview.winfo_manager() == "pack"
        texts = [t for _i, t, _im in app.rows]
        assert all("X" not in t or "Hello" not in t for t in texts)
    finally:
        app.destroy()


def test_ctrl_s_in_edit_mode_commits_and_saves(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        doc = app.doc_var.get()
        app.set_preview_edit(True)
        app.update()
        app.preview_edit_text.mark_set("insert", "1.end")
        app.preview_edit_text.focus_force()
        _key(app.preview_edit_text, "<KeyPress>", keysym="x")
        _key(app.preview_edit_text, "<Control-s>")
        app.update()
        assert app.preview_edit_var.get() is False
        from meikadocs.engine import document as engine

        rows, _info, _flags = engine.read_document(doc)
        assert any(t == "Hello worldx" for _i, t, _im in rows), rows[:2]
    finally:
        app.destroy()


SOFT_LINES = ["def hitung(x):", "    return x + 1", "print(hitung(2))"]
SOFT_PROSE = "Penjelasan berikut menunjukkan contoh perhitungan sederhana."


def _softbreak_app(tmp_path):
    """A foreign listing typed as ONE paragraph with soft breaks (Shift+Enter)."""
    from docx.oxml import OxmlElement

    from test_editor_advanced import ready_app

    doc = docx.Document()
    doc.add_heading("Chapter", 1)
    doc.add_paragraph(SOFT_PROSE)
    para = doc.add_paragraph()
    run = para.add_run(SOFT_LINES[0])
    for line in SOFT_LINES[1:]:
        run.add_break()
        run.add_text(line)
    run.font.name = "Courier New"
    run.font.size = docx.shared.Pt(10)
    shd = OxmlElement("w:shd")
    shd.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill", "F7F7F7")
    para._p.get_or_add_pPr().append(shd)
    doc.add_paragraph(SOFT_PROSE)
    path = tmp_path / "soft.docx"
    doc.save(str(path))
    app = ready_app(tmp_path)
    app.doc_var.set(str(path))
    app.refresh()
    app.update()
    idx = next(i for i, t, _im in app.rows if "def hitung" in t)
    assert idx in app.code_flags, app.rows
    assert app.para_info[idx]["lines_text"].split("\n") == SOFT_LINES
    return app, path, idx


def test_softbreak_paragraph_renders_one_display_line_per_soft_line(tmp_path):
    app, _path, idx = _softbreak_app(tmp_path)
    try:
        assert app.display_rows.count(idx) == len(SOFT_LINES), app.display_rows
        body = app.preview.get("1.0", "end-1c")
        for line in SOFT_LINES:
            assert line.strip() in body, body
        tokens, _lang, _language, _likely = app._scan_code_blocks()
        assert len(tokens[idx]) == len(SOFT_LINES), tokens
        plain = [ln.strip() for ln in body.splitlines()
                 if ln.strip() and ln.strip() not in SOFT_PROSE]
        assert not any("return x + 1print" in ln for ln in plain), plain
    finally:
        app.destroy()


def test_softbreak_block_folds_by_display_lines(tmp_path):
    app, _path, idx = _softbreak_app(tmp_path)
    try:
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        assert idx in app.folded_rows.values(), app.folded_rows
        assert "%d lines" % len(SOFT_LINES) in app.preview.get("1.0", "end-1c")
        app.preview.mark_set("insert", "%d.0" % min(app.folded_rows))
        app._on_preview_enter()
        app.update()
        assert idx in app.expanded_blocks and app.display_rows.count(idx) == len(SOFT_LINES)
        app.preview.mark_set("insert", "%d.0" % (app.display_rows.index(idx) + 1))
        app._on_preview_enter()
        app.update()
        assert idx in app.folded_rows.values(), app.folded_rows
    finally:
        app.destroy()


def test_softbreak_edit_snapshot_sublines_and_noop_commit(tmp_path):
    import hashlib

    app, path, idx = _softbreak_app(tmp_path)
    try:
        before = hashlib.sha256(open(path, "rb").read()).hexdigest()
        work_before = hashlib.sha256(
            open(app._current_document_path(), "rb").read()).hexdigest()
        app.set_preview_edit(True)
        app.update()
        entries = [s["text"] for s in app._edit_snapshot if s["index"] == idx]
        assert entries == SOFT_LINES, entries
        app.set_preview_edit(False)
        app.update()
        assert hashlib.sha256(open(path, "rb").read()).hexdigest() == before
        assert hashlib.sha256(
            open(app._current_document_path(), "rb").read()).hexdigest() == work_before
    finally:
        app.destroy()


def test_softbreak_edit_one_line_commit_expands_paragraphs(tmp_path):
    app, _path, idx = _softbreak_app(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        row = next(k for k, s in enumerate(app._edit_snapshot) if s["index"] == idx)
        app.preview_edit_text.delete("%d.0" % (row + 2), "%d.end" % (row + 2))
        app.preview_edit_text.insert("%d.0" % (row + 2), "    return x + 41")
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert SOFT_LINES[0] in texts and "    return x + 41" in texts, texts
        assert SOFT_LINES[2] in texts, texts
        assert "def hitung(x):    return x + 41print(hitung(2))" not in texts, texts
    finally:
        app.destroy()


def test_softbreak_search_and_copy_use_subline_text(tmp_path):
    app, _path, idx = _softbreak_app(tmp_path)
    try:
        app.search_var.set("return x + 1")
        app.update()
        assert app.search_hits == [idx], app.search_hits
        app.select_row(idx)
        assert app._copy_selected_block()
        assert app.clipboard_get() == "\n".join(SOFT_LINES), repr(app.clipboard_get())
    finally:
        app.destroy()


def test_top_anchor_is_occurrence_aware_for_softbreak_blocks(tmp_path):
    from test_editor_advanced import ready_app

    app = ready_app(tmp_path)
    try:
        rows_values = [5, 5, 5, 6]

        class FakeWidget:
            def index(self, spec):
                return "3.0"

            def bbox(self, spec):
                return (0, 7, 0, 20)

        anchor = app._capture_top_anchor(FakeWidget(), rows_values)
        calls = []
        app._scroll_line_to_y = lambda widget, line_no, y_px: calls.append((line_no, y_px))
        assert app._restore_top_anchor(FakeWidget(), anchor, rows_values)
        assert calls == [(3, 7)], calls
        calls.clear()
        assert app._restore_top_anchor(FakeWidget(), anchor, [5, 6])  # folded: sole line
        assert calls == [(1, 7)], calls
    finally:
        app.destroy()


def test_gui_edit_mode_refuses_pdf_source(tmp_path):
    fitz = pytest.importorskip("fitz")
    from test_editor_advanced import ready_app

    pdf = tmp_path / "doc.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Hello from PDF")
    doc.save(str(pdf))
    doc.close()
    app = ready_app(tmp_path)
    try:
        assert app.open_pdf_source(str(pdf))
        app.update()
        app.set_preview_edit(True)
        app.update()
        assert app.preview_edit_var.get() is False
    finally:
        app.destroy()
