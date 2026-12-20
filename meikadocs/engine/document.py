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
import copy
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile

from meikadocs.languages import LANGUAGES
from meikadocs.settings import VERSION
from meikadocs.engine.ooxml import (
    _NS_WP, _NS_A,
    XML_SPACE, NUMBERING_PART, qn, _ooxml_bool_on, paragraph_text,
    _dominant_run_style, THEMES, make_paragraph, tokenize_lines,
    _insert_in_ppr_order)
from meikadocs.engine.detection import (
    guess_language, _build_detect_context, detect_code_block_ranges)
from meikadocs.engine.package import load, _finish_write, _write_document
from meikadocs.engine.numbering import ensure_numbering, find_numbering_near
from meikadocs.engine.ooxml import _update_run_rpr as _update_run_rpr
from meikadocs.engine.insert import insert_code, _plain_paragraph, _q2, _table_listing
from meikadocs.engine.blocklang import (
    _paragraph_block_language, _remove_lang_bookmarks, _insert_lang_bookmark)

from lxml import etree

from meikadocs.engine import detection as _detection_module
from meikadocs.engine import ooxml as _ooxml_module
from meikadocs.engine import package as _package_module
from meikadocs.engine import numbering as _numbering_module
from meikadocs.engine import insert as _insert_module

# Re-export every moved helper: the root facades merge vars(document) and
# tests/tools patch engine.<name> directly, so this namespace must stay a
# superset of the pre-split module's.
for _module in (_ooxml_module, _detection_module, _package_module, _numbering_module,
                _insert_module):
    globals().update({_name: _value for _name, _value in vars(_module).items()
                      if not _name.startswith("__") and _name not in globals()})
del _module


# Numbering formats offered by the GUI, mapped to WordprocessingML numFmt values.


# Color palettes. Keys are Pygments token types; values are hex RGB (no '#').


# Strong foreign markers, checked before the Python keyword hint so that
# e.g. a Java/Go "import" line is not claimed as Python.


# A one-line snippet can make Pygments guess an obscure lexer; keep it only with real markers.


# Every package part the read-only analysis (read_document + detector) can touch.
_READ_PARTS = ("word/document.xml", "word/styles.xml", "word/numbering.xml",
               "word/theme/theme1.xml")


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


# 8.4: single scoring config. Content has the largest weight; no single weak
# signal passes alone. Values chosen from tests/corpus.py (see corpus report).


# 8.4 manual session controls
# Marks hold the element itself (strongly, so its identity cannot be recycled by another
# document). They are session-only; the GUI uses the index-based parameters instead.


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


def _section_page_increment(sect_pr):
    """1 when a section break starts a new page, else 0 (continuous/nextColumn)."""
    if sect_pr is None:
        return 0
    type_el = sect_pr.find(qn("w:type"))
    value = (type_el.get(qn("w:val")) if type_el is not None else "nextPage") or "nextPage"
    return 0 if value in ("continuous", "nextColumn") else 1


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
