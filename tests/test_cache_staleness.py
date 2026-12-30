"""Caches must never return an answer for a document that no longer exists."""
import io
import zipfile

import pytest
from lxml import etree

import insert_highlighted_code as engine

docx = pytest.importorskip("docx")
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _build(lines, font=None, size=None, extra_parts=None):
    d = docx.Document()
    d.add_paragraph("Intro paragraph that explains the topic in a plain sentence.")
    for line in lines:
        r = d.add_paragraph().add_run(line)
        if font:
            r.font.name = font
        if size:
            r.font.size = docx.shared.Pt(size)
    d.add_paragraph("Closing paragraph that wraps the topic up in a plain sentence.")
    return d


def _save(d, path):
    d.save(str(path))
    return path


CODE = ["def f(x):", "    y = x * 2", "    return y", "print(f(2))"]


def test_editing_the_file_between_reads_changes_the_result(tmp_path):
    path = _save(_build(CODE, font="Consolas", size=9), tmp_path / "a.docx")
    first = engine.read_document(path)[2]
    assert first                                   # the code lines are found
    _save(_build(["Plain words only here, no code at all in this sentence."], size=11), path)
    second = engine.read_document(path)[2]
    assert not second                              # nothing from the first read survives


def test_same_text_different_formatting_is_scored_by_its_own_formatting(tmp_path):
    lines = ["x = 1", "y = 2", "z = x + y"]
    flat = _save(_build(lines), tmp_path / "flat.docx")
    marked = _save(_build(lines, font="Consolas", size=8), tmp_path / "marked.docx")
    d1, d2 = {}, {}
    engine.read_document(flat, detection=d1)
    engine.read_document(marked, detection=d2)
    assert d1["scores"] != d2["scores"]            # format-dependent evidence is not shared across documents
    engine.read_document(flat, detection={})       # and a third read of the first matches the first
    d3 = {}
    engine.read_document(flat, detection=d3)
    assert d3["scores"] == d1["scores"]


def test_a_new_pass_sees_an_in_place_text_edit(tmp_path):
    path = _save(_build(CODE, font="Consolas", size=9), tmp_path / "a.docx")
    with zipfile.ZipFile(path) as z:
        data = {n: z.read(n) for n in z.namelist()}
    before = engine.detect_code_block_ranges(data)
    root = etree.fromstring(data["word/document.xml"])
    for t in root.iter(engine.qn("w:t")):
        if t.text in CODE:
            t.text = "Ordinary prose that is certainly a sentence."
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    after = engine.detect_code_block_ranges(data)
    assert before[0] and not after[0]


def test_the_format_memo_is_cleared_when_a_pass_raises():
    assert engine._FORMAT_MEMO.get() is None
    with pytest.raises(Exception):
        engine.detect_code_block_ranges({"word/document.xml": b"<not-xml"})
    assert engine._FORMAT_MEMO.get() is None
    with pytest.raises(Exception):
        engine.detect_code_block_ranges({"word/document.xml": b'<w:document %s/>' % W.encode()})
    assert engine._FORMAT_MEMO.get() is None


def test_memo_entries_do_not_leak_between_paragraphs_that_reuse_an_id():
    token = engine._FORMAT_MEMO.set({})
    try:
        for size in ("18", "22", "30", "12"):
            p = etree.fromstring('<w:p %s><w:r><w:rPr><w:sz w:val="%s"/></w:rPr><w:t>x</w:t></w:r></w:p>' % (W, size))
            assert engine._para_size(p) == int(size)      # a fresh element is never answered with an old one
            del p
    finally:
        engine._FORMAT_MEMO.reset(token)


