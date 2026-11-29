#!/usr/bin/env python3
"""Insert a syntax-highlighted Python file into a .docx document.

This module is the engine shared by the command-line tool and the GUI.

CLI usage:
  python3 insert_highlighted_code.py --list report.docx
  python3 insert_highlighted_code.py report.docx snippet.py --after-index 12
  python3 insert_highlighted_code.py report.docx snippet.py --after-text "Introduction"

Dependencies: pip install lxml pygments
"""
import argparse
import shutil
import sys
import zipfile

from lxml import etree
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def qn(tag):
    """Turn 'w:p' into '{http://...}p'."""
    prefix, local = tag.split(":")
    return "{%s}%s" % ({"w": W}[prefix], local)


# Color palettes. Keys are Pygments token types; values are hex RGB (no '#').
THEMES = {
    "Editor (Geany-like)": {
        Token.Keyword: "0000CC",
        Token.Keyword.Namespace: "800080",
        Token.Name.Function: "800000",
        Token.Name.Class: "800000",
        Token.Name.Decorator: "800080",
        Token.Name.Exception: "800000",
        Token.Name.Builtin: "000080",
        Token.Literal.String: "008000",
        Token.Literal.Number: "0000FF",
        Token.Comment: "808080",
        Token.Operator: "000000",
        Token.Punctuation: "000000",
    },
    "Dark": {
        Token.Keyword: "569CD6",
        Token.Keyword.Namespace: "C586C0",
        Token.Name.Function: "DCDCAA",
        Token.Name.Class: "4EC9B0",
        Token.Name.Decorator: "C586C0",
        Token.Name.Exception: "4EC9B0",
        Token.Name.Builtin: "4EC9B0",
        Token.Literal.String: "CE9178",
        Token.Literal.Number: "B5CEA8",
        Token.Comment: "6A9955",
        Token.Operator: "D4D4D4",
        Token.Punctuation: "D4D4D4",
        Token.Name: "D4D4D4",
        Token.Text: "D4D4D4",
    },
    "Plain black": {},
}

COLORS = THEMES["Editor (Geany-like)"]  # backwards-compatible default


def color_for(ttype, colors=None):
    """Return the hex color for a token, preferring the most specific match."""
    colors = colors if colors is not None else COLORS
    best, depth = "000000", -1
    for key, color in colors.items():
        if ttype in key:
            d = len(str(key).split("."))
            if d > depth:
                best, depth = color, d
    return best


def is_comment(ttype):
    return ttype in Token.Comment


def make_run(text, color, font="Consolas", size=20, italic=False):
    """Create one <w:r>: a colored, monospaced piece of text."""
    run = etree.Element(qn("w:r"))
    rpr = etree.SubElement(run, qn("w:rPr"))
    fonts = etree.SubElement(rpr, etree.QName(W, "rFonts"))
    for attr in ("ascii", "hAnsi", "cs"):
        fonts.set(qn("w:" + attr), font)
    etree.SubElement(rpr, qn("w:color")).set(qn("w:val"), color)
    etree.SubElement(rpr, qn("w:sz")).set(qn("w:val"), str(size))
    etree.SubElement(rpr, qn("w:szCs")).set(qn("w:val"), str(size))
    if italic:
        etree.SubElement(rpr, qn("w:i"))
    node = etree.SubElement(run, qn("w:t"))
    node.set(XML_SPACE, "preserve")  # keep leading spaces / indentation
    node.text = text
    return run


def make_paragraph(tokens, colors=None, font="Consolas", size=20,
                   fill="F7F7F7", indent=360):
    """Create one <w:p> (one code line) containing colored runs."""
    p = etree.Element(qn("w:p"))
    ppr = etree.SubElement(p, qn("w:pPr"))
    shd = etree.SubElement(ppr, qn("w:shd"))
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    spacing = etree.SubElement(ppr, qn("w:spacing"))
    for k, v in (("before", "0"), ("after", "0"), ("line", "240"), ("lineRule", "auto")):
        spacing.set(qn("w:" + k), v)
    ind = etree.SubElement(ppr, qn("w:ind"))
    ind.set(qn("w:left"), str(indent))
    ind.set(qn("w:right"), str(indent))
    for text, ttype in tokens:
        if text:
            p.append(make_run(text, color_for(ttype, colors), font, size,
                              is_comment(ttype)))
    return p


def tokenize_lines(code):
    """Split highlighted code into lines of (text, token_type) pairs."""
    lines = [[]]
    for ttype, value in lex(code, PythonLexer()):
        for i, part in enumerate(value.split("\n")):
            if i:
                lines.append([])
            if part:
                lines[-1].append((part, ttype))
    if lines and not lines[-1]:
        lines.pop()
    return lines


def paragraph_text(p):
    return "".join(t.text or "" for t in p.iter(qn("w:t")))


def load(path):
    with zipfile.ZipFile(path) as z:
        return z.namelist(), {n: z.read(n) for n in z.namelist()}


def save(path, names, data):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            z.writestr(name, data[name])


def describe_body(path):
    """Return [(index, text, is_image), ...] for every body child."""
    _, data = load(path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    rows = []
    for i, el in enumerate(body):
        if el.tag == qn("w:p"):
            image = any(a.endswith("}embed")
                        for node in el.iter() for a in node.attrib)
            rows.append((i, paragraph_text(el), image))
        else:
            rows.append((i, "<%s>" % etree.QName(el).localname, False))
    return rows


def insert_code(docx_path, code, after_index, out=None, theme="Editor (Geany-like)",
                font="Consolas", size=20, fill="F7F7F7", indent=360):
    """Insert highlighted code after a body index. Returns the line count."""
    colors = THEMES.get(theme, {})
    names, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    children = list(body)
    if not 0 <= after_index < len(children):
        raise IndexError("index %d out of range" % after_index)

    lines = tokenize_lines(code)
    for offset, line in enumerate(lines, start=1):
        body.insert(after_index + offset,
                    make_paragraph(line, colors, font, size, fill, indent))

    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    if not out:
        shutil.copyfile(docx_path, docx_path + ".bak")
    save(out or docx_path, names, data)
    return len(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("docx", help="target .docx file")
    ap.add_argument("code", nargs="?", help="Python source file to insert")
    ap.add_argument("--list", action="store_true", help="list body indexes")
    ap.add_argument("--after-index", type=int, help="insert after this body-child index")
    ap.add_argument("--after-text", help="insert after the paragraph containing this text")
    ap.add_argument("--out", help="output path (default: overwrite the input)")
    args = ap.parse_args()

    rows = describe_body(args.docx)
    if args.list:
        for i, text, image in rows:
            marker = " [IMAGE]" if image else ""
            print("%3d  %s%s" % (i, text[:90].replace("\n", " "), marker))
        return

    if not args.code:
        ap.error("a Python source file is required unless --list is used")

    idx = None
    if args.after_index is not None:
        idx = args.after_index
    elif args.after_text:
        for i, text, _ in rows:
            if args.after_text in text:
                idx = i
        if idx is None:
            ap.error("--after-text not found in document")
    else:
        ap.error("choose an insertion point with --after-index or --after-text")
    if not 0 <= idx < len(rows):
        ap.error("index out of range")

    with open(args.code, encoding="utf-8") as f:
        code = f.read()
    count = insert_code(args.docx, code, idx, out=args.out)
    print("Inserted %d highlighted lines after index %d into %s"
          % (count, idx, args.out or args.docx))
    if not args.out:
        print("Backup:", args.docx + ".bak")


if __name__ == "__main__":
    sys.exit(main())
