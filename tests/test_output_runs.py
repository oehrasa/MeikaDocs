"""Program output set like the code (same small size) joins the block; look-alike notes must not."""
import corpus
from meikadocs.engine import document as engine

CODE = ["def total(items):", "    result = 0", "    for item in items:", "        result += item", "    return result",
        "print(total([1, 2, 3]))"]
OUT = ["Tagihan: Rp250,000", "Metode : Virtual Account", "Biaya Admin: Rp4,000", "Total Bayar: Rp254,000"]
PROSE2 = ("Paragraf kedua membahas contoh lain yang lebih panjang, supaya tidak dianggap pengulangan "
          "header halaman oleh pendeteksi.")
PROSE3 = ("Paragraf ketiga menutup uraian dengan kesimpulan singkat tentang cara kerja program tadi "
          "dan hal yang perlu diperhatikan.")
PROSE = ("Bagian ini menjelaskan bagaimana program menghitung total dari daftar angka yang diberikan "
         "oleh pengguna dan menampilkan hasilnya.")


def _para(text, size, style=None):
    ppr = '<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % style if style else ""
    return ('<w:p>%s<w:r><w:rPr><w:sz w:val="%d"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r></w:p>'
            % (ppr, size, corpus._esc(text)))


def _detect(*paragraphs):
    data = corpus.doc("".join(paragraphs))
    ranges, noise, members, scores = engine.detect_code_block_ranges(data)
    return set(members)


def _listing(extra_after):
    parts = [_para(PROSE, 22), _para(PROSE, 22)]
    parts += [_para(t, 18) for t in CODE]
    return parts + extra_after


def test_output_after_a_label_joins_the_code_size_run():
    members = _detect(*_listing([_para("Output:", 22)] + [_para(t, 18) for t in OUT] + [_para(PROSE, 22)]))
    first_out = 2 + len(CODE) + 1
    assert set(range(first_out, first_out + len(OUT))) <= members
    assert 0 not in members and (first_out + len(OUT)) not in members      # prose stays prose
    assert 2 + len(CODE) not in members                                      # the label itself is not code


def test_output_directly_after_the_code_is_included_too():
    members = _detect(*_listing([_para(t, 18) for t in OUT] + [_para(PROSE, 22)]))
    assert set(range(2, 2 + len(CODE) + len(OUT))) <= members


def test_small_notes_with_no_code_before_them_are_not_promoted():
    notes = [_para(t, 18) for t in OUT]
    members = _detect(_para(PROSE, 22), *notes, _para(PROSE, 22), *[_para(t, 18) for t in CODE])
    assert not (set(range(1, 1 + len(OUT))) & members)


def test_a_run_shorter_than_three_lines_is_left_alone():
    members = _detect(*_listing([_para("Output:", 22), _para(OUT[0], 18), _para(OUT[1], 18), _para(PROSE, 22)]))
    out = 2 + len(CODE) + 1
    assert out not in members and out + 1 not in members


def test_a_long_gap_between_the_code_and_the_run_blocks_promotion():
    gap = [_para(PROSE2, 22), _para(PROSE3, 22)]
    members = _detect(*_listing(gap + [_para(t, 18) for t in OUT]))
    first_out = 2 + len(CODE) + 2
    assert not (set(range(first_out, first_out + len(OUT))) & members)


def test_sentences_at_the_code_size_are_not_promoted():
    sentences = ["Langkah pertama adalah membuka berkas yang dimaksud dengan hati-hati.",
                 "Setelah itu kita memeriksa isi berkas tersebut satu per satu.",
                 "Terakhir hasil pemeriksaan disimpan pada folder yang disediakan."]
    members = _detect(*_listing([_para("Output:", 22)] + [_para(t, 18) for t in sentences] + [_para(PROSE, 22)]))
    first = 2 + len(CODE) + 1
    assert not (set(range(first, first + 3)) & members)


def test_headings_at_the_code_size_are_not_promoted():
    members = _detect(*_listing([_para("Output:", 22)] + [_para(t, 18, "Heading3") for t in OUT] + [_para(PROSE, 22)]))
    first = 2 + len(CODE) + 1
    assert not (set(range(first, first + len(OUT))) & members)


def test_a_different_size_is_not_promoted():
    members = _detect(*_listing([_para("Output:", 22)] + [_para(t, 20) for t in OUT] + [_para(PROSE, 22)]))
    first = 2 + len(CODE) + 1
    assert not (set(range(first, first + len(OUT))) & members)


def test_manual_not_code_still_wins():
    paras = _listing([_para("Output:", 22)] + [_para(t, 18) for t in OUT] + [_para(PROSE, 22)])
    first = 2 + len(CODE) + 1
    data = corpus.doc("".join(paras))
    members = set(engine.detect_code_block_ranges(data, manual_not_code=(first,))[2])
    assert first not in members and first + 1 in members


def test_decorators_must_look_like_decorators():
    for text in ("@property", "@staticmethod", '@app.route("/")', "@dataclass(frozen=True)"):
        assert engine._content_score_line(text) > 0.5, text
    assert engine._content_score_line("@property / raise.") < 0.5


def test_short_small_print_prose_is_not_promoted_by_the_output_rule(monkeypatch):
    """Short prose lines (no digits, plain words) can look like output but are not code."""
    short_prose = ["Note: this value", "is explained in", "the next section", "of the module"]
    data = corpus.doc("".join(_listing([_para(t, 18) for t in short_prose])))
    on = set(engine.detect_code_block_ranges(data)[2])
    monkeypatch.setattr(engine, "_promote_output_runs", lambda *a, **k: None)
    off = set(engine.detect_code_block_ranges(data)[2])
    first = 2 + len(CODE)
    added = set(range(first, first + len(short_prose))) & (on - off)
    assert not added, sorted(added)


def test_short_prose_next_to_code_is_not_absorbed_as_a_neighbour():
    short_prose = ["Note: this value", "is explained in", "the next section", "of the module"]
    members = _detect(*_listing([_para(t, 18) for t in short_prose]))
    first = 2 + len(CODE)
    assert not (set(range(first, first + len(short_prose))) & members), sorted(members)


def test_output_one_half_point_smaller_joins_the_block():
    """The spec says 'below the body size', not 'at least 1 pt below'."""
    parts = [_para(PROSE, 22), _para(PROSE2, 22)]
    parts += [_para(t, 21) for t in CODE]
    parts += [_para(t, 21) for t in OUT]
    members = _detect(*parts)
    first_out = 2 + len(CODE)
    assert set(range(first_out, first_out + len(OUT))) <= members, sorted(members)
