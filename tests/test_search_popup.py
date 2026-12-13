"""Search & go-to popup: result building, live jumps, preview-size invariance."""
from meikadocs import i18n
from meikadocs.preview import _collect_search_results
from test_preview_ux import _docx_with_code


def _sample():
    rows = [
        (0, "Lab report title", False),
        (1, "Introduction to titration", False),
        (2, "def measure():\n    return 42", False),
        (3, "Results and discussion", False),
        (4, "", True),
    ]
    para_info = {
        0: {"style": "Heading 1"},
        1: {"style": "Normal"},
        2: {"style": "CodeBlock"},
        3: {"style": "Heading 2"},
        4: {"style": "Normal"},
    }
    code_flags = {2}
    return rows, para_info, code_flags


def test_search_results_group_document_and_code():
    rows, para_info, code_flags = _sample()
    code_lines = ["def measure():", "    return 42", "print(measure)"]
    results, doc_total, code_total = _collect_search_results(
        rows, para_info, code_flags, code_lines, "measure")
    sources = [r["source"] for r in results]
    assert sources == ["doc", "code", "code"], results
    assert results[0]["index"] == 2 and results[0]["kind"] == "code"
    assert results[1]["line"] == 1 and results[2]["line"] == 3
    assert doc_total == 1 and code_total == 2


def test_search_number_matches_paragraph_and_line():
    rows, para_info, code_flags = _sample()
    code_lines = ["a", "b", "c", "d"]
    results, doc_total, code_total = _collect_search_results(
        rows, para_info, code_flags, code_lines, "3")
    assert any(r["source"] == "doc" and r["index"] == 3 for r in results), results
    assert any(r["source"] == "code" and r["line"] == 3 for r in results), results


def test_empty_query_is_the_document_outline():
    rows, para_info, code_flags = _sample()
    results, doc_total, code_total = _collect_search_results(
        rows, para_info, code_flags, ["x = 1"], "")
    kinds = [(r["index"], r["kind"]) for r in results if r["source"] == "doc"]
    assert kinds == [(0, "heading1"), (2, "code"), (3, "heading2")], results
    assert code_total == 0


def test_search_results_are_capped_with_totals():
    rows = [(i, "needle %d" % i, False) for i in range(300)]
    code_lines = ["needle"] * 250
    results, doc_total, code_total = _collect_search_results(
        rows, {}, set(), code_lines, "needle", limit=10)
    assert doc_total == 300 and code_total == 250
    assert len([r for r in results if r["source"] == "doc"]) == 10
    assert len([r for r in results if r["source"] == "code"]) == 10


def test_popup_live_jumps_between_panes(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "def measure():\n    return 42\n")
        app.open_search_popup()
        app.update()
        top = app._search_popup
        assert top is not None and top.winfo_exists()
        top._query_var.set("return")
        app.update()
        assert top._results_list.size() >= 2, [top._results_list.get(i) for i in range(top._results_list.size())]
        doc_item = next(i for i in top._result_items if i and i["source"] == "doc")
        app._jump_to_search_result(doc_item)
        app.update()
        assert app.selected == doc_item["index"]
        code_item = next(i for i in top._result_items if i and i["source"] == "code")
        app._jump_to_search_result(code_item)
        app.update()
        assert app.code_text.index("insert").startswith("%d." % code_item["line"])
        top.destroy()
        app._search_popup = None
    finally:
        i18n.set_language("en")
        app.destroy()


def test_popup_arrow_keys_jump_live_and_escape_closes(tmp_path):
    from helpers import _key

    app = _docx_with_code(tmp_path)
    try:
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "def measure():\n    return 42\n")
        app.open_search_popup()
        app.update()
        top = app._search_popup
        top._query_var.set("return")
        app.update()
        # typing alone does not jump; the first arrow-press does
        _key(top._entry, "<Down>")
        app.update()
        moved = next(i for i in top._result_items
                     if i and i["source"] == "code")
        assert app.code_text.index("insert").startswith("%d." % moved["line"])
        top.event_generate("<Escape>")
        app.update()
        assert app._search_popup is None
        assert not top.winfo_exists()
    finally:
        app.destroy()


def test_search_jump_expands_folded_block(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        assert app.folded_rows
        folded_idx = app.folded_rows[min(app.folded_rows)]
        inside = sorted(app.code_flags)[-1]
        assert inside != folded_idx
        app._jump_to_search_result({"source": "doc", "index": inside,
                                    "kind": "code", "snippet": ""})
        app.update()
        assert app.selected == inside
        assert inside in app.display_rows
    finally:
        app.destroy()


def test_code_jump_by_line_number_stays_on_that_line(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", "alpha\nbeta\nvalue = 2\n")
        app.search_var.set("2")
        app._jump_to_search_result({"source": "code", "line": 2,
                                    "kind": "code", "snippet": "beta"})
        app.update()
        assert app.code_text.index("insert").startswith("2.")
    finally:
        app.destroy()


def test_opening_popup_does_not_change_selection_or_edit_target(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        code_start = next(i for i, _t, _im in app.rows if i in app.code_flags)
        app.select_row(code_start)
        app.code_block_target = code_start
        app.open_search_popup()
        app.update()
        app._search_popup._query_var.set("Second")
        app.update()
        assert app.selected == code_start
        assert app.code_block_target == code_start
        app._search_popup.destroy()
        app._search_popup = None
    finally:
        app.destroy()


def test_popup_open_close_does_not_change_preview_size(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.geometry("900x600")
        app.deiconify()
        app.select_row(app.rows[0][0])
        app.update_idletasks()
        app.update()
        before = (app.preview.winfo_width(), app.preview.winfo_height(),
                  app.panes.cget("width") if False else app.winfo_width())
        app.open_search_popup()
        app.update()
        app.search_var.set("def")
        app.update()
        if app._search_popup is not None:
            app._search_popup.destroy()
            app._search_popup = None
        app.update_idletasks()
        app.update()
        after = (app.preview.winfo_width(), app.preview.winfo_height(), app.winfo_width())
        assert after == before, (before, after)
    finally:
        app.destroy()
