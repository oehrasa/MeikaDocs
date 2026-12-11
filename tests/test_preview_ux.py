"""Preview UX: fold anchoring, code/heading distinction, Enter toggling, search count."""
import insert_highlighted_code as engine
from test_engine import make_docx
from test_editor_advanced import ready_app


def _docx_with_code(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "ux.docx")
    engine.insert_code(doc, "def a():\n    return 1\n", 0, backup=False, language="python")
    app.doc_var.set(str(doc))
    app.refresh()
    app.update()
    return app


def test_fold_anchor_keeps_the_block_at_the_same_offset(tmp_path):
    app = ready_app(tmp_path)
    try:
        app.display_rows = [0, 1, 2, 3, 4, 5]
        app.preview.index = lambda spec: "2.0" if spec == "@0,0" else "4.0"
        calls = []
        app.preview.yview = lambda *args: calls.append(args)

        def rebuild():                      # expanding adds lines before the anchor
            app.display_rows = [0, 10, 11, 1, 2, 3, 4, 5]   # anchor 3 moves from line 4 to line 6
        app.rebuild_preview = rebuild
        app._rebuild_preview_keeping_view(anchor=3)   # line 4, top 2 -> offset 2; now line 6 -> top 4
        assert calls and calls[-1] == ("4.0",), calls
    finally:
        app.destroy()


def test_code_lines_have_a_band_and_headings_do_not(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        assert app.preview.tag_cget("codeband", "background")
        assert app.preview.tag_ranges("codeband")
        heading_line = next(line for line, idx in enumerate(app.display_rows, 1)
                            if (app.para_info.get(idx, {}).get("style") or "").startswith("Heading"))
        assert app.preview.tag_nextrange("codeband", "%d.0" % heading_line,
                                         "%d.end" % heading_line) == ()
    finally:
        app.destroy()


def test_enter_toggles_a_folded_block(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        assert app.folded_rows
        line = min(app.folded_rows)
        idx = app.folded_rows[line]
        app.preview.mark_set("insert", "%d.0" % line)
        assert app._on_preview_enter() == "break"
        app.update()
        assert idx in app.expanded_blocks
        assert idx in app.display_rows
    finally:
        app.destroy()


def test_search_shows_a_count_and_can_go_backwards(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.search_var.set("def")
        app.update()
        assert len(app.search_hits) >= 1
        app.find_next(1)
        first = app.hit_pos
        app.find_next(1)
        app.find_next(-1)
        assert app.hit_pos == first
        assert "of" in app.search_count_var.get(), app.search_count_var.get()
    finally:
        app.destroy()


def test_preview_menu_opens_a_block_in_the_editor(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        labels = [app.preview_menu.entrycget(i, "label")
                  for i in range(app.preview_menu.index("end") + 1)
                  if app.preview_menu.type(i) != "separator"]
        assert any("edit block" in label.lower() for label in labels), labels
    finally:
        app.destroy()
