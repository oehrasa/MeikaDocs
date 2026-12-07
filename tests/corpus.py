import re
"""8.4: 30+ labelled synthetic documents varying ONE property at a time.

Synthetic only — no course material. Each case: (name, body_xml, code_indexes).
body_xml is inserted inside <w:body>; code_indexes are body-child indexes of code.
"""
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'

CODE_LINES = [
    "def greet(name):",
    "    return 'hi ' + name",
    "    # comment",
    "for i in range(3):",
    "    print(i)",
]
JS_LINES = ["function add(a, b) {", "  return a + b;", "}", "const x = 1;", "console.log(x);"]
C_LINES = ["#include <stdio.h>", "int main(void) {", "  printf(\"hi\\n\");", "  return 0;", "}"]
SQL_LINES = ["SELECT name, age", "FROM users", "WHERE age > 18", "ORDER BY name;", "-- comment"]
BASH_LINES = ["#!/bin/sh", "cd /tmp", "echo hello", "ls -la", "sudo apt update"]


def p(text, **attrs):
    ppr = attrs.pop("ppr", "")
    rpr = attrs.pop("rpr", "")
    run_rpr = attrs.pop("run_rpr", rpr)
    body = "".join(
        '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (run_rpr, _esc(line))
        for line in (text if isinstance(text, list) else [text]))
    return '<w:p>%s%s</w:p>' % (ppr, body)


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def doc(body):
    return {"word/document.xml": ('<?xml version="1.0"?><w:document %s><w:body>%s</w:body></w:document>' % (NS, body)).encode("utf-8")}


PROSE = "This is ordinary prose describing the experiment and its results."
CODE_PPR_MONO = '<w:pPr><w:rPr><w:rFonts w:ascii="Courier New" w:hAnsi="Courier New"/></w:rPr></w:pPr>'
CODE_RUN_MONO = '<w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/></w:rPr>'
SHADED = '<w:pPr><w:shd w:val="clear" w:color="auto" w:fill="EEEEEE"/></w:pPr>'


def _code_block(lines, **attrs):
    return "".join(p(line, **attrs) for line in lines)


def _prose_body():
    return p("Introduction.") + p(PROSE) + p("Conclusion.")


