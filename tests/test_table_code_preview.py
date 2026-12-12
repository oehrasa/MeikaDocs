"""A one-cell code table is shown as preview paragraphs."""
import pytest

from test_editor_advanced import ready_app

docx = pytest.importorskip("docx")


def _table_docx(path):
    document = docx.Document()
    document.add_paragraph("Intro prose.")
    cell = document.add_table(rows=1, cols=1).rows[0].cells[0]
    cell.text = "def f():"
    cell.add_paragraph("    return 1")
    document.save(str(path))
    return path


def test_one_cell_code_table_is_shown_as_preview_paragraphs(tmp_path):
    app = ready_app(tmp_path)
    try:
        app.doc_var.set(str(_table_docx(tmp_path / "table.docx")))
        app.refresh()
        app.update()
        preview = app.preview.get("1.0", "end")
        assert "def f():" in preview, preview
        assert "return 1" in preview, preview
        table_index = next(idx for idx, text, _ in app.rows if "def f()" in text)
        assert app.display_rows.count(table_index) == 2
    finally:
        app.destroy()
