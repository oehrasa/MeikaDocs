"""Document editing operations: text rewrites, restyling, moves and preview commits."""
import copy
import os
import re

from lxml import etree
from meikadocs.engine.xmlsafe import fromstring as _safe_xml

from meikadocs.languages import LANGUAGES
from meikadocs.engine.blocklang import (
    _insert_lang_bookmark, _paragraph_block_language, _remove_lang_bookmarks)
from meikadocs.engine.ooxml import (
    XML_SPACE, THEMES, qn, make_paragraph, tokenize_lines, _insert_in_ppr_order,
    _update_run_rpr, _NS_A, _NS_WP, paragraph_text)
from meikadocs.engine.insert import _q2
from meikadocs.engine.pages import read_paragraph_info
from meikadocs.engine.package import load, _finish_write, _write_document
from meikadocs.engine.numbering import ensure_numbering, find_numbering_near
from meikadocs.engine.insert import _plain_paragraph


def copy_paragraph_format(docx_path, source_index, target_indexes,
                          out=None, backup=True):
    """Copy paragraph style, numbering and run formatting; keep target text."""
    infos, data = load(docx_path)
    root = _safe_xml(data["word/document.xml"])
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
    root = _safe_xml(data["word/document.xml"])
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


def _editable_paragraph(docx_path, index, guard_rich):
    """Load and validate one editable paragraph; returns (infos, data, root, p, ppr)."""
    infos, data = load(docx_path)
    root = _safe_xml(data["word/document.xml"])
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
    root = _safe_xml(data["word/document.xml"])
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
    root = _safe_xml(data["word/document.xml"])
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
    root = _safe_xml(data["word/document.xml"])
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
    root = _safe_xml(data["word/document.xml"])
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
    root = _safe_xml(data["word/document.xml"])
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
    root = _safe_xml(data["word/document.xml"])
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


def fix_heading_numbering(docx_path, out=None, backup=True, timestamped=True):
    """Unify headings of the same style onto one numbering instance.

    Returns (fixed_indexes, master_num_id). The most common numId per heading
    style wins; ties use the first heading in document order.
    """
    infos, data = load(docx_path)
    root = _safe_xml(data["word/document.xml"])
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
    _finish_write(docx_path, target, infos, data, backup, timestamped=timestamped)
    master = max(masters)[1]
    return sorted(fixed), master


def describe_paragraphs(data):
    """Map body index -> {text, image, style, num_id, ilvl} for GUI preview."""
    root = _safe_xml(data["word/document.xml"])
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
    root = _safe_xml(data["word/document.xml"])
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
