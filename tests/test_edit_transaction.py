"""One-transaction preview edits: alignment planner + engine application."""
import pytest

from meikadocs.engine import document as engine
from meikadocs.preview import _plan_edit_ops
from test_preview_ux import _docx_with_code

docx = pytest.importorskip("docx")


def _plain_doc(tmp_path):
    path = tmp_path / "plain.docx"
    d = docx.Document()
    d.add_paragraph("Alpha.")
    d.add_paragraph("")
    d.add_paragraph("Beta.")
    d.save(str(path))
    return path


def _texts(path):
    rows, _info, _flags = engine.read_document(str(path))
    return [t for _i, t, _im in rows if t != "<sectPr>"]


def test_apply_preview_edits_transaction(tmp_path):
    doc = _plain_doc(tmp_path)
    engine.apply_preview_edits(
        str(doc),
        plain_edits={0: "Alpha changed."},
        deletions=[1],
        insertions=[(2, ["Inserted line."])],
        code_replacements=[(2, 1, "x = 1\ny = 2", "python", "Editor (Geany-like)",
                            "Consolas", 20, "F7F7F7")],
        backup=False)
    texts = _texts(doc)
    assert texts == ["Alpha changed.", "Inserted line.", "x = 1", "y = 2"], texts
    _rows, _info, flags = engine.read_document(str(doc))
    assert 2 in flags and 3 in flags


def _snap(*entries):
    return [{"index": i, "kind": k, "text": t} for i, k, t in entries]


def test_plan_modify_delete_insert_plain():
    snap = _snap((0, "plain", "Alpha."), (1, "plain", ""), (2, "plain", "Beta."))
    ops = _plan_edit_ops(snap, ["Alpha changed.", "Beta.", "Inserted."])
    assert ops["plain_edits"] == {0: "Alpha changed."}
    assert ops["deletions"] == [1]
    assert ops["insertions"] == [(2, ["Inserted."])] or ops["insertions"] == [(3, ["Inserted."])]


def test_plan_code_block_change():
    snap = _snap((0, "plain", "Intro."), (1, "code", "def a():"), (2, "code", "    return 1"))
    ops = _plan_edit_ops(snap, ["Intro.", "def a():", "    return  1"])
    assert ops["plain_edits"] == {}
    assert len(ops["code_replacements"]) == 1
    start, count, text = ops["code_replacements"][0][:3]
    assert (start, count) == (1, 2) and text == "def a():\n    return  1"


def test_gui_edit_v2_keeps_normal_rendering_and_applies(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.set_preview_edit(True)
        app.update()
        # edit widget holds plain paragraph text; gutter is a separate widget
        assert app.preview_edit_text.get("1.0", "1.end") == "Hello world"
        assert app.preview_gutter.get("1.0", "1.end").strip() == "0"
        app.preview_edit_text.delete("1.0", "1.end")
        app.preview_edit_text.insert("1.0", "Hello edited world")
        app.set_preview_edit(False)
        app.update()
        texts = [t for _i, t, _im in app.rows]
        assert "Hello edited world" in texts, texts
    finally:
        app.destroy()
