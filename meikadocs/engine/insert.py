"""Document insertion operations: code, text, tables, images and structured blocks."""
import copy
import os
import posixpath
import zipfile
import re
import shutil
import subprocess
import tempfile

from lxml import etree

from meikadocs.languages import LANGUAGES
from meikadocs.engine.blocklang import _insert_lang_bookmark, _paragraph_block_language
from meikadocs.engine.ooxml import (
    XML_SPACE, _update_run_rpr, R_ID_NS, _NS_WP, _NS_A, _NS_PIC, _NS_REL_PKG, _NS_CT, _NS_ASVG, _IMAGE_TYPES,
    qn, THEMES, make_paragraph, make_text_run, tokenize_lines, _insert_in_ppr_order,
    paragraph_text, paragraph_lines_text)
from meikadocs.engine.package import load, _finish_write, _write_document
from meikadocs.engine.numbering import ensure_numbering, find_adjacent_num_id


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
