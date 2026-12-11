"""8.4 GUI: likely (score-only) code blocks are marked and confirmed."""
import pytest

import insert_highlighted_code as engine
from test_engine import make_docx
from test_gui_editor_undo import ready_app

docx = pytest.importorskip("docx")


def _likely_doc(path):
    document = docx.Document()
    document.add_paragraph("Intro prose.")
    document.add_paragraph("def greet(name):")
    document.add_paragraph("    return 'hi ' + name")
    document.add_paragraph("for i in range(3):")
    document.add_paragraph("    print(i)")
    document.add_paragraph("Outro prose.")
    document.save(str(path))
    return path


def _certain_doc(path):
    make_docx(path)
    engine.insert_code(path, "def a():\n    return 1\n", 0, backup=False, language="python")
    return path


def test_likely_block_is_marked_in_preview(tmp_path):
    app = ready_app(tmp_path)
    doc = _likely_doc(tmp_path / "likely.docx")
    app.doc_var.set(str(doc)); app.refresh(); app.update_idletasks()
    assert app.code_flags, "score-only block was not detected at all"
    scores = app._detection.get("scores") or {}
    likely = [i for i in app.code_flags if scores.get(i, 0) < 1.0]
    assert likely, "fixture should contain a likely (score-only) block"
    preview = app.preview.get("1.0", "end")
    assert "?" in preview, "likely block is not marked differently from certain blocks"
    app.destroy()


def test_certain_block_has_no_likely_marker(tmp_path):
    app = ready_app(tmp_path)
    doc = _certain_doc(tmp_path / "certain.docx")
    app.doc_var.set(str(doc)); app.refresh(); app.update_idletasks()
    scores = app._detection.get("scores") or {}
    assert all(scores.get(i, 0) >= 1.0 for i in app.code_flags)
    preview = app.preview.get("1.0", "end")
    assert "[?" not in preview
    app.destroy()


def test_normalize_on_likely_block_asks_and_can_cancel(tmp_path, monkeypatch):
    import meikadocs.app as gui
    app = ready_app(tmp_path)
    doc = _likely_doc(tmp_path / "likely2.docx")
    app.doc_var.set(str(doc)); app.refresh(); app.update_idletasks()
    scores = app._detection.get("scores") or {}
    target = min(i for i in app.code_flags if scores.get(i, 0) < 1.0)
    app.select_row(target)
    calls = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: (calls.append(a), False)[1])
    before = app.code_text.get("1.0", "end-1c")
    result = app.normalize_current_block()
    assert calls, "no confirmation was asked for a likely block"
    assert result is None
    assert app.code_text.get("1.0", "end-1c") == before
    app.destroy()


def test_language_is_shown_for_code_blocks(tmp_path):
    app = ready_app(tmp_path)
    app.doc_var.set(str(_likely_doc(tmp_path / "lang.docx")))
    app.refresh(); app.update_idletasks()
    preview = app.preview.get("1.0", "end")
    assert "[python" in preview, preview
    app.destroy()


def test_folded_label_shows_language(tmp_path):
    app = ready_app(tmp_path)
    app.fold_var.set(True)
    app.doc_var.set(str(_certain_doc(tmp_path / "langf.docx")))
    app.refresh(); app.update_idletasks()
    preview = app.preview.get("1.0", "end")
    assert "CODE BLOCK" in preview and "python" in preview, preview
    app.destroy()


def test_question_mark_only_once_per_likely_block(tmp_path):
    app = ready_app(tmp_path)
    app.doc_var.set(str(_likely_doc(tmp_path / "q.docx")))
    app.refresh(); app.update_idletasks()
    assert app.preview.get("1.0", "end").count("?") == 1
    app.destroy()


def _broken_indent_doc(path):
    document = docx.Document()
    document.add_paragraph("Intro prose.")
    document.add_paragraph("def greet(name):")
    document.add_paragraph("  return 'hi ' + name")     # 2 spaces
    document.add_paragraph(" print(name)")               # 1 space: unindent does not match
    document.save(str(path))
    return path


def test_unparsed_python_is_labelled(tmp_path):
    app = ready_app(tmp_path)
    app.doc_var.set(str(_broken_indent_doc(tmp_path / "broken.docx")))
    app.refresh()
    # the block as a whole does not parse (one-space indentation), so the label says so
    app.code_flags = {1, 2, 3}
    app._detection = {"ranges": [(1, 3, [1, 2, 3])], "noise": set(),
                      "scores": {1: 0.8, 2: 0.8, 3: 0.8}}
    app.rebuild_preview()
    preview = app.preview.get("1.0", "end")
    assert "[python (unparsed)]" in preview, preview
    app.destroy()


def test_folded_likely_block_says_likely_instead_of_a_question_mark_prefix(tmp_path):
    app = ready_app(tmp_path)
    try:
        app.fold_var.set(True)
        app.doc_var.set(str(_likely_doc(tmp_path / "likely_fold.docx")))
        app.refresh(); app.update_idletasks()
        preview = app.preview.get("1.0", "end")
        assert "[? CODE BLOCK" not in preview, preview
        assert "likely" in preview, preview
    finally:
        app.destroy()
