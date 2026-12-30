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
    """A regression guard, not a benchmark: 0.75 s before the one-walk property record,
    0.36 s after (measured here), so 1.0 s leaves room for a slower machine."""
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
    # Best of two: the numbers are ~0.36s here, but a busy machine (load 5+)
    # stretched a single run past 1.0s and tripped this guard. The budget
    # stays the same; only machine noise is allowed one retry.
    best = None
    for _attempt in range(2):
        start = time.perf_counter()
        engine.detect_code_block_ranges(data)
        taken = time.perf_counter() - start
        best = taken if best is None else min(best, taken)
        if best < 1.0:
            break
    assert best < 1.0, best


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


# --- Phase 2: one property walk per paragraph per pass ----------------------

def _docx_data(paragraphs):
    d = docx.Document()
    for text, font in paragraphs:
        r = d.add_paragraph(text).runs[0]
        if font:
            r.font.name = font
    buffer = io.BytesIO()
    d.save(buffer)
    with zipfile.ZipFile(buffer) as z:
        return {n: z.read(n) for n in z.namelist()}


def _ctx_with_root(data):
    root = etree.fromstring(data["word/document.xml"])
    body = list(root.find(engine.qn("w:body")))
    return engine._build_detect_context(data, body), root, body


def test_paragraph_properties_are_remembered_per_pass():
    data = _docx_data([("x = 1", "Consolas"), ("plain sentence here", None), ("y = 2", "Consolas")])
    ctx, _root, body = _ctx_with_root(data)
    p = next(el for el in body if el.tag == engine.qn("w:p"))
    assert engine._monospace(p, ctx) is True
    assert id(p) in ctx.mono_cache               # the probe was remembered for this pass
    assert engine._monospace(p, ctx) is True    # and the second probe is a cache hit


def test_context_build_and_the_pass_share_the_format_memo():
    data = _docx_data([("x = 1", "Consolas"), ("plain sentence here", None)])
    ctx, _root, body = _ctx_with_root(data)
    p = next(el for el in body if el.tag == engine.qn("w:p"))
    assert id(p) in ctx.fmt_memo                 # already walked during the context build
    assert engine._FORMAT_MEMO.get() is None     # but nothing outlives the build


def test_detection_pass_reuses_the_context_format_memo():
    data = _docx_data([("x = 1", "Consolas")] * 40 + [("plain sentence here", None)] * 40)
    ctx, root, _body = _ctx_with_root(data)
    before = len(ctx.fmt_memo)
    engine.detect_code_block_ranges(data, context=ctx, root=root)
    assert len(ctx.fmt_memo) == before           # the pass re-walked nothing


def _walk_counting_root(data):
    """Parse document.xml with elements that count subtree walks started AT a paragraph."""
    walks = []
    p_tag = engine.qn("w:p")

    class _Counted(etree.ElementBase):
        def iter(self, *args, **kwargs):
            if self.tag == p_tag:
                walks.append(args)
            return super().iter(*args, **kwargs)

    parser = etree.XMLParser()
    parser.set_element_class_lookup(etree.ElementDefaultClassLookup(element=_Counted))
    return etree.fromstring(data["word/document.xml"], parser), walks


def test_one_detect_pass_walks_each_paragraph_once():
    """The per-paragraph property record is built by ONE subtree walk and reused by
    every consumer (format, mono, shading, noise, text). Before the fusion a pass
    walked each paragraph 5x (plus 6-7 single-tag finds)."""
    data = _docx_data([("    value_%d = compute(%d)" % (i, i), "Consolas" if i % 10 < 4 else None)
                       for i in range(200)])
    root, walks = _walk_counting_root(data)
    n_paras = sum(1 for ch in root.find(engine.qn("w:body")) if ch.tag == engine.qn("w:p"))
    engine.clear_read_document_cache()
    engine.detect_code_block_ranges(data, root=root)
    assert n_paras == 200
    assert len(walks) <= 1.5 * n_paras, "%d walks for %d paragraphs" % (len(walks), n_paras)
