"""LibreOffice headless render checks for inserted content (skipped without soffice)."""
import shutil
import subprocess

import pytest

from meikadocs.engine import document as engine

docx = pytest.importorskip("docx")
Image = pytest.importorskip("PIL.Image")
fitz = pytest.importorskip("fitz")

SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")
pytestmark = pytest.mark.skipif(SOFFICE is None, reason="LibreOffice not available")


def _row_index(path, needle):
    rows, _info, _flags = engine.read_document(str(path))
    return next(i for i, text, _im in rows if needle in text)


def test_inserted_content_renders_in_libreoffice(tmp_path):
    path = tmp_path / "render.docx"
    d = docx.Document()
    d.add_paragraph("Before the figure.")
    d.add_paragraph("After the figure.")
    d.save(str(path))

    png = tmp_path / "fig.png"
    Image.new("RGB", (800, 400), (30, 90, 180)).save(str(png))
    engine.insert_image(str(path), str(png), _row_index(path, "Before"), backup=False)

    svg = tmp_path / "chart.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="150" '
        'viewBox="0 0 300 150"><rect width="300" height="150" fill="green"/></svg>',
        encoding="utf-8")
    engine.insert_image(str(path), str(svg), _row_index(path, "Before"), backup=False)

    rows, _info, _flags = engine.read_document(str(path))
    last_image = [i for i, _t, im in rows if im][-1]
    engine.insert_text(str(path), "Figure 1", last_image, backup=False)
    engine.insert_table(str(path), 2, 2, _row_index(path, "Figure 1"), backup=False)
    engine.set_page_break_before(str(path), _row_index(path, "After"), True, backup=False)

    profile = tmp_path / "lo-profile"
    result = subprocess.run(
        [SOFFICE, "-env:UserInstallation=file://" + str(profile),
         "--headless", "--convert-to", "pdf", "--outdir", str(tmp_path), str(path)],
        capture_output=True, text=True, timeout=240)
    assert result.returncode == 0, result.stderr[-2000:]
    pdf = tmp_path / "render.pdf"
    assert pdf.exists()
    doc = fitz.open(str(pdf))
    try:
        assert len(doc) >= 2, "page break did not produce a second page"
        text = "\n".join(page.get_text() for page in doc)
        image_count = sum(len(page.get_images()) for page in doc)
    finally:
        doc.close()
    assert image_count >= 2, image_count
    assert text.index("Before the figure.") < text.index("Figure 1") < text.index("After the figure."), text
