"""Low-level OOXML element helpers shared by the engine modules."""
import contextvars
import functools
import re

from lxml import etree
from meikadocs.engine.xmlsafe import fromstring as _safe_xml
from pygments import lex
from pygments.lexers import PythonLexer, get_lexer_by_name
from pygments.token import Token

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


_FORMAT_MEMO = contextvars.ContextVar("para_format_memo", default=None)


_NOISE_FIELD = re.compile(r"\b(PAGE|NUMPAGES|SECTIONPAGES|NUMWORDS)\b")


@functools.lru_cache(maxsize=None)
def qn(tag):
    """Turn 'w:p' into '{http://...}p' (cached: one 3000-paragraph pass calls it ~130k times)."""
    prefix, local = tag.split(":")
    return "{%s}%s" % ({"w": W}[prefix], local)


def _ooxml_bool_on(element):
    """OOXML on/off element: bare or non-false val counts as on."""
    if element is None:
        return False
    val = (element.get(qn("w:val")) or "").strip().lower()
    return val not in ("0", "false", "off", "none")


class _ParaProps:
    """Every fact the detector needs about ONE paragraph, from a single subtree walk.

    Built by `_compute_para_props` and remembered per pass (see `_para_props`), so the
    format / font / shading / noise / text readers cost one walk together instead of
    five separate ones per paragraph."""
    __slots__ = ("size", "color", "colors", "fonts", "pstyle", "bordered", "numpr",
                 "line", "before", "shaded", "noise", "text")


_NO_SHADE_FILLS = ("auto", "clear", "none", "transparent", "ffffff", "000000")


def _compute_para_props(p):
    """One walk over the paragraph subtree collecting its properties.

    Same facts, and the same answers, as the separate readers it replaces
    (`_para_format`, `_monospace`'s font scan, `_shaded`, `_bordered`, the spacing
    and numbering lookups, `_noise_elements` and the paragraph text)."""
    sz_tag, color_tag, rpr_tag = qn("w:sz"), qn("w:color"), qn("w:rPr")
    val, rfonts, shd_tag = qn("w:val"), qn("w:rFonts"), qn("w:shd")
    ppr_tag, pstyle_tag = qn("w:pPr"), qn("w:pStyle")
    numpr_tag, spacing_tag = qn("w:numPr"), qn("w:spacing")
    r_tag, footnote, endnote = qn("w:r"), qn("w:footnoteReference"), qn("w:endnoteReference")
    fldsimple, fldchar = qn("w:fldSimple"), qn("w:fldChar")
    instr, t_tag, br_tag, tab_tag = qn("w:instrText"), qn("w:t"), qn("w:br"), qn("w:tab")

    size = first = None
    colors, fonts = set(), set()
    shaded = bordered = numpr = False
    pstyle = line = before = None
    skip = set()                      # elements whose text is page furniture
    pieces = []                       # (kind, element) in document order
    seen_ppr = False

    for el in p.iter():
        tag = el.tag
        if tag == rpr_tag:
            sz = el.find(sz_tag)
            if sz is not None and sz.get(val):
                try:
                    number = int(sz.get(val))
                except ValueError:
                    number = None
                if number is not None and (size is None or number > size):
                    size = number
            col = el.find(color_tag)
            if col is not None and col.get(val) and col.get(val).lower() != "auto":
                upper = col.get(val).upper()
                colors.add(upper)
                if first is None:
                    first = upper
            rf = el.find(rfonts)
            if rf is not None:
                for attr in ("ascii", "hAnsi", "cs"):
                    found = rf.get(qn("w:" + attr))
                    if found:
                        fonts.add(found)
        elif tag == ppr_tag and not seen_ppr and el.getparent() is p:
            seen_ppr = True
            ps = el.find(pstyle_tag)
            if ps is not None:
                pstyle = ps.get(val)
            numpr = el.find(numpr_tag) is not None
            bordered = el.find(qn("w:pBdr")) is not None
            sp = el.find(spacing_tag)
            if sp is not None:
                raw = sp.get(qn("w:line"))
                if raw is not None:
                    try:
                        line = int(raw)
                    except ValueError:
                        line = None
                raw = sp.get(qn("w:before"))
                if raw is not None:
                    try:
                        before = int(raw)
                    except ValueError:
                        before = None
        elif tag == shd_tag:
            fill = el.get(qn("w:fill"))
            if fill and fill.lower() not in _NO_SHADE_FILLS:
                shaded = True
        elif tag == r_tag:
            if _is_superscript_run(el) or el.find(footnote) is not None \
                    or el.find(endnote) is not None:
                skip.update(el.iter())
        elif tag == fldsimple:
            if _NOISE_FIELD.search(el.get(qn("w:instr")) or ""):
                skip.update(el.iter())
        if tag == fldchar:
            pieces.append(("fld", el))
        elif tag == instr:
            pieces.append(("instr", el))
        elif tag == t_tag:
            pieces.append(("t", el))
        elif tag == br_tag:
            pieces.append(("br", el))
        elif tag == tab_tag:
            pieces.append(("tab", el))

    # complex fields: begin ... instrText ... separate ... end (the result text is furniture)
    stack = []
    for kind, el in pieces:
        if kind == "fld":
            ftype = el.get(qn("w:fldCharType"))
            if ftype == "begin":
                stack.append({"instr": "", "noise": False})
            elif ftype == "separate" and stack:
                stack[-1]["noise"] = bool(_NOISE_FIELD.search(stack[-1]["instr"]))
            elif ftype == "end" and stack:
                stack.pop()
        elif kind == "instr" and stack:
            stack[-1]["instr"] += el.text or ""
        elif kind == "t" and any(f["noise"] for f in stack):
            skip.add(el)

    out = []
    for kind, el in pieces:
        if skip and el in skip:
            continue
        if kind == "t":
            out.append(el.text or "")
        elif kind == "tab":
            parent = el.getparent()
            if parent is not None and parent.tag == r_tag:
                out.append("\t")
        elif kind == "br" and el.get(qn("w:type")) in (None, "textWrapping"):
            out.append("\n")

    rec = _ParaProps()
    rec.size, rec.color, rec.colors = size, first, colors
    rec.fonts, rec.pstyle, rec.bordered, rec.numpr = fonts, pstyle, bordered, numpr
    rec.line, rec.before, rec.shaded, rec.noise = line, before, shaded, skip
    rec.text = "".join(out)
    return rec


