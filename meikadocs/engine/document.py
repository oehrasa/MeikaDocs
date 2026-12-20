#!/usr/bin/env python3
"""Insert a syntax-highlighted Python file into a .docx document.

This module is the engine shared by the command-line tool and the GUI.

CLI usage:
  python3 insert_highlighted_code.py --list report.docx
  python3 insert_highlighted_code.py report.docx snippet.py --after-index 12
  python3 insert_highlighted_code.py report.docx snippet.py --after-text "Introduction"
  python3 insert_highlighted_code.py report.docx snippet.py --after-index 12 --no-backup

Dependencies: pip install lxml pygments PyMuPDF
"""
import argparse
import contextvars
import copy
import datetime
import ast
import functools
import json
import os
import posixpath
import pathlib
import platform
import re
import shutil
import stat
import subprocess
import sys
import unicodedata
import tempfile
import zipfile

from meikadocs.languages import LANGUAGES
from meikadocs.settings import VERSION

from lxml import etree
from pygments import lex
from pygments.lexers import PythonLexer, get_lexer_by_name, guess_lexer
from pygments.token import Token

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
NUMBERING_PART = "word/numbering.xml"
STYLES_PART = "word/styles.xml"

# Numbering formats offered by the GUI, mapped to WordprocessingML numFmt values.
NUMBERING_FORMATS = {
    "decimal": "decimal",
    "lowerLetter": "lowerLetter",
    "upperLetter": "upperLetter",
    "lowerRoman": "lowerRoman",
    "upperRoman": "upperRoman",
    "bullet": "bullet",
    "1)": "decimal",
    "(a)": "lowerLetter",
    "a.": "lowerLetter",
    "A.": "upperLetter",
    "legal": "decimal",
}


@functools.lru_cache(maxsize=None)
def qn(tag):
    """Turn 'w:p' into '{http://...}p' (cached: one 3000-paragraph pass calls it ~130k times)."""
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


def color_for(ttype, colors=None):
    """Return the hex color for a token, preferring the most specific match."""
    if colors is None:
        colors = THEMES["Editor (Geany-like)"]
    best, depth = "000000", -1
    for key, color in colors.items():
        if ttype in key:
            d = len(str(key).split("."))
            if d > depth:
                best, depth = color, d
    return best


def is_comment(ttype):
    return ttype in Token.Comment


def _append_text_content(run, text):
    """Append run content, turning \n into <w:br/> and \t into <w:tab/>.

    <w:t> pieces keep xml:space="preserve" for indentation/leading spaces.
    """
    if text is None:
        return
    parts = re.split("(\n|\t)", str(text))
    for part in parts:
        if part == "":
            continue
        if part == "\n":
            etree.SubElement(run, qn("w:br"))
        elif part == "\t":
            etree.SubElement(run, qn("w:tab"))
        else:
            node = etree.SubElement(run, qn("w:t"))
            node.set(XML_SPACE, "preserve")
            node.text = part


def make_run(text, color, font="Consolas", size=20, italic=False):
    """Create one <w:r>: a colored, monospaced piece of text."""
    run = etree.Element(qn("w:r"))
    rpr = etree.SubElement(run, qn("w:rPr"))
    fonts = etree.SubElement(rpr, etree.QName(W, "rFonts"))
    for attr in ("ascii", "hAnsi", "cs"):
        fonts.set(qn("w:" + attr), font)
    if italic:
        etree.SubElement(rpr, qn("w:i"))
    etree.SubElement(rpr, qn("w:color")).set(qn("w:val"), color)
    etree.SubElement(rpr, qn("w:sz")).set(qn("w:val"), str(size))
    etree.SubElement(rpr, qn("w:szCs")).set(qn("w:val"), str(size))
    _append_text_content(run, text)
    return run


def make_paragraph(tokens, colors=None, font="Consolas", size=20,
                   fill="F7F7F7", indent=360):
    """Create one <w:p> (one code line) containing colored runs."""
    p = etree.Element(qn("w:p"))
    ppr = etree.SubElement(p, qn("w:pPr"))
    pstyle = etree.SubElement(ppr, qn("w:pStyle"))
    pstyle.set(qn("w:val"), "CodeBlock")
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


SHELL_COMMANDS = frozenset("""ls cd rm mkdir cp mv cat grep find chmod echo git pip pip3 python
python3 apt apt-get sudo tar zip unzip head tail nano vi vim touch pwd curl wget ssh scp make gcc npm
node docker brew conda source export history man less more diff sort uniq wc du df ps kill mount
umount ping ip ifconfig systemctl service local rsync""".split())
_SHELL_FIRST = re.compile(r"^\s*(?:\$\s+|>\s+|#\s+)?([A-Za-z0-9_.-]+)")
_MARKUP_START = re.compile(r"^\s*<(?:!doctype|\?xml|html|head|body|div|span|p|table|ul|ol|script|style)\b",
                           re.I | re.M)
_SQL_HINT = re.compile(
    r"^\s*(select\b.+|insert\s+into\b|update\s+\w+\s+set\b|delete\s+from\b|create\s+(table|index|view)\b|"
    r"alter\s+table\b|drop\s+(table|index|view)\b)", re.I | re.M)
# Strong foreign markers, checked before the Python keyword hint so that
# e.g. a Java/Go "import" line is not claimed as Python.
_LANG_MARKERS = (
    ("cpp", re.compile(r"std::|namespace\s+\w+\s*\{|template\s*<|#include\s*<iostream>")),
    ("c", re.compile(r"^\s*#(?:include|define)\s*[<\"(]|\bstruct\s+\w+\s*\{|\bint\s+main\s*\(",
                     re.M)),
    ("java", re.compile(r"\bpublic\s+(?:final\s+)?class\b|^\s*package\s+[\w.]+;|"
                        r"public\s+static\s+void\s+main|System\.out\.print|@Override\b|"
                        r"\bnew\s+\w+<[^>]*>\(\)|^\s*public\s+[\w<>\[\], ?]+\s+\w+\s*\(", re.M)),
    ("go", re.compile(r"^\s*package\s+\w+\s*$|\bfunc\s+(?:\w+\s+)?\w*\s*\(", re.M)),
    ("php", re.compile(r"<\?php")),
    ("javascript", re.compile(r"^\s*(?:const|let|var)\s+\w+\s*=|=>|\bfunction\s*\w*\s*\(", re.M)),
)


def _looks_json(code):
    stripped = code.strip()
    if stripped[:1] not in ("{", "["):
        return False
    try:
        return isinstance(json.loads(stripped), (dict, list))
    except Exception:
        return False


# A one-line snippet can make Pygments guess an obscure lexer; keep it only with real markers.
_OBSCURE_MARKERS = {
    "objective-c": r"@interface|@implementation|@property|@end|#import|NSString|NSObject",
    "scdoc": r"^\s*=",
    "transact-sql": r"\b(select|from|where|insert|update|delete|create|join|order\s+by|group\s+by)\b",
}


def _looks_shell(code):
    """Most lines start with a shell command (or the file has a shell shebang)."""
    lines = [l for l in code.splitlines() if l.strip()]
    if not lines:
        return False
    if lines[0].startswith("#!") and re.search(r"\b(?:ba|z|k)?sh\b", lines[0]):
        return True
    hits = 0
    for line in lines:
        stripped = _strip_invisible_prefix(line)
        m = _SHELL_FIRST.match(stripped)
        if m and m.group(1).lower() in SHELL_COMMANDS:
            hits += 1
        elif re.match(r"\s*[A-Za-z_][\w-]*\s*\(\s*\)\s*\{", stripped):
            hits += 1  # bash function definition: name() {
    return hits >= max(1, int(0.6 * len(lines) + 0.5))


def _plausible_language(name, code):
    marker = _OBSCURE_MARKERS.get(name)
    return True if marker is None else bool(re.search(marker, code, re.I | re.M))


@functools.lru_cache(maxsize=512)
def guess_language(code, fallback="python"):
    """Guess a Pygments language name for preview highlighting.

    Pure function of its arguments (Pygments' guess_lexer is the slow part, ~1.3 ms per block), so
    results are cached: every refresh re-guesses the same blocks."""
    if _looks_shell(code):
        return "bash"                       # before ast: "ls -a" parses as a Python expression
    if _MARKUP_START.match(code.lstrip()):
        return "html"                       # markup first: before the keyword hint (HTML has class= etc.)
    if _looks_json(code):
        return "json"                       # before ast: JSON objects parse as Python expressions
    for language, marker in _LANG_MARKERS:
        if marker.search(code):
            return language                 # before the keyword hint: Java/Go imports say "import" too
    if _MARKUP_START.search(code):
        return "html"                       # markup elsewhere (e.g. after a JS template literal? JS won above)
    if re.search(r"\b(def|class|import|from|self|elif|lambda)\b", code):
        return "python"                     # also when the indentation is broken
    try:
        ast.parse(code)
        return "python"
    except SyntaxError:
        pass
    if _SQL_HINT.match("\n".join(_strip_invisible_prefix(line) for line in code.splitlines())):
        return "sql"
    try:
        name = guess_lexer(code).name.lower().split()[0]
    except Exception:
        return fallback
    if not _plausible_language(name, code):
        return "text"
    # Pygments will happily name an obscure lexer ("s" for a directory
    # tree); only languages this app supports may label a block.
    if name not in LANGUAGES and name not in ("c++", "c#"):
        return "text"
    return name


@functools.lru_cache(maxsize=32)
def _get_lexer(language):
    """Return a cached Pygments lexer for a language name."""
    if not language or language == "python":
        return PythonLexer(stripnl=False)
    try:
        return get_lexer_by_name(language, stripnl=False)
    except TypeError:
        return get_lexer_by_name(language)
    except Exception:
        return PythonLexer(stripnl=False)


def tokenize_lines(code, language="python"):
    """Split highlighted code into lines of (text, token_type) pairs."""
    lexer = _get_lexer(language)
    lines = [[]]
    for ttype, value in lex(code, lexer):
        for i, part in enumerate(value.split("\n")):
            if i:
                lines.append([])
            if part:
                lines[-1].append((part, ttype))
    if lines and not lines[-1]:
        lines.pop()
    return lines


def paragraph_text(p):
    """Plain text of the w:t runs (used for matching; tabs and breaks are not part of it)."""
    return "".join(t.text or "" for t in p.iter(qn("w:t")))


def paragraph_lines_text(p, skip=None):
    """Like paragraph_text but line breaks (Shift+Enter) become newlines and tabs stay tabs, so code
    typed into one paragraph with soft breaks keeps its lines."""
    out = []
    for el in p.iter(qn("w:t"), qn("w:br"), qn("w:tab")):
        if skip and el in skip:
            continue
        if el.tag == qn("w:t"):
            out.append(el.text or "")
        elif el.tag == qn("w:tab"):
            if el.getparent() is not None and el.getparent().tag == qn("w:r"):
                out.append("\t")
        elif el.get(qn("w:type")) in (None, "textWrapping"):
            out.append("\n")
    return "".join(out)


R_ID_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def image_info(data, index):
    """Embedded pictures of body child `index` (read-only, DOCX only).

    Returns [{name, target, part, data, width, height}]: relationship target, the
    resolved package part, its bytes (None when missing) and the displayed size in
    pixels (EMU / 9525). Externally linked images are not part of the package.
    """
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or not 0 <= index < len(body):
        return []
    el = body[index]
    rels = {}
    rels_data = data.get("word/_rels/document.xml.rels")
    if rels_data:
        for rel in etree.fromstring(rels_data):
            if rel.get("TargetMode") == "External":
                continue
            rels[rel.get("Id")] = rel.get("Target")
    name = None
    for node in el.iter():
        if etree.QName(node).localname == "docPr":
            name = node.get("name") or node.get("descr")
            break
    width = height = None
    for node in el.iter():
        if etree.QName(node).localname in ("extent", "ext") and node.get("cx"):
            try:
                width, height = int(node.get("cx")) // 9525, int(node.get("cy")) // 9525
            except (TypeError, ValueError):
                pass
            break
    out, seen = [], set()
    for node in el.iter():
        if etree.QName(node).localname not in ("blip", "imagedata"):
            continue
        rid = node.get("{%s}embed" % R_ID_NS) or node.get("{%s}id" % R_ID_NS)
        if not rid or rid in seen:
            continue
        seen.add(rid)
        target = rels.get(rid)
        if not target or target.startswith(("http:", "https:", "file:", "ftp:")):
            continue
        part = posixpath.normpath(posixpath.join("word", target))
        out.append({"name": name, "target": target, "part": part,
                    "data": data.get(part), "width": width, "height": height})
    return out


_NS_WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
_NS_REL_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
_NS_ASVG = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"
_IMAGE_TYPES = {
    "PNG": ("png", "image/png"), "JPEG": ("jpg", "image/jpeg"),
    "GIF": ("gif", "image/gif"), "BMP": ("bmp", "image/bmp"),
    "TIFF": ("tiff", "image/tiff"),
}


def _q2(ns, local):
    return "{%s}%s" % (ns, local)


def _text_width_emu(body, at_index=None):
    """Usable text width in EMU from the applicable section's size/margins.

    With at_index, the first section ending at/after that body position
    governs (its sectPr describes the section containing the insertion);
    without, the final section is used. A4 fallback when absent."""
    sects = [(pos, el) for pos, el in enumerate(body)
             if etree.QName(el).localname == "sectPr"]
    width_twips, left_twips, right_twips = 11906, 1800, 1800
    if sects:
        if at_index is None:
            sect = sects[-1][1]
        else:
            sect = next((el for pos, el in sects if pos >= at_index), sects[-1][1])
        size = sect.find(qn("w:pgSz"))
        if size is not None and size.get(qn("w:w")):
            width_twips = int(size.get(qn("w:w")))
        margins = sect.find(qn("w:pgMar"))
        if margins is not None:
            if margins.get(qn("w:left")):
                left_twips = int(margins.get(qn("w:left")))
            if margins.get(qn("w:right")):
                right_twips = int(margins.get(qn("w:right")))
    usable = (width_twips - left_twips - right_twips) * 635
    return usable if usable > 0 else int(6.5 * 914400)


def _next_media_name(data, ext):
    numbers = []
    for name in data:
        if name.startswith("word/media/"):
            stem = os.path.splitext(os.path.basename(name))[0]
            if stem.startswith("image") and stem[5:].isdigit():
                numbers.append(int(stem[5:]))
    return "word/media/image%d.%s" % ((max(numbers) + 1) if numbers else 1, ext)


def _next_rid(rels_root):
    top = 0
    for rel in rels_root:
        rid = rel.get("Id") or ""
        if rid.startswith("rId") and rid[3:].isdigit():
            top = max(top, int(rid[3:]))
    return "rId%d" % (top + 1)


