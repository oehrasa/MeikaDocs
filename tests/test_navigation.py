"""Preview navigation: heading/code-block jumps and per-document view memory."""
from helpers import _key
from meikadocs.settings import load_settings
from test_preview_ux import _docx_with_code
from test_editor_advanced import ready_app


def _headings(app):
    return [idx for idx, _t, _i in app.rows
            if (app.para_info.get(idx, {}).get("style") or "").startswith("Heading")]


def test_ctrl_arrows_jump_between_headings(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        headings = _headings(app)
        assert len(headings) >= 2, app.para_info
        app.select_row(headings[0])
        app.preview.focus_force()
        _key(app.preview, "<Control-Down>")
        assert app.selected == headings[1]
        _key(app.preview, "<Control-Up>")
        assert app.selected == headings[0]
        # at the first heading, jumping up stays put (no wrap)
        _key(app.preview, "<Control-Up>")
        assert app.selected == headings[0]
    finally:
        app.destroy()


def test_jump_shortcut_survives_the_key_release(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        headings = _headings(app)
        assert len(headings) >= 2
        app.select_row(headings[0])
        line0 = app.display_rows.index(headings[0]) + 1
        app.preview.mark_set("insert", "%d.0" % line0)
        app.preview.focus_force()
        _key(app.preview, "<Control-Down>")
        app.preview.event_generate("<KeyRelease>", keysym="Down")
        app.update()
        assert app.selected == headings[1]
    finally:
        app.destroy()


def test_ctrl_shift_arrows_jump_between_code_blocks(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        starts = [idx for idx, _t, _i in app.rows
                  if idx in app.code_flags
                  and (app.rows.index((idx, _t, _i)) == 0
                       or app.rows[app.rows.index((idx, _t, _i)) - 1][0] not in app.code_flags)]
        assert starts, app.code_flags
        app.select_row(app.rows[0][0])
        app.preview.focus_force()
        _key(app.preview, "<Control-Shift-Down>")
        assert app.selected in app.code_flags
        first = app.selected
        _key(app.preview, "<Control-Shift-Down>")
        app.update()
        if len(starts) > 1:
            assert app.selected in app.code_flags and app.selected != first
    finally:
        app.destroy()


def test_view_memory_restores_selection_and_expanded_blocks(tmp_path):
    from helpers import engine

    app = _docx_with_code(tmp_path)
    doc_path = app.doc_var.get()
    try:
        # make the document tall enough to scroll
        engine.insert_code(doc_path, "\n".join("x_%d = %d" % (i, i) for i in range(200)),
                           len(app.rows) - 1, backup=False, language="python")
        app._open_document(doc_path)  # reopen so the working copy picks up the external edit
        app.update()
        headings = _headings(app)
        assert headings
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        assert app.folded_rows
        big_start = next(idx for idx, text, _i in app.rows if text.startswith("x_0"))
        folded_idx = next(v for v in app.folded_rows.values() if v != big_start)
        app.expanded_blocks.add(folded_idx)
        app.expanded_blocks.add(big_start)
        app.rebuild_preview()
        app.update()
        app.select_row(headings[-1])
        app.preview.yview_moveto(0.5)
        app.update()
        app.save_settings()
        saved = load_settings()
        assert doc_path in saved.get("document_views", {}), saved.keys()
    finally:
        app.destroy()
    second = ready_app(tmp_path)
    try:
        second.doc_var.set(doc_path)
        second.refresh()
        second.update()
        assert second.selected == headings[-1]
        assert folded_idx in second.expanded_blocks
        assert second.preview.yview()[0] > 0.3
    finally:
        second.destroy()


def test_view_memory_is_capped(tmp_path):
    app = ready_app(tmp_path)
    try:
        for i in range(12):
            fake = tmp_path / ("doc%d.docx" % i)
            fake.write_bytes(b"")
            app.doc_var.set(str(fake))
            app.rows = [(0, "text", False)]
            app.para_info = {0: {}}
            app.selected = 0
            app.expanded_blocks = set()
            app._capture_document_view()
        app.save_settings()
        views = load_settings().get("document_views", {})
        assert len(views) <= 10, views.keys()
    finally:
        app.destroy()