def _para_props(p):
    """The paragraph's property record, remembered for the running detect pass."""
    memo = _FORMAT_MEMO.get()
    if memo is not None:
        hit = memo.get(id(p))
        if hit is not None and hit[0] is p:
            return hit[1]
    rec = _compute_para_props(p)
    if memo is not None:
        memo[id(p)] = (p, rec)
    return rec


def _para_text(p, cache=None):
    """Text the detector reads (noise-stripped). `cache`, when given, is a per-call
    {id: (element, text)} memo scoped to ONE detect pass; nothing crosses documents."""
    if cache is not None:
        entry = cache.get(id(p))
        if entry is not None and entry[0] is p:
            return entry[1]
    if _FORMAT_MEMO.get() is not None:
        result = _para_props(p).text          # a running pass already holds the walk
    else:
        result = _para_text_compute(p)
    if cache is not None:
        cache[id(p)] = (p, result)
    return result


def _para_text_compute(p):
    """Text the detector reads: like paragraph_lines_text but without footnote marks, superscripts and
    page-number fields, so a "2" or a page number can neither make nor hide a code line.

    Outside a detect pass this stays the light text-only path: `read_document` asks for
    the text of every paragraph and must not pay for the full property record."""
    if _has_noise_ref(p):
        return paragraph_lines_text(p, skip=_noise_elements(p))
    return paragraph_lines_text(p)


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


def _para_format(p):
    """(largest w:sz, first non-auto colour, set of non-auto colours); the record behind it is
    remembered per paragraph inside a detect pass (a context variable, so it is thread-safe and
    never survives the pass)."""
    rec = _para_props(p)
    return rec.size, rec.color, rec.colors


def _para_size(p):
    return _para_props(p).size


def _para_color(p):
    return _para_props(p).color


def _para_colors(p):
    return set(_para_props(p).colors)


def _shaded(p):
    return _para_props(p).shaded


def _bordered(p):
    return _para_props(p).bordered


def _leading_whitespace(p, text=None):
    text = _para_text(p) if text is None else text
    stripped = text.lstrip(" \t")
    return len(text) != len(stripped) and bool(stripped)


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


STYLES_PART = "word/styles.xml"


NUMBERING_PART = "word/numbering.xml"


THEME_PART = "word/theme/theme1.xml"


def _theme_fonts(data):
    """Theme latin typefaces keyed by theme-font slot name (major/minor × script)."""
    raw = data.get(THEME_PART) if data else None
    if not raw:
        return {}
    try:
        root = _safe_xml(raw)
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
        root = _safe_xml(data[STYLES_PART])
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


_PPR_ORDER = ("pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
              "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
              "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd",
              "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc",
              "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr",
              "sectPr", "pPrChange")


R_ID_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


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


_READ_PARTS = ("word/document.xml", "word/styles.xml", "word/numbering.xml",
               "word/theme/theme1.xml")
