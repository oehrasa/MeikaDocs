"""Document reading and page mapping (stored breaks and rendered pages)."""
import hashlib
import os
import pathlib
import platform
import shutil
import subprocess
import tempfile
from collections import OrderedDict

from lxml import etree
from meikadocs.engine.xmlsafe import fromstring as _safe_xml

from meikadocs.engine.ooxml import (
    NUMBERING_PART, _READ_PARTS, qn, _ooxml_bool_on, paragraph_text,
    paragraph_lines_text, _dominant_run_style)
from meikadocs.engine.package import load
from meikadocs.engine.detection import (
    detect_code_block_ranges, _build_detect_context, guess_language)
from meikadocs.engine.insert import _table_listing
from meikadocs.engine.blocklang import _paragraph_block_language

_READ_CACHE_MAX = 4
_READ_CACHE = OrderedDict()          # content key -> cached read_document result


def clear_read_document_cache():
    """Drop the read_document result cache (tests and session resets)."""
    _READ_CACHE.clear()


def _read_content_key(data, manual_code, manual_not_code):
    """Key read_document's result by the parts it loads plus the manual marks.

    Content-keyed, never path-keyed: working copies and sessions that point at
    the same bytes share one entry, and any edit changes the key."""
    h = hashlib.sha256()
    for name in sorted(data):
        h.update(name.encode("utf-8") + b"\0")
        h.update(hashlib.sha256(data[name]).digest())
    h.update(b"|marks|")
    h.update(repr((tuple(manual_code), tuple(manual_not_code))).encode("ascii"))
    return h.hexdigest()


def _copy_read_result(rows, para_info, code_flags):
    """Fresh containers so a caller cannot mutate what the cache holds."""
    return (list(rows),
            {i: {k: (list(v) if isinstance(v, list) else v) for k, v in info.items()}
             for i, info in para_info.items()},
            set(code_flags))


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
        root = _safe_xml(data[NUMBERING_PART])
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
    br, kind = qn("w:br"), qn("w:type")
    for node in el.iter():
        tag = node.tag
        if not isinstance(tag, str):
            continue
        if tag == "lastRenderedPageBreak" or tag.endswith("}lastRenderedPageBreak"):
            count += 1
        elif (tag == br or tag.endswith("}br")) and node.get(kind) == "page":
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


def read_document(path, manual_code=(), manual_not_code=(), detection=None):
    """Return (rows, para_info, code_flags) from one load and one parse.

    code_flags comes from the document-relative detector (own blocks and foreign ones alike);
    manual_* are body-child indexes the user marked. If `detection` is a dict it receives
    ranges / noise / scores for the caller (Normalize needs the noise paragraphs)."""
    _, data = load(path, _READ_PARTS)
    manual_code = tuple(sorted(manual_code))
    manual_not_code = tuple(sorted(manual_not_code))
    key = _read_content_key(data, manual_code, manual_not_code)
    cached = _READ_CACHE.get(key)
    if cached is not None:
        _READ_CACHE.move_to_end(key)
        rows, para_info, code_flags, ranges, noise, scores = cached
        if detection is not None:
            detection.update(ranges=list(ranges), noise=set(noise), scores=dict(scores))
        return _copy_read_result(rows, para_info, code_flags)
    root = _safe_xml(data["word/document.xml"])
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
            # one walk for both: an embedded image and an anchored (floating) drawing
            image = image_anchor = False
            for node in el.iter():
                tag = node.tag
                if not isinstance(tag, str):
                    continue
                if not image_anchor and (tag == "anchor" or tag.endswith("}anchor")):
                    image_anchor = True
                if not image and any(a.endswith("}embed") for a in node.attrib):
                    image = True
                if image and image_anchor:
                    break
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
            para_info[i] = {"text": text, "lines_text": paragraph_lines_text(el), "image": image, "style": style,
                            "num_id": num_id, "ilvl": ilvl, "font": run_font,
                            "size": run_size, "bold": run_bold,
                            "image_anchor": image_anchor}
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
    ranges, noise, scores = list(ranges), set(noise), dict(scores)
    _READ_CACHE[key] = (rows, para_info, code_flags, ranges, noise, scores)
    while len(_READ_CACHE) > _READ_CACHE_MAX:
        _READ_CACHE.popitem(last=False)
    if detection is not None:
        detection.update(ranges=list(ranges), noise=set(noise), scores=dict(scores))
    return _copy_read_result(rows, para_info, code_flags)


def describe_body(path, data=None):
    """Return [(index, text, is_image), ...] for every body child."""
    if data is None:
        _, data = load(path)
    root = _safe_xml(data["word/document.xml"])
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
    root = _safe_xml(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or not 0 <= index < len(body):
        raise ValueError("Paragraph index out of range")
    return read_paragraph_info(data, body, index)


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