def _add_relationship(rels_root, rid, target):
    rel = etree.SubElement(rels_root, _q2(_NS_REL_PKG, "Relationship"))
    rel.set("Id", rid)
    rel.set("Type", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image")
    rel.set("Target", target)


def _ensure_content_type(types_root, ext, content_type):
    for default in types_root.iter(_q2(_NS_CT, "Default")):
        if (default.get("Extension") or "").lower() == ext.lower():
            return
    default = etree.SubElement(types_root, _q2(_NS_CT, "Default"))
    default.set("Extension", ext)
    default.set("ContentType", content_type)


def _css_length_px(value):
    """CSS length to px at 96 dpi (percentages/unknown units -> None)."""
    if not value:
        return None
    match = re.match(r"^\s*([\d.]+)\s*([a-z%]*)\s*$", value.strip())
    if not match:
        return None
    number, unit = float(match.group(1)), match.group(2)
    factors = {"": 1.0, "px": 1.0, "in": 96.0, "cm": 96 / 2.54, "mm": 96 / 25.4,
               "pt": 96 / 72.0, "pc": 16.0, "em": 16.0}
    return number * factors[unit] if unit in factors else None


def _svg_size_px(svg_bytes):
    """(width_px, height_px) of an SVG from its length attributes or viewBox."""
    root = etree.fromstring(svg_bytes)
    width = _css_length_px(root.get("width"))
    height = _css_length_px(root.get("height"))
    view_box = root.get("viewBox") or ""
    parts = view_box.replace(",", " ").split()
    if len(parts) == 4:
        try:
            vb_w, vb_h = float(parts[2]), float(parts[3])
        except ValueError:
            vb_w = vb_h = 0.0
        width = width if width else vb_w
        height = height if height else vb_h
    return (int(round(width)) if width else 640, int(round(height)) if height else 480)


def _rasterize_svg(svg_path):
    """PNG bytes for an SVG via LibreOffice/Inkscape when available, else None."""
    stem = os.path.splitext(os.path.basename(svg_path))[0]
    with tempfile.TemporaryDirectory(prefix="meikadocs-svg-") as folder:
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if soffice:
            try:
                subprocess.run([soffice, "--headless", "--convert-to", "png",
                                "--outdir", folder, os.path.abspath(svg_path)],
                               timeout=60, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, check=False)
            except Exception:
                pass
            produced = os.path.join(folder, stem + ".png")
            if os.path.isfile(produced):
                with open(produced, "rb") as fh:
                    return fh.read()
        inkscape = shutil.which("inkscape")
        if inkscape:
            produced = os.path.join(folder, stem + ".png")
            try:
                subprocess.run([inkscape, os.path.abspath(svg_path),
                                "--export-type=png", "--export-filename=" + produced],
                               timeout=60, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, check=False)
            except Exception:
                pass
            if os.path.isfile(produced):
                with open(produced, "rb") as fh:
                    return fh.read()
    return None


def _image_paragraph(cx, cy, embed_rid, filename, docpr_id, svg_rid=None):
    """One inline-picture paragraph (Word-style; no anchor/wrap elements)."""
    p = etree.Element(qn("w:p"))
    ppr = etree.SubElement(p, qn("w:pPr"))
    spacing = etree.SubElement(ppr, qn("w:spacing"))
    spacing.set(qn("w:line"), "240")
    spacing.set(qn("w:lineRule"), "auto")
    run = etree.SubElement(p, qn("w:r"))
    drawing = etree.SubElement(run, qn("w:drawing"))
    inline = etree.SubElement(drawing, _q2(_NS_WP, "inline"))
    for attr in ("distT", "distB", "distL", "distR"):
        inline.set(attr, "0")
    extent = etree.SubElement(inline, _q2(_NS_WP, "extent"))
    extent.set("cx", str(cx))
    extent.set("cy", str(cy))
    effects = etree.SubElement(inline, _q2(_NS_WP, "effectExtent"))
    for attr in ("l", "t", "r", "b"):
        effects.set(attr, "0")
    docpr = etree.SubElement(inline, _q2(_NS_WP, "docPr"))
    docpr.set("id", str(docpr_id))
    docpr.set("name", filename)
    docpr.set("descr", os.path.splitext(filename)[0])
    locks_owner = etree.SubElement(inline, _q2(_NS_WP, "cNvGraphicFramePr"))
    locks = etree.SubElement(locks_owner, _q2(_NS_A, "graphicFrameLocks"))
    locks.set("noChangeAspect", "1")
    graphic = etree.SubElement(inline, _q2(_NS_A, "graphic"))
    data_el = etree.SubElement(graphic, _q2(_NS_A, "graphicData"))
    data_el.set("uri", "http://schemas.openxmlformats.org/drawingml/2006/picture")
    pic = etree.SubElement(data_el, _q2(_NS_PIC, "pic"))
    nv = etree.SubElement(pic, _q2(_NS_PIC, "nvPicPr"))
    cnv = etree.SubElement(nv, _q2(_NS_PIC, "cNvPr"))
    cnv.set("id", str(docpr_id))
    cnv.set("name", filename)
    etree.SubElement(nv, _q2(_NS_PIC, "cNvPicPr"))
    fill = etree.SubElement(pic, _q2(_NS_PIC, "blipFill"))
    blip = etree.SubElement(fill, _q2(_NS_A, "blip"))
    blip.set(_q2(R_ID_NS, "embed"), embed_rid)
    stretch = etree.SubElement(fill, _q2(_NS_A, "stretch"))
    etree.SubElement(stretch, _q2(_NS_A, "fillRect"))
    if svg_rid is not None:
        ext_lst = etree.SubElement(blip, _q2(_NS_A, "extLst"))
        ext = etree.SubElement(ext_lst, _q2(_NS_A, "ext"))
        ext.set("uri", "{96DAC541-7B7A-43D3-8B79-37D633B846F1}")
        svg_blip = etree.SubElement(ext, _q2(_NS_ASVG, "svgBlip"))
        svg_blip.set(_q2(R_ID_NS, "embed"), svg_rid)
    spPr = etree.SubElement(pic, _q2(_NS_PIC, "spPr"))
    xfrm = etree.SubElement(spPr, _q2(_NS_A, "xfrm"))
    off = etree.SubElement(xfrm, _q2(_NS_A, "off"))
    off.set("x", "0")
    off.set("y", "0")
    ext_el = etree.SubElement(xfrm, _q2(_NS_A, "ext"))
    ext_el.set("cx", str(cx))
    ext_el.set("cy", str(cy))
    geom = etree.SubElement(spPr, _q2(_NS_A, "prstGeom"))
    geom.set("prst", "rect")
    etree.SubElement(geom, _q2(_NS_A, "avLst"))
    return p


def insert_image(docx_path, image_path, after_index, out=None, backup=True, timestamped=True,
                 position="after", max_width_fraction=1.0):
    """Insert an image as an inline own paragraph. Returns (backup_path, svg_only).

    Raster images keep their original bytes; SVGs are embedded with a PNG
    fallback (rasterized via LibreOffice/Inkscape when available). The
    picture is never upscaled and never wider than the text width.
    """
    from PIL import Image

    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    image_path = os.fspath(image_path)
    with open(image_path, "rb") as fh:
        raw = fh.read()
    is_svg = image_path.lower().endswith(".svg")
    specs = []          # (part_name, bytes, ext, content_type)
    svg_only = False
    if is_svg:
        width_px, height_px = _svg_size_px(raw)
        png_raw = _rasterize_svg(image_path)
        svg_name = _next_media_name(data, "svg")
        specs.append((svg_name, raw, "svg", "image/svg+xml"))
        if png_raw:
            specs.append((_next_media_name({**data, svg_name: b""}, "png"),
                          png_raw, "png", "image/png"))
        else:
            svg_only = True
    else:
        with Image.open(image_path) as img:
            fmt = img.format
            width_px, height_px = img.size
        if fmt not in _IMAGE_TYPES:
            raise ValueError("Unsupported image format: %s" % fmt)
        ext, ctype = _IMAGE_TYPES[fmt]
        specs.append((_next_media_name(data, ext), raw, ext, ctype))

    rels_raw = data.get("word/_rels/document.xml.rels")
    if rels_raw:
        rels_root = etree.fromstring(rels_raw)
    else:
        rels_root = etree.Element(_q2(_NS_REL_PKG, "Relationships"))
        infos.append(zipfile.ZipInfo("word/_rels/document.xml.rels"))
    types_root = etree.fromstring(data["[Content_Types].xml"])
    rids = {}
    for part_name, blob, ext, ctype in specs:
        rid = _next_rid(rels_root)
        _add_relationship(rels_root, rid, part_name.removeprefix("word/"))
        _ensure_content_type(types_root, ext, ctype)
        data[part_name] = blob
        infos.append(zipfile.ZipInfo(part_name))
        rids[ext] = rid
    svg_rid = rids.get("svg") if is_svg else None
    embed_rid = rids.get("png") or rids.get("svg") or next(iter(rids.values()))

    sect_pr = body.find(qn("w:sectPr"))
    limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
    base = max(0, min(int(after_index), limit))
    at = min(base + 1, limit) if position == "after" else base
    cx, cy = width_px * 9525, height_px * 9525
    max_cx = int(_text_width_emu(body, at) * max_width_fraction)
    if cx > max_cx:
        cy = int(cy * max_cx / cx)
        cx = max_cx
    docpr_id = 1
    for node in root.iter():
        if etree.QName(node).localname == "docPr" and (node.get("id") or "").isdigit():
            docpr_id = max(docpr_id, int(node.get("id")) + 1)
    paragraph = _image_paragraph(cx, cy, embed_rid, os.path.basename(image_path),
                                 docpr_id, svg_rid=svg_rid)
    body.insert(at, paragraph)

    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    data["word/_rels/document.xml.rels"] = etree.tostring(
        rels_root, xml_declaration=True, encoding="UTF-8", standalone=True)
    data["[Content_Types].xml"] = etree.tostring(
        types_root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup=backup, timestamped=timestamped)
    return backup_path, svg_only


def _plain_paragraph(text):
    """One plain (non-code) paragraph: Normal spacing, optional single run."""
    p = etree.Element(qn("w:p"))
    ppr = etree.SubElement(p, qn("w:pPr"))
    spacing = etree.SubElement(ppr, qn("w:spacing"))
    spacing.set(qn("w:line"), "240")
    spacing.set(qn("w:lineRule"), "auto")
    if text:
        run = etree.SubElement(p, qn("w:r"))
        t = etree.SubElement(run, qn("w:t"))
        t.set(XML_SPACE, "preserve")
        t.text = text
    return p


def insert_text(docx_path, text, after_index, out=None, backup=True, timestamped=True, position="after"):
    """Insert plain text lines as Normal paragraphs. Returns (count, backup_path).

    position="replace" swaps the paragraph at after_index for the new
    paragraphs, keeping its properties on the first inserted paragraph.
    """
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if text.endswith("\n"):
        lines = lines[:-1]
    paragraphs = [_plain_paragraph(line) for line in lines]
    sect_pr = body.find(qn("w:sectPr"))
    limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
    if position == "replace":
        base = max(0, min(int(after_index), limit - 1))
        old = body[base]
        old_ppr = old.find(qn("w:pPr")) if old.tag == qn("w:p") else None
        if paragraphs and old_ppr is not None:
            new_ppr = paragraphs[0].find(qn("w:pPr"))
            if new_ppr is not None:
                paragraphs[0].remove(new_ppr)
            paragraphs[0].insert(0, copy.deepcopy(old_ppr))
        body.remove(old)
        at = base
    else:
        base = max(0, min(int(after_index), limit))
        at = min(base + 1, limit) if position == "after" else base
    for offset, paragraph in enumerate(paragraphs):
        body.insert(at + offset, paragraph)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup=backup, timestamped=timestamped)
    return len(paragraphs), backup_path


def _make_table(rows, cols, text_width_twips, header):
    """A bordered table with an optional shaded header row."""
    tbl = etree.Element(qn("w:tbl"))
    tbl_pr = etree.SubElement(tbl, qn("w:tblPr"))
    tbl_w = etree.SubElement(tbl_pr, qn("w:tblW"))
    tbl_w.set(qn("w:w"), str(text_width_twips))
    tbl_w.set(qn("w:type"), "dxa")
    borders = etree.SubElement(tbl_pr, qn("w:tblBorders"))
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = etree.SubElement(borders, qn("w:" + side))
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "6")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "auto")
    layout = etree.SubElement(tbl_pr, qn("w:tblLayout"))
    layout.set(qn("w:type"), "fixed")
    grid = etree.SubElement(tbl, qn("w:tblGrid"))
    base_width = text_width_twips // cols
    widths = [base_width] * cols
    widths[0] += text_width_twips - base_width * cols
    for width in widths:
        col = etree.SubElement(grid, qn("w:gridCol"))
        col.set(qn("w:w"), str(width))
    for r in range(rows):
        tr = etree.SubElement(tbl, qn("w:tr"))
        for c in range(cols):
            tc = etree.SubElement(tr, qn("w:tc"))
            tc_pr = etree.SubElement(tc, qn("w:tcPr"))
            tc_w = etree.SubElement(tc_pr, qn("w:tcW"))
            tc_w.set(qn("w:w"), str(widths[c]))
            tc_w.set(qn("w:type"), "dxa")
            if header and r == 0:
                shd = etree.SubElement(tc_pr, qn("w:shd"))
                shd.set(qn("w:val"), "clear")
                shd.set(qn("w:color"), "auto")
                shd.set(qn("w:fill"), "D9D9D9")
            tc.append(_plain_paragraph(""))
    return tbl


def insert_table(docx_path, rows, cols, after_index, out=None, backup=True, timestamped=True,
                 position="after", header=True):
    """Insert a bordered rows x cols table. Returns the backup path."""
    rows, cols = int(rows), int(cols)
    if rows < 1 or cols < 1:
        raise ValueError("Table needs at least one row and one column.")
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    sect_pr = body.find(qn("w:sectPr"))
    limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
    base = max(0, min(int(after_index), limit))
    at = min(base + 1, limit) if position == "after" else base
    tbl = _make_table(rows, cols, _text_width_emu(body, at) // 635, header)
    body.insert(at, tbl)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup=backup, timestamped=timestamped)


def load(path, parts=None):
    """Read a .docx into (ZipInfo list, {name: bytes}). Validate the package.

    `parts` limits which members are decompressed (read-only callers that never write the package
    back); the default reads every part, which is what every saving path needs."""
    path = os.fspath(path)
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        names = [info.filename for info in infos]
        if "word/document.xml" not in names:
            raise ValueError("Not a valid .docx: word/document.xml is missing")
        if parts is not None:
            wanted = set(parts)
            names = [n for n in names if n in wanted]
        return infos, {name: z.read(name) for name in names}


# Every package part the read-only analysis (read_document + detector) can touch.
_READ_PARTS = ("word/document.xml", "word/styles.xml", "word/numbering.xml",
               "word/theme/theme1.xml")


_COMPRESSED_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico",
    ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm",
    ".mp3", ".m4a", ".aac", ".ogg", ".wav",  # wav sometimes compressed; safe to store
    ".zip", ".jar", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp",
}


def _is_compressed_media(name):
    return os.path.splitext(name.lower())[1] in _COMPRESSED_EXTS


def locks_present(path):
    """Editor lock files beside `path` (LibreOffice `.~lock.<name>#`,
    Word `~$<name>`): the file is likely open in another editor."""
    path = os.path.abspath(os.fspath(path))
    folder = os.path.dirname(path)
    base = os.path.basename(path)
    return [os.path.join(folder, name) for name in (".~lock.%s#" % base, "~$%s" % base)
            if os.path.isfile(os.path.join(folder, name))]


def _raise_if_locked(path):
    locks = locks_present(path)
    if locks:
        raise PermissionError("Document appears open in another editor (lock file: %s)"
                              % ", ".join(os.path.basename(p) for p in locks))


def _preserve_mode(tmp, target):
    """Give the temp file the target's permission bits (mkstemp makes 0600)."""
    if os.name == "nt":
        return
    try:
        mode = stat.S_IMODE(os.stat(target).st_mode) if os.path.exists(target) else 0o644
        os.chmod(tmp, mode)
    except OSError:
        pass


def save(path, infos, data):
    """Write the package atomically, preserving per-entry ZIP metadata."""
    target = os.path.abspath(os.fspath(path))
    _raise_if_locked(target)
    directory = os.path.dirname(target) or "."
    fd, tmp = tempfile.mkstemp(prefix=".meikadocs-", suffix=".tmp", dir=directory)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for info in infos:
                entry = zipfile.ZipInfo(info.filename)
                entry.date_time = info.date_time
                entry.compress_type = (
                    zipfile.ZIP_STORED if _is_compressed_media(info.filename)
                    else zipfile.ZIP_DEFLATED)
                entry.external_attr = info.external_attr
                entry.internal_attr = info.internal_attr
                entry.flag_bits = info.flag_bits
                entry.comment = info.comment
                entry.extra = info.extra
                entry.create_system = info.create_system
                entry.create_version = info.create_version
                entry.extract_version = info.extract_version
                z.writestr(entry, data[info.filename])
        _preserve_mode(tmp, target)
        os.replace(tmp, target)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def create_backup(source, label="change", folder=None):
    """Keep a timestamped copy in a 'backups' folder next to the document."""
    source = os.fspath(source)
    if folder is None:
        folder = os.path.join(os.path.dirname(os.path.abspath(source)), "backups")
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in label)[:40]
    base = os.path.basename(source)
    path = os.path.join(folder, "%s.bak-%s-%s" % (base, stamp, safe))
    number = 1
    while os.path.exists(path):
        path = os.path.join(folder, "%s.bak-%s-%s-%d" % (base, stamp, safe, number))
        number += 1
    shutil.copyfile(source, path)
    return path


def list_backups(path):
    """Return backup files for path, newest first, with metadata."""
    path = os.fspath(path)
    folder = os.path.join(os.path.dirname(os.path.abspath(path)), "backups")
    base = os.path.basename(path)
    result = []
    latest = path + ".bak"
    if os.path.isfile(latest):
        result.append({"path": latest, "name": os.path.basename(latest),
                       "label": "latest", "time": os.path.getmtime(latest)})
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            full = os.path.join(folder, name)
            if not os.path.isfile(full) or not name.startswith(base + ".bak-"):
                continue
            stamp, _, label = name[len(base) + len(".bak-"):].rpartition("-")
            try:
                when = datetime.datetime.strptime(stamp, "%Y%m%d-%H%M%S-%f").timestamp()
            except ValueError:
                when = os.path.getmtime(full)
            result.append({"path": full, "name": name,
                           "label": label or "backup", "time": when})
    return sorted(result, key=lambda item: item["time"], reverse=True)


def _write_document(docx_path, root, infos, data, out, backup):
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup)


