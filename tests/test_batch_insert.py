"""Batch insert: several code blocks queued in the code box, applied in one insert."""
from meikadocs.engine import document as engine
from test_engine import make_docx
from test_gui_editor_undo import ready_app


def _two_blocks(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "batch.docx")
    engine.insert_code(doc, "def a():\n    return 1\n", 0, backup=False, language="python")
    engine.insert_code(doc, "def b():\n    return 2\n", 10 ** 6, backup=False, language="python")
    app.doc_var.set(str(doc))
    app.refresh()
    app.update()
    return app, doc, app._detection["ranges"]


def _queue_both(app, ranges):
    app.batch_insert_var.set(True)
    app.select_row(ranges[0][0])
    app.edit_code_block()
    app.select_row(ranges[1][0])
    app.edit_code_block()
    app.update()


def test_second_block_appends_with_headers(tmp_path):
    app, doc, ranges = _two_blocks(tmp_path)
    try:
        _queue_both(app, ranges)
        text = app.code_text.get("1.0", "end-1c")
        assert "# >>> block 1" in text and "# >>> block 2" in text, text
        assert "def a():" in text and "def b():" in text
        assert app.insert_btn.cget("text") == "Replace 2 blocks"
    finally:
        app.destroy()


def test_insert_writes_every_batched_block(tmp_path):
    app, doc, ranges = _two_blocks(tmp_path)
    try:
        _queue_both(app, ranges)
        text = (app.code_text.get("1.0", "end-1c")
                .replace("return 1", "return 10").replace("return 2", "return 20"))
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", text)
        app.backup_var.set(False)
        app.insert()
        app.update()
        app.save()
        _, data = engine.load(doc)
        listing = "\n".join(engine.code_block_text(data, s, c)
                           for s, c, _ in engine.detect_code_block_ranges(data)[0])
        assert "return 10" in listing and "return 20" in listing, listing
    finally:
        app.destroy()


def test_batch_without_headers_splits_by_recorded_lines(tmp_path):
    app, doc, ranges = _two_blocks(tmp_path)
    try:
        app.batch_headers_var.set(False)
        _queue_both(app, ranges)
        text = app.code_text.get("1.0", "end-1c")
        assert "# >>> block" not in text, text
        app.backup_var.set(False)
        app.insert()
        app.update()
        _, data = engine.load(doc)
        listing = "\n".join(engine.code_block_text(data, s, c)
                           for s, c, _ in engine.detect_code_block_ranges(data)[0])
        assert "def a():" in listing and "def b():" in listing, listing
    finally:
        app.destroy()


def test_batch_insert_is_off_by_default(tmp_path):
    app, doc, ranges = _two_blocks(tmp_path)
    try:
        assert app.batch_insert_var.get() is False
        app.select_row(ranges[0][0])
        app.edit_code_block()
        app.select_row(ranges[1][0])
        app.edit_code_block()
        assert not app.code_batch
        box = app.code_text.get("1.0", "end-1c")
        assert "def b():" in box and "def a():" not in box, box
    finally:
        app.destroy()
