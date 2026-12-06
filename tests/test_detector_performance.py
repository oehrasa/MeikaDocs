"""Pure-Python speed work on the detector: results must not change, and nothing may outlive a pass."""
import io
import time
import zipfile

import pytest
from lxml import etree

import insert_highlighted_code as engine

docx = pytest.importorskip("docx")
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _p(xml):
    return etree.fromstring("<w:p %s>%s</w:p>" % (W, xml))


def test_paragraph_format_reads_largest_size_first_colour_and_all_colours():
    p = _p('<w:r><w:rPr><w:sz w:val="18"/><w:color w:val="auto"/></w:rPr><w:t>a</w:t></w:r>'
           '<w:r><w:rPr><w:sz w:val="22"/><w:color w:val="ff0000"/></w:rPr><w:t>b</w:t></w:r>'
           '<w:r><w:rPr><w:sz w:val="bad"/><w:color w:val="00aa00"/></w:rPr><w:t>c</w:t></w:r>')
    assert engine._para_size(p) == 22
    assert engine._para_color(p) == "FF0000"
    assert engine._para_colors(p) == {"FF0000", "00AA00"}
    plain = _p("<w:r><w:t>x</w:t></w:r>")
    assert engine._para_size(plain) is None and engine._para_color(plain) is None and engine._para_colors(plain) == set()


def test_the_format_memo_exists_only_during_a_pass():
    d = docx.Document()
    d.add_paragraph("x = 1").runs[0].font.name = "Consolas"
    buffer = io.BytesIO()
    d.save(buffer)
    with zipfile.ZipFile(buffer) as z:
        data = {n: z.read(n) for n in z.namelist()}
    assert engine._FORMAT_MEMO.get() is None
    engine.detect_code_block_ranges(data)
    assert engine._FORMAT_MEMO.get() is None
    p = _p('<w:r><w:rPr><w:sz w:val="18"/></w:rPr><w:t>x</w:t></w:r>')
    p.find(".//" + engine.qn("w:sz")).set(engine.qn("w:val"), "30")      # outside a pass nothing is remembered
    assert engine._para_size(p) == 30


def test_qn_is_cached_and_unchanged():
    assert engine.qn("w:p") == "{%s}p" % engine.W
    assert engine.qn("w:p") is engine.qn("w:p")


def test_detection_budget_on_a_3000_paragraph_document():
    """A regression guard (it was ~0.5 s before caching), not a benchmark."""
    d = docx.Document()
    for i in range(3000):
        if i % 10 < 4:
            d.add_paragraph("    value_%d = compute(%d)" % (i, i)).runs[0].font.name = "Consolas"
        else:
            d.add_paragraph("This is an ordinary sentence number %d that explains something to the reader." % i)
    buffer = io.BytesIO()
    d.save(buffer)
    with zipfile.ZipFile(buffer) as z:
        data = {n: z.read(n) for n in z.namelist()}
    start = time.perf_counter()
    engine.detect_code_block_ranges(data)
    assert time.perf_counter() - start < 3.0


SNIPPETS = ["def f(x):", "    return x * 2", "SELECT * FROM t;", "<div class=\"a\">", "$ pip install x", "});", "x = 1", "}",
            "This is an ordinary sentence that explains the idea.", "Langkah berikutnya adalah menjalankan program.",
            "FROM the previous chapter we know that", "status: completed", "", "   ", "for item in items:", "# a comment",
            "public class Main {", "import os", "SELECT one option below, then press the button."]


@pytest.mark.parametrize("text", SNIPPETS)
def test_cached_text_scoring_equals_the_uncached_functions(text):
    for cached in (engine._content_score_line, engine._sentence_like):
        assert cached(text) == cached.__wrapped__(text)
        assert cached(text) == cached.__wrapped__(text)        # a second call comes from the cache, same answer


@pytest.mark.parametrize("code", ["def f():\n    return 1", "SELECT * FROM t;", "int main() {\n  return 0;\n}", "just words here", ""])
def test_cached_language_guess_equals_the_uncached_one(code):
    assert engine.guess_language(code) == engine.guess_language.__wrapped__(code)
    assert engine.guess_language(code, "text") == engine.guess_language.__wrapped__(code, "text")