def copy_paragraph_format(docx_path, source_index, target_indexes,
                          out=None, backup=True):
    """Copy paragraph style, numbering and run formatting; keep target text."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or not 0 <= source_index < len(body):
        raise ValueError("Source paragraph out of range")
    source = body[source_index]
    sppr = source.find(qn("w:pPr"))
    style = sppr.find(qn("w:pStyle")) if sppr is not None else None
    numpr = sppr.find(qn("w:numPr")) if sppr is not None else None
    runs = source.findall(qn("w:r"))
    rpr = runs[0].find(qn("w:rPr")) if runs else None
    changed = 0
    for index in target_indexes:
        if not 0 <= index < len(body) or index == source_index or body[index].tag != qn("w:p"):
            continue
        p = body[index]
        ppr = p.find(qn("w:pPr"))
        if ppr is None:
            ppr = etree.Element(qn("w:pPr"))
            p.insert(0, ppr)
        for child in list(ppr):
            if child.tag in (qn("w:pStyle"), qn("w:numPr")):
                ppr.remove(child)
        if style is not None:
            ppr.insert(0, copy.deepcopy(style))
        if numpr is not None:
            _insert_in_ppr_order(ppr, copy.deepcopy(numpr))
        if rpr is not None:
            for run in p.findall(qn("w:r")):
                old = run.find(qn("w:rPr"))
                if old is not None:
                    run.remove(old)
                run.insert(0, copy.deepcopy(rpr))
        changed += 1
    if not changed:
        return 0, None
    backup_path = _write_document(docx_path, root, infos, data, out, backup)
    return changed, backup_path


def replace_text(docx_path, old, new, out=None, backup=True, match_case=False):
    """Replace text while preserving run order, tabs, breaks and embedded objects."""
    if not old:
        raise ValueError("Search text cannot be empty")
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    flags = 0 if match_case else re.IGNORECASE
    pattern = re.compile(re.escape(old), flags)
    changed = 0
    for paragraph in root.iter(qn("w:p")):
        runs = paragraph.findall(qn("w:r"))
        nodes = [node for run in runs for node in run.findall(qn("w:t"))]
        original = "".join(node.text or "" for node in nodes)
        matches = list(pattern.finditer(original))
        if not matches:
            continue
        matched = [False] * len(original)
        starts = set()
        for match in matches:
            starts.add(match.start())
            for i in range(match.start(), match.end()):
                matched[i] = True
        rebuilt = []
        index = 0
        for node in nodes:
            text = node.text or ""
            new_text = ""
            for local, char in enumerate(text):
                global_index = index + local
                if global_index in starts:
                    new_text += new
                if not matched[global_index]:
                    new_text += char
            rebuilt.append(new_text)
            index += len(text)
        for node, text in zip(nodes, rebuilt):
            node.text = text
        changed += 1
    if not changed:
        return 0, None
    backup_path = _write_document(docx_path, root, infos, data, out, backup)
    return changed, backup_path


def _finish_write(docx_path, target, infos, data, backup, timestamped=True):
    """Keep backups (latest .bak plus timestamped copy), then write atomically.

    With timestamped, the .bak is a hardlink to the timestamped copy
    (one copy instead of two); without, only the .bak copy is made
    (callers that already recorded a history snapshot pass False)."""
    docx_path = os.fspath(docx_path)
    target = os.fspath(target) if target is not None else target
    _raise_if_locked(target)  # before any backup churn on a refused write
    backup_path = None
    if backup and os.path.abspath(target) == os.path.abspath(docx_path):
        backup_path = docx_path + ".bak"
        if timestamped:
            stamp_path = create_backup(docx_path, "before-change")
            try:
                if os.path.exists(backup_path):
                    os.unlink(backup_path)
                os.link(stamp_path, backup_path)
            except OSError:
                shutil.copyfile(docx_path, backup_path)
        else:
            shutil.copyfile(docx_path, backup_path)
    save(target, infos, data)
    return backup_path


def copy_document(source, dest, ignore_locks=False):
    """Atomically copy the current document to a new path ("Save As")."""
    if not os.path.isfile(source):
        raise FileNotFoundError("Document not found: " + source)
    if os.path.abspath(source) == os.path.abspath(dest):
        return False
    if not ignore_locks:
        _raise_if_locked(dest)
    directory = os.path.dirname(os.path.abspath(dest)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".meikadocs-", suffix=".tmp", dir=directory)
    os.close(fd)
    try:
        shutil.copyfile(source, tmp)
        _preserve_mode(tmp, dest)
        os.replace(tmp, dest)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return True


def open_document(path):
    """Open a document in the OS default application."""
    path = os.fspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    system = platform.system()
    if system == "Windows":
        os.startfile(path)  # noqa: S606
    elif system == "Darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
    return path


def save_current(path):
    """Atomically re-save the current document to its own path."""
    infos, data = load(path)
    save(path, infos, data)


THEME_PART = "word/theme/theme1.xml"


def _theme_fonts(data):
    """Theme latin typefaces keyed by theme-font slot name (major/minor × script)."""
    raw = data.get(THEME_PART) if data else None
    if not raw:
        return {}
    try:
        root = etree.fromstring(raw)
    except Exception:
        return {}
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    scheme = root.find(".//%sfontScheme" % a)
    if scheme is None:
        return {}
    out = {}
    for slot, tag in (("major", "majorFont"), ("minor", "minorFont")):
        latin = scheme.find("%s%s/%slatin" % (a, tag, a))
        typeface = latin.get("typeface") if latin is not None else None
        if typeface:
            for suffix in ("Ascii", "HAnsi", "EastAsia", "Cs"):
                out[slot + suffix] = typeface
    return out


def read_style_fonts(data, root=None):
    """Map styleId -> (font name, size in half-points) from styles.xml.

    Fonts/sizes inherit through `w:basedOn` chains; theme font references
    (`w:asciiTheme="majorHAnsi"` etc.) resolve via theme1.xml when present."""
    if root is None:
        if STYLES_PART not in data:
            return {}
        root = etree.fromstring(data[STYLES_PART])
    theme_fonts = _theme_fonts(data)
    raw = {}
    for style in root.iter(qn("w:style")):
        sid = style.get(qn("w:styleId"))
        if not sid:
            continue
        based_on = style.find(qn("w:basedOn"))
        base = based_on.get(qn("w:val")) if based_on is not None else None
        rpr = style.find(qn("w:rPr"))
        font, size = None, None
        if rpr is not None:
            fonts = rpr.find(qn("w:rFonts"))
            if fonts is not None:
                # OOXML: a theme attribute supersedes the direct font for
                # the same script; direct fonts remain the fallback.
                font = (theme_fonts.get(fonts.get(qn("w:asciiTheme")))
                        or fonts.get(qn("w:ascii"))
                        or theme_fonts.get(fonts.get(qn("w:hAnsiTheme")))
                        or fonts.get(qn("w:hAnsi"))
                        or theme_fonts.get(fonts.get(qn("w:eastAsiaTheme")))
                        or theme_fonts.get(fonts.get(qn("w:csTheme"))))
            sz = rpr.find(qn("w:sz"))
            if sz is not None and sz.get(qn("w:val")):
                size = int(sz.get(qn("w:val")))
        raw[sid] = (font, size, base)
    resolved = {}

    def _resolve(sid, seen=()):
        if sid in resolved:
            return resolved[sid]
        font, size, base = raw.get(sid, (None, None, None))
        bfont = bsize = None
        if base and base in raw and base not in seen:
            bfont, bsize = _resolve(base, seen + (sid,))
        resolved[sid] = (font or bfont, size if size is not None else bsize)
        return resolved[sid]

    return {sid: _resolve(sid) for sid in raw}


MONO_FONT_HINTS = ("mono", "courier", "consol", "menlo", "monaco", "fira", "jetbrains",
                   "cascadia", "liberation mono", "dejavu sans mono", "source code")
CODE_FONTS = {
    "Consolas", "Courier New", "DejaVu Sans Mono", "Liberation Mono", "Menlo",
    "Monaco", "Monospace", "Courier", "Source Code", "SourceCode Pro",
    "Fira Code", "Fira Mono", "JetBrains Mono", "Cascadia Code", "Cascadia Mono",
    "Lucida Console", "Lucida Sans Typewriter", "Andale Mono", "PT Mono",
}

# 8.4: single scoring config. Content has the largest weight; no single weak
# signal passes alone. Values chosen from tests/corpus.py (see corpus report).
DETECTION_WEIGHTS = {
    "content": 0.55,
    "monospace": 0.18,
    "size_smaller": 0.12,
    "color": 0.12,
    "style": 0.10,
    "shading": 0.10,
    "border": 0.06,
    "one_cell_table": 0.10,
    "tight_spacing": 0.05,
    "consistency": 0.07,
    "leading_whitespace": 0.05,
    "neighbour_code": 0.25,      # same look as an adjacent strong code paragraph (pass, }, output lines)
}
DETECTION_THRESHOLD = 0.35
STRONG_CODE = 0.5
CODE_STYLE_HINTS = ("code", "source", "preformatted", "listing", "verbatim")


def _para_text(p, cache=None):
    """Text the detector reads (noise-stripped). `cache`, when given, is a per-call
    {id: (element, text)} memo scoped to ONE detect pass; nothing crosses documents."""
    if cache is not None:
        entry = cache.get(id(p))
        if entry is not None and entry[0] is p:
            return entry[1]
    result = _para_text_compute(p)
    if cache is not None:
        cache[id(p)] = (p, result)
    return result


def _para_text_compute(p):
    """Text the detector reads: like paragraph_lines_text but without footnote marks, superscripts and
    page-number fields, so a "2" or a page number can neither make nor hide a code line."""
    if _has_noise_ref(p):
        return paragraph_lines_text(p, skip=_noise_elements(p))
    return paragraph_lines_text(p)


_FORMAT_MEMO = contextvars.ContextVar("para_format_memo", default=None)


def _para_format(p):
    """(largest w:sz, first non-auto colour, set of non-auto colours) from ONE walk over the run properties.
    Inside a detect pass the result is remembered per paragraph (a context variable, so it is thread-safe
    and never survives the pass)."""
    memo = _FORMAT_MEMO.get()
    if memo is not None:
        hit = memo.get(id(p))
        if hit is not None and hit[0] is p:
            return hit[1]
    size, first, colors = None, None, set()
    sz_tag, color_tag, rpr_tag = qn("w:sz"), qn("w:color"), qn("w:rPr")
    val = qn("w:val")
    for rpr in p.iter(rpr_tag):
        sz = rpr.find(sz_tag)
        if sz is not None and sz.get(val):
            try:
                number = int(sz.get(val))
                size = number if size is None or number > size else size
            except ValueError:
                pass
        col = rpr.find(color_tag)
        if col is not None and col.get(val) and col.get(val).lower() != "auto":
            upper = col.get(val).upper()
            colors.add(upper)
            if first is None:
                first = upper
    result = (size, first, colors)
    if memo is not None:
        memo[id(p)] = (p, result)
    return result


def _para_size(p):
    return _para_format(p)[0]


def _para_color(p):
    return _para_format(p)[1]


def _para_colors(p):
    return set(_para_format(p)[2])


def _monospace(p, context):
    fonts = set()
    for rpr in p.iter(qn("w:rPr")):
        rf = rpr.find(qn("w:rFonts"))
        if rf is not None:
            for attr in ("ascii", "hAnsi", "cs"):
                v = rf.get(qn("w:" + attr))
                if v:
                    fonts.add(v)
    ppr = p.find(qn("w:pPr"))
    if ppr is not None:
        rpr = ppr.find(qn("w:rPr"))
        if rpr is not None:
            rf = rpr.find(qn("w:rFonts"))
            if rf is not None:
                for attr in ("ascii", "hAnsi", "cs"):
                    v = rf.get(qn("w:" + attr))
                    if v:
                        fonts.add(v)
        pstyle = ppr.find(qn("w:pStyle"))
        if pstyle is not None and context and pstyle.get(qn("w:val")) in context.style_fonts:
            f = context.style_fonts[pstyle.get(qn("w:val"))][0]
            if f:
                fonts.add(f)
    return any(f in CODE_FONTS or any(k in f.lower() for k in MONO_FONT_HINTS) for f in fonts)


def _shaded(p):
    for el in [p] + list(p.iter()):
        if el.tag == qn("w:shd"):
            fill = el.get(qn("w:fill"))
            if fill and fill.lower() not in ("auto", "clear", "none", "transparent", "ffffff", "000000"):
                return True
    return False


def _bordered(p):
    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        return False
    for name in ("w:pBdr",):
        if ppr.find(qn(name)) is not None:
            return True
    return False


def _leading_whitespace(p, text=None):
    text = _para_text(p) if text is None else text
    stripped = text.lstrip(" \t")
    return len(text) != len(stripped) and bool(stripped)


_CODE_START = re.compile(
    r"""^\s*(
        def\s+\w+\s*\(|class\s+\w+\s*[(:{]?|import\s+[\w.*{]|from\s+[\w.]+\s+import\b|
        elif\b.*:\s*$|else\s*:|else\s*\{|\}\s*else\b|try\s*[:{]|except\b.*:\s*$|finally\s*[:{]|
        if\s*\(|if\s+.+:\s*$|for\s*\(|for\s+[\w,() ]+\s+in\s+.+:\s*$|while\s*\(|while\s+.+:\s*$|
        with\s+.+:\s*$|return\b\s*[\w(\[{'"\-]|return\s*;?\s*$|raise\s+\w|assert\s+\w|yield\b|lambda\b|
        pass\s*$|break\s*;?\s*$|continue\s*;?\s*$|
        @[\w.]+(?:\(.*\))?\s*$|\#include\b|\#define\b|function\s*\w*\s*\(|(const|let|var)\s+\w+\s*=|
        (public|private|protected|static)\s+[\w<]|
        (select|insert\s+into|update|delete\s+from|create\s+(table|index)|alter\s+table|drop\s+table)\b.*(\bfrom\b|\binto\b|\bset\b|\btable\b|\bindex\b)|
        (echo|cd|git|npm|pip3?|sudo|apt(-get)?|mkdir|chmod|export|python3?)\s+[-\w./~$]|
        (print|printf|console\.log|System\.out\.println?)\s*\(|
        [\w.\[\]'"]+\s*(=|\+=|-=|\*=|/=)(?!=)\s*\S|
        [\w.]+\([^()]*\)\s*;?\s*(\#.*|//.*)?$|
        [{}\[\]]\s*[;,]?\s*$|\)\s*[;{:]?\s*$
    )""", re.X | re.I)
_KEYWORD_START = re.compile(
    r"^\s*(def\s+\w+\s*\(|class\s+\w+|import\s+[\w.*{]|from\s+[\w.]+\s+import\b|elif\b.*:\s*$|else\s*:|"
    r"try\s*:|except\b.*:\s*$|finally\s*:|with\s+.+:\s*$|raise\s+\w|assert\s+\w|pass\s*$|break\s*;?\s*$|"
    r"continue\s*;?\s*$|@\w+\s*$|\#include\b|function\s*\w*\s*\()", re.I)
_COMMENT_START = re.compile(r"^\s*(\#|//|--\s|/\*|\*\s|<!--)\s*\S")
_LIST_PREFIX = re.compile(r"^\s*(\d+[.)]|[A-Za-z][.)]|[\u25cf\u25cb\u2022\u25aa\u25a0\u2013\-*])\s+[A-Za-z(]")
_CODE_PUNCT = re.compile(r"[={}\[\];]|->|=>|\w\(|::|\+\+|&&|\|\|")
_PLAIN_WORD = re.compile(r"^[^\W\d_]{2,}[.,:;!?]?$")


@functools.lru_cache(maxsize=8192)
def _sentence_like(text):
    """True for a line shaped like a sentence: several plain words and no code punctuation."""
    s = text.strip()
    tokens = s.split()
    if len(tokens) < 4 or _KEYWORD_START.match(s):
        return False
    if s.endswith(":") and re.match(r"(for|while|if|elif|with|except)\b", s):
        return False                     # `for item in items:` is a statement (prose capitalises: "If ...")
    plain = sum(1 for t in tokens if _PLAIN_WORD.match(t))
    return plain / len(tokens) >= 0.6 and not _CODE_PUNCT.search(s)


_SQL_START = re.compile(
    r"^\s*(SELECT\b|FROM\s+\w|WHERE\s+\w|JOIN\s+\w|(LEFT|RIGHT|INNER|OUTER)\s+JOIN\b|GROUP\s+BY\b|"
    r"ORDER\s+BY\b|HAVING\s+\w|INSERT\s+INTO\b|UPDATE\s+\w+\s+SET\b|DELETE\s+FROM\b|"
    r"CREATE\s+(TABLE|INDEX|VIEW|DATABASE)\b|ALTER\s+TABLE\b|DROP\s+(TABLE|INDEX|VIEW)\b|VALUES\s*\()")
_MARKUP_LINE = re.compile(r"^\s*(<[!?/]?[A-Za-z][^<>]*>.*|<[!?/]?[A-Za-z][^<>]*)$")
_SHELL_PROMPT = re.compile(r"^\s*(\$\s+[a-z./~]|>>>\s+\S|\.\.\.\s+\S)")
_WEAK_SQL = re.compile(r"^\s*(FROM|WHERE|JOIN|HAVING|VALUES)\b")
_SHELL_CMD = re.compile(
    r"^\s*(pip3?|npm|npx|yarn|git|sudo|cd|ls|mkdir|rm|cp|mv|cat|echo|python3?|java|javac|node|docker|"
    r"apt(-get)?|brew|cargo|curl|wget|chmod|export|source|make|gcc|dotnet)\s+[-./~$\w]\S*")
_CONFIG_KEY = re.compile(r"^\s*(-\s+)?[a-z_][\w.-]*\s*:(\s+\S.{0,40})?$")


_CLOSER_ONLY = re.compile(r"^[\]\)\}]+[;,]?$")


def _line_content(s):
    s = s.strip()
    if _CLOSER_ONLY.match(s):
        return 0.7
    if _SQL_START.match(s):
        weak = _WEAK_SQL.match(s)
        if not weak or ((len(s.split()) <= 4 or re.search(r"[=.(,;<>]", s)) and "?" not in s
                        and not (s.endswith(".") and len(s.split()) > 4)):
            return 0.75
    if _MARKUP_LINE.match(s):
        return 0.75
    if _SHELL_PROMPT.match(s):
        return 0.8
    if _SHELL_CMD.match(s) and not s.endswith("."):
        return 0.7
    if _CONFIG_KEY.match(s) and len(s.split()) <= 4:
        return 0.45
    return None


def _content_score(text):
    """Average line evidence for a paragraph that holds several lines (Shift+Enter)."""
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if len(lines) > 1:
        return sum(_content_score_line(ln) for ln in lines) / len(lines)
    return _content_score_line(text)


def _strip_invisible_prefix(text):
    """Drop leading icon-font/format/control characters (U+E000..U+F8FF etc.).

    PDF-to-DOCX conversions often prefix code lines with a private-use glyph from
    an icon font; the anchored code patterns must see the real first character."""
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in "\t\n\r":
            break
        if unicodedata.category(ch) in ("Co", "Cf", "Cc"):
            i += 1
            continue
        break
    return text[i:]


@functools.lru_cache(maxsize=8192)
def _content_score_line(text):
    """0..1 evidence that a line is code, language neutral: statement shapes (keyword + the
    punctuation that goes with it, assignments, calls, braces, comment markers) against the shape of
    a sentence (several plain words, no code punctuation, a list marker or a capitalised sentence)."""
    s = _strip_invisible_prefix(text.strip())
    if not s:
        return 0.0
    tokens = s.split()
    sentence_like = _sentence_like(s)
    if _COMMENT_START.match(s):
        return 0.7                           # comment text is prose but the marker is code
    shaped = _line_content(s)
    if shaped is not None and not (s.endswith(".") and len(tokens) > 6):
        return shaped
    score = 0.0
    if _CODE_START.match(s):
        score += 0.55
        if not sentence_like:
            score += 0.15
    if s[-1] in "{;" or s.endswith(("});", "};", ");", "=>", ") {")):
        score += 0.25
    if s[-1] == ":" and len(tokens) <= 8 and not sentence_like:
        score += 0.15
    if _CODE_PUNCT.search(s) and not sentence_like:
        score += min(0.25, 0.08 * len(_CODE_PUNCT.findall(s)))
    symbols = sum(1 for ch in s if not ch.isalnum() and not ch.isspace())
    score += min(0.15, symbols / max(1, len(s)))
    if sentence_like:
        score *= 0.25
    if _LIST_PREFIX.match(s) and score < 0.6:
        score *= 0.5
    return max(0.0, min(1.0, score))


def _is_noise_paragraph(text, context):
    """A pasted running header: the same non-code sentence repeated three or more times. A repeated
    one-word code line such as `pass` or `}` is code, never noise."""
    stripped = text.strip()
    if not stripped:
        return False
    if context.repeated.get(stripped, 0) < 3:
        return False
    words = stripped.split()
    if len(words) < 2 or _CODE_START.match(stripped) or _COMMENT_START.match(stripped):
        return False
    return _content_score(stripped) < 0.3


_NOISE_FIELD = re.compile(r"\b(PAGE|NUMPAGES|SECTIONPAGES|NUMWORDS)\b")


def _is_superscript_run(run):
    rpr = run.find(qn("w:rPr"))
    va = rpr.find(qn("w:vertAlign")) if rpr is not None else None
    return va is not None and va.get(qn("w:val")) == "superscript"


def _noise_elements(p):
    """Set of elements whose text is page furniture rather than content.

    Elements are held by reference (lxml proxies can be recycled, so id() is not
    safe): superscript runs (footnote and reference marks), footnote/endnote
    references, and the result of PAGE/NUMPAGES fields."""
    skip = set()
    for run in p.iter(qn("w:r")):
        if _is_superscript_run(run) or run.find(qn("w:footnoteReference")) is not None \
                or run.find(qn("w:endnoteReference")) is not None:
            skip.update(run.iter())
    for fld in p.iter(qn("w:fldSimple")):
        if _NOISE_FIELD.search(fld.get(qn("w:instr")) or ""):
            skip.update(fld.iter())
    stack = []                                   # complex fields: begin ... instrText ... separate ... end
    for el in p.iter(qn("w:fldChar"), qn("w:instrText"), qn("w:t")):
        if el.tag == qn("w:fldChar"):
            kind = el.get(qn("w:fldCharType"))
            if kind == "begin":
                stack.append({"instr": "", "noise": False})
            elif kind == "separate" and stack:
                stack[-1]["noise"] = bool(_NOISE_FIELD.search(stack[-1]["instr"]))
            elif kind == "end" and stack:
                stack.pop()
        elif el.tag == qn("w:instrText") and stack:
            stack[-1]["instr"] += el.text or ""
        elif any(f["noise"] for f in stack):
            skip.add(el)
    return skip


def _has_noise_ref(p):
    """True when the paragraph holds a footnote/endnote reference, a superscript run or a page field."""
    footnote, endnote = qn("w:footnoteReference"), qn("w:endnoteReference")
    run, instr, simple = qn("w:r"), qn("w:instrText"), qn("w:fldSimple")
    for el in p.iter(footnote, endnote, run, instr, simple):
        tag = el.tag
        if tag == footnote or tag == endnote:
            return True
        if tag == run:
            if _is_superscript_run(el):
                return True
        elif tag == instr:
            if el.text and _NOISE_FIELD.search(el.text):
                return True
        elif _NOISE_FIELD.search(el.get(qn("w:instr")) or ""):
            return True
    return False


class _DetectContext:
    def __init__(self):
        self.body_font_size = None
        self.body_color = None
        self.body_spacing = None
        self.repeated = {}
        self.style_fonts = {}
        self.style_names = {}
        self.manual_code = set()
        self.manual_not_code = set()
        self.learned_colors = set()
        self.learned_size = None
        # per-paragraph neighbour signals filled during scoring
        self.neighbor_props = {}
        self.para_text_cache = {}


def _build_detect_context(data, body):
    ctx = _DetectContext()
    children = list(body)
    size_counts = {}
    color_counts = {}
    spacing = []
    repeated = {}
    try:
        if STYLES_PART in data:
            sroot = etree.fromstring(data[STYLES_PART])
            ctx.style_fonts = read_style_fonts(data, sroot)
            for st in sroot.iter(qn("w:style")):
                sid = st.get(qn("w:styleId"))
                nm = st.find(qn("w:name"))
                if sid:
                    ctx.style_names[sid] = (nm.get(qn("w:val")) if nm is not None else sid)
    except Exception:
        pass
    for p in children:
        if p.tag != qn("w:p"):
            continue
        text = _para_text(p, ctx.para_text_cache)
        if text.strip():
            repeated[text.strip()] = repeated.get(text.strip(), 0) + 1
        sz = _para_size(p)
        n = max(1, len(text))
        if sz is not None:
            size_counts[sz] = size_counts.get(sz, 0) + n
        col = _para_color(p)
        if col:
            color_counts[col] = color_counts.get(col, 0) + n
        ppr = p.find(qn("w:pPr"))
        if ppr is not None:
            sp = ppr.find(qn("w:spacing"))
            if sp is not None and sp.get(qn("w:before")):
                try:
                    spacing.append(int(sp.get(qn("w:before"))))
                except ValueError:
                    pass
    if size_counts:
        ctx.body_font_size = max(size_counts, key=size_counts.get)
    if color_counts:
        ctx.body_color = max(color_counts, key=color_counts.get)
    if spacing:
        spacing.sort()
        ctx.body_spacing = spacing[len(spacing) // 2]
    ctx.repeated = repeated
    ctx.manual_code = set(_MANUAL_CODE)
    ctx.manual_not_code = set(_MANUAL_NOT_CODE)
    return ctx


def _score_additive_signals(p, context, text, content, mono, shaded, pstyle_val):
    """Additive detector signals in their established order (do not reorder)."""
    score = 0.0
    w = DETECTION_WEIGHTS
    score += w["content"] * content
    if mono:
        score += w["monospace"]
    # size smaller than body (hint only, no fixed point values)
    sz = _para_size(p)
    if sz is not None and context.body_font_size and sz <= context.body_font_size - 2:
        score += w["size_smaller"]
    # colour (relative to the document's own body colour, no palette): several distinct non-body colours
    # inside one short paragraph is what syntax colouring looks like; neighbours sharing them confirm it
    own = {c for c in _para_colors(p) if c != context.body_color}
    if len(own) >= 2:
        score += w["color"]
    elif len(own) == 1:
        score += w["color"] * 0.3
    if len(context.neighbor_props.get(id(p), {}).get("colors", set())) >= 3 and own:
        score += w["color"] * 0.3
    # learned from manual marks: same size and colour set as a paragraph the user called code
    if context.learned_size is not None and sz == context.learned_size:
        score += w["consistency"] * 0.5
    if context.learned_colors and own & context.learned_colors:
        score += w["consistency"] * 0.5
    # style name hints
    style_name = ""
    if pstyle_val:
        style_name = (context.style_names.get(pstyle_val, pstyle_val) or "").lower()
    style_hit = any(h in style_name for h in CODE_STYLE_HINTS)
    id_hit = bool(pstyle_val) and any(h in pstyle_val.lower() for h in CODE_STYLE_HINTS)
    if style_hit or id_hit:
        score += w["style"]
    if shaded:
        score += w["shading"]
    if _bordered(p):
        score += w["border"]
    # tight spacing relative to body spacing
    ppr2 = p.find(qn("w:pPr"))
    if ppr2 is not None and context.body_spacing:
        sp = ppr2.find(qn("w:spacing"))
        if sp is not None and sp.get(qn("w:line")) is not None:
            try:
                if int(sp.get(qn("w:line"))) <= context.body_spacing:
                    score += w["tight_spacing"]
            except ValueError:
                pass
    # leading whitespace differs from body
    if _leading_whitespace(p, text):
        score += w["leading_whitespace"]
    # neighbour consistency (size/spacing/colour) - consistency counts more
    if context.neighbor_props.get(id(p), {}).get("consistent"):
        score += w["consistency"]
    return score


def _score_caps(p, text, content, mono, shaded, pstyle_val, score):
    """Prose guards: cap inline-code and numbered-prose paragraphs below threshold."""
    # inline code NOT a block: monospace under 50% of a prose paragraph
    if mono and content < 0.2 and not shaded and pstyle_val != "CodeBlock":
        total_len = len(text)
        mono_len = 0
        for r in p.findall(qn("w:r")):
            rpr = r.find(qn("w:rPr"))
            rf = rpr.find(qn("w:rFonts")) if rpr is not None else None
            if rf is not None:
                v = rf.get(qn("w:ascii")) or rf.get(qn("w:hAnsi")) or ""
                if v in CODE_FONTS or "mono" in v.lower() or "courier" in v.lower():
                    mono_len += len("".join(t.text or "" for t in r.findall(qn("w:t"))))
        if total_len and mono_len / total_len < 0.5 and content < 0.2:
            score = min(score, DETECTION_THRESHOLD - 0.01)
    # numbered/bulleted prose list is not code
    ppr2 = p.find(qn("w:pPr"))
    if ppr2 is not None and ppr2.find(qn("w:numPr")) is not None and content < 0.25:
        score = min(score, DETECTION_THRESHOLD - 0.01)
    return score


def _code_score(p, context):
    """8.4: 0..1 score for a single paragraph. 1.0 certain for CodeBlock or shaded+monospace."""
    if p.tag != qn("w:p"):
        return 0.0
    ppr = p.find(qn("w:pPr"))
    pstyle_val = None
    if ppr is not None:
        ps = ppr.find(qn("w:pStyle"))
        pstyle_val = ps.get(qn("w:val")) if ps is not None else None
    if pstyle_val == "CodeBlock":
        return 1.0
    text = _para_text(p, context.para_text_cache if context is not None else None)
    if not text.strip():
        return 0.0
    mono = _monospace(p, context)
    shaded = _shaded(p)
    if shaded and mono:
        return 1.0
    content = _content_score(text)
    score = _score_additive_signals(p, context, text, content, mono, shaded, pstyle_val)
    score = _score_caps(p, text, content, mono, shaded, pstyle_val, score)
    # manual session controls on top
    if p in context.manual_code:
        return 1.0
    if p in context.manual_not_code:
        return 0.0
    return max(0.0, min(1.0, score))


def _look_alike(a, b, body_size, ctx=None):
    """Same run size and paragraph style, and that size sits below the document body size (or both are
    set in a fixed-pitch font)."""
    sa, sb = _para_size(a), _para_size(b)
    if sa is None or sa != sb:
        return False

    def style(p):
        ppr = p.find(qn("w:pPr"))
        ps = ppr.find(qn("w:pStyle")) if ppr is not None else None
        return ps.get(qn("w:val")) if ps is not None else None
    if style(a) != style(b):
        return False
    if body_size and sa <= body_size - 2:
        return True
    return ctx is not None and _monospace(a, ctx) and _monospace(b, ctx)


def detect_code_block_ranges(data, context=None, manual_code=(), manual_not_code=(), root=None):
    """8.4: group scored members into (start,count) blocks; bridge one empty/noise gap;
    drop noise; return (ranges, noise_indexes, member_indexes, scores).
    `root` is an already parsed document.xml (saves a second parse)."""
    token = _FORMAT_MEMO.set({})
    try:
        return _detect_code_block_ranges(data, context, manual_code, manual_not_code, root)
    finally:
        _FORMAT_MEMO.reset(token)         # the memo holds elements: never let it outlive the pass


def _para_style_id(p):
    ppr = p.find(qn("w:pPr"))
    node = ppr.find(qn("w:pStyle")) if ppr is not None else None
    return node.get(qn("w:val")) if node is not None else None


OUTPUT_LABEL_MAX = 60          # a caption between a listing and its output ("Output:", "Hasil:") is short
OUTPUT_MIN_LINES = 3


def _prose_line(text):
    """Prose for the output-run rule: a sentence, or a short line of plain words with no
    digit and no code punctuation ("is explained in", "the next section"). Output lines
    usually carry a number or a symbol ("Total: 10", "KeyError: 'x'")."""
    s = text.strip()
    if not s:
        return False
    if _sentence_like(s):
        return True
    if re.search(r"\d", s) or re.search(r"[=_{}\[\]();<>/\\|&*#@$%^~+]", s):
        return False
    words = s.split()
    return len(words) >= 2 and all(re.fullmatch(r"[A-Za-z][A-Za-z,.';:!?\-]*", w) for w in words)


def _output_code_size(children, strong):
    """(code_size, strong_paras) from the strong lines, or (None, paras) if too few."""
    strong_paras = [children[i] for i in strong if children[i].tag == qn("w:p")]
    sizes = [z for z in (_para_size(p) for p in strong_paras) if z]
    if len(sizes) < 3:
        return None, strong_paras
    return max(set(sizes), key=sizes.count), strong_paras


def _output_prose_size(children, scores, strong, ctx):
    """The document's prose size, read from its own long sentence-like paragraphs."""
    prose = []
    for i in scores:
        if i in strong:
            continue
        text = _para_text(children[i], ctx.para_text_cache).strip()
        if len(text) >= 40 and _sentence_like(text):
            size = _para_size(children[i])
            if size:
                prose.append(size)
    return max(set(prose), key=prose.count) if prose else ctx.body_font_size


def _is_output_candidate(p, code_size, code_style, ctx):
    return (_para_size(p) == code_size and _para_style_id(p) == code_style
            and p not in ctx.manual_not_code
            and not (_para_style_id(p) or "").startswith(("Heading", "Title")))


def _collect_candidate_run(children, i, scores, strong, noise, ctx, code_size, code_style):
    """Candidate run starting at i (noise and blanks transparent); returns (run, next_index)."""
    n = len(children)
    run, j = [], i
    while j < n and children[j].tag == qn("w:p"):
        q = children[j]
        if j in noise or not _para_text(q, ctx.para_text_cache).strip():
            j += 1
            continue
        if j in scores and _is_output_candidate(q, code_size, code_style, ctx) and j not in strong:
            run.append(j)
            j += 1
            continue
        break
    return run, j


def _run_promotable(run, texts, last_strong, gap):
    prose = sum(1 for t in texts if _prose_line(t))
    return (last_strong is not None and len(gap) <= 2 and len(run) >= OUTPUT_MIN_LINES
            and prose * 2 <= len(run) and max(len(t) for t in texts) <= 120)


def _promote_output_runs(children, scores, strong, noise, ctx):
    """Program output pasted in the listing's own small size: after a code block and a short label line,
    a run of lines set exactly like that code (same size and style, below the body size) belongs to
    the block even though each line alone says little ("Total: 100").

    Evidence is the document's own: the code size is that of its strong code lines, a run needs at
    least OUTPUT_MIN_LINES such lines, most of them not sentences, and it must follow a strong code line
    with at most two short label paragraphs between. Nothing else is promoted."""
    code_size, strong_paras = _output_code_size(children, strong)
    if code_size is None:
        return
    # The document's prose size is read from its own sentences: code can outnumber prose, which
    # would make the most common size (ctx.body_font_size) the code size itself.
    prose_size = _output_prose_size(children, scores, strong, ctx)
    if not prose_size or code_size >= prose_size:
        return                                  # any amount below the body size counts
    styles = [_para_style_id(p) for p in strong_paras if _para_size(p) == code_size]
    code_style = max(set(styles), key=styles.count)

    n = len(children)
    i = 0
    last_strong = None                      # body index of the latest strong code line
    gap = []                                # label paragraphs seen since it
    while i < n:
        el = children[i]
        if el.tag != qn("w:p"):
            last_strong, gap = None, []
            i += 1
            continue
        if i in noise or not _para_text(el, ctx.para_text_cache).strip():
            i += 1
            continue
        if i in strong:
            last_strong, gap = i, []
            i += 1
            continue
        # a run of candidates starting here (noise and blanks are transparent, anything else ends it)
        run, j = _collect_candidate_run(children, i, scores, strong, noise, ctx,
                                        code_size, code_style)
        if run:
            texts = [_para_text(children[k], ctx.para_text_cache).strip() for k in run]
            if _run_promotable(run, texts, last_strong, gap):
                for k in run:
                    scores[k] = max(scores[k], DETECTION_THRESHOLD)
            last_strong, gap = None, []
            i = j
            continue
        text = _para_text(el, ctx.para_text_cache).strip()
        if last_strong is not None and len(text) <= OUTPUT_LABEL_MAX and len(gap) < 2:
            gap.append(i)                  # a short caption between the listing and what follows
        else:
            last_strong, gap = None, []
        i += 1


def _apply_manual_marks(ctx, children, manual_code, manual_not_code):
    """Body-index marks -> elements, and learn this document's signature from them."""
    ctx.manual_code = set(ctx.manual_code) | {children[i] for i in manual_code if 0 <= i < len(children)}
    ctx.manual_not_code = set(ctx.manual_not_code) | {children[i] for i in manual_not_code if 0 <= i < len(children)}
    marked = [children[i] for i in manual_code if 0 <= i < len(children) and children[i].tag == qn("w:p")]
    if not marked:
        return
    sizes = [size for size in (_para_size(p) for p in marked) if size]
    colors = set()
    for p in marked:
        colors |= set(_para_colors(p))
    if sizes:
        ctx.learned_size = max(set(sizes), key=sizes.count)
    ctx.learned_colors = colors


def _collect_neighbour_props(ctx, paras):
    """Per paragraph: the colours and size consistency of itself and its neighbours."""
    for k, (i, p) in enumerate(paras):
        colors = set()
        sizes = []
        for j in range(max(0, k - 1), min(len(paras), k + 2)):
            color = _para_color(paras[j][1])
            if color:
                colors.add(color)
            size = _para_size(paras[j][1])
            if size is not None:
                sizes.append(size)
        ctx.neighbor_props[id(p)] = {
            "colors": colors,
            "consistent": len(sizes) >= 2 and len(set(sizes)) == 1 and len(colors) <= 1,
        }


def _score_paragraphs(paras, ctx):
    """Score every non-noise paragraph; noise indexes are collected separately."""
    scores = {}
    noise = set()
    for i, p in paras:
        text = _para_text(p, ctx.para_text_cache)
        if _is_noise_paragraph(text, ctx):
            noise.add(i)
            continue
        scores[i] = _code_score(p, ctx)
    return scores, noise


def _promote_neighbour_code(scores, paras, ctx):
    """A paragraph shaped like a strong code neighbour joins that block.

    Returns the strong indexes as they were *before* the promotion (the output-run
    rule later uses that same snapshot)."""
    para_at = dict(paras)
    order = [i for i, _ in paras if i in scores]
    strong = {i for i in order if scores[i] >= STRONG_CODE}
    body_size = ctx.body_font_size
    # Promote in passes: a promoted line is strong for the next pass, so a
    # run of sub-threshold lines (e.g. SQL column definitions inside a
    # triple-quoted string) joins the block line by line instead of
    # splitting it. Bounded passes keep pathological docs linear-ish.
    for _pass in range(8):
        current_strong = {i for i in order if scores[i] >= STRONG_CODE}
        changed = False
        for pos, i in enumerate(order):
            if (scores[i] >= DETECTION_THRESHOLD
                    or not _para_text(para_at[i], ctx.para_text_cache).strip()
                    or para_at[i] in ctx.manual_not_code):
                continue
            for step in (-1, 1):
                q = pos + step
                hops = 0
                while (0 <= q < len(order) and hops < 3
                       and not _para_text(para_at[order[q]], ctx.para_text_cache).strip()):
                    q += step
                    hops += 1
                if not (0 <= q < len(order)) or order[q] not in current_strong:
                    continue
                a, b = para_at[i], para_at[order[q]]
                # Monospace lines are never prose, whatever their word shapes
                # (SQL fragments like "id INTEGER PRIMARY KEY AUTOINCREMENT,").
                if (_look_alike(a, b, body_size, ctx)
                        and not (_prose_line(_para_text(a, ctx.para_text_cache))
                                 and not _monospace(a, ctx))):
                    scores[i] = min(1.0, scores[i] + DETECTION_WEIGHTS["neighbour_code"])
                    changed = True
                    break
        if not changed:
            break
    _promote_mono_runs(scores, paras, ctx)
    return strong


def _promote_mono_runs(scores, paras, ctx):
    """A uniform monospace run containing strong code lines is a listing.

    Bridges interior lines the content scorer reads as prose-ish (SQL column
    definitions, struct fields, tagged lines) without letting a marginal
    lone line recruit its neighbours: a run is only promoted when at least
    one line in it is genuinely strong.
    """
    para_at = dict(paras)
    order = [i for i, _ in paras if i in scores]
    pos = 0
    while pos < len(order):
        p = para_at[order[pos]]
        if not _para_text(p, ctx.para_text_cache).strip() or not _monospace(p, ctx):
            pos += 1
            continue
        size, style = _para_size(p), _para_style_id(p)
        run = []
        q = pos
        while q < len(order):
            kp = para_at[order[q]]
            if not _para_text(kp, ctx.para_text_cache).strip():
                r = q + 1
                while r < len(order) and not _para_text(para_at[order[r]],
                                                        ctx.para_text_cache).strip():
                    r += 1
                if (r < len(order) and _monospace(para_at[order[r]], ctx)
                        and _para_size(para_at[order[r]]) == size
                        and _para_style_id(para_at[order[r]]) == style):
                    q = r
                    continue
                break
            if (not _monospace(kp, ctx) or _para_size(kp) != size
                    or _para_style_id(kp) != style):
                break
            run.append(order[q])
            q += 1
        if run and any(scores[k] >= STRONG_CODE for k in run):
            for k in run:
                if scores[k] >= 0.15:  # floor: never drag in near-empty lines
                    scores[k] = max(scores[k], DETECTION_THRESHOLD)
        pos = max(q, pos + 1)


def _noise_before_paragraphs(paras, noise, ctx):
    """An empty spacer with a large spaceBefore right before a noise paragraph is noise too."""
    extra = set()
    for k, (i, _p) in enumerate(paras):
        if i not in noise or k == 0:
            continue
        prev_i, prev = paras[k - 1]
        if _para_text(prev, ctx.para_text_cache).strip():
            continue
        ppr = prev.find(qn("w:pPr"))
        if ppr is None:
            continue
        spacing = ppr.find(qn("w:spacing"))
        if spacing is None or not spacing.get(qn("w:before")):
            continue
        try:
            if int(spacing.get(qn("w:before"))) >= 400:
                extra.add(prev_i)
        except ValueError:
            pass
    return extra


def _assemble_blocks(idxs, children, ctx, members, noise):
    """Merge members into blocks, bridging one gap (blank lines or one noise paragraph)."""
    blocks = []
    i = 0
    while i < len(idxs):
        start = idxs[i]
        end = idxs[i] + 1
        extra = set()
        j = i
        while j + 1 < len(idxs):
            nxt = idxs[j + 1]
            gap = nxt - end
            if gap == 0:
                end = nxt + 1
                j += 1
                continue
            if 1 <= gap <= 3:
                between = list(range(end, nxt))

                def _blank(k):
                    return (k not in members and k < len(children) and children[k].tag == qn("w:p")
                            and not _para_text(children[k], ctx.para_text_cache).strip())

                def _clean_blank(k):
                    # really empty: not a paragraph whose text is only page furniture (a page number)
                    return (_blank(k) and not paragraph_lines_text(children[k]).strip()
                            and not _has_noise_ref(children[k]))

                def _matches_code(k, reference):
                    return (reference is not None and _clean_blank(k)
                            and _para_size(children[k]) == _para_size(children[reference])
                            and _para_style_id(children[k]) == _para_style_id(children[reference]))

                # a listing interrupted by ONE pasted page noise paragraph (plus blanks) stays
                # one block; a blank-only gap needs the blank to look like the code
                nonblank = [k for k in between if not _blank(k)]
                if all(k in noise or _blank(k) for k in between) and len(nonblank) <= 1:
                    if not nonblank and not all(_matches_code(k, end - 1) or _matches_code(k, nxt)
                                                for k in between):
                        break
                    extra.update(between)
                    end = nxt + 1
                    j += 1
                    continue
            break
        blocks.append((start, end, extra))
        i = j + 1
    return blocks


def _promote_bridged_blanks(blocks, children, ctx, members, noise):
    """Blanks bridged inside a listing become members, so folds/edits see one block."""
    for start, stop, _extra in blocks:
        for k in range(start, stop):
            if k in members or k in noise or k >= len(children):
                continue
            if children[k].tag != qn("w:p") or _para_text(children[k], ctx.para_text_cache).strip():
                continue
            if paragraph_lines_text(children[k]).strip() or _has_noise_ref(children[k]):
                continue                    # page furniture, not a blank code line
            previous = next((m for m in range(k - 1, start - 1, -1) if m in members), None)
            following = next((m for m in range(k + 1, stop) if m in members), None)
            reference = previous if previous is not None else following
            if (reference is not None
                    and _para_size(children[k]) == _para_size(children[reference])
                    and _para_style_id(children[k]) == _para_style_id(children[reference])):
                members.add(k)


def _ranges_from_blocks(blocks, noise):
    ranges = []
    for start, end, extra in blocks:
        incl = set(range(start, end))
        incl |= (extra & noise)
        ranges.append((start, len(incl), sorted(incl)))
    return ranges


def _detect_code_block_ranges(data, context, manual_code, manual_not_code, root):
    """One detection pass: marks, scoring, neighbour/output promotion, then block ranges."""
    if root is None:
        root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    children = list(body)
    ctx = context or _build_detect_context(data, children)
    _apply_manual_marks(ctx, children, manual_code, manual_not_code)
    paras = [(i, ch) for i, ch in enumerate(children) if ch.tag == qn("w:p")]
    _collect_neighbour_props(ctx, paras)
    scores, noise = _score_paragraphs(paras, ctx)
    strong = _promote_neighbour_code(scores, paras, ctx)
    _promote_output_runs(children, scores, strong, noise, ctx)
    members = {i for i, score in scores.items() if score >= DETECTION_THRESHOLD}
    noise |= _noise_before_paragraphs(paras, noise, ctx)
    blocks = _assemble_blocks(sorted(members), children, ctx, members, noise)
    _promote_bridged_blanks(blocks, children, ctx, members, noise)
    blocks = _drop_isolated_text_singles(blocks, children, ctx, members, scores)
    return _ranges_from_blocks(blocks, noise), sorted(noise), sorted(members), scores


def _drop_isolated_text_singles(blocks, children, ctx, members, scores):
    """Drop one-paragraph blocks whose text guesses as plain prose and whose
    evidence is not certain: either a marginal score, or a long multi-word
    line (prose sentences can score strong from keyword-like starts plus
    size/mono signals). Real one-liners guess as a language, are short, or
    score strong without being long; certain signals (CodeBlock style,
    shading+mono, manual marks) score 1.0 and always keep."""
    kept = []
    for start, end, extra in blocks:
        block_members = [k for k in range(start, end) if k in members]
        if len(block_members) == 1 and end - start == 1:
            idx = block_members[0]
            score = scores.get(idx, 0.0)
            if score < 1.0 and children[idx] not in ctx.manual_code:
                text = _para_text(children[idx], ctx.para_text_cache)
                if guess_language(text) == "text" and (
                        score < STRONG_CODE or len(text.split()) > 6):
                    members.discard(idx)
                    continue
        kept.append((start, end, extra))
    return kept


def detect_code_blocks(data):
    """Return the indexes of paragraphs belonging to a code block (8.4 keeps index-set API)."""
    ranges, noise, members, _ = detect_code_block_ranges(data)
    return set(members)


# 8.4 manual session controls
# Marks hold the element itself (strongly, so its identity cannot be recycled by another
# document). They are session-only; the GUI uses the index-based parameters instead.
_MANUAL_CODE = set()
_MANUAL_NOT_CODE = set()


def clear_manual_marks():
    """Forget every element-based manual mark (the GUI switches documents or finishes an edit)."""
    _MANUAL_CODE.clear()
    _MANUAL_NOT_CODE.clear()


def mark_selection_as_code(p):
    _MANUAL_CODE.add(p)
    _MANUAL_NOT_CODE.discard(p)


def mark_selection_not_code(p):
    _MANUAL_NOT_CODE.add(p)
    _MANUAL_CODE.discard(p)


def read_heading_styles(data):
    """Return the Heading style IDs actually present in the document."""
    root = etree.fromstring(data[STYLES_PART])
    ids = []
    for style in root.iter(qn("w:style")):
        sid = style.get(qn("w:styleId"))
        if sid and sid.startswith("Heading") and sid[len("Heading"):].isdigit():
            ids.append(sid)
    return sorted(ids, key=lambda s: int(s[len("Heading"):]))


def _next_id(root, tag, attr):
    used = []
    for el in root.iter(qn(tag)):
        value = el.get(qn(attr))
        if value and value.isdigit():
            used.append(int(value))
    return max(used, default=0) + 1


def _lvl_text(fmt, level):
    if fmt == "bullet":
        return "\u2022"
    if fmt == "1)":
        return "%%%d)" % level
    if fmt == "(a)":
        return "(%%%d)" % level
    if fmt == "a.":
        return "%%%d." % level
    if fmt == "A.":
        return "%%%d." % level
    if fmt == "legal":
        # multilevel legal: 1. / 1.1 / 1.1.1 / 1.1.1.1 …
        if level <= 1:
            return "%1."
        return ".".join("%%%d" % i for i in range(1, level + 1))
    if fmt in ("lowerLetter", "upperLetter"):
        return "%%%d)" % level
    return "%%%d." % level


def _is_true_legal_abstract(abstract):
    """7.1: True when the abstract is a genuine multilevel legal list.

    A legal abstract must use multiLevelType "multilevel", mark its levels with
    w:isLgl and carry the nested lvlText patterns ("%1.", "%1.%2", "%1.%2.%3", ...).
    A plain decimal/letter/roman list must not be reused for legal numbering.
    """
    mlt = abstract.find(qn("w:multiLevelType"))
    if mlt is None or mlt.get(qn("w:val")) != "multilevel":
        return False
    levels = {}
    for lvl in abstract.findall(qn("w:lvl")):
        levels[int(lvl.get(qn("w:ilvl")) or "0")] = lvl
    for ilvl in range(0, 3):
        lvl = levels.get(ilvl)
        if lvl is None or lvl.find(qn("w:lvlText")) is None:
            return False
        if lvl.find(qn("w:lvlText")).get(qn("w:val")) != _lvl_text("legal", ilvl + 1):
            return False
    # Levels 1-8 carry w:isLgl. Level 0 is never numbered "legally" (it has no parent level), so a
    # list without it at level 0 is still legal. OOXML booleans: bare <w:isLgl/> means true; only an
    # explicit 0/false/off turns it off.
    for ilvl, lvl in levels.items():
        if ilvl == 0:
            continue
        isgl = lvl.find(qn("w:isLgl"))
        if isgl is None or isgl.get(qn("w:val"), "true").lower() in ("0", "false", "off"):
            return False
    return True


def _find_matching_abstract(root, fmt, w_fmt, level):
    """Existing abstractNum whose level matches fmt/level (legal guards included)."""
    for candidate in root.findall(qn("w:abstractNum")):
        chosen = None
        for lvl in candidate.findall(qn("w:lvl")):
            num_fmt_el = lvl.find(qn("w:numFmt"))
            if num_fmt_el is None or num_fmt_el.get(qn("w:val")) != w_fmt:
                continue
            if int(lvl.get(qn("w:ilvl")) or "0") != level:
                continue
            chosen = lvl
            break
        if chosen is None:
            continue
        lvl_text = chosen.find(qn("w:lvlText"))
        if (lvl_text is not None
                and lvl_text.get(qn("w:val")) == _lvl_text(fmt, level + 1)):
            if fmt == "legal":
                # 7.1: legal reuses a list only when it is a true multilevel legal list
                if not _is_true_legal_abstract(candidate):
                    continue
            elif any(lvl.find(qn("w:isLgl")) is not None for lvl in candidate.findall(qn("w:lvl"))):
                # 7.1: a plain format never reuses a legal (isLgl-marked) abstract
                continue
            return candidate
    return None


def _make_abstract(root, fmt, w_fmt, start):
    """Create a nine-level abstractNum and insert it in schema order."""
    abstract_id = _next_id(root, "w:abstractNum", "w:abstractNumId")
    abstract = etree.Element(qn("w:abstractNum"))
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    multi_val = "multilevel" if fmt == "legal" else "hybridMultilevel"
    etree.SubElement(abstract, qn("w:multiLevelType")).set(qn("w:val"), multi_val)
    for i in range(9):
        lvl = etree.SubElement(abstract, qn("w:lvl"))
        lvl.set(qn("w:ilvl"), str(i))
        etree.SubElement(lvl, qn("w:start")).set(qn("w:val"), str(start))
        etree.SubElement(lvl, qn("w:numFmt")).set(qn("w:val"), w_fmt)
        if fmt == "legal":
            # 6.2: legal numbering is a true multilevel list with arabic numerals
            etree.SubElement(lvl, qn("w:isLgl")).set(qn("w:val"), "1")
        etree.SubElement(lvl, qn("w:lvlText")).set(
            qn("w:val"), _lvl_text(fmt, i + 1))
        etree.SubElement(lvl, qn("w:lvlJc")).set(qn("w:val"), "left")
        ppr = etree.SubElement(lvl, qn("w:pPr"))
        ind = etree.SubElement(ppr, qn("w:ind"))
        ind.set(qn("w:left"), str(720 * (i + 1)))
        ind.set(qn("w:hanging"), "360")
    # Schema order: all abstractNum elements must precede num elements.
    first_num = root.find(qn("w:num"))
    if first_num is not None:
        root.insert(list(root).index(first_num), abstract)
    else:
        root.append(abstract)
    return abstract


def _make_num(root, abstract, start, restart):
    """Create the num instance for an abstract; returns its numId string."""
    num_id = _next_id(root, "w:num", "w:numId")
    num = etree.SubElement(root, qn("w:num"))
    num.set(qn("w:numId"), str(num_id))
    ref = etree.SubElement(num, qn("w:abstractNumId"))
    ref.set(qn("w:val"), abstract.get(qn("w:abstractNumId")))
    if restart or start != 1:
        for i in range(9):
            override = etree.SubElement(num, qn("w:lvlOverride"))
            override.set(qn("w:ilvl"), str(i))
            etree.SubElement(override, qn("w:startOverride")).set(qn("w:val"), str(start))
    return str(num_id)


def ensure_numbering(data, fmt, level, start=1, restart=False):
    """Return a numId for fmt at level, creating a definition if necessary.

    `start` sets the starting number; `restart=True` creates a numId with
    w:startOverride=start on every level (a new list restarting at 1/a),
    without touching any existing list.
    """
    if fmt not in NUMBERING_FORMATS:
        raise ValueError("Unsupported numbering format: %s" % fmt)
    w_fmt = NUMBERING_FORMATS[fmt]
    try:
        start = int(start)
    except (TypeError, ValueError):
        start = 1
    if NUMBERING_PART not in data:
        raise ValueError("This document has no word/numbering.xml")
    root = etree.fromstring(data[NUMBERING_PART])

    abstract = _find_matching_abstract(root, fmt, w_fmt, level)
    if abstract is None:
        abstract = _make_abstract(root, fmt, w_fmt, start)
    num_id = _make_num(root, abstract, start, restart)
    data[NUMBERING_PART] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return str(num_id)


def find_adjacent_num_id(body, after_index):
    """Reuse the numbering instance of the paragraph before/after insertion."""
    for i in (after_index, after_index + 1):
        if 0 <= i < len(body) and body[i].tag == qn("w:p"):
            node = body[i].find(".//" + qn("w:numId"))
            if (node is not None and node.get(qn("w:val"))
                    and node.get(qn("w:val")) != "0"):
                return node.get(qn("w:val"))
    return None


def make_text_run(text, font=None, size=20, bold=False, color=None):
    """Build one formatted run for structured text."""
    run = etree.Element(qn("w:r"))
    rpr = etree.SubElement(run, qn("w:rPr"))
    if font:
        fonts = etree.SubElement(rpr, etree.QName(W, "rFonts"))
        for attr in ("ascii", "hAnsi", "cs"):
            fonts.set(qn("w:" + attr), font)
    if bold:
        etree.SubElement(rpr, qn("w:b"))
    if color:
        etree.SubElement(rpr, qn("w:color")).set(qn("w:val"), color)
    etree.SubElement(rpr, qn("w:sz")).set(qn("w:val"), str(size))
    etree.SubElement(rpr, qn("w:szCs")).set(qn("w:val"), str(size))
    _append_text_content(run, text)
    return run


def _apply_text_keep_runs(p, new_text):
    """Rewrite paragraph text with minimal diff, preserving formatting of
    unchanged parts and leaving no empty runs."""
    text_runs = [run for run in p.findall(qn("w:r"))
                 if run.find(qn("w:t")) is not None]
    original = "".join(node.text or "" for run in text_runs
                       for node in run.findall(qn("w:t")))
    new_text = "" if new_text is None else str(new_text)
    if not text_runs:
        run = etree.SubElement(p, qn("w:r"))
        node = etree.SubElement(run, qn("w:t"))
        node.set(XML_SPACE, "preserve")
        node.text = new_text
        return
    if new_text == original:
        return

    pre = 0
    n = min(len(original), len(new_text))
    while pre < n and original[pre] == new_text[pre]:
        pre += 1
    suf = 0
    m = min(len(original) - pre, len(new_text) - pre)
    while suf < m and original[len(original) - 1 - suf] == new_text[len(new_text) - 1 - suf]:
        suf += 1
    # rebuild text across runs keeping per-run rPr; unchanged prefix/suffix
    # stays in its original runs; no empty runs are left.
    _rewrite_runs_text(text_runs, original, new_text, pre, len(original) - suf if suf else len(original))
    _remove_empty_runs(p)


def _rewrite_runs_text(text_runs, original, new_text, pre, end):
    # preserve run formatting for unchanged regions outside [pre, end).
    # Find run containing `pre`, run containing `end`.
    bounds = []
    pos = 0
    for run in text_runs:
        txt = "".join(node.text or "" for node in run.findall(qn("w:t")))
        bounds.append((run, pos, pos + len(txt), txt))
        pos += len(txt)

    keep_suf = [b for b in bounds if b[1] >= end]

    # Changed runs keep their unchanged prefix/suffix portions; the changed
    # middle goes into the first run overlapping [pre, end). (A single run
    # spanning the whole paragraph must keep both parts around the middle.)
    changed_text = new_text[pre:len(new_text) - (len(original) - end) if (len(original) - end) else len(new_text)]
    placed = False
    for run, a, b, txt in bounds:
        pre_part = txt[:pre - a] if a < pre else ""
        suf_part = txt[max(0, end - a):] if b > end else ""
        middle = ""
        if a < end and b > pre and not placed:
            middle = changed_text
            placed = True
        nodes = run.findall(qn("w:t"))
        if not nodes and (pre_part or middle or suf_part):
            nodes = [etree.SubElement(run, qn("w:t"))]
        for i, node in enumerate(nodes):
            node.text = (pre_part + middle + suf_part) if i == 0 else ""
            node.set(XML_SPACE, "preserve")
    if changed_text:
        if placed:
            pass
        else:
            # insert a new run before suffix runs
            run = etree.Element(qn("w:r"))
            node = etree.SubElement(run, qn("w:t"))
            node.set(XML_SPACE, "preserve")
            node.text = changed_text
            anchor = keep_suf[0][0] if keep_suf else None
            if anchor is not None:
                anchor.getparent().insert(anchor.getparent().index(anchor), run)
            else:
                changed_parent = text_runs[0].getparent() if text_runs else None
                if changed_parent is not None:
                    changed_parent.append(run)


def _remove_empty_runs(p):
    for run in list(p.findall(qn("w:r"))):
        has_text = any((node.text or "") != "" for node in run.findall(qn("w:t")))
        has_other = (run.find(qn("w:br")) is not None or run.find(qn("w:tab")) is not None
                     or run.find(qn("w:drawing")) is not None or run.find(qn("w:pict")) is not None
                     or run.find(qn("w:object")) is not None or run.find(qn("w:fldSimple")) is not None)
        if not has_text and not has_other:
            p.remove(run)


def structured_paragraph(text, style=None, num_id=None, level=0,
                         font=None, size=20, bold=False, color=None):
    """Build one paragraph for a heading or list item."""
    p = etree.Element(qn("w:p"))
    ppr = etree.SubElement(p, qn("w:pPr"))
    if style:
        etree.SubElement(ppr, qn("w:pStyle")).set(qn("w:val"), style)
    if num_id is not None:
        numpr = etree.Element(qn("w:numPr"))
        _insert_in_ppr_order(ppr, numpr)
        etree.SubElement(numpr, qn("w:ilvl")).set(qn("w:val"), str(level))
        etree.SubElement(numpr, qn("w:numId")).set(qn("w:val"), str(num_id))
    p.append(make_text_run(text, font, size, bold, color))
    return p


def _num_id_at(body, i):
    if 0 <= i < len(body) and body[i].tag == qn("w:p"):
        node = body[i].find(".//" + qn("w:numId"))
        if (node is not None and node.get(qn("w:val"))
                and node.get(qn("w:val")) != "0"):
            return node.get(qn("w:val"))
    return None


def find_numbering_near(body, index):
    """Look for numbering on the paragraphs beside index (not index itself)."""
    for i in (index - 1, index + 1):
        found = _num_id_at(body, i)
        if found:
            return found
    return None


def read_paragraph_info(data, body, index):
    """Describe a paragraph for the GUI's edit mode."""
    p = body[index]
    if p.tag != qn("w:p"):
        raise ValueError("Selected element is not a text paragraph")
    style, num_id, level = None, None, 0
    ppr = p.find(qn("w:pPr"))
    if ppr is not None:
        node = ppr.find(qn("w:pStyle"))
        if node is not None:
            style = node.get(qn("w:val"))
        numpr = ppr.find(qn("w:numPr"))
        if numpr is not None:
            node = numpr.find(qn("w:numId"))
            if node is not None:
                num_id = node.get(qn("w:val"))
            node = numpr.find(qn("w:ilvl"))
            if node is not None and node.get(qn("w:val")):
                level = int(node.get(qn("w:val")))

    fmt = None
    if num_id and num_id != "0" and NUMBERING_PART in data:
        root = etree.fromstring(data[NUMBERING_PART])
        abstract_id = None
        for num in root.findall(qn("w:num")):
            if num.get(qn("w:numId")) == num_id:
                ref = num.find(qn("w:abstractNumId"))
                if ref is not None:
                    abstract_id = ref.get(qn("w:val"))
                break
        if abstract_id is not None:
            for abstract in root.findall(qn("w:abstractNum")):
                if abstract.get(qn("w:abstractNumId")) != abstract_id:
                    continue
                for lvl in abstract.findall(qn("w:lvl")):
                    if lvl.get(qn("w:ilvl")) == str(level):
                        node = lvl.find(qn("w:numFmt"))
                        if node is not None:
                            fmt = node.get(qn("w:val"))
                        break
                break
    return {"text": paragraph_text(p), "style": style, "num_id": num_id,
            "level": level, "format": fmt}


def _page_break_count(el):
    """Stored page breaks inside an element (rendered breaks + explicit page breaks)."""
    count = 0
    for node in el.iter():
        local = etree.QName(node).localname
        if local == "lastRenderedPageBreak":
            count += 1
        elif local == "br" and node.get(qn("w:type")) == "page":
            count += 1
    return count


def _ooxml_bool_on(element):
    """OOXML on/off element: bare or non-false val counts as on."""
    if element is None:
        return False
    val = (element.get(qn("w:val")) or "").strip().lower()
    return val not in ("0", "false", "off", "none")


def _section_page_increment(sect_pr):
    """1 when a section break starts a new page, else 0 (continuous/nextColumn)."""
    if sect_pr is None:
        return 0
    type_el = sect_pr.find(qn("w:type"))
    value = (type_el.get(qn("w:val")) if type_el is not None else "nextPage") or "nextPage"
    return 0 if value in ("continuous", "nextColumn") else 1


def _dominant_run_style(p):
    """(font_name, size_pt, bold) of the first styled run in a paragraph."""
    for run in p.findall(qn("w:r")):
        rpr = run.find(qn("w:rPr"))
        if rpr is None:
            continue
        fonts = rpr.find(qn("w:rFonts"))
        name = (fonts.get(qn("w:ascii")) or fonts.get(qn("w:hAnsi"))) if fonts is not None else None
        sz = rpr.find(qn("w:sz"))
        size = int(sz.get(qn("w:val"))) // 2 if sz is not None and (sz.get(qn("w:val")) or "").isdigit() else None
        bold = _ooxml_bool_on(rpr.find(qn("w:b")))
        if name or size or bold:
            return name, size, bold
    return None, None, False


def _assign_page_numbers(body, para_info):
    """Fill para_info[i]["page"]/["page_start"] from stored break markers.

    Page numbers follow the breaks stored by the last editor: a
    pageBreakBefore paragraph starts the new page, breaks inside a
    paragraph (lastRenderedPageBreak, explicit page break) and section
    breaks move *following* paragraphs to the next page. Documents that
    were never rendered carry only their explicit breaks."""
    page = 1
    seen = set()
    for i, el in enumerate(body):
        info = para_info.get(i)
        if el.tag == qn("w:p"):
            ppr = el.find(qn("w:pPr"))
            break_before = _ooxml_bool_on(
                ppr.find(qn("w:pageBreakBefore")) if ppr is not None else None)
            if info is not None:
                info["page_break_before"] = bool(break_before)
            if break_before:
                page += 1
            if info is not None:
                info["page"] = page
                info["page_start"] = page not in seen
            seen.add(page)
            page += _page_break_count(el)
            if ppr is not None:
                page += _section_page_increment(ppr.find(qn("w:sectPr")))
        elif el.tag == qn("w:tbl"):
            if info is not None:
                info["page"] = page
                info["page_start"] = page not in seen
            seen.add(page)
            page += _page_break_count(el)
        elif etree.QName(el).localname == "sectPr":
            page += _section_page_increment(el)


def _match_pages_to_paragraphs(pdf_pages_text, para_texts):
    """Map paragraph texts to 1-based PDF pages by sequential needle search.

    Each paragraph is located by its first words in the whitespace-
    normalized page stream, scanning forward only (monotonic). Paragraphs
    that cannot be found (placeholders, images) keep the current page."""
    norm_pages = [" ".join((text or "").split()) for text in pdf_pages_text]
    lowered = [text.lower() for text in norm_pages]
    total = len(norm_pages)
    pages = []
    page_idx = 0
    offset = 0
    for text in para_texts:
        flat = " ".join((text or "").split())
        if not flat or flat == "[TABLE]" or total == 0:
            pages.append(min(page_idx + 1, total) if total else 1)
            continue
        needle = flat[:48].lower()
        found = None
        for candidate in range(page_idx, total):
            start = offset if candidate == page_idx else 0
            pos = lowered[candidate].find(needle, start)
            if pos >= 0:
                found = (candidate, pos)
                break
        if found is not None:
            page_idx, pos = found
            offset = pos + len(needle)
            pages.append(page_idx + 1)
        else:
            pages.append(min(page_idx + 1, total))
    return pages


def rendered_page_numbers(docx_path, rows=None):
    """{body_index: page} from a LibreOffice PDF rendering of the document.

    Falls back to sequential matching failures keeping the last matched
    page. Requires LibreOffice (render_pdf) and PyMuPDF."""
    from meikadocs.engine.pdf import _fitz

    pdf_path = render_pdf(docx_path)
    fitz = _fitz()
    doc = fitz.open(pdf_path)
    try:
        pages_text = [page.get_text() for page in doc]
    finally:
        doc.close()
    if rows is None:
        rows, _info, _flags = read_document(docx_path)
    matched = _match_pages_to_paragraphs(pages_text, [text for _i, text, _im in rows])
    return {idx: page for (idx, _t, _im), page in zip(rows, matched)}


# A user-chosen block language persists as a hidden Word bookmark (leading
# "_" = internal bookmark) on the block's first paragraph. Bookmark names
# allow letters/digits/underscore only, so "objective-c" is stored as
# "objective_c"; duplicated paragraphs get a "_copy" suffix (see
# _fresh_copy_identities), which the parser strips.
_LANG_BOOKMARK_PREFIX = "_MeikaDocsLang_"


def _parse_lang_bookmark(name):
    if not name or not name.startswith(_LANG_BOOKMARK_PREFIX):
        return None
    token = re.sub(r"(_copy\d*)+$", "", name[len(_LANG_BOOKMARK_PREFIX):])
    if token == "objective_c":
        token = "objective-c"
    return token if token in LANGUAGES else None


def _paragraph_block_language(para):
    """Persisted block language marked on this paragraph, or None (first wins)."""
    for child in para:
        if child.tag == qn("w:bookmarkStart"):
            language = _parse_lang_bookmark(child.get(qn("w:name")))
            if language:
                return language
    return None


def _remove_lang_bookmarks(para):
    doomed_ids = set()
    for child in list(para):
        if child.tag == qn("w:bookmarkStart") \
                and _parse_lang_bookmark(child.get(qn("w:name"))) is not None:
            doomed_ids.add(child.get(qn("w:id")))
            para.remove(child)
    if doomed_ids:
        for child in list(para):
            if child.tag == qn("w:bookmarkEnd") and child.get(qn("w:id")) in doomed_ids:
                para.remove(child)


def _insert_lang_bookmark(root, para, language):
    used = {int(el.get(qn("w:id"))) for el in root.iter(qn("w:bookmarkStart"))
            if (el.get(qn("w:id")) or "").isdigit()}
    new_id = str(max(used, default=-1) + 1)
    # Bookmark names must be unique document-wide (Word keeps only the last
    # of a repeated name); allocate _copyN suffixes the parser strips.
    existing = {el.get(qn("w:name")) for el in root.iter(qn("w:bookmarkStart"))}
    base_name = _LANG_BOOKMARK_PREFIX + language.replace("-", "_")
    name = base_name
    if name in existing:
        name = base_name + "_copy"
        suffix = 2
        while name in existing:
            name = "%s_copy%d" % (base_name, suffix)
            suffix += 1
    start_el = etree.Element(qn("w:bookmarkStart"))
    start_el.set(qn("w:id"), new_id)
    start_el.set(qn("w:name"), name)
    end_el = etree.Element(qn("w:bookmarkEnd"))
    end_el.set(qn("w:id"), new_id)
    pos = 1 if len(para) and para[0].tag == qn("w:pPr") else 0
    para.insert(pos, end_el)
    para.insert(pos, start_el)


def read_document(path, manual_code=(), manual_not_code=(), detection=None):
    """Return (rows, para_info, code_flags) from one load and one parse.

    code_flags comes from the document-relative detector (own blocks and foreign ones alike);
    manual_* are body-child indexes the user marked. If `detection` is a dict it receives
    ranges / noise / scores for the caller (Normalize needs the noise paragraphs)."""
    _, data = load(path, _READ_PARTS)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    rows = []
    para_info = {}
    code_flags = set()
    try:
        # Build the detector context once: its style-font resolution
        # (styles.xml parse) serves both para_info below and detection.
        detect_ctx = _build_detect_context(data, body)
        style_fonts = detect_ctx.style_fonts or {}
    except Exception:
        detect_ctx = None
        style_fonts = {}
    for i, el in enumerate(body):
        if el.tag == qn("w:p"):
            image = any(a.endswith("}embed")
                        for node in el.iter() for a in node.attrib)
            text = paragraph_text(el)
            rows.append((i, text, image))
            ppr = el.find(qn("w:pPr"))
            style = num_id = None
            ilvl = 0
            if ppr is not None:
                node = ppr.find(qn("w:pStyle"))
                if node is not None:
                    style = node.get(qn("w:val"))
                numpr = ppr.find(qn("w:numPr"))
                if numpr is not None:
                    node = numpr.find(qn("w:numId"))
                    if node is not None:
                        num_id = node.get(qn("w:val"))
                    node = numpr.find(qn("w:ilvl"))
                    if node is not None and node.get(qn("w:val")):
                        ilvl = int(node.get(qn("w:val")))
            run_font, run_size, run_bold = _dominant_run_style(el)
            para_info[i] = {"text": text, "image": image, "style": style,
                            "num_id": num_id, "ilvl": ilvl, "font": run_font,
                            "size": run_size, "bold": run_bold,
                            "image_anchor": any(
                                etree.QName(node).localname == "anchor" for node in el.iter())}
            marker = _paragraph_block_language(el)
            if marker:
                para_info[i]["block_language"] = marker
            if style:
                sfont, ssize = style_fonts.get(style, (None, None))
                if sfont:
                    para_info[i]["style_font"] = sfont
                if ssize:
                    para_info[i]["style_size"] = ssize // 2
        elif el.tag == qn("w:tbl"):
            listing = _table_listing(body, i)
            if listing and guess_language(listing) != "text":
                para_info[i] = {"text": listing, "table_lines": listing.split("\n")}
                rows.append((i, " ".join(listing.split())[:80], False))
            else:
                rows.append((i, "[TABLE]", False))
        else:
            rows.append((i, "<%s>" % etree.QName(el).localname, False))
    _assign_page_numbers(body, para_info)
    ranges, noise, members, scores = detect_code_block_ranges(
        data, context=detect_ctx, manual_code=manual_code,
        manual_not_code=manual_not_code, root=root)
    code_flags = set(members)
    if detection is not None:
        detection.update(ranges=ranges, noise=set(noise), scores=scores)
    return rows, para_info, code_flags


def describe_body(path, data=None):
    """Return [(index, text, is_image), ...] for every body child."""
    if data is None:
        _, data = load(path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    rows = []
    for i, el in enumerate(body):
        if el.tag == qn("w:p"):
            image = any(a.endswith("}embed")
                        for node in el.iter() for a in node.attrib)
            rows.append((i, paragraph_text(el), image))
        else:
            rows.append((i, "<%s>" % etree.QName(el).localname, False))
    return rows


def _insert_code_lines(body, index, lines, colors, font, size, fill, indent,
                       position="after"):
    sect_pr = body.find(qn("w:sectPr"))
    limit0 = list(body).index(sect_pr) if sect_pr is not None else len(body)
    base = max(0, min(int(index), limit0))
    start = min(base + 1, limit0) if position == "after" else base
    for offset, line in enumerate(lines):
        sect_pr = body.find(qn("w:sectPr"))
        limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
        at = max(0, min(start + offset, limit))
        body.insert(at, make_paragraph(line, colors, font, size, fill, indent))
    return start


def insert_code(docx_path, code, after_index, out=None, theme="Editor (Geany-like)",
                font="Consolas", size=20, fill="F7F7F7", indent=360, backup=True, timestamped=True,
                language="python", position="after"):
    """Insert highlighted code after a body index. Returns (line_count, backup_path).

    The document is parsed and validated before anything is written, and the new
    package is written to a temporary file then atomically moved into place, so
    a failure can never leave a half-written .docx behind.
    """
    colors = THEMES.get(theme, {})
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    children = list(body)
    if not children:
        raise IndexError("index %d out of range" % after_index)
    # insertion index is clamped to before any body-level sectPr (item 6)

    lines = tokenize_lines(code, language)
    start = _insert_code_lines(body, after_index, lines, colors, font, size, fill, indent,
                               position)
    if lines and language in LANGUAGES and language != "text":
        # the pane language is an explicit choice: persist it on the block
        _insert_lang_bookmark(root, body[start], language)

    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)

    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup=backup, timestamped=timestamped)
    return len(lines), backup_path


def _table_listing(body, index):
    """Text of a one-column table at body[index] as code lines, or None."""
    if body is None or not 0 <= index < len(body) or body[index].tag != qn("w:tbl"):
        return None
    lines = []
    for row in body[index].findall(qn("w:tr")):
        cells = row.findall(qn("w:tc"))
        if len(cells) != 1:
            return None
        for para in cells[0].iter(qn("w:p")):
            lines.append(paragraph_lines_text(para))
    return "\n".join(lines) if any(ln.strip() for ln in lines) else None


def table_code_text(data, index):
    """Text of a one-column table (Word's "code box": a 1x1 table holding the listing) as code lines,
    or None when body[index] is not such a table. Read-only: tables are never rewritten."""
    root = etree.fromstring(data["word/document.xml"])
    return _table_listing(root.find(qn("w:body")), index)


def code_block_text(data, start, count, skip_indexes=()):
    """Return an inserted code block as plain text for editing.

    `skip_indexes` (body indexes) leaves out bridged noise paragraphs, so a pasted
    running header is never loaded into the editor as if it were code."""
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or count < 1 or not 0 <= start < len(body) or start + count > len(body):
        raise ValueError("Code block range is out of bounds")
    skip = set(skip_indexes or ())
    return "\n".join(paragraph_lines_text(body[start + i]) for i in range(count)
                     if (start + i) not in skip)


def replace_code_block(docx_path, start, count, code, out=None,
                       theme="Editor (Geany-like)", font="Consolas", size=20,
                       fill="F7F7F7", indent=360, backup=True, timestamped=True, language=None):
    """Replace an existing highlighted code block with new highlighted code.

    An explicit `language` wins the block marker; omitting it tokenizes as
    Python (legacy default) and preserves any existing marker."""
    colors = THEMES.get(theme, {})
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    if count < 1 or not 0 <= start < len(body) or start + count > len(body):
        raise ValueError("Code block range is out of bounds")
    for i in range(start, start + count):
        if body[i].tag != qn("w:p"):
            raise ValueError("Code block contains a non-paragraph element")
    marker = next((m for m in (_paragraph_block_language(body[start + k])
                               for k in range(count)) if m), None)
    for _ in range(count):
        body.remove(body[start])

    lines = tokenize_lines(code, language or "python")
    new_start = _insert_code_lines(body, start - 1 if start > 0 else -1, lines,
                                   colors, font, size, fill, indent)
    if language is None:
        chosen = marker
    elif language in LANGUAGES and language != "text":
        chosen = language
    else:
        chosen = None
    if lines and chosen:
        _insert_lang_bookmark(root, body[new_start], chosen)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup=backup, timestamped=timestamped)
    return len(lines), backup_path


def _insert_index(body, after_index, position="after"):
    """Clamp insertion index to before any body-level sectPr (end of body)."""
    sect_pr = body.find(qn("w:sectPr"))
    limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
    base = max(0, min(int(after_index), limit))
    if position == "after":
        return min(base + 1, limit)
    return base


def insert_structured(docx_path, after_index, blocks, out=None, backup=True,
                      font=None, size=20, bold_headings=True, color=None,
                      position="after"):
    """Insert headings/list items. Returns (block_count, backup_path).

    Each block is a dict: text, style (None or a styleId), numbering
    (None, "continue", or a NUMBERING_FORMATS key), level (0-based).
    """
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    children = list(body)
    if not children:
        raise IndexError("index %d out of range" % after_index)
    # insertion index is clamped to before any body-level sectPr (item 6)

    # Numbering introduced earlier in this same batch can be continued too.
    active_num_id = find_adjacent_num_id(children, after_index)

    # One numId per list batch, not per item; each new list restarts at 1/a.
    insert_start = _insert_index(body, after_index, position)
    current_list = None  # (numbering_key, num_id) for the contiguous numbered run

    for offset, block in enumerate(blocks, start=1):
        style = block.get("style") or None
        numbering = block.get("numbering") or None
        level = int(block.get("level", 0) or 0)
        num_id = None
        if numbering == "continue":
            num_id = active_num_id
            if num_id is None:
                raise ValueError(
                    "No numbered paragraph found next to the insertion point; "
                    "choose a numbering format instead of 'Continue previous'.")
            current_list = None
        elif numbering:
            # one numId for the whole contiguous list batch, restarted per list
            if current_list is None or current_list[0] != numbering:
                start_at = int(block.get("start", 1) or 1)
                num_id = ensure_numbering(data, numbering, level, start=start_at, restart=True)
                current_list = (numbering, num_id)
            else:
                num_id = current_list[1]
            active_num_id = num_id
        else:
            # Suppress numbering inherited from a heading style (numId 0 = none).
            num_id = "0"
            current_list = None
        bold = bool(bold_headings and style and style.startswith("Heading"))
        block_font = block.get("font") or font
        block_size = int(block.get("size") or size)
        sect_pr = body.find(qn("w:sectPr"))
        limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
        at = max(0, min(insert_start + offset - 1, limit))
        body.insert(at,
                    structured_paragraph(block.get("text", ""), style, num_id,
                                         level, block_font, block_size, bold, color))

    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup)
    return len(blocks), backup_path


def paragraph_info(data, index):
    """Convenience wrapper used by the GUI for edit mode."""
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or not 0 <= index < len(body):
        raise ValueError("Paragraph index out of range")
    return read_paragraph_info(data, body, index)


def _editable_paragraph(docx_path, index, guard_rich):
    """Load and validate one editable paragraph; returns (infos, data, root, p, ppr)."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    if not 0 <= index < len(body) or body[index].tag != qn("w:p"):
        raise ValueError("Selected element is not a text paragraph")
    p = body[index]
    if guard_rich:
        for tag in ("w:drawing", "w:pict", "w:hyperlink", "w:object", "w:fldSimple"):
            if p.find(".//" + qn(tag)) is not None:
                raise ValueError(
                    "This paragraph contains an image, link, or field and cannot be "
                    "edited safely here.")
    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        p.insert(0, ppr)
    return infos, data, root, p, ppr


def make_image_inline(docx_path, index, out=None, backup=True, timestamped=True):
    """Convert anchored pictures in one paragraph to inline (own-paragraph) form.

    Extent and graphic are preserved; anchor positioning and wrap
    elements are dropped, so the picture sits in the paragraph flow
    like an inserted one. Returns the backup path."""
    infos, data, root, p, _ppr = _editable_paragraph(docx_path, index, guard_rich=False)
    anchors = [el for el in p.iter(_q2(_NS_WP, "anchor"))]
    if not anchors:
        raise ValueError("This paragraph has no anchored image to convert.")
    for anchor in anchors:
        inline = etree.Element(_q2(_NS_WP, "inline"))
        for attr in ("distT", "distB", "distL", "distR"):
            inline.set(attr, "0")
        for local in ("extent", "effectExtent", "docPr", "cNvGraphicFramePr", "graphic"):
            child = anchor.find(_q2(_NS_WP, local))
            if child is None and local == "graphic":
                child = anchor.find(_q2(_NS_A, local))
            if child is not None:
                inline.append(copy.deepcopy(child))
        parent = anchor.getparent()
        parent.replace(anchor, inline)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup=backup, timestamped=timestamped)


def set_paragraph_style(docx_path, index, style, out=None, backup=True, timestamped=True):
    """Change only the paragraph style (None removes it); runs stay untouched."""
    infos, data, root, _p, ppr = _editable_paragraph(docx_path, index, guard_rich=True)
    for child in list(ppr.findall(qn("w:pStyle"))):
        ppr.remove(child)
    if style:
        element = etree.Element(qn("w:pStyle"))
        element.set(qn("w:val"), style)
        ppr.insert(0, element)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup=backup, timestamped=timestamped)


def set_page_break_before(docx_path, index, enabled, out=None, backup=True, timestamped=True):
    """Set pageBreakBefore, or write an explicit false to override style inheritance."""
    infos, data, root, _p, ppr = _editable_paragraph(docx_path, index, guard_rich=False)
    for child in list(ppr.findall(qn("w:pageBreakBefore"))):
        ppr.remove(child)
    element = etree.Element(qn("w:pageBreakBefore"))
    if not enabled:
        element.set(qn("w:val"), "0")
    _insert_in_ppr_order(ppr, element)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup=backup, timestamped=timestamped)


def move_paragraph(docx_path, index, step, out=None, backup=True, timestamped=True):
    """Swap a body element with its neighbour (step +/-1). Returns backup path."""
    if step not in (-1, 1):
        raise ValueError("Move step must be -1 or +1.")
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    children = list(body)
    if not 0 <= index < len(children) or not 0 <= index + step < len(children):
        raise IndexError("Cannot move past the document boundary.")
    if etree.QName(children[index]).localname == "sectPr" \
            or etree.QName(children[index + step]).localname == "sectPr":
        raise ValueError("Cannot move a section break.")
    element, neighbour = children[index], children[index + step]
    body.remove(element)
    body.remove(neighbour)
    if step > 0:
        body.insert(index, neighbour)
        body.insert(index + 1, element)
    else:
        body.insert(index - 1, element)
        body.insert(index, neighbour)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup=backup, timestamped=timestamped)


def _fresh_copy_identities(clone, root):
    """Allocate fresh bookmark/drawing identities inside a duplicated element.

    Bookmark ids and names must be unique document-wide (Word keeps the
    later bookmark of a duplicated name and drops the original), as must
    drawing docPr/cNvPr ids. Matching bookmarkEnd ids follow their start."""
    bookmark_ids = [int(el.get(qn("w:id"))) for el in root.iter(qn("w:bookmarkStart"))
                    if (el.get(qn("w:id")) or "").isdigit()]
    bookmark_ids += [int(el.get(qn("w:id"))) for el in root.iter(qn("w:bookmarkEnd"))
                     if (el.get(qn("w:id")) or "").isdigit()]
    next_bookmark = (max(bookmark_ids) + 1) if bookmark_ids else 0
    names = {el.get(qn("w:name")) for el in root.iter(qn("w:bookmarkStart")) if el.get(qn("w:name"))}

    def fresh(local):
        current = 0
        for el in root.iter():
            if etree.QName(el).localname == local and (el.get("id") or "").isdigit():
                current = max(current, int(el.get("id")))
        return current

    next_docpr = fresh("docPr")
    next_cnv = fresh("cNvPr")
    id_map = {}
    for el in clone.iter(qn("w:bookmarkStart")):
        old_id = el.get(qn("w:id"))
        if old_id and old_id.isdigit():
            id_map[old_id] = str(next_bookmark)
            el.set(qn("w:id"), str(next_bookmark))
            next_bookmark += 1
        name = el.get(qn("w:name"))
        if name and name in names:
            candidate, suffix = name + "_copy", 2
            while candidate in names:
                candidate = "%s_copy%d" % (name, suffix)
                suffix += 1
            el.set(qn("w:name"), candidate)
            names.add(candidate)
    for el in clone.iter(qn("w:bookmarkEnd")):
        if el.get(qn("w:id")) in id_map:
            el.set(qn("w:id"), id_map[el.get(qn("w:id"))])
    for el in clone.iter():
        local = etree.QName(el).localname
        if local == "docPr" and (el.get("id") or "").isdigit():
            next_docpr += 1
            el.set("id", str(next_docpr))
        elif local == "cNvPr" and (el.get("id") or "").isdigit():
            next_cnv += 1
            el.set("id", str(next_cnv))


def set_block_language(docx_path, index, language, out=None, backup=True, timestamped=True):
    """Set (or clear, with None) the persisted language marker on a paragraph.

    The marker is a hidden bookmark on the paragraph itself; it travels with
    the paragraph through moves/duplicates and is re-inserted when a code
    block is rebuilt by apply_preview_edits. Returns the backup path."""
    if language is not None and language not in LANGUAGES:
        raise ValueError("Unknown language: %r" % (language,))
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    if not 0 <= index < len(body):
        raise IndexError("Paragraph index out of range")
    para = body[index]
    if para.tag != qn("w:p"):
        raise ValueError("Selected element is not a text paragraph")
    if _paragraph_block_language(para) == language and (
            out is None or os.path.abspath(out) == os.path.abspath(docx_path)):
        return None  # already the chosen state in-place: no rewrite, no backup churn
    _remove_lang_bookmarks(para)
    if language:
        _insert_lang_bookmark(root, para, language)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup=backup, timestamped=timestamped)


def duplicate_paragraph(docx_path, index, out=None, backup=True, timestamped=True):
    """Insert a copy of a body element right after it. Returns backup path."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    if not 0 <= index < len(body):
        raise IndexError("Paragraph index out of range")
    if etree.QName(body[index]).localname == "sectPr":
        raise ValueError("Cannot duplicate the final section properties.")
    sect_pr = body.find(qn("w:sectPr"))
    limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
    at = min(index + 1, limit)
    clone = copy.deepcopy(body[index])
    _fresh_copy_identities(clone, root)
    body.insert(at, clone)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup=backup, timestamped=timestamped)


def rewrite_paragraphs(docx_path, edits, out=None, backup=True, timestamped=True):
    """Apply {body_index: new_text} paragraph rewrites in one write.

    Styles, numbering and unchanged run formatting are preserved
    (minimal-diff text application per paragraph)."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    for index, text in edits.items():
        if not 0 <= index < len(body) or body[index].tag != qn("w:p"):
            raise ValueError("Selected element is not a text paragraph")
        _apply_text_keep_runs(body[index], text)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup=backup, timestamped=timestamped)


def apply_preview_edits(docx_path, plain_edits=None, deletions=(), insertions=(),
                        code_replacements=(), out=None, backup=True, timestamped=True):
    """Apply preview-edit operations in one load/write transaction.

    plain_edits: {body_index: new_text}; deletions: body indexes;
    insertions: [(anchor_index, [texts])] plain paragraphs inserted
    before the element at anchor_index; code_replacements:
    [(start, count, new_text, language, theme, font, size, fill)].
    Operations apply in descending index order so anchors stay valid.
    Returns the backup path."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    priority = {"code": 0, "delete": 1, "edit": 2, "insert": 3}
    ops = []
    for index, text in (plain_edits or {}).items():
        ops.append((index, "edit", text))
    for index in deletions:
        ops.append((index, "delete", None))
    for anchor, texts in insertions:
        ops.append((anchor, "insert", list(texts)))
    for replacement in code_replacements:
        ops.append((replacement[0], "code", replacement))
    ops.sort(key=lambda op: (-op[0], priority[op[1]]))
    for anchor, kind, payload in ops:
        if kind == "edit":
            if not 0 <= anchor < len(body) or body[anchor].tag != qn("w:p"):
                raise ValueError("Selected element is not a text paragraph")
            _apply_text_keep_runs(body[anchor], payload)
        elif kind == "delete":
            if not 0 <= anchor < len(body):
                raise IndexError("Paragraph index out of range")
            body.remove(body[anchor])
        elif kind == "insert":
            sect_pr = body.find(qn("w:sectPr"))
            limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
            at = max(0, min(int(anchor), limit))
            for offset, text in enumerate(payload):
                body.insert(at + offset, _plain_paragraph(text))
        else:
            start, count, text, language, theme, font, size, fill = payload
            if start < 0 or start + count > len(body):
                raise IndexError("Code block out of range")
            marker = next((m for m in (_paragraph_block_language(body[start + k])
                                       for k in range(count)) if m), None)
            for _ in range(count):
                body.remove(body[start])
            lines = tokenize_lines(text, language)
            colors = THEMES.get(theme, {})
            for offset, line in enumerate(lines):
                body.insert(start + offset,
                            make_paragraph(line, colors, font, size, fill, 360))
            if marker and lines:
                _insert_lang_bookmark(root, body[start], marker)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup=backup, timestamped=timestamped)


def _resolve_edit_numbering(data, body, index, info, numbering, level):
    """(num_id, use_level) for an edit_paragraph numbering request."""
    if numbering == "keep":
        num_id = info["num_id"] if info["num_id"] and info["num_id"] != "0" else None
        return num_id, info["level"]
    if numbering == "continue":
        num_id = find_numbering_near(body, index)
        if num_id is None:
            raise ValueError("No neighbouring numbered paragraph found to continue.")
        return num_id, level
    if numbering:
        return ensure_numbering(data, numbering, level), level
    return "0", 0


def _apply_style_and_numbering(ppr, style, num_id, use_level):
    """Replace the paragraph style/numbering properties in schema order."""
    for child in list(ppr):
        if child.tag in (qn("w:pStyle"), qn("w:numPr")):
            ppr.remove(child)
    if style:
        ppr.insert(0, etree.Element(qn("w:pStyle")))
        ppr[0].set(qn("w:val"), style)
    if num_id is not None:
        numpr = etree.Element(qn("w:numPr"))
        _insert_in_ppr_order(ppr, numpr)
        etree.SubElement(numpr, qn("w:ilvl")).set(qn("w:val"), str(use_level))
        etree.SubElement(numpr, qn("w:numId")).set(qn("w:val"), str(num_id))


def _restyle_runs(p, font, size, effective_bold, color, italic, require_text):
    """Apply run properties; optionally only to runs that carry text."""
    runs = p.findall(qn("w:r"))
    for run in (runs if require_text else list(runs)):
        if require_text and run.find(qn("w:t")) is None:
            continue
        rpr = run.find(qn("w:rPr"))
        if rpr is None:
            rpr = etree.Element(qn("w:rPr"))
            run.insert(0, rpr)
        _update_run_rpr(rpr, font=font, size=size, bold=effective_bold, color=color, italic=italic)


def edit_paragraph(docx_path, index, text=None, style=None, numbering=None,
                   level=0, font=None, size=20, bold=False, color=None,
                   italic=False, out=None, backup=True, timestamped=True):
    """Restyle and/or rewrite an existing paragraph. Returns (True, backup_path).

    numbering: None removes numbering, "keep" preserves it, "continue" uses a
    neighbouring list, or a NUMBERING_FORMATS key creates/reuses a format.
    """
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    if not 0 <= index < len(body) or body[index].tag != qn("w:p"):
        raise ValueError("Selected element is not a text paragraph")
    p = body[index]
    for tag in ("w:drawing", "w:pict", "w:hyperlink", "w:object", "w:fldSimple"):
        if p.find(".//" + qn(tag)) is not None:
            raise ValueError(
                "This paragraph contains an image, link, or field and cannot be "
                "edited safely here.")

    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        p.insert(0, ppr)
    info = read_paragraph_info(data, body, index)

    num_id, use_level = _resolve_edit_numbering(data, body, index, info, numbering, level)
    _apply_style_and_numbering(ppr, style, num_id, use_level)

    effective_bold = bool(bold and style and style.startswith("Heading"))
    if text is None:
        _restyle_runs(p, font, size, effective_bold, color, italic, require_text=True)
    else:
        _apply_text_keep_runs(p, text)
        # formatting of unchanged parts is kept; apply requested run props to remaining runs
        _restyle_runs(p, font, size, effective_bold, color, italic, require_text=False)

    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup=backup, timestamped=timestamped)
    return True, backup_path


_RPR_MANAGED = (
    qn("w:rFonts"),
    qn("w:b"),
    qn("w:i"),
    qn("w:color"),
    qn("w:sz"),
    qn("w:szCs"),
)


def _insert_rpr_child(rpr, element, first=False):
    """Insert an rPr child, keeping the managed OOXML order (rFonts, b, i, color, sz, szCs)."""
    if first:
        rpr.insert(0, element)
        return element
    last = None
    for child in list(rpr):
        if child.tag in _RPR_MANAGED:
            last = child
    index = 0 if last is None else rpr.index(last) + 1
    rpr.insert(index, element)
    return element


def _update_run_rpr(rpr, font=None, size=20, bold=False, color=None, italic=False):
    """Update run properties in place: create only missing children, never duplicate,
    and keep the OOXML run-rPr child order (rFonts, b, i, color, sz, szCs)."""
    if font:
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = _insert_rpr_child(rpr, etree.Element(qn("w:rFonts")), first=True)
        for attr in ("ascii", "hAnsi", "cs"):
            fonts.set(qn("w:" + attr), font)
    if bold:
        b = rpr.find(qn("w:b"))
        if b is None:
            _insert_rpr_child(rpr, etree.Element(qn("w:b")))
    if italic:
        i = rpr.find(qn("w:i"))
        if i is None:
            _insert_rpr_child(rpr, etree.Element(qn("w:i")))
    if color:
        color_el = rpr.find(qn("w:color"))
        if color_el is None:
            color_el = etree.Element(qn("w:color"))
            _insert_rpr_child(rpr, color_el)
        color_el.set(qn("w:val"), color)
    sz = rpr.find(qn("w:sz"))
    if sz is None:
        sz = _insert_rpr_child(rpr, etree.Element(qn("w:sz")))
    sz.set(qn("w:val"), str(size))
    szcs = rpr.find(qn("w:szCs"))
    if szcs is None:
        szcs = _insert_rpr_child(rpr, etree.Element(qn("w:szCs")))
    szcs.set(qn("w:val"), str(size))


_PPR_ORDER = ("pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
              "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
              "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd",
              "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc",
              "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr",
              "sectPr", "pPrChange")


def _insert_in_ppr_order(ppr, element):
    """Insert a child of w:pPr where the schema wants it (Word can reject out-of-order children)."""
    name = etree.QName(element).localname
    rank = _PPR_ORDER.index(name) if name in _PPR_ORDER else len(_PPR_ORDER)
    for position, child in enumerate(ppr):
        other = etree.QName(child).localname
        if (_PPR_ORDER.index(other) if other in _PPR_ORDER else len(_PPR_ORDER)) > rank:
            ppr.insert(position, element)
            return
    ppr.append(element)


def _set_num_pr(p, num_id, ilvl=0):
    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        p.insert(0, ppr)
    numpr = ppr.find(qn("w:numPr"))
    if numpr is None:
        numpr = etree.Element(qn("w:numPr"))
        _insert_in_ppr_order(ppr, numpr)
    ilvl_node = numpr.find(qn("w:ilvl"))
    if ilvl_node is None:
        ilvl_node = etree.Element(qn("w:ilvl"))
        numpr.insert(0, ilvl_node)
    ilvl_node.set(qn("w:val"), str(ilvl))
    numid_node = numpr.find(qn("w:numId"))
    if numid_node is None:
        numid_node = etree.SubElement(numpr, qn("w:numId"))
    numid_node.set(qn("w:val"), str(num_id))


def fix_heading_numbering(docx_path, out=None, backup=True):
    """Unify headings of the same style onto one numbering instance.

    Returns (fixed_indexes, master_num_id). The most common numId per heading
    style wins; ties use the first heading in document order.
    """
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")

    by_style = {}
    for i, p in enumerate(body):
        if p.tag != qn("w:p"):
            continue
        info = read_paragraph_info(data, body, i)
        style = info["style"] or ""
        if not style.startswith("Heading") or not info["text"].strip():
            continue
        by_style.setdefault(style, []).append((i, info))

    fixed = []
    masters = []
    for style, headings in by_style.items():
        if len(headings) < 2:
            continue
        counts = {}
        for _, info in headings:
            nid = info["num_id"]
            if nid and nid != "0":
                counts[nid] = counts.get(nid, 0) + 1
        if not counts:
            continue
        master = sorted(counts, key=lambda n: (-counts[n], n))[0]
        master_ilvl = next(info["level"] for _, info in headings
                           if info["num_id"] == master)
        masters.append((len(headings), master))
        for i, info in headings:
            if info["num_id"] != master:
                _set_num_pr(body[i], master, master_ilvl)
                fixed.append(i)

    if not fixed:
        return [], None
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    _finish_write(docx_path, target, infos, data, backup)
    master = max(masters)[1]
    return sorted(fixed), master


def describe_paragraphs(data):
    """Map body index -> {text, image, style, num_id, ilvl} for GUI preview."""
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    result = {}
    for i, p in enumerate(body):
        if p.tag != qn("w:p"):
            continue
        ppr = p.find(qn("w:pPr"))
        style = num_id = None
        ilvl = 0
        image = False
        if ppr is not None:
            node = ppr.find(qn("w:pStyle"))
            if node is not None:
                style = node.get(qn("w:val"))
            numpr = ppr.find(qn("w:numPr"))
            if numpr is not None:
                node = numpr.find(qn("w:numId"))
                if node is not None:
                    num_id = node.get(qn("w:val"))
                node = numpr.find(qn("w:ilvl"))
                if node is not None and node.get(qn("w:val")):
                    ilvl = int(node.get(qn("w:val")))
        image = any(a.endswith("}embed") for node in p.iter() for a in node.attrib)
        result[i] = {"text": paragraph_text(p), "image": image, "style": style,
                     "num_id": num_id, "ilvl": ilvl}
    return result


def set_paragraph_numbering(docx_path, index, num_id, ilvl=0, out=None, backup=True):
    """Re-point one paragraph at an existing numbering instance."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or not 0 <= index < len(body) or body[index].tag != qn("w:p"):
        raise ValueError("Paragraph index out of range")
    p = body[index]
    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        p.insert(0, ppr)
    numpr = ppr.find(qn("w:numPr"))
    if numpr is None:
        numpr = etree.Element(qn("w:numPr"))
        _insert_in_ppr_order(ppr, numpr)
    ilvl_node = numpr.find(qn("w:ilvl"))
    if ilvl_node is None:
        ilvl_node = etree.Element(qn("w:ilvl"))
        numpr.insert(0, ilvl_node)
    ilvl_node.set(qn("w:val"), str(ilvl))
    numid_node = numpr.find(qn("w:numId"))
    if numid_node is None:
        numid_node = etree.SubElement(numpr, qn("w:numId"))
    numid_node.set(qn("w:val"), str(num_id))
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup)
    return backup_path


def list_table_paragraphs(docx_path):
    """Return paragraphs inside tables as (table, row, col, para) locations."""
    _, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    result = []
    for t, table in enumerate(body.findall(qn("w:tbl"))):
        for r, row in enumerate(table.findall(qn("w:tr"))):
            for c, cell in enumerate(row.findall(qn("w:tc"))):
                for p, para in enumerate(cell.findall(qn("w:p"))):
                    result.append({
                        "location": (t, r, c, p),
                        "text": paragraph_text(para),
                        "table": t, "row": r, "col": c, "para": p,
                    })
    return result


def _table_paragraph(root, location):
    t, r, c, p = location
    body = root.find(qn("w:body"))
    tables = body.findall(qn("w:tbl"))
    if not 0 <= t < len(tables):
        raise ValueError("Table index out of range")
    rows = tables[t].findall(qn("w:tr"))
    if not 0 <= r < len(rows):
        raise ValueError("Row index out of range")
    cells = rows[r].findall(qn("w:tc"))
    if not 0 <= c < len(cells):
        raise ValueError("Cell index out of range")
    paragraphs = cells[c].findall(qn("w:p"))
    if not 0 <= p < len(paragraphs):
        raise ValueError("Paragraph index out of range")
    return cells[c], paragraphs[p]


def table_insert_code(docx_path, location, code, position="after",
                      out=None, theme="Editor (Geany-like)", font="Consolas",
                      size=20, fill="F7F7F7", indent=360, backup=True,
                      language="python"):
    """Insert a highlighted code block beside a paragraph in a table cell."""
    colors = THEMES.get(theme, {})
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    cell, target = _table_paragraph(root, location)
    anchor = cell.index(target)
    lines = tokenize_lines(code, language)
    for offset, line in enumerate(lines):
        para = make_paragraph(line, colors, font, size, fill, indent)
        cell.insert(anchor + (1 + offset if position == "after" else offset), para)
    backup_path = _write_document(docx_path, root, infos, data, out, backup)
    return len(lines), backup_path


def table_edit_paragraph(docx_path, location, text=None, style=None,
                         numbering=None, level=0, font=None, size=20,
                         bold=False, color=None, italic=False, out=None, backup=True):
    """Restyle or rewrite a paragraph inside a table cell."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    _, para = _table_paragraph(root, location)
    ppr = para.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        para.insert(0, ppr)
    for child in list(ppr):
        if child.tag in (qn("w:pStyle"), qn("w:numPr")):
            ppr.remove(child)
    if style:
        head = etree.Element(qn("w:pStyle"))
        head.set(qn("w:val"), style)
        ppr.insert(0, head)
    if numbering == "continue":
        raise ValueError("Numbering continuation is not supported inside table cells")
    num_id = None
    if numbering:
        num_id = ensure_numbering(data, numbering, level)
    else:
        num_id = "0"
    numpr = etree.Element(qn("w:numPr"))
    _insert_in_ppr_order(ppr, numpr)
    etree.SubElement(numpr, qn("w:ilvl")).set(qn("w:val"), str(level))
    etree.SubElement(numpr, qn("w:numId")).set(qn("w:val"), str(num_id))

    effective_bold = bool(bold and style and style.startswith("Heading"))
    if text is None:
        for run in para.findall(qn("w:r")):
            if run.find(qn("w:t")) is None:
                continue
            rpr = run.find(qn("w:rPr"))
            if rpr is None:
                rpr = etree.Element(qn("w:rPr"))
                run.insert(0, rpr)
            _update_run_rpr(rpr, font=font, size=size, bold=effective_bold, color=color, italic=italic)
    else:
        text_runs = [run for run in para.findall(qn("w:r"))
                     if run.find(qn("w:t")) is not None]
        if text_runs:
            target_run = text_runs[0]
            for run in text_runs[1:]:
                for node in run.findall(qn("w:t")):
                    node.text = ""
        else:
            target_run = etree.SubElement(para, qn("w:r"))
        target_node = target_run.find(qn("w:t"))
        if target_node is None:
            target_node = etree.SubElement(target_run, qn("w:t"))
        target_node.text = text
        rpr = target_run.find(qn("w:rPr"))
        if rpr is None:
            rpr = etree.Element(qn("w:rPr"))
            target_run.insert(0, rpr)
        _update_run_rpr(rpr, font=font, size=size, bold=effective_bold, color=color, italic=italic)

    backup_path = _write_document(docx_path, root, infos, data, out, backup)
    return backup_path


def find_libreoffice():
    """Locate LibreOffice on Windows, Linux or macOS."""
    direct = shutil.which("soffice.exe") or shutil.which("soffice") or shutil.which("libreoffice")
    if direct and os.path.isfile(direct):
        return direct
    if platform.system() == "Windows":
        roots = [os.environ.get("ProgramFiles"),
                 os.environ.get("ProgramFiles(x86)"),
                 os.environ.get("LOCALAPPDATA")]
        for root in roots:
            if root:
                candidate = os.path.join(root, "LibreOffice", "program", "soffice.exe")
                if os.path.isfile(candidate):
                    return candidate
    for candidate in ("/usr/bin/libreoffice", "/usr/bin/soffice",
                      "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if os.path.isfile(candidate):
            return candidate
    return None


def render_pdf(docx_path, out_dir=None):
    """Convert a .docx to PDF with a private headless LibreOffice profile."""
    exe = find_libreoffice()
    if not exe:
        raise RuntimeError("LibreOffice was not found on this system.")
    out_dir = out_dir or tempfile.mkdtemp(prefix="meikadocs-preview-")
    os.makedirs(out_dir, exist_ok=True)
    profile = pathlib.Path(tempfile.mkdtemp(prefix="meikadocs-lo-")).as_uri()
    command = [exe, "-env:UserInstallation=" + profile, "--headless",
               "--convert-to", "pdf", "--outdir", out_dir, docx_path]
    result = subprocess.run(command, capture_output=True, text=True, timeout=180)
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
    if result.returncode != 0 or not os.path.isfile(pdf):
        raise RuntimeError("LibreOffice could not render the document: "
                           + (result.stderr or result.stdout or "unknown error"))
    return pdf


def render_preview_images(pdf_path, scale=1.5):
    """Render PDF pages to PNG files using PyMuPDF."""
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            raise RuntimeError("PyMuPDF is required for page preview (pip install PyMuPDF).")
    document = fitz.open(pdf_path)
    folder = tempfile.mkdtemp(prefix="meikadocs-pages-")
    paths = []
    for number, page in enumerate(document, start=1):
        pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
        path = os.path.join(folder, "page-%d.png" % number)
        pixmap.save(path)
        paths.append(path)
    return paths


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version", action="version", version="MeikaDocs %s" % VERSION)
    ap.add_argument("docx", help="target .docx file")
    ap.add_argument("code", nargs="?", help="Python source file to insert")
    ap.add_argument("--list", action="store_true", help="list body indexes")
    ap.add_argument("--after-index", type=int, help="insert after this body-child index")
    ap.add_argument("--after-text", help="insert after the paragraph containing this text")
    ap.add_argument("--out", help="output path (default: overwrite the input)")
    ap.add_argument("--theme", default="Editor (Geany-like)",
                    help="colour theme name")
    ap.add_argument("--font", default="Consolas", help="code font family")
    ap.add_argument("--size", type=int, default=10, help="font size in points")
    ap.add_argument("--background", default="F7F7F7",
                    help="code background hex colour (without #)")
    ap.add_argument("--language", default="python", help="Pygments language name")
    ap.add_argument("--no-backup", action="store_true",
                    help="do not create a .bak when overwriting the original")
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
    count, backup_path = insert_code(
        args.docx, code, idx, out=args.out, backup=not args.no_backup,
        theme=args.theme, font=args.font, size=args.size * 2,
        fill=args.background, language=args.language)
    print("Inserted %d highlighted lines after index %d into %s"
          % (count, idx, args.out or args.docx))
    if backup_path:
        print("Backup:", backup_path)


if __name__ == "__main__":
    sys.exit(main())