def build_corpus():
    cases = []

    def add(name, body, code):
        cases.append((name, doc(body), set(code)))

    # baseline: unshaded, no declared monospace, under larger body, one-space indent, one style, syntax colours
    body_size = '<w:pPr><w:rPr><w:sz w:val="24"/></w:rPr></w:pPr>'
    intro = p("Report body text here.", ppr=body_size)
    coloured = []
    colors = ["0000CC", "008000", "FF0000", "800080", "FF4500"]
    for i, line in enumerate(CODE_LINES):
        ind = " " if line.startswith("    ") else ""
        line2 = ind + line.strip()
        coloured.append('<w:p><w:pPr><w:rPr><w:sz w:val="18"/></w:rPr></w:pPr><w:r><w:rPr><w:color w:val="%s"/><w:sz w:val="18"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (colors[i % len(colors)], _esc(line2)))
    add("unshaded_no_mono_smaller_onespace_syntaxcolour", intro + "".join(coloured) + p("after", ppr=body_size), range(1, 1 + len(CODE_LINES)))

    # monospace declared or not
    add("consolas_unshaded", _prose_body() + _code_block(CODE_LINES, run_rpr=CODE_RUN_MONO), range(3, 3 + len(CODE_LINES)))
    add("courier_new_source_code_style", _prose_body() + _code_block(CODE_LINES, ppr='<w:pPr><w:pStyle w:val="SourceCode"/></w:pPr>', run_rpr='<w:rPr><w:rFonts w:ascii="Courier New" w:hAnsi="Courier New"/></w:rPr>'), range(3, 3 + len(CODE_LINES)))
    add("no_monospace", _prose_body() + _code_block(CODE_LINES), range(3, 3 + len(CODE_LINES)))

    # size gap present or not
    big = '<w:pPr><w:rPr><w:sz w:val="24"/></w:rPr></w:pPr>'
    small = '<w:pPr><w:rPr><w:sz w:val="16"/></w:rPr></w:pPr>'
    add("size_gap", p("Body", ppr=big) + _code_block(CODE_LINES, ppr=small), range(1, 1 + len(CODE_LINES)))
    add("no_size_gap", p("Body", ppr=big) + _code_block(CODE_LINES, ppr=big), range(1, 1 + len(CODE_LINES)))

    # shading
    add("run_shading", _prose_body() + _code_block(CODE_LINES, ppr=SHADED), range(3, 3 + len(CODE_LINES)))
    add("no_shading", _prose_body() + _code_block(CODE_LINES), range(3, 3 + len(CODE_LINES)))

    # number of colours
    def colour_lines(n):
        out = []
        for i, line in enumerate(CODE_LINES):
            col = colors[i % n]
            out.append('<w:p><w:r><w:rPr><w:color w:val="%s"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (col, _esc(line)))
        return "".join(out)
    add("three_colours", _prose_body() + colour_lines(3), range(3, 3 + len(CODE_LINES)))
    add("one_colour", _prose_body() + colour_lines(1), range(3, 3 + len(CODE_LINES)))

    # indent styles
    for name, ind in [("indent_spaces", "    "), ("indent_tabs", "\t"), ("indent_one_lone_space", " "), ("indent_none", "")]:
        lines = [(ind + line.strip()) for line in CODE_LINES]
        add(name, _prose_body() + _code_block(lines), range(3, 3 + len(lines)))

    # pasted running header inside a class (repeated 3+)
    hdr = "LAB REPORT — CHAPTER 4"
    cls = ["class Foo:", "    def a(self):", hdr, "        return 1", "    def b(self):", hdr, "        return 2", hdr]
    add("pasted_running_header_inside_class", _prose_body() + _code_block(cls), range(3, 3 + len(cls)))

    # bullets (prose) not code
    bullet = '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
    add("bulleted_prose", p("items:") + p("first item", ppr=bullet) + p("second item", ppr=bullet) + p("third item", ppr=bullet), set())
    # numbered prose not code
    num = '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
    add("numbered_prose", p("steps") + p("do this", ppr=num) + p("do that", ppr=num) + p("finish", ppr=num), set())

    # tables of prose not code
    table = '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>cell text</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    add("prose_table", _prose_body() + table, set())

    # one-cell table of code
    codecell = '<w:tbl><w:tr><w:tc><w:p><w:r><w:rPr><w:rFonts w:ascii="Consolas"/></w:rPr><w:t>def f():</w:t></w:r></w:p><w:p><w:r><w:t>    return 1</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    add("one_cell_code_table", _prose_body() + codecell, set())  # table-child not paragraph index; engine handles separately

    # inline code not a block
    inline = '<w:p><w:r><w:t>Use </w:t></w:r><w:r><w:rPr><w:rFonts w:ascii="Consolas"/></w:rPr><w:t>print(x)</w:t></w:r><w:r><w:t> in your script to output.</w:t></w:r></w:p>'
    add("inline_consolas_in_prose", _prose_body() + inline, set())

    # 9pt prose table
    smalltbl = '<w:tbl><w:tr><w:tc><w:p><w:pPr><w:rPr><w:sz w:val="18"/></w:rPr></w:pPr><w:r><w:t>ordinary cell prose text</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    add("nine_pt_prose_table", _prose_body() + smalltbl, set())

    # languages
    add("javascript", _prose_body() + _code_block(JS_LINES), range(3, 3 + len(JS_LINES)))
    add("c_language", _prose_body() + _code_block(C_LINES), range(3, 3 + len(C_LINES)))
    add("sql", _prose_body() + _code_block(SQL_LINES), range(3, 3 + len(SQL_LINES)))
    add("bash", _prose_body() + _code_block(BASH_LINES), range(3, 3 + len(BASH_LINES)))

    # footnote reference inside code
    fnoted = CODE_LINES[:2] + ['    return x<w:r><w:footnoteReference w:id="2"/></w:r>'] + CODE_LINES[3:]
    fnote = "".join(('<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % _esc(l)) if not l.startswith("    return x<w:r>") else ('<w:p><w:r><w:t xml:space="preserve">    return x</w:t></w:r><w:r><w:footnoteReference w:id="2"/></w:r></w:p>') for l in fnoted)
    add("footnote_reference_in_code", _prose_body() + fnote, range(3, 3 + len(CODE_LINES)))

    # style variants
    for hint in ["Code", "Source", "Preformatted", "Listing", "Verbatim", "code", "SourceCode"]:
        add("style_" + hint, _prose_body() + _code_block(CODE_LINES, ppr='<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % hint), range(3, 3 + len(CODE_LINES)))

    cases.extend(realistic_cases())
    return cases


# ---------------------------------------------------------------- realistic reports (hard negatives)
EN_PROSE = [
    "In this lab we build a small payment gateway and compare two ways of structuring the classes.",
    "Read the listing below carefully, because the second class forgets to implement an important method:",
    "Students should already know how objects store data, how methods change it (and why that matters),",
    "The result is shown in the table, and every value was measured three times before averaging.",
    "Note that the constructor receives the amount (an integer) and keeps it for later use.",
]
ID_PROSE = [
    "Bayangkan kita sedang membangun sistem pembayaran untuk toko online yang memiliki banyak metode bayar.",
    "Perhatikan kode di bawah ini, ada dua celah logika yang berbahaya dan harus diperbaiki:",
    "Mahasiswa sudah memahami konsep kelas dan objek, serta cara menulis method sederhana (termasuk konstruktor),",
    "Abstraksi (Abstraction) dalam pemrograman berorientasi objek menyembunyikan detail yang tidak perlu.",
    "Setelah mengikuti modul ini, mahasiswa mampu menjelaskan konsep dasar dan membuat contoh sendiri.",
]
LIST_PROSE = [
    "\u25cf Kita tidak bisa pergi ke dealer lalu meminta kendaraan secara umum tanpa memilih jenisnya.",
    "1. Menjelaskan konsep dasar abstraksi (abstraction) dengan contoh yang mudah dipahami.",
    "a. Melarang pembuatan objek langsung dari kelas induk yang masih belum lengkap.",
]
SHORT_HEADS = ["Module Practicum:", "Learning Objectives:", "Part 2: Worked Example (Case Study)",
               "Real World Analogy", "Step 4: Building the Parent Class - Inheritance (Parent Class)",
               "Modul Praktikum:", "Tujuan Pembelajaran:", "Tahap 4: Membuat Kelas Induk (Parent Class)"]
PY_LINES = ["class Payment:", "def __init__(self, amount):", "self.amount = amount", "def pay(self):", "pass",
            "class Card(Payment):", "def pay(self):", "print(f\"card {self.amount}\")", "}", "return self.amount"]
DEPTH = [0, 1, 2, 1, 2, 0, 1, 2, 2, 2]
HEADER = "Object Oriented Programming - Lab Module"


def _rpr(size=None, color=None, mono=False, italic=False, font=None, run_shaded=None):
    parts = ""
    if font:
        parts += '<w:rFonts w:ascii="%s" w:hAnsi="%s"/>' % (font, font)
    elif mono:
        parts += '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/>'
    if italic:
        parts += "<w:i/>"
    if color:
        parts += '<w:color w:val="%s"/>' % color
    if size:
        parts += '<w:sz w:val="%d"/>' % size
    if run_shaded:
        parts += '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % run_shaded
    return "<w:rPr>%s</w:rPr>" % parts if parts else ""


def _para(text, size=None, color=None, mono=False, italic=False, before=None, shaded=False, style=None,
          font=None, border=False, run_shaded=None, mark_size=None):
    ppr = ""
    if style:
        ppr += '<w:pStyle w:val="%s"/>' % style
    if mark_size:
        ppr += '<w:rPr><w:sz w:val="%d"/></w:rPr>' % mark_size
    if shaded:
        ppr += '<w:shd w:val="clear" w:color="auto" w:fill="F0F0F0"/>'
    if border:
        ppr += ('<w:pBdr><w:top w:val="single" w:sz="4" w:color="auto"/>'
                '<w:left w:val="single" w:sz="4" w:color="auto"/>'
                '<w:bottom w:val="single" w:sz="4" w:color="auto"/>'
                '<w:right w:val="single" w:sz="4" w:color="auto"/></w:pBdr>')
    if before is not None:
        ppr += '<w:spacing w:before="%d"/>' % before
    ppr = "<w:pPr>%s</w:pPr>" % ppr if ppr else ""
    return "<w:p>%s<w:r>%s<w:t xml:space=\"preserve\">%s</w:t></w:r></w:p>" % (
        ppr, _rpr(size, color, mono, italic, font, run_shaded), _esc(text))


def report_case(name, prose, *, code_size=18, body_size=21, mono=False, shaded=False, colours=False,
                indent="one", header=True, caption=True, lines=None):
    """A document shaped like a real teaching module. Returns (name, data, truth_indexes)."""
    lines = lines or PY_LINES
    parts, truth = [], set()

    def add(xml, code=False):
        if code:
            truth.add(len(parts))
        parts.append(xml)

    add(_para("Module: Abstraction in Object Oriented Programming", 36, "334155"))
    add(_para("Part 1: Why do we need it?", 30, "334155"))
    for head in SHORT_HEADS:
        add(_para(head + " ", body_size, "334155", before=200))
    for text in prose[:3]:
        add(_para(text, body_size, "334155"))
    for text in LIST_PROSE:
        add(_para(text, body_size, "334155"))
    add(_para("Problematic code (without abstraction)", 24, "334155"))
    palette = ["1967D2", "B80672", "188038", "C5221F"]
    for k, line in enumerate(lines):
        if header and k == len(lines) // 2:
            add(_para("", 17, "334155", before=966))
            add(_para(HEADER + " ", body_size, "334155", before=0))
        depth = DEPTH[k % len(DEPTH)]
        lead = {"one": " " if depth else "", "four": "    " * depth, "none": ""}[indent]
        color = palette[k % 4] if colours else "37474F"
        add(_para(lead + line, code_size, color, mono=mono, shaded=shaded, before=121), code=True)
    if caption:
        add(_para("Listing 1. Class structure of the payment code", code_size, "334155", italic=True, before=121))
    for text in prose[3:]:
        add(_para(text, body_size, "334155"))
    if header:
        add(_para("", 17, "334155", before=900))
        add(_para(HEADER + " ", body_size, "334155", before=0))
        add(_para("", 17, "334155", before=700))
        add(_para(HEADER + " ", body_size, "334155", before=0))
    return name, doc("".join(parts)), truth


def realistic_cases():
    cases = []
    for lang, prose in (("en", EN_PROSE), ("id", ID_PROSE)):
        for label, kw in (
            ("plain_smaller", {}),
            ("mono", {"mono": True}),
            ("colours", {"colours": True}),
            ("no_size_gap", {"code_size": 21}),
            ("shaded_mono", {"shaded": True, "mono": True}),
            ("four_space", {"indent": "four"}),
            ("no_header", {"header": False}),
        ):
            cases.append(report_case("report_%s_%s" % (lang, label), prose, **kw))
    return cases


def synthetic_pdf_structures():
    """Reference-shaped structures for 8.4/8.6 reports (not the originals)."""
    return {
        "word_export_embedded_font": {"embedded_font": "___WRD_EMBED_SUB_47", "monospace_bit": False, "smaller_than_body": True, "running_header": True, "split_across_pages": True, "wrapped_long_lines": True},
        "pdf_to_docx_conversion": {"one_style_for_all": True, "no_shading": True, "no_monospace": True, "smaller_than_body": True, "indent_lost": True, "two_statements_joined": True, "syntax_colours": True, "header_pasted_8x": True},
    }


# --------------------------------------------------- detector matrix: fonts, shading, border, size
MONO_FONTS = ["Consolas", "Courier New", "Menlo", "Monaco", "Source Code Pro", "DejaVu Sans Mono",
              "Liberation Mono", "Fira Code", "JetBrains Mono", "Cascadia Code", "Lucida Console",
              "Hack", "Inconsolata", "IBM Plex Mono", "Ubuntu Mono", "Roboto Mono", "Anonymous Pro",
              "Iosevka"]
PROP_FONTS = ["Calibri", "Arial", "Times New Roman", "Helvetica", "Georgia", "Segoe UI", "Roboto",
              "Open Sans"]
MATRIX_CODE = ["def f(x):", "    if x:", "        return x + 1", "    return 0", "print(f(2))"]
MATRIX_OUTPUT = ["Total: 10", "Count: 3", "Average: 3.3", "Done"]
MATRIX_PROSE_OUT = [
    "The function above returns one more than its input, as explained in the module text.",
    "Students should notice that the recursive call stops when the value reaches zero.",
    "The final line prints the result of calling the function with the argument two.",
    "Every value was measured three times before the average was written down here.",
]


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def matrix_case(name, *, font=None, mono=False, shaded=False, border=False, run_shaded=None,
                colours=0, code_size=18, body_size=21, out_len=4, out_prose=False, label=False,
                trailing=False, mark_size=None, out_texts=None):
    """One labelled document: prose, a code block, then output lines set like the code.
    Truth is the code lines plus the output lines when the output is real program output."""
    parts, truth = [], set()

    def add(xml, code=False):
        if code:
            truth.add(len(parts))
        parts.append(xml)

    palette = ["1967D2", "B80672", "188038", "C5221F", "6A3D9A"]
    add(_para(EN_PROSE[0], body_size, "333333"))
    add(_para(EN_PROSE[1], body_size, "333333"))
    for k, line in enumerate(MATRIX_CODE):
        color = palette[k % colours] if colours else "37474F"
        add(_para(line, code_size, color, font=font, mono=mono, shaded=shaded, border=border,
                  run_shaded=run_shaded, mark_size=mark_size), code=True)
    if label:
        add(_para("Output:", body_size, "333333"))
    out_lines = out_texts or (MATRIX_PROSE_OUT if out_prose else MATRIX_OUTPUT)[:out_len]
    # output belongs to the block only where the listing is set smaller than the body
    out_is_code = (not out_prose) and code_size < body_size
    for k, line in enumerate(out_lines):
        color = palette[k % colours] if colours else "37474F"
        add(_para(line, code_size, color, font=font, mono=mono, shaded=shaded, border=border,
                  run_shaded=run_shaded, mark_size=mark_size), code=out_is_code)
    if trailing:
        add(_para(EN_PROSE[2], body_size, "333333"))
    return name, doc("".join(parts)), truth


def table_case(name, *, code=False):
    """Prose (or code) inside a 1x1 table. Returns (name, data, truth) with no paragraph truth."""
    cell = ('<w:p><w:r><w:t>ordinary cell prose text that should never be code</w:t></w:r></w:p>'
            if not code else
            '<w:p><w:r><w:rPr><w:rFonts w:ascii="Consolas"/></w:rPr><w:t>def f():</w:t></w:r></w:p>')
    tbl = "<w:tbl><w:tr><w:tc>%s</w:tc></w:tr></w:tbl>" % cell
    return name, doc(_para(EN_PROSE[0], 21, "333333") + tbl + _para(EN_PROSE[1], 21, "333333")), set()


def matrix_cases():
    """One property at a time (plus adversarial combinations) for the detector matrix."""
    cases = []

    def add(case):
        cases.append(case)

    # fonts: monospace positives
    for f in MONO_FONTS:
        add(matrix_case("font_mono/" + _slug(f), font=f, mono=True))
    # fonts: proportional negatives (code-shaped text in a proportional font)
    for f in PROP_FONTS:
        add(matrix_case("font_prop/" + _slug(f), font=f))
    # shading
    add(matrix_case("shading/para_mono", shaded=True, mono=True))
    add(matrix_case("shading/para_no_mono", shaded=True))
    add(matrix_case("shading/run_mono", run_shaded="EEEEEE", mono=True))
    add(matrix_case("shading/run_no_mono", run_shaded="EEEEEE"))
    add(matrix_case("shading/para_prose", shaded=True, out_prose=True))
    # border
    add(matrix_case("border/border_mono", border=True, mono=True))
    add(matrix_case("border/border_no_mono", border=True))
    add(matrix_case("border/border_prose", border=True, out_prose=True))
    # colours count (no size gap, no mono)
    for n in (1, 2, 3, 5):
        add(matrix_case("colour/colours_%d" % n, colours=n, code_size=21))
    # size variations (no mono, no colour)
    for offset, tag in ((0, "same"), (1, "minus1"), (2, "minus2"), (4, "minus4"), (6, "minus6")):
        add(matrix_case("size/" + tag, code_size=21 - offset))
    add(matrix_case("size/plus2", code_size=23))
    add(matrix_case("size/mark_size", mark_size=18))
    # size + colour only (no mono) - the marginal class under review
    add(matrix_case("size_colour/size_colour", colours=3))
    # output run lengths / label / trailing / prose
    for n in (1, 2, 3, 5, 10):
        add(matrix_case("output/len_%d" % n, out_len=n))
    add(matrix_case("output/label", label=True))
    add(matrix_case("output/trailing_prose", trailing=True))
    add(matrix_case("output/mono", mono=True))
    add(matrix_case("output/shaded", shaded=True))
    # adversarial: prose set exactly like the code (must not be promoted)
    add(matrix_case("output_prose/size_only", out_prose=True))
    add(matrix_case("output_prose/mono", out_prose=True, mono=True))
    add(matrix_case("output_prose/shaded", out_prose=True, shaded=True))
    add(matrix_case("output_prose/colour", out_prose=True, colours=3, code_size=21))
    add(matrix_case("output_prose/short_prose", out_prose=True, out_texts=[
        "Note: this value", "is explained in", "the next section", "of the module"]))
    # combinations: a monospace font plus one other separating property
    for font in ("Consolas", "Courier New", "Menlo", "Source Code Pro", "Hack"):
        for tag, kw in (("shaded", {"shaded": True}), ("border", {"border": True}),
                        ("colour", {"colours": 3}), ("smaller", {"code_size": 17}),
                        ("run_shaded", {"run_shaded": "EEEEEE"})):
            add(matrix_case("combo_" + _slug(font) + "/" + tag, font=font, mono=True, **kw))
    # size gap together with colour (no mono)
    for offset, tag in ((1, "minus1"), (2, "minus2"), (4, "minus4")):
        add(matrix_case("size_colour_combo/" + tag, colours=3, code_size=21 - offset))
    # output runs combined with label/trailing/mono/shading
    add(matrix_case("output_combo/label_trailing", label=True, trailing=True))
    add(matrix_case("output_combo/shaded_mono", shaded=True, mono=True))
    # adversarial prose sharing the code's look
    add(matrix_case("output_prose/shaded_border", out_prose=True, shaded=True, border=True))
    add(matrix_case("output_prose/mono_colour", out_prose=True, mono=True, colours=3))
    # prose in a table must never be code
    add(table_case("table/prose"))
    add(table_case("table/code", code=True))
    return cases
