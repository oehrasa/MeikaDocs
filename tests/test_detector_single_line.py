"""Isolated single-line detection: prose that merely resembles code stays prose,
while real one-line code (commands, calls, assignments) is still found."""
import io
import zipfile

import pytest
from lxml import etree

import insert_highlighted_code as engine

docx = pytest.importorskip("docx")

PROSE = ["In this section we explain how the algorithm works and why it matters.",
         "The following listing shows the full implementation of the idea."]

# Sentences from real lecture modules that score just over the detection
# threshold (capitalised keyword-like starts, colons, long tails).
FALSE_POSITIVES = [
    "Class Diagram berikut memvisualisasikan penerapan Abstraksi, "
    "Enkapsulasi, dan Inheritance dalam sistem.",
    "Class Attribute: Variabel bersama yang dideklarasikan di luar method "
    "langsung di dalam badan kelas.",
]

# Real one-line code that must keep being detected on its own. Scores are
# mostly just over the 0.35 threshold, so a blanket strong-only gate for
# singles would lose them; their guessed language is never plain text
# (except "{" whose score clears the strong bar on its own).
KEEPERS = [
    "git clone https://github.com/x/y.git",
    "ls -la",
    "echo $HOME",
    "print(x)",
    "return 1",
    "x = 42",
    "import os",
    "SELECT * FROM t;",
    "{",
]


def _found(lines, mono=False):
    doc = docx.Document()
    doc.add_heading("Chapter", 1)
    for text in PROSE:
        doc.add_paragraph(text)
    for line in lines:
        if mono:
            run = doc.add_paragraph().add_run(line)
            run.font.name = "Courier New"
            run.font.size = docx.shared.Pt(10)
        else:
            doc.add_paragraph(line)
    doc.add_paragraph(PROSE[1])
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as z:
        data = {name: z.read(name) for name in z.namelist()}
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    texts = [engine.paragraph_text(child) for child in body]
    found = engine.detect_code_blocks(data)
    return {texts[i] for i in found if i < len(texts)}


@pytest.mark.parametrize("line", FALSE_POSITIVES)
def test_prose_resembling_code_is_not_a_single_line_block(line):
    assert line not in _found([line])


@pytest.mark.parametrize("line", KEEPERS)
def test_real_single_line_code_is_detected(line):
    assert line in _found([line])


def test_monospace_sql_fragments_join_neighbouring_block():
    doc = docx.Document()
    doc.add_heading("Chapter", 1)
    for text in PROSE:
        doc.add_paragraph(text)
    lines = [
        "def init_db(conn):",
        '    conn.execute("""',
        "        CREATE TABLE IF NOT EXISTS karyawan (",
        "        id INTEGER PRIMARY KEY AUTOINCREMENT,",
        "        nama TEXT NOT NULL,",
        "        gaji_pokok REAL DEFAULT 0",
        "    )",
        '    """)',
    ]
    for line in lines:
        run = doc.add_paragraph().add_run(line)
        run.font.name = "Roboto Mono"
        run.font.size = docx.shared.Pt(9)
    doc.add_paragraph(PROSE[1])
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as z:
        data = {name: z.read(name) for name in z.namelist()}
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    texts = [engine.paragraph_text(child) for child in body]
    found = engine.detect_code_blocks(data)
    fragment_idx = texts.index("        id INTEGER PRIMARY KEY AUTOINCREMENT,")
    assert fragment_idx in found
    assert texts.index("        nama TEXT NOT NULL,") in found


def test_long_sentence_single_line_is_not_a_block_even_when_strong():
    doc = docx.Document()
    doc.add_heading("Chapter", 1)
    for text in PROSE:
        doc.add_paragraph(text)
    run = doc.add_paragraph().add_run(
        "Class Diagram lanjutan berikut memvisualisasikan penerapan Abstraksi, "
        "Enkapsulasi, Inheritance, dan Polimorfisme pada sistem penggajian.")
    # monospace + small size: the strong-signal shape the sample line had
    run.font.name = "Roboto Mono"
    run.font.size = docx.shared.Pt(9)
    doc.add_paragraph(PROSE[1])
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as z:
        data = {name: z.read(name) for name in z.namelist()}
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    texts = [engine.paragraph_text(child) for child in body]
    found = engine.detect_code_blocks(data)
    idx = next(i for i, t in enumerate(texts) if t.startswith("Class Diagram lanjutan"))
    assert idx not in found


NUMBERED_PROSE = [
    "1. Terapkan lima mode numerik pada data.txt secara berurutan.",
    "2. Amati bentuk simbolik dan nilai oktal setiap mode dengan stat.",
    "3. Catat hasilnya pada tabel laporan.",
]


def test_numbered_prose_list_is_not_a_block():
    # the real documents format instructions in the listing's monospace font,
    # directly after a code block (where the output-run rule applies)
    listing = ["chmod u+x halo.sh", "ls -l data.txt", "sudo -u citra cat data.txt"]
    found = _found(listing + NUMBERED_PROSE, mono=True)
    assert not set(NUMBERED_PROSE) & found
    assert set(listing) <= found


def test_lone_numbered_prose_line_is_not_a_block():
    line = "4. Bandingkan dengan /tmp dan amati SUID pada /usr/bin/passwd."
    assert line not in _found([line], mono=True)


def test_bracketed_placeholder_line_is_not_a_block():
    # like a template's shaded monospace fill-in box: certain code evidence
    from docx.oxml import OxmlElement

    line = "[perintah atau skrip]"
    doc = docx.Document()
    doc.add_heading("Chapter", 1)
    for text in PROSE:
        doc.add_paragraph(text)
    p = doc.add_paragraph()
    run = p.add_run(line)
    run.font.name = "Courier New"
    run.font.size = docx.shared.Pt(10)
    shd = OxmlElement("w:shd")
    shd.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill", "F7F7F7")
    p._p.get_or_add_pPr().append(shd)
    doc.add_paragraph(PROSE[1])
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as z:
        data = {name: z.read(name) for name in z.namelist()}
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    texts = [engine.paragraph_text(child) for child in body]
    assert texts.index(line) not in engine.detect_code_blocks(data)


def test_closing_brace_inside_multiline_block_stays_detected():
    lines = ["const add = (a, b) => {", "  return a + b;", "};"]
    found = _found(lines)
    assert set(lines) <= found, found
