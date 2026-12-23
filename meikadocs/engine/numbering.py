"""Numbering definitions: formats, abstract/num reuse and lookup."""
from lxml import etree
from meikadocs.engine.xmlsafe import fromstring as _safe_xml

from meikadocs.engine.ooxml import NUMBERING_PART, STYLES_PART, qn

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
    root = _safe_xml(data[NUMBERING_PART])

    abstract = _find_matching_abstract(root, fmt, w_fmt, level)
    if abstract is None:
        abstract = _make_abstract(root, fmt, w_fmt, start)
    num_id = _make_num(root, abstract, start, restart)
    data[NUMBERING_PART] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return str(num_id)


def read_heading_styles(data):
    """Return the Heading style IDs actually present in the document."""
    root = _safe_xml(data[STYLES_PART])
    ids = []
    for style in root.iter(qn("w:style")):
        sid = style.get(qn("w:styleId"))
        if sid and sid.startswith("Heading") and sid[len("Heading"):].isdigit():
            ids.append(sid)
    return sorted(ids, key=lambda s: int(s[len("Heading"):]))


def find_adjacent_num_id(body, after_index):
    """Reuse the numbering instance of the paragraph before/after insertion."""
    for i in (after_index, after_index + 1):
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


def _num_id_at(body, i):
    if 0 <= i < len(body) and body[i].tag == qn("w:p"):
        node = body[i].find(".//" + qn("w:numId"))
        if (node is not None and node.get(qn("w:val"))
                and node.get(qn("w:val")) != "0"):
            return node.get(qn("w:val"))
    return None
