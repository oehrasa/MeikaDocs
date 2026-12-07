"""Performance-oriented checks that must not change behaviour."""
import os

import pytest

from insert_highlighted_code import _get_lexer
from test_engine import gui_app_or_skip


def ready_app(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    os.environ["APPDATA"] = str(tmp_path / "appdata")
    app = gui_app_or_skip()
    for _ in range(20):
        app.update()
    return app


def test_lexer_is_cached():
    _get_lexer.cache_clear()
    first = _get_lexer("python")
    second = _get_lexer("python")
    assert first is second
    assert _get_lexer.cache_info().hits >= 1


def test_token_cache_returns_same_result(tmp_path):
    app = ready_app(tmp_path)
    app._token_cache.clear()
    code = "def f():\n    return 'x'\n"
    first = app._tokens_for(code, "python")
    second = app._tokens_for(code, "python")
    assert first is second
    assert len(app._token_cache) == 1
    app.destroy()


def test_editor_tag_set_stays_bounded(tmp_path):
    app = ready_app(tmp_path)
    expected = len(app._editor_tags)
    snippets = [
        "def f():\n    return 'x'\n",
        "class A:\n    pass\n",
        "# comment\nimport os\n",
        "x = 123\n",
    ]
    for snippet in snippets:
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", snippet)
        app._highlight_code()
    assert len(app._editor_tags) == expected
    app.destroy()


def test_gutter_not_rewritten_when_line_count_unchanged(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "x = 1\n")
    app._update_gutter()
    calls = []
    original = app.gutter_text.delete
    app.gutter_text.delete = lambda *args: (calls.append(args), original(*args))[1]
    app._update_gutter()
    assert calls == []
    app.destroy()


def test_para_text_computed_once_per_paragraph_and_output_identical(tmp_path, monkeypatch):
    """Per-call memoization: one _para_text_compute per paragraph per read_document; output identical."""
    from meikadocs.engine import document as engine
    from test_engine import make_docx
    doc = make_docx(tmp_path / "memo.docx")
    baseline_rows, baseline_info, baseline_flags = engine.read_document(str(doc))
    calls = {"compute": 0}
    orig_compute = engine._para_text_compute
    def counting(p):
        calls["compute"] += 1
        return orig_compute(p)
    monkeypatch.setattr(engine, "_para_text_compute", counting)
    rows, info, flags = engine.read_document(str(doc))
    assert (rows, info, flags) == (baseline_rows, baseline_info, baseline_flags)
    assert calls["compute"] <= len(rows), calls


def _paragraphs_docx(path, count):
    """A document with `count` body paragraphs (prose + code-like lines)."""
    from lxml import etree
    from meikadocs.engine import document as engine
    from test_engine import make_docx
    make_docx(path)
    _, data = engine.load(path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(engine.qn("w:body"))
    for el in list(body):
        if el.tag == engine.qn("w:p"):
            body.remove(el)
    for i in range(count):
        p = etree.Element(engine.qn("w:p"))
        r = etree.SubElement(p, engine.qn("w:r"))
        t = etree.SubElement(r, engine.qn("w:t"))
        if i % 7 == 0:
            t.text = "def f%d():" % i
        elif i % 7 == 1:
            t.text = "    return %d" % i
        else:
            t.text = "Ordinary prose paragraph %d with several plain words." % i
        body.insert(len(body) - 1 if body.find(engine.qn("w:sectPr")) is not None else len(body), p)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    infos, _ = engine.load(path)
    engine.save(path, infos, data)
    return path


def test_document_read_scales_linearly_and_stays_bounded(tmp_path):
    """2000 paragraphs: about twice 1000 and with bounded memory (catches O(n^2) and leaks)."""
    import gc
    import time
    import tracemalloc
    from meikadocs.engine import document as engine

    small = _paragraphs_docx(tmp_path / "small.docx", 1000)
    big = _paragraphs_docx(tmp_path / "big.docx", 2000)
    engine.read_document(str(small))       # warm caches
    engine.read_document(str(big))

    def best(path, runs=3):
        times = []
        for _ in range(runs):
            started = time.perf_counter()
            engine.read_document(str(path))
            times.append(time.perf_counter() - started)
        return min(times)

    t_small, t_big = best(small), best(big)
    assert t_big < 30.0, t_big                        # a hang/catastrophe
    assert t_big <= 3.5 * t_small, (t_small, t_big)   # ~linear, generous for noise

    tracemalloc.start()
    engine.read_document(str(big))
    base = tracemalloc.take_snapshot()
    for _ in range(5):
        engine.read_document(str(big))
    gc.collect()
    growth = sum(s.size_diff for s in tracemalloc.take_snapshot().compare_to(base, "filename"))
    tracemalloc.stop()
    assert growth < 20 * 1024 * 1024, growth          # caches stay bounded