def test_a_detection_context_is_per_pass_so_a_fresh_one_is_never_stale():
    d = _build(CODE, font="Consolas", size=9)
    buf = io.BytesIO(); d.save(buf)
    with zipfile.ZipFile(buf) as z:
        data = {n: z.read(n) for n in z.namelist()}
    body = list(etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body")))
    a = engine._build_detect_context(data, body)
    b = engine._build_detect_context(data, body)
    assert a is not b and a.para_text_cache is not b.para_text_cache


def test_the_pure_text_caches_do_not_depend_on_formatting_or_state():
    for fn in (engine._content_score_line, engine._sentence_like):
        assert fn("x = 1") == fn("x = 1")
    # the language guess is a pure function of the text and the fallback
    assert engine.guess_language("SELECT * FROM t;", "python") == engine.guess_language.__wrapped__("SELECT * FROM t;", "python")
    for code in ("", "x", "SELECT 1", "<a></a>"):
        for fallback in ("python", "sql"):                 # the fallback is part of the cache key
            assert engine.guess_language(code, fallback) == engine.guess_language.__wrapped__(code, fallback)


def test_read_document_touches_only_the_parts_it_loads(tmp_path):
    path = _save(_build(CODE, font="Consolas", size=9), tmp_path / "a.docx")
    _, data = engine.load(path, engine._READ_PARTS)
    assert set(data) <= set(engine._READ_PARTS) and "word/document.xml" in data
    _, full = engine.load(path)
    assert all(full[k] == data[k] for k in data)          # same bytes, just fewer parts
    assert engine.read_document(path) is not None


def test_has_noise_ref_matches_each_kind():
    cases = {
        "footnote": '<w:r><w:footnoteReference w:id="1"/></w:r>',
        "endnote": '<w:r><w:endnoteReference w:id="1"/></w:r>',
        "superscript": '<w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>1</w:t></w:r>',
        "page": '<w:r><w:instrText> PAGE </w:instrText></w:r>',
        "simple": '<w:fldSimple w:instr=" NUMPAGES "><w:r><w:t>2</w:t></w:r></w:fldSimple>',
    }
    for name, xml in cases.items():
        assert engine._has_noise_ref(etree.fromstring("<w:p %s>%s</w:p>" % (W, xml))), name
    for xml in ('<w:r><w:t>plain</w:t></w:r>', '<w:r><w:instrText> HYPERLINK "x" </w:instrText></w:r>',
                '<w:fldSimple w:instr=" HYPERLINK x "><w:r><w:t>a</w:t></w:r></w:fldSimple>'):
        assert not engine._has_noise_ref(etree.fromstring("<w:p %s>%s</w:p>" % (W, xml)))


# --- Phase 1: read_document result cache (content-keyed) ---------------------

@pytest.fixture(autouse=True)
def _clean_read_cache():
    engine.clear_read_document_cache()
    yield
    engine.clear_read_document_cache()


def _rewrite_document_xml(path, mutate):
    """Apply mutate(root) to word/document.xml and rewrite the zip in place."""
    with zipfile.ZipFile(path) as z:
        data = {n: z.read(n) for n in z.namelist()}
    root = etree.fromstring(data["word/document.xml"])
    mutate(root)
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8",
                                                standalone=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, payload in data.items():
            z.writestr(name, payload)


def _spy_detection(monkeypatch):
    import meikadocs.engine.pages as pages
    calls = []
    real = pages.detect_code_block_ranges
    def spy(*a, **k):
        calls.append(1)
        return real(*a, **k)
    monkeypatch.setattr(pages, "detect_code_block_ranges", spy)
    return calls


def test_read_document_reuses_detection_for_unchanged_content(tmp_path, monkeypatch):
    path = _save(_build(CODE, font="Consolas", size=9), tmp_path / "a.docx")
    calls = _spy_detection(monkeypatch)
    r1 = engine.read_document(path)
    r2 = engine.read_document(path)
    assert len(calls) == 1                      # the second read is a cache hit
    assert r1[0] == r2[0] and r1[1] == r2[1] and r1[2] == r2[2]


def test_read_document_recomputes_after_document_xml_change(tmp_path, monkeypatch):
    path = _save(_build(CODE, font="Consolas", size=9), tmp_path / "a.docx")
    calls = _spy_detection(monkeypatch)
    assert engine.read_document(path)[2]
    def make_prose(root):
        for t in root.iter(engine.qn("w:t")):
            t.text = "Ordinary prose that is certainly a sentence."
    _rewrite_document_xml(path, make_prose)
    assert not engine.read_document(path)[2]   # stale code flags must not survive
    assert len(calls) == 2


def test_read_document_recomputes_when_manual_marks_change(tmp_path, monkeypatch):
    path = _save(_build(["Some words that are prose, marked by hand."], size=11), tmp_path / "a.docx")
    calls = _spy_detection(monkeypatch)
    plain = engine.read_document(path)[2]
    marked = engine.read_document(path, manual_code=(2,))[2]
    assert len(calls) == 2                      # marks are part of the key
    assert not plain and 2 in marked


def test_read_document_ignores_media_only_changes(tmp_path, monkeypatch):
    path = _save(_build(CODE, font="Consolas", size=9), tmp_path / "a.docx")
    calls = _spy_detection(monkeypatch)
    first = engine.read_document(path)
    with zipfile.ZipFile(path) as z:
        data = {n: z.read(n) for n in z.namelist()}
    data["word/media/new-image.bin"] = b"\x89PNG fake payload"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, payload in data.items():
            z.writestr(name, payload)
    second = engine.read_document(path)
    assert len(calls) == 1                      # media is not read by read_document
    assert first[2] == second[2]


def test_read_document_cache_is_bounded(tmp_path):
    for i in range(engine._READ_CACHE_MAX + 3):
        d = docx.Document()
        d.add_paragraph("Document number %d, a plain sentence." % i)
        d.save(str(tmp_path / ("d%d.docx" % i)))
        engine.read_document(tmp_path / ("d%d.docx" % i))
    assert len(engine._READ_CACHE) <= engine._READ_CACHE_MAX


def test_read_document_returns_copies_so_callers_cannot_corrupt_the_cache(tmp_path):
    path = _save(_build(CODE, font="Consolas", size=9), tmp_path / "a.docx")
    rows1, info1, flags1 = engine.read_document(path)
    info1[0]["text"] = "MUTATED"
    rows1.append((999, "junk", False))
    flags1.clear()
    rows2, info2, flags2 = engine.read_document(path)
    assert info2[0]["text"] != "MUTATED"
    assert (999, "junk", False) not in rows2
    assert flags2


def test_a_second_refresh_of_the_same_document_does_not_re_detect(tmp_path):
    """The GUI refresh path re-reads the document; unchanged content must come from the
    content-keyed cache instead of running the detector again."""
    from test_gui_editor_undo import ready_app
    from meikadocs.engine import pages as pages_mod

    doc = tmp_path / "refresh.docx"
    d = docx.Document()
    d.add_paragraph("Intro paragraph that explains the topic in a plain sentence.")
    for line in CODE:
        r = d.add_paragraph().add_run(line)
        r.font.name = "Consolas"
    d.save(str(doc))

    app = ready_app(tmp_path)
    app.doc_var.set(str(doc))
    engine.clear_read_document_cache()
    calls = []
    orig = pages_mod.detect_code_block_ranges

    def counting(*a, **k):
        calls.append(1)
        return orig(*a, **k)

    pages_mod.detect_code_block_ranges = counting
    try:
        app.refresh()                            # cold: one detection pass
        first = len(calls)
        app.refresh()                            # warm: content unchanged
        second = len(calls)
    finally:
        pages_mod.detect_code_block_ranges = orig
        app.destroy()
    assert first >= 1, "the cold refresh should detect"
    assert second == first, "the warm refresh re-ran the detector %d times" % (second - first)
