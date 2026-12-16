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


def _rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _contrast(a, b):
    def lum(c):
        parts = []
        for v in c:
            v /= 255.0
            parts.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    la, lb = sorted((lum(_rgb(a)), lum(_rgb(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _headings_app(tmp_path):
    import docx as _docx

    doc = _docx.Document()
    doc.add_heading("Top level", level=1)
    doc.add_heading("Middle level", level=2)
    doc.add_heading("Low level", level=3)
    doc.add_paragraph("Body text.")
    path = tmp_path / "heads.docx"
    doc.save(str(path))
    app = ready_app(tmp_path)
    app.doc_var.set(str(path))
    app.refresh()
    app.update()
    return app


def _font_size(spec):
    import re

    numbers = [int(n) for n in re.findall(r"\d+", str(spec))]
    return numbers[-1] if numbers else 0


def _heading_line_size(widget, app, text):
    line = next(k for k, idx in enumerate(app.display_rows, 1)
                if app.para_info.get(idx, {}).get("text") == text)
    tags = []
    for col in range(0, 10):  # skip the gutter prefix characters
        tags = [t for t in widget.tag_names("%d.%d" % (line, col)) if t.startswith("h_")]
        if tags:
            break
    assert tags, (text, widget.tag_names("%d.3" % line))
    return _font_size(widget.tag_cget(tags[0], "font"))


def test_heading_font_sizes_decrease_by_level(tmp_path):
    app = _headings_app(tmp_path)
    try:
        s1 = _heading_line_size(app.preview, app, "Top level")
        s2 = _heading_line_size(app.preview, app, "Middle level")
        s3 = _heading_line_size(app.preview, app, "Low level")
        assert s1 > s2 > s3, (s1, s2, s3)
    finally:
        app.destroy()


def test_heading_levels_distinguished_in_edit_mode(tmp_path):
    app = _headings_app(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        s1 = _heading_line_size(app.preview_edit_text, app, "Top level")
        s3 = _heading_line_size(app.preview_edit_text, app, "Low level")
        assert s1 > s3, (s1, s3)
        app.set_preview_edit(False)
    finally:
        app.destroy()


def test_single_line_code_block_is_never_folded(tmp_path):
    app = ready_app(tmp_path)
    try:
        doc = make_docx(tmp_path / "one.docx")
        engine.insert_code(doc, "return 1\n", 0, backup=False, language="python")
        app.doc_var.set(str(doc))
        app.refresh()
        app.update()
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        text = app.preview.get("1.0", "end-1c")
        assert "return 1" in text
        assert "click to expand" not in text
    finally:
        app.destroy()


def test_folded_likely_text_block_has_no_text_language_label(tmp_path, monkeypatch):
    app = _docx_with_code(tmp_path)
    try:
        start = next(idx for idx, _t, _im in app.rows if idx in app.code_flags)
        real_scan = app._scan_code_blocks

        def fake_scan():
            tokens, block_lang, block_language, likely = real_scan()
            block_lang = dict(block_lang)
            block_language = dict(block_language)
            block_lang[start] = "text"
            block_language[start] = "text"
            return tokens, block_lang, block_language, set(likely) | {start}

        monkeypatch.setattr(app, "_scan_code_blocks", fake_scan)
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        text = app.preview.get("1.0", "end-1c")
        assert "CODE BLOCK" in text and "likely" in text
        assert "[text] CODE BLOCK" not in text
        assert "2 lines" in text
    finally:
        app.destroy()


def _click_line(app, text):
    line = next(k for k, idx in enumerate(app.display_rows, 1)
                if app.para_info.get(idx, {}).get("text") == text)
    box = app.preview.bbox("%d.0" % line)
    assert box, "line %r has no bbox" % text
    app.preview.event_generate("<Button-1>", x=box[0] + 30, y=box[1] + box[3] // 2)
    app.update()
    return line, box


def _double_click_line(app, text):
    # Tk refuses synthetic <Double-Button-1> generation; invoke the same
    # handler the binding dispatches to, with real widget coordinates.
    from types import SimpleNamespace

    line = next(k for k, idx in enumerate(app.display_rows, 1)
                if app.para_info.get(idx, {}).get("text") == text)
    box = app.preview.bbox("%d.0" % line)
    assert box, "line %r has no bbox" % text
    app._on_preview_double(SimpleNamespace(x=box[0] + 30, y=box[1] + box[3] // 2))
    app.update()
    return line, box


def test_single_click_expanded_first_line_selects_without_collapsing(tmp_path):
    app = _fold_doc_app(tmp_path)
    try:
        first_code = next(t for _i, t, _im in app.rows if t.strip().startswith("x0 ="))
        _double_click_line(app, first_code)  # expand via double-click
        app.update()
        assert app.expanded_blocks
        _click_line(app, first_code)  # single click on the first code line
        app.update()
        assert app.expanded_blocks, "single click collapsed the block"
        start = next(i for i, t, _im in app.rows if t == first_code)
        assert app.selected == start
    finally:
        app.destroy()


def _fold_doc_app(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "foldpx.docx")
    for text in ("Filler one.", "Filler two.", "Filler three."):
        n = len(engine.read_document(str(doc))[0])
        engine.insert_text(str(doc), text, n - 1, backup=False)
    engine.insert_code(str(doc), "\n".join("    x%d = %d" % (i, i) for i in range(30)) + "\n",
                       6, backup=False, language="python")
    engine.insert_text(str(doc), "\n".join("Tail line %d." % i for i in range(80)),
                       100, backup=False)
    app.doc_var.set(str(doc))
    app.refresh()
    app.update()
    app.fold_var.set(True)
    app._on_fold_changed()
    app.update()
    return app


def test_fold_expand_writes_gutter_numbers(tmp_path):
    app = _fold_doc_app(tmp_path)
    try:
        first_code = next(t for _i, t, _im in app.rows if t.strip().startswith("x0 ="))
        _double_click_line(app, first_code)  # expand
        app.update()
        start_line = next(k for k, idx in enumerate(app.display_rows, 1)
                          if app.para_info.get(idx, {}).get("text") == first_code)
        for off in range(3):
            line_no = start_line + off
            idx = app.display_rows[line_no - 1]
            text = app.preview.get("%d.0" % line_no, "%d.end" % line_no)
            assert text.startswith("%4d" % idx), (line_no, text)
    finally:
        app.destroy()


def test_fold_expand_without_highlight_still_shows_code(tmp_path):
    app = _fold_doc_app(tmp_path)
    try:
        app.preview_highlight_var.set(False)
        app._on_fold_changed()
        app.update()
        first_code = next(t for _i, t, _im in app.rows if t.strip().startswith("x0 ="))
        _double_click_line(app, first_code)  # expand with highlighting off
        app.update()
        text = app.preview.get("1.0", "end-1c")
        assert "x0 = 0" in text and "x29 = 29" in text
    finally:
        app.destroy()


def test_fold_expand_preserves_selection_and_insert_mark(tmp_path):
    app = _fold_doc_app(tmp_path)
    try:
        first_code = next(t for _i, t, _im in app.rows if t.strip().startswith("x0 ="))
        # selection + insert mark on a line ABOVE the block
        above_line = next(k for k, idx in enumerate(app.display_rows, 1)
                          if app.para_info.get(idx, {}).get("text") == "Filler one.")
        app.preview.mark_set("insert", "%d.2" % above_line)
        app.preview.tag_add("sel", "%d.0" % above_line, "%d.end" % above_line)
        _double_click_line(app, first_code)  # expand via the folded label
        app.update()
        assert app.preview.index("insert") == "%d.2" % above_line
        sel = [str(s) for s in app.preview.tag_ranges("sel")]
        assert sel and sel[0].startswith("%d." % above_line), sel
        assert "Filler one." in app.preview.get("sel.first", "sel.last")
    finally:
        app.destroy()


def test_fold_collapse_preserves_selection_below(tmp_path):
    app = _fold_doc_app(tmp_path)
    try:
        first_code = next(t for _i, t, _im in app.rows if t.strip().startswith("x0 ="))
        _double_click_line(app, first_code)  # expand
        app.update()
        assert app.expanded_blocks
        # selection on the line right after the block, insert mark above it
        sel_line = next(k for k, idx in enumerate(app.display_rows, 1)
                        if app.para_info.get(idx, {}).get("text", "").startswith("Tail line 0"))
        app.preview.mark_set("insert", "%d.2" % sel_line)
        app.preview.tag_add("sel", "%d.0" % sel_line, "%d.end" % sel_line)
        _double_click_line(app, first_code)  # collapse via double-click
        app.update()
        assert not app.expanded_blocks
        assert "Tail line 0." in app.preview.get("sel.first", "sel.last")
        assert app.preview.index("insert").startswith("%d." % (sel_line - 29))
    finally:
        app.destroy()


def test_fold_expand_collapse_keeps_block_pixel_exact(tmp_path):
    app = ready_app(tmp_path)
    try:
        doc = make_docx(tmp_path / "foldpx.docx")
        for text in ("Filler one.", "Filler two.", "Filler three."):
            engine.insert_text(str(doc), text, len(engine.read_document(str(doc))[0]) - 1,
                               backup=False)
        engine.insert_code(str(doc), "\n".join("    x%d = %d" % (i, i) for i in range(30)) + "\n",
                           6, backup=False, language="python")
        engine.insert_text(str(doc), "\n".join("Tail line %d." % i for i in range(80)),
                           100, backup=False)
        app.doc_var.set(str(doc))
        app.refresh()
        app.update()
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        first_code = next(t for _i, t, _im in app.rows if t.strip().startswith("x0 ="))
        _line, box = _double_click_line(app, first_code)  # expands the folded block
        app.update()
        box_after = app.preview.bbox("%d.0" % _line)
        assert box_after, "expanded block start has no bbox"
        assert abs(box_after[1] - box[1]) <= 2, (box, box_after)
        # collapse it again by double-clicking its first code line: pixel-exact
        _line2, box2 = _double_click_line(app, first_code)
        app.update()
        folded_starts = set(app.folded_rows.values())
        assert folded_starts, "block did not collapse"
        end_line = next(k for k, idx in enumerate(app.display_rows, 1)
                        if idx in folded_starts)
        box_end = app.preview.bbox("%d.0" % end_line)
        assert box_end, "collapsed label has no bbox"
        assert abs(box_end[1] - box2[1]) <= 2, (box2, box_end)
    finally:
        app.destroy()


def test_scroll_line_to_y_is_pixel_exact(tmp_path):
    from helpers import engine as _engine

    app = _docx_with_code(tmp_path)
    try:
        _engine.insert_text(app.doc_var.get(),
                            "\n".join("Filler line %d" % i for i in range(200)),
                            len(app.rows) - 1, backup=False)
        app._open_document(app.doc_var.get())
        app.update()
        for fraction in (0.23, 0.37, 0.51, 0.73):
            app.preview.yview_moveto(fraction)
            app.update()
            line = int(app.preview.index("@0,40").split(".")[0])
            box = app.preview.bbox("%d.0" % line)
            assert box, "probe line has no bbox"
            app.preview.yview_moveto(0.0)
            app.update()
            app._scroll_line_to_y(app.preview, line, box[1])
            app.update()
            box_after = app.preview.bbox("%d.0" % line)
            assert box_after, "restored line has no bbox"
            assert abs(box_after[1] - box[1]) <= 2, (fraction, box, box_after)
    finally:
        app.destroy()


def test_fold_toggle_keeps_top_paragraph(tmp_path):
    from helpers import engine as _engine

    app = _docx_with_code(tmp_path)
    try:
        engine.insert_code(app.doc_var.get(),
                           "\n".join("    x%d = %d" % (i, i) for i in range(60)),
                           0, backup=False, language="python")
        _engine.insert_text(app.doc_var.get(),
                            "\n".join("Filler line %d" % i for i in range(200)),
                            len(app.rows) - 1, backup=False)
        app._open_document(app.doc_var.get())
        app.update()
        app.preview.yview_moveto(0.6)
        app.update()
        top_line = int(app.preview.index("@0,0").split(".")[0])
        anchor = app.display_rows[top_line - 1]
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        top_line = int(app.preview.index("@0,0").split(".")[0])
        assert app.display_rows[top_line - 1] == anchor
        app.fold_var.set(False)
        app._on_fold_changed()
        app.update()
        top_line = int(app.preview.index("@0,0").split(".")[0])
        assert app.display_rows[top_line - 1] == anchor
    finally:
        app.destroy()


def test_heading_badge_is_grey_metadata(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        assert app.preview.tag_cget("hbadge", "foreground")
        heading_line = next(line for line, idx in enumerate(app.display_rows, 1)
                            if (app.para_info.get(idx, {}).get("style") or "").startswith("Heading"))
        assert app.preview.tag_nextrange("hbadge", "%d.0" % heading_line, "%d.end" % heading_line)
    finally:
        app.destroy()


def test_code_band_keeps_the_number_column_aligned(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.update()
        code_line = next(l for l, idx in enumerate(app.display_rows, 1) if idx in app.code_flags)
        heading_line = next(l for l, idx in enumerate(app.display_rows, 1)
                            if (app.para_info.get(idx, {}).get("style") or "").startswith("Heading"))
        assert app.preview.bbox("%d.0" % code_line)[0] == app.preview.bbox("%d.0" % heading_line)[0]
    finally:
        app.destroy()


def test_preview_hides_section_properties_and_labels_tables(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        text = app.preview.get("1.0", "end")
        assert "<sectPr>" not in text, text[-300:]
        assert "[TABLE]" in text
    finally:
        app.destroy()


def test_search_count_label_only_takes_space_while_searching(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.update()
        assert not app.search_count_label.winfo_ismapped()
        app.search_var.set("def")
        app.update()
        assert app.search_count_label.winfo_ismapped()
        app.search_var.set("")
        app.update()
        assert not app.search_count_label.winfo_ismapped()
    finally:
        app.destroy()


def test_expanded_blocks_reset_when_another_document_opens(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.expanded_blocks.add(1)
        other = make_docx(tmp_path / "other.docx")
        app._activate_document(str(other))
        assert not app.expanded_blocks
    finally:
        app.destroy()


def test_heading_colours_do_not_collide_with_token_colours_and_have_contrast(tmp_path):
    from pygments.token import Token
    from meikadocs.engine import document as engine_mod
    app = _docx_with_code(tmp_path)
    try:
        palette = app._heading_palette()
        assert palette
        tokens = (Token.Keyword, Token.Name.Function, Token.Name.Class,
                  Token.Literal.String, Token.Literal.Number, Token.Comment)
        token_colors = [engine_mod.color_for(t, app._preview_theme_colors()) for t in tokens]
        token_colors = ["#" + c for c in token_colors if c]
        for heading in palette:
            for token in token_colors:
                distance = sum((a - b) ** 2 for a, b in zip(_rgb(heading), _rgb(token))) ** 0.5
                assert distance >= 40, (heading, token, distance)
            assert _contrast(heading, app.preview.cget("background")) >= 3.0, heading
    finally:
        app.destroy()


def test_icon_glyphs_are_hidden_in_display_text():
    from meikadocs.text_utils import display_text
    assert display_text("\uec02Bagian 4") == "Bagian 4"
    assert display_text("normal text") == "normal text"


def test_language_label_colours_are_distinct_and_manual_override_wins(tmp_path):
    from meikadocs.language_colors import contrast
    from meikadocs.settings import load_settings
    app = _docx_with_code(tmp_path)
    try:
        app.code_label_auto_var.set(True)
        app.code_label_color_var.set("auto")
        app._on_code_label_color()
        background = app.preview.cget("background")
        colours = {language: app._language_label_color(language)
                   for language in ("python", "html", "bash")}
        assert len(set(colours.values())) == 3, colours
        for colour in colours.values():
            assert contrast(colour, background) >= 3.0, colour
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        assert app.preview.tag_ranges("lang_python"), "folded label is not tagged with its language"
        app.code_label_auto_var.set(False)
        app.code_label_color_var.set("#123456")
        app._on_code_label_color()
        assert app._language_label_color("python") == "#123456"
        assert load_settings().get("code_label_color") == "#123456"
    finally:
        app.destroy()


def test_unchecking_auto_freezes_the_current_theme_colour(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.code_label_auto_var.set(True)
        app.code_label_color_var.set("auto")
        app._on_code_label_color()
        app.code_label_auto_var.set(False)
        app._on_code_label_color()
        assert app.code_label_color_var.get() != "auto"
        assert app._language_label_color("python").upper() == app.code_label_color_var.get().upper()
    finally:
        app.destroy()


def test_editor_settings_dialog_shows_its_close_button(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.show_editor_settings()
        app.update()
        tops = [w for w in app.winfo_children() if w.winfo_class() == "Toplevel"
                and w.title() == "Editor settings"]
        assert tops
        top = tops[-1]
        close = [w for w in top.winfo_children() if w.winfo_class() == "TButton"
                 and w.cget("text") == "Close"]
        assert close and close[0].winfo_ismapped(), "Close button is clipped"
        assert top.winfo_width() >= top.winfo_reqwidth(), (top.winfo_width(), top.winfo_reqwidth())
        assert top.winfo_height() >= top.winfo_reqheight(), (top.winfo_height(), top.winfo_reqheight())
        top.destroy()
    finally:
        app.destroy()


def test_folded_label_follows_bold_fold_setting(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        assert app.preview.tag_ranges("lang_python"), "no folded python label"
        # initial render (default: bold label ON) must already be bold
        assert "bold" in str(app.preview.tag_cget("lang_python", "font")).lower()
        # bold code OFF, bold label ON (the reported combination): label must be bold
        app.bold_code_var.set(False)
        app.bold_fold_label_var.set(True)
        app._apply_bold_settings()
        app.update()
        font = str(app.preview.tag_cget("lang_python", "font")).lower()
        assert "bold" in font, font
        # live toggle, no rebuild: label un-bolds, code band unaffected
        app.bold_fold_label_var.set(False)
        app._apply_bold_settings()
        app.update()
        font = str(app.preview.tag_cget("lang_python", "font")).lower()
        assert "bold" not in font, font
        app.bold_fold_label_var.set(True)
        app.bold_code_var.set(True)
        app._apply_bold_settings()
        app.update()
        font = str(app.preview.tag_cget("lang_python", "font")).lower()
        assert "bold" in font, font
    finally:
        app.destroy()


def test_heading_tags_follow_preview_zoom_without_rebuild(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.preview_zoom_var.set(14)
        app._apply_preview_zoom()
        app.update()
        heading_tags = [t for t in app.preview.tag_names() if t.startswith("h_")]
        assert heading_tags, app.preview.tag_names()
        for tag in heading_tags:
            font = str(app.preview.tag_cget(tag, "font"))
            assert "14" in font and "bold" in font.lower(), (tag, font)
    finally:
        app.destroy()


def test_bold_settings_are_independent(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.bold_code_var.set(True)
        app.bold_fold_label_var.set(False)
        app._apply_bold_settings()
        assert "bold" in str(app.preview.tag_cget("codeband", "font")).lower()
        app.bold_code_var.set(False)
        app.bold_fold_label_var.set(True)
        app._apply_bold_settings()
        assert "bold" not in str(app.preview.tag_cget("codeband", "font")).lower()
    finally:
        app.destroy()
