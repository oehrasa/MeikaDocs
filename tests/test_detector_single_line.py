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


def _found(lines):
    doc = docx.Document()
    doc.add_heading("Chapter", 1)
    for text in PROSE:
        doc.add_paragraph(text)
    for line in lines:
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


def test_closing_brace_inside_multiline_block_stays_detected():
    lines = ["const add = (a, b) => {", "  return a + b;", "};"]
    found = _found(lines)
    assert set(lines) <= found, found
