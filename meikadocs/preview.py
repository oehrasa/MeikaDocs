"""Document preview rendering, navigation and selection for the MeikaDocs GUI."""
import ast
import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from meikadocs import i18n
from meikadocs.engine import document as engine
from meikadocs.dialogs import BackupDialog, PagePreviewWindow, ReplaceDialog, TableCellDialog
from meikadocs.text_utils import display_text


def _snippet_around(text, needle):
    """Flattened snippet of `text` windowed around the (lowercased) needle."""
    flat = " ".join((text or "").split())
    if not flat:
        return ""
    pos = flat.lower().find(needle) if needle else 0
    if pos < 0:
        pos = 0
    start = max(0, pos - 20)
    end = min(len(flat), start + 70)
    start = max(0, end - 70)
    return ("…" if start > 0 else "") + flat[start:end] + ("…" if end < len(flat) else "")


def _result_kind(info, idx, code_flags):
    style = (info.get("style") or "") if info else ""
    if style.startswith("Heading"):
        return "heading" + (style[len("Heading"):].strip() or "?")
    if idx in code_flags:
        return "code"
    if info and info.get("table_lines"):
        return "table"
    return "paragraph"


def _collect_search_results(rows, para_info, code_flags, code_lines, query, limit=200):
    """Grouped search results for the Search & go-to popup.

    Returns (results, document_total, code_total); results are capped at
    `limit` per pane. An empty query yields the document outline (headings
    and code-block starts, in document order) and no code results. A bare
    number matches paragraph index and code line number respectively.
    Items are {"source": "doc"|"code", "index"|"line", "kind", "snippet"}.
    """
    needle = (query or "").strip().lower()
    results = []
    if not needle:
        previous_code = False
        for idx, text, _image in rows:
            kind = _result_kind(para_info.get(idx, {}), idx, code_flags)
            is_heading = kind.startswith("heading")
            is_block_start = idx in code_flags and not previous_code
            previous_code = idx in code_flags
            if is_heading or is_block_start:
                results.append({"source": "doc", "index": idx, "kind": kind,
                                "snippet": _snippet_around(text, "")})
        total = len(results)
        return results[:limit], total, 0
    doc_results = []
    for idx, text, image in rows:
        flat = " ".join((text or "").split()).lower()
        if needle in flat or needle == str(idx):
            doc_results.append({"source": "doc", "index": idx,
                                "kind": _result_kind(para_info.get(idx, {}), idx, code_flags),
                                "snippet": _snippet_around(text, needle)})
    code_results = []
    for number, line in enumerate(code_lines, 1):
        if needle in line.lower() or needle == str(number):
            code_results.append({"source": "code", "line": number, "kind": "code",
                                 "snippet": _snippet_around(line, needle)})
    return doc_results[:limit] + code_results[:limit], len(doc_results), len(code_results)


def _aligned_current_lines(snapshot_texts, current_texts):
    """Align snapshot lines to current lines.

    Returns (mapping, insertions): mapping is snap_pos -> cur_pos for
    equal/replaced pairs that correspond; insertions is
    {snap_anchor_pos: [cur texts]} for lines added before that position
    (anchor == len(snapshot) means at the end)."""
    import difflib

    matcher = difflib.SequenceMatcher(a=list(snapshot_texts), b=list(current_texts),
                                      autojunk=False)
    mapping = {}
    insertions = {}
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("equal", "replace"):
            for off in range(min(i2 - i1, j2 - j1)):
                mapping[i1 + off] = j1 + off
        if tag == "insert":
            insertions.setdefault(i1, []).extend(current_texts[j1:j2])
        elif tag == "replace" and (j2 - j1) > (i2 - i1):
            extra = current_texts[j1 + (i2 - i1):j2]
            insertions.setdefault(i2, []).extend(extra)
    return mapping, insertions


def _plan_edit_ops(snapshot, current_texts):
    """Plan engine ops from snapshot entries and current segment texts.

    snapshot: [{"index", "kind": plain|code|fixed, "text"}] in display order.
    Returns {"plain_edits": {idx: text}, "deletions": [idx],
             "insertions": [(anchor_idx, [texts])],
             "code_replacements": [(start, count, new_text)]}.
    Fixed (placeholder) lines are never modified, deleted or inserted into
    by alignment: their changes are ignored."""
    snap_texts = [entry["text"] for entry in snapshot]
    mapping, insertions = _aligned_current_lines(snap_texts, current_texts)
    # contiguous code blocks in snapshot order: (body_start, snap_lo, snap_hi)
    blocks = []
    pos = 0
    while pos < len(snapshot):
        if snapshot[pos]["kind"] == "code":
            start = pos
            while pos < len(snapshot) and snapshot[pos]["kind"] == "code":
                pos += 1
            blocks.append((snapshot[start]["index"], start, pos))
        else:
            pos += 1
    block_of_pos = {}
    for block in blocks:
        for p in range(block[1], block[2]):
            block_of_pos[p] = block
    dirty_blocks = set()
    plain_edits = {}
    deletions = []
    for p, entry in enumerate(snapshot):
        if entry["kind"] == "fixed":
            continue
        if p not in mapping:
            if entry["kind"] == "code":
                dirty_blocks.add(block_of_pos[p][0])
            else:
                deletions.append(entry["index"])
        elif current_texts[mapping[p]] != entry["text"]:
            if entry["kind"] == "code":
                dirty_blocks.add(block_of_pos[p][0])
            else:
                plain_edits[entry["index"]] = current_texts[mapping[p]]
    plain_insertions = []
    for anchor_pos in sorted(insertions):
        texts = insertions[anchor_pos]
        prev_entry = snapshot[anchor_pos - 1] if anchor_pos > 0 else None
        next_entry = snapshot[anchor_pos] if anchor_pos < len(snapshot) else None
        if prev_entry is not None and prev_entry["kind"] == "code" \
                and next_entry is not None and next_entry["kind"] == "code":
            dirty_blocks.add(block_of_pos[anchor_pos - 1][0])
            continue
        if anchor_pos < len(snapshot):
            plain_insertions.append((snapshot[anchor_pos]["index"], texts))
        elif snapshot:
            plain_insertions.append((snapshot[-1]["index"] + 1, texts))
        else:
            plain_insertions.append((0, texts))
    code_replacements = []
    for body_start, lo, hi in blocks:
        if body_start not in dirty_blocks:
            continue
        new_lines = []
        for p in range(lo, hi):
            new_lines.extend(insertions.get(p, []))
            if p in mapping:
                new_lines.append(current_texts[mapping[p]])
        new_lines.extend(insertions.get(hi, []) if hi < len(snapshot)
                         and snapshot[hi]["kind"] == "code" else [])
        old_text = "\n".join(snapshot[p]["text"] for p in range(lo, hi))
        new_text = "\n".join(new_lines)
        if new_text != old_text:
            code_replacements.append((body_start, hi - lo, new_text))
    return {"plain_edits": plain_edits, "deletions": deletions,
            "insertions": plain_insertions, "code_replacements": code_replacements}


class PreviewMixin:
    # ---------- document preview navigation ----------

    def refresh(self):
        if self.pdf_view:
            self.pdf_view = None
            self.pdf_button.configure(text=i18n._('PDF / MD source…'), command=self.open_pdf_source)
        path = self.doc_var.get().strip()
        if not path or not os.path.isfile(path):
            self.status.set(i18n._('Document not found: %s') % path)
            return
        try:
            # 6.1: one load + one parse per GUI action
            if getattr(self, "_manual_path", None) != path:
                engine.clear_manual_marks()
                self._manual_code_idx.clear()
                self._manual_not_code_idx.clear()
                self._manual_path = path
            self._detection = {}
            self.rows, self.para_info, self.code_flags = engine.read_document(
                path, self._manual_code_idx, self._manual_not_code_idx, detection=self._detection)
            # NOTE: undo history is kept in memory in change order; it is never
            # rebuilt from the backups folder (and redo points stay out of it).
        except Exception as exc:
            messagebox.showerror(i18n._('Cannot read document'), str(exc))
            return
        self.selected = None
        self.hit_pos = -1
        self.code_block_target = None
        self._apply_rendered_pages(path)
        view = (getattr(self, "_document_views", None) or {}).get(path) or {}
        if view.get("expanded"):
            self.expanded_blocks = {i for i in view["expanded"] if isinstance(i, int)}
        self.rebuild_preview()
        if view:
            selected = view.get("selected")
            if isinstance(selected, int) and selected in self.para_info:
                self.select_row(selected)
            try:
                self.preview.yview_moveto(float(view.get("scroll", 0.0)))
            except Exception:
                pass
        self.status.set(i18n._('Loaded %d elements from %s') % (len(self.rows), os.path.basename(path)))

    def _block_at(self, idx):
        """Return (start, count) of the code block containing idx, or None."""
        if idx not in self.code_flags:
            return None
        start = idx
        while start > 0 and self.rows[start - 1][0] in self.code_flags:
            start -= 1
        count = 1
        while start + count < len(self.rows) and self.rows[start + count][0] in self.code_flags:
            count += 1
        return start, count

    def edit_code_block(self):
        """Load an existing highlighted block into the code box for editing."""
        if self.pdf_view:
            return self._load_pdf_block(self.selected)
        if self.selected is None:
            messagebox.showwarning(i18n._('Edit code block'),
                                   i18n._('Click a line inside a code block first.'))
            return
        # 8.5/singular edit: contiguous single code block; do NOT bridge noise or merge next listing
        block = self._block_at(self.selected)
        if not block:
            messagebox.showwarning(i18n._('Edit code block'),
                                   i18n._('The selected paragraph is not part of an inserted code block.'))
            return
        start, count = block
        source = self._current_document_path()
        try:
            _, data = engine.load(source)
            text = engine.code_block_text(data, start, count)
        except Exception as exc:
            messagebox.showerror(i18n._('Edit code block'), str(exc))
            return
        # extracted code for a programming language must be syntactically indented; preserve spaces/tabs otherwise
        try:
            from meikadocs.engine import repair as code_repair
            if (self.lang_var.get() or "").lower() in ("python", "py", "python3"):
                text, _warnings, _removed = code_repair.normalize_block(
                    text, language="python", apply_noise_removal=False)
        except Exception:
            pass
        # batch: selecting another block while one is loaded appends it (headers separate them)
        batch = bool(getattr(self, "batch_insert_var", None) and self.batch_insert_var.get())
        if not batch or getattr(self, "code_block_target", None) is None:
            self.code_batch = []
        previous = self.code_batch if batch else None
        if (batch and not previous and self.code_block_target
                and (start, count) != self.code_block_target):
            current = self.code_text.get("1.0", "end-1c").rstrip("\n")
            self.code_batch = [{"start": self.code_block_target[0],
                                "count": self.code_block_target[1],
                                "text": current,
                                "lines": len(current.split("\n"))}]
            previous = self.code_batch
        if batch and previous and (start, count) != (previous[-1]["start"], previous[-1]["count"]):
            previous.append({"start": start, "count": count,
                             "text": text, "lines": len(text.split("\n"))})
            self._render_code_batch()
            self.code_source.set("Source: %d code blocks" % len(previous))
            self._update_code_block_state()
            self._schedule_editor_refresh()
            self.status.set(i18n._('Added block #%d to the batch (%d blocks).') % (start, len(previous)))
            return
        if batch and previous and (start, count) == (previous[-1]["start"], previous[-1]["count"]):
            previous.pop()                    # re-selecting the last block reloads it alone
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", text)
        self.code_source.set("Source: code block #%d" % start)
        self.code_block_target = (start, count)
        self._update_code_block_state()
        self._schedule_editor_refresh()   # programmatic load: syntax + left-pane highlighting
        self.status.set(i18n._('Editing code block #%d — Insert will replace it.') % start)

    def match_previous_heading(self):
        """Re-point the selected heading at the previous heading's list."""
        if self.selected is None:
            messagebox.showwarning(i18n._('Match heading'), i18n._('Select a heading in the preview first.'))
            return
        info = self.para_info.get(self.selected)
        if not info or not (info.get("style") or "").startswith("Heading"):
            messagebox.showwarning(i18n._('Match heading'), i18n._('The selected paragraph is not a heading.'))
            return
        previous = None
        for j in range(self.selected - 1, -1, -1):
            candidate = self.para_info.get(j)
            if (candidate and (candidate.get("style") or "").startswith("Heading")
                    and candidate.get("text", "").strip()
                    and candidate.get("num_id") and candidate["num_id"] != "0"):
                previous = (j, candidate)
                break
        if previous is None:
            messagebox.showwarning(i18n._('Match heading'), i18n._('No earlier numbered heading found.'))
            return
        idx = self.selected
        source = self._current_document_path()
        self._record_history(source, "match heading numbering")
        try:
            backup_path = engine.set_paragraph_numbering(
                source, idx, previous[1]["num_id"], previous[1]["ilvl"],
                out=self._output_target(), backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror(i18n._('Match heading'), str(exc))
            return
        self.last_output = self._output_target() or source
        extra = "\nBackup: " + backup_path if backup_path else ""
        self.status.set(i18n._('Heading #%d now follows heading #%d%s') % (idx, previous[0], extra))
        self.refresh()
        self.select_row(idx)
        self.preview.see("%d.0" % (self.display_rows.index(idx) + 1)
                         if idx in self.display_rows else "1.0")

    def fix_heading_lists(self):
        """Detect headings of one style on different lists and unify them."""
        source = self._current_document_path()
        if not source or not os.path.isfile(source):
            messagebox.showwarning(i18n._('Fix headings'), i18n._('No document loaded.'))
            return
        try:
            _, data = engine.load(source)
            rows = engine.describe_paragraphs(data)
        except Exception as exc:
            messagebox.showerror(i18n._('Fix headings'), str(exc))
            return
        groups = {}
        for info in rows.values():
            style = info.get("style") or ""
            if style.startswith("Heading") and info.get("text", "").strip():
                groups.setdefault(style, set()).add(info.get("num_id"))
        mismatched = {s: ids for s, ids in groups.items()
                      if len({x for x in ids if x and x != "0"}) > 1}
        if not mismatched:
            messagebox.showinfo(i18n._('Fix headings'),
                                i18n._('Each heading style already uses a single list.'))
            return
        detail = "\n".join(
            "%s: %s" % (style, ", ".join(str(x) for x in ids))
            for style, ids in sorted(mismatched.items()))
        if not messagebox.askyesno(
                i18n._('Fix headings'),
                "These heading styles use several lists:\n\n" + detail
                + "\n\nUnify them onto one list per style?"):
            return
        self._record_history(source, "fix heading lists")
        try:
            fixed, master = engine.fix_heading_numbering(
                source, out=self._output_target(), backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror(i18n._('Fix headings'), str(exc))
            return
        self.last_output = self._output_target() or source
        self.refresh()
        self.status.set(i18n._('Fixed %d headings (list N%s)') % (len(fixed), master))

    def copy_style_to_selected(self):
        """Apply the active paragraph's style/numbering to Ctrl-selected lines."""
        targets = [i for i in self.multi_selection if i != self.selected]
        if self.selected is None or not targets:
            messagebox.showwarning(
                i18n._('Copy style'), i18n._('Ctrl+click other paragraphs first, then click Copy style.'))
            return
        source = self._current_document_path()
        self._record_history(source, "copy style to selection")
        try:
            changed, backup_path = engine.copy_paragraph_format(
                source, self.selected, targets,
                out=self._output_target(), backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror(i18n._('Copy style'), str(exc))
            return
        self.last_output = self._output_target() or source
        self.refresh()
        self.status.set(i18n._('Copied style to %d paragraph(s)') % changed)

    def open_backups(self):
        source = self._current_document_path()
        backups = engine.list_backups(source)
        if not backups:
            messagebox.showwarning(i18n._('Backups'), i18n._('No backups found for this document.'))
            return
        BackupDialog(self, source, backups)

    def open_table_cell(self):
        source = self._current_document_path()
        if not source or not os.path.isfile(source):
            messagebox.showwarning(i18n._('Table cell'), i18n._('Choose a valid Word document first.'))
            return
        cells = engine.list_table_paragraphs(source)
        if not cells:
            messagebox.showinfo(i18n._('Table cell'), i18n._('This document has no table paragraphs.'))
            return
        TableCellDialog(self, source, cells)

    def open_replace(self):
        ReplaceDialog(self)

    def open_page_preview(self):
        """Opt-in: render the actual document pages through LibreOffice."""
        source = self._current_document_path()
        if not source or not os.path.isfile(source):
            messagebox.showwarning(i18n._('Page preview'), i18n._('Choose a valid Word document first.'))
            return
        self.status.set(i18n._('Rendering pages with LibreOffice…'))
        self.update_idletasks()
        try:
            pdf = engine.render_pdf(source)
            images = engine.render_preview_images(pdf)
        except Exception as exc:
            messagebox.showerror(i18n._('Page preview'), str(exc))
            return
        PagePreviewWindow(self, images)

    def _on_fold_changed(self):
        """Toggling folding starts fresh: no block stays expanded."""
        self.expanded_blocks.clear()
        self._rebuild_preview_keeping_view()

    def _configure_heading_tags(self):
        """One colour per heading list (same list -> same colour)."""
        heading_colors = self._heading_palette()
        seen_lists = {}
        for info in self.para_info.values():
            style = info.get("style") or ""
            if not style.startswith("Heading"):
                continue
            key = info.get("num_id") or "none"
            if key not in seen_lists:
                seen_lists[key] = heading_colors[len(seen_lists) % len(heading_colors)]
            self.preview.tag_configure("h_" + key, foreground=seen_lists[key],
                                       font=("TkDefaultFont", self._preview_font_size(), "bold"))

    def _scan_code_blocks(self):
        """Per code block: tokens, language label, raw language and the likely marker."""
        scores = (getattr(self, "_detection", None) or {}).get("scores") or {}
        code_tokens = {}
        block_lang = {}
        block_language = {}
        likely_start = set()
        i = 0
        while i < len(self.rows):
            if self.rows[i][0] not in self.code_flags:
                i += 1
                continue
            start = i
            while i < len(self.rows) and self.rows[i][0] in self.code_flags:
                i += 1
            source = "\n".join(self.rows[k][1] for k in range(start, i))
            language = engine.guess_language(source)
            label = language
            if language in ("python", "py", "python3"):
                try:
                    ast.parse(source)
                except SyntaxError:
                    label += " (unparsed)"       # broken indent or an incomplete suite
            block_lang[self.rows[start][0]] = label
            block_language[self.rows[start][0]] = language
            if any(scores.get(self.rows[k][0], 1.0) < 1.0 for k in range(start, i)):
                likely_start.add(self.rows[start][0])
            if self.preview_highlight_var.get():
                lines = self._tokens_for(source, language)
                for offset, index in enumerate(range(start, i)):
                    if offset < len(lines):
                        code_tokens[index] = lines[offset]
        return code_tokens, block_lang, block_language, likely_start

    def _apply_rendered_pages(self, path):
        """Replace stored-break pages with LibreOffice-rendered pages when shown.

        Documents never rendered by Word/LibreOffice carry no stored
        breaks (every paragraph would read page 1); the rendered PDF
        pagination is authoritative when LibreOffice is available."""
        if getattr(self, "pdf_view", None):
            return
        pages_var = getattr(self, "show_page_numbers_var", None)
        if pages_var is None or not pages_var.get() or not getattr(self, "rows", None):
            return
        try:
            if not engine.find_libreoffice():
                return
            stat = os.stat(path)
            key = (os.path.abspath(path), stat.st_mtime_ns, stat.st_size)
            cache = getattr(self, "_rendered_pages_cache", None)
            if cache is None:
                cache = self._rendered_pages_cache = {}
            if key not in cache:
                cache[key] = engine.rendered_page_numbers(path, self.rows)
                while len(cache) > 4:
                    cache.pop(next(iter(cache)))
            rendered = cache[key]
        except Exception:
            return
        seen = set()
        for idx, _text, _image in self.rows:
            if idx in rendered and idx in self.para_info:
                self.para_info[idx]["page"] = rendered[idx]
                self.para_info[idx]["page_start"] = rendered[idx] not in seen
                seen.add(rendered[idx])

    def _on_page_numbers_toggled(self):
        if self.show_page_numbers_var.get() and not getattr(self, "pdf_view", None):
            self._apply_rendered_pages(self._current_document_path())
        self.rebuild_preview()

    def _insert_page_badge(self, info):
        """Distinct [Page N] prefix when this paragraph starts a page."""
        pages_var = getattr(self, "show_page_numbers_var", None)
        if (pages_var is not None and pages_var.get()
                and info.get("page_start") and info.get("page")):
            self.preview.insert("end", "[Page %d]  " % info["page"], "pagebadge")

    def _render_folded_block(self, idx, line_count, block_lang, block_language, likely_start,
                             add_prefix):
        add_prefix(idx)
        band_start = self.preview.index("end-1c")
        self.folded_rows[len(self.display_rows)] = idx
        lang = block_lang.get(idx)
        raw = block_language.get(idx, "")
        tag = "lang_" + "".join(ch if ch.isalnum() else "_" for ch in raw or "text")
        self.preview.tag_configure(tag, foreground=self._language_label_color(raw),
                                   font=self._fold_label_font())
        self._insert_page_badge(self.para_info.get(idx, {}))
        self.preview.insert(
            "end", i18n._("[%s] CODE BLOCK · %d lines (%sclick to expand)\n")
            % (lang or "text", line_count, i18n._("likely, ") if idx in likely_start else ""), tag)
        self.preview.tag_add("codeband", band_start, "end-1c")
        self.preview.tag_raise(tag)   # label font/colour win over the band on this range

    def _render_table_lines(self, idx, table_lines):
        """A one-cell code table: every line maps back to the table's body index."""
        language = engine.guess_language("\n".join(table_lines))
        token_lines = (self._tokens_for("\n".join(table_lines), language)
                       if self.preview_highlight_var.get() else None)
        for n, line in enumerate(table_lines):
            self.display_rows.append(idx)
            self.preview.insert("end", "%4d  " % idx if n == 0 else "      ", "gutter")
            if n == 0:
                self._insert_page_badge(self.para_info.get(idx, {}))
            if token_lines is not None and n < len(token_lines):
                for value, ttype in token_lines[n]:
                    self.preview.insert("end", value, self._preview_token_tag(ttype))
            else:
                self.preview.insert("end", line)
            self.preview.insert("end", "\n")

    def _render_code_line(self, idx, code_tokens, block_lang):
        band_start = self.preview.index("end-1c")
        self._insert_page_badge(self.para_info.get(idx, {}))
        for value, ttype in code_tokens[idx]:
            value = display_text(value)
            if value:
                self.preview.insert("end", value, self._preview_token_tag(ttype))
        if idx in block_lang:
            self.preview.insert("end", "  [%s]" % block_lang[idx], "lang")
        self.preview.insert("end", "\n")
        self.preview.tag_add("codeband", band_start, "end-1c")

    def _render_plain_row(self, idx, text, image, info, block_lang):
        band_start = self.preview.index("end-1c") if idx in self.code_flags else None
        style = info.get("style") or ""
        if image:
            label, tag = i18n._("[IMAGE]"), "image"
        elif not text.strip():
            label, tag = i18n._("(blank paragraph)"), "blank"
        elif text == "[TABLE]":
            label, tag = i18n._("[TABLE]"), None
        else:
            label, tag = " ".join(text.split()), None
        badge = None
        if style.startswith("Heading"):
            level = style[len("Heading"):] or "?"
            badge = "[H%s · N%s]" % (level, info.get("num_id") or "none")
            tag = "h_" + (info.get("num_id") or "none")
        if idx in block_lang:
            label += "  [%s]" % block_lang[idx]
        self._insert_page_badge(info)
        self.preview.insert("end", display_text(label), tag)
        if badge:
            self.preview.insert("end", "  " + badge, "hbadge")
        self.preview.insert("end", "\n")
        if band_start is not None:
            self.preview.tag_add("codeband", band_start, "end-1c")

    def rebuild_preview(self):
        if getattr(self, "_edit_snapshot", None) is not None \
                and not getattr(self, "_in_edit_render", False):
            return  # an edit-mode draft is showing; rebuilds resume after commit
        editing = bool(getattr(self, "preview_edit_var", None) is not None
                       and self.preview_edit_var.get())
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.display_rows = []
        self.folded_rows = {}
        self._configure_heading_tags()
        code_tokens, block_lang, block_language, likely_start = self._scan_code_blocks()

        def add_prefix(idx):
            self.display_rows.append(idx)
            mark = " ?" if idx in likely_start else "  "   # once per block, on its first line
            self.preview.insert("end", "%4d%s" % (idx, mark), "gutter")

        i = 0
        while i < len(self.rows):
            idx, text, image = self.rows[i]
            starts_block = (i == 0 or self.rows[i - 1][0] not in self.code_flags)
            if self.fold_var.get() and not editing and idx in self.code_flags and starts_block:
                j = i
                while j < len(self.rows) and self.rows[j][0] in self.code_flags:
                    j += 1
                if idx not in self.expanded_blocks:
                    self._render_folded_block(idx, j - i, block_lang, block_language,
                                              likely_start, add_prefix)
                    i = j
                    continue
            if self.skip_var.get() and not editing and not image and not text.strip():
                i += 1
                continue
            if text == "<sectPr>":
                i += 1
                continue
            info = self.para_info.get(idx, {})
            table_lines = info.get("table_lines")
            if table_lines:
                self._render_table_lines(idx, table_lines)
                i += 1
                continue
            add_prefix(idx)
            if idx in code_tokens:
                self._render_code_line(idx, code_tokens, block_lang)
                i += 1
                continue
            self._render_plain_row(idx, text, image, info, block_lang)
            i += 1
        self.refresh_matches()
        self._apply_current()
        self._apply_multi()
        self.preview.tag_raise("sel")           # heading tags are created in this pass
        self._update_context()
        try:
            self.preview.edit_reset()
        except Exception:
            pass

    def _rebuild_preview_keeping_view(self, anchor=None):
        """Rebuild, keeping `anchor` (a body index) at the same screen offset.

        Without an anchor the top fraction is kept, which "snaps" when a folded
        block expands or collapses; with it the clicked block stays put."""
        if anchor is not None and anchor in self.display_rows:
            line_before = self.display_rows.index(anchor) + 1
            try:
                top_before = int(self.preview.index("@0,0").split(".")[0])
            except Exception:
                top_before = 1
            offset = line_before - top_before
            self.rebuild_preview()
            if anchor in self.display_rows:
                line_after = self.display_rows.index(anchor) + 1
                self.preview.yview("%d.0" % max(1, line_after - offset))
            return
        view = self.preview.yview()
        self.rebuild_preview()
        self.after_idle(lambda: self.preview.yview("moveto", view[0]))

    def on_preview_click(self, event):
        line = int(self.preview.index("@%d,%d" % (event.x, event.y)).split(".")[0])
        if line in self.folded_rows:
            anchor = self.folded_rows[line]
            self.expanded_blocks.add(anchor)
            self._rebuild_preview_keeping_view(anchor=anchor)
            return
        if (self.fold_var.get() and 1 <= line <= len(self.display_rows)
                and self.display_rows[line - 1] in self.expanded_blocks
                and self.display_rows[line - 1] in self.code_flags):
            anchor = self.display_rows[line - 1]
            self.expanded_blocks.discard(anchor)
            self._rebuild_preview_keeping_view(anchor=anchor)
            return
        if self._click_in_blank_area(event, line):
            self.deselect()
            return
        if 1 <= line <= len(self.display_rows):
            idx = self.display_rows[line - 1]
            if getattr(event, "state", 0) & 0x0004:  # Ctrl+click
                if idx in self.multi_selection:
                    self.multi_selection.discard(idx)
                else:
                    self.multi_selection.add(idx)
                self.selected = idx
                self._apply_multi()
                return
            self.multi_selection.clear()
            self._apply_multi()
            self.select_row(idx)
            if idx < len(self.rows) and self.rows[idx][2]:
                self.open_image_preview(idx)

    def _click_in_blank_area(self, event, line):
        """True when the click landed below the last line of text (empty part of the preview)."""
        if line < len(self.display_rows) or not self.display_rows:
            return not self.display_rows
        box = self.preview.bbox("%d.0" % line)
        if not box:
            return False
        last = self.preview.bbox("end-1c")
        bottom = (last[1] + last[3]) if last else (box[1] + box[3])
        return event.y >= bottom

    def deselect(self):
        """Clear the selected paragraph (and Ctrl+click selection) and shrink the context strip."""
        if self.selected is None and not self.multi_selection:
            return "break"
        self.selected = None
        self.multi_selection.clear()
        if self.code_block_target:
            self.code_block_target = None
            self._update_code_block_state()
            self.status.set(i18n._('Code block edit cancelled.'))
        self._apply_multi()
        self._apply_current()
        self._update_context()
        return "break"

    def select_row(self, idx, scroll=False):
        self.selected = idx
        if self.code_block_target and idx not in self.code_flags:
            self.code_block_target = None
            self._update_code_block_state()
            self.status.set(i18n._('Code block edit cancelled.'))
        self._apply_current()
        if idx in self.display_rows:
            line = self.display_rows.index(idx) + 1
            if scroll:
                self.preview.see("%d.0" % line)
        self._update_context()

    def _apply_multi(self):
        self.preview.tag_remove("multi", "1.0", "end")
        for idx in self.multi_selection:
            if idx in self.display_rows:
                line = self.display_rows.index(idx) + 1
                self.preview.tag_add("multi", "%d.0" % line, "%d.end" % line)

    def _apply_current(self):
        self.preview.tag_remove("current", "1.0", "end")
        if self.selected is not None and self.selected in self.display_rows:
            line = self.display_rows.index(self.selected) + 1
            self.preview.tag_add("current", "%d.0" % line, "%d.end" % line)

    def _fit_text(self, text, width):
        """Truncate text with ... only when it exceeds the measured pixel width."""
        if self.context_font.measure(text) <= width:
            return text
        low, high = 0, len(text)
        while low < high:
            middle = (low + high + 1) // 2
            if self.context_font.measure(text[:middle] + "...") <= width:
                low = middle
            else:
                high = middle - 1
        return text[:low] + "..."

    def _render_context(self):
        width = self.context_label.winfo_width() - 6
        if width <= 40:
            width = max(40, self.context_frame.winfo_width() - 12)
        shown = [self._fit_text(line, width) for line in self.context_full]
        self.context_var.set("\n".join(shown))
        if getattr(self, "context_tip", None):
            self.context_tip.text = "\n".join(self.context_full)

    def _refresh_context_width(self):
        self._render_context()

    # ------------------------------------------------------------ preview selection (read-only)

    _PREVIEW_MOTION = ("Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next")

    def _preview_readonly_key(self, event):
        """Allow motion/selection in the preview, block anything that would change its text."""
        key = getattr(event, "keysym", "")
        ctrl = bool(getattr(event, "state", 0) & 0x4)
        if ctrl and key.lower() == "c":
            self._copy_preview_selection()
            return "break"
        if ctrl and key.lower() == "a":
            self.preview.tag_add("sel", "1.0", "end-1c")
            self.preview.mark_set("insert", "end-1c")
            self._update_preview_selection_status()
            return "break"
        if ctrl:
            return None                        # let app shortcuts (undo/redo/save/find) run;
            # paste/cut are blocked via <<Paste>>/<<Cut>>
        if key in self._PREVIEW_MOTION or key == "Escape":
            return None                        # normal motion, Shift selection included
        return "break"

    def _preview_block_edit(self, event=None):
        return "break"

    def _copy_text(self, text, what):
        if not text:
            return False
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.set(i18n._('Copied %s (%d characters).') % (what, len(text)))
        return True

    def _copy_preview_selection(self, event=None):
        try:
            text = self.preview.get("sel.first", "sel.last")
        except Exception:
            return "break"
        self._copy_text(text, "the selection")
        return "break"

    def _copy_selected_paragraph(self):
        if self.selected is None or self.selected >= len(self.rows):
            return False
        return self._copy_text(self.rows[self.selected][1], "paragraph #%d" % self.selected)

    def _copy_selected_block(self):
        if self.selected is None:
            return False
        block = self._block_at(self.selected)
        if not block:
            return self._copy_selected_paragraph()
        start, count = block
        text = "\n".join(self.rows[i][1] for i in range(start, min(start + count, len(self.rows))))
        return self._copy_text(text, "code block #%d" % start)

    def _on_preview_enter(self, event=None):
        """Enter expands/collapses the folded block under the caret.

        In edit mode Enter moves to the next line instead (lines map
        1:1 to paragraphs, so new lines are rejected at commit)."""
        if getattr(self, "preview_edit_var", None) is not None and self.preview_edit_var.get():
            self.preview.mark_set("insert", "insert+1l")
            self.preview.see("insert")
            return "break"
        try:
            line = int(self.preview.index("insert").split(".")[0])
        except Exception:
            return "break"
        if line in self.folded_rows:
            anchor = self.folded_rows[line]
            self.expanded_blocks.add(anchor)
            self._rebuild_preview_keeping_view(anchor=anchor)
        elif 1 <= line <= len(self.display_rows):
            anchor = self.display_rows[line - 1]
            if (self.fold_var.get() and anchor in self.expanded_blocks
                    and anchor in self.code_flags):
                self.expanded_blocks.discard(anchor)
                self._rebuild_preview_keeping_view(anchor=anchor)
        return "break"

    def _on_preview_motion(self, event=None):
        """The selected paragraph follows the caret (keyboard navigation without stealing keys)."""
        if getattr(event, "keysym", "") not in self._PREVIEW_MOTION:
            return
        try:
            line = int(self.preview.index("insert").split(".")[0])
        except Exception:
            return
        if 1 <= line <= len(self.display_rows):
            idx = self.display_rows[line - 1]
            if idx != self.selected:
                self.select_row(idx)
        self._update_preview_selection_status()

    def _selection_length(self, widget):
        try:
            return len(widget.get("sel.first", "sel.last"))
        except Exception:
            return 0

    def _update_preview_selection_status(self, event=None):
        self._update_context()

    def _update_context(self):
        # nothing selected: a one-line strip, so the preview gets the height of the two detail lines
        heights = getattr(self, "_context_heights", None)
        if heights:
            self.context_frame.configure(height=heights[0] if self.selected is None else heights[1])
        if self.selected is None:
            self.context_full = ["No paragraph selected", "", ""]
        else:
            idx = self.selected
            _, text, image = self.rows[idx]
            selected = "[IMAGE]" if image else (" ".join(text.split()) or "(empty paragraph)")

            def context_line(position):
                if position < 0 or position >= len(self.rows):
                    return "none"
                _, value, has_image = self.rows[position]
                return "[IMAGE]" if has_image else (
                    " ".join(value.split()) or "(empty paragraph)")

            self.context_full = ["Selected #%d: %s" % (idx, selected),
                                 "Before: %s" % context_line(idx - 1),
                                 "After: %s" % context_line(idx + 1)]
            self.context_full[0] += "  · " + i18n._("%d words") % len(text.split())
        length = self._selection_length(self.preview)
        if length:
            self.context_full[0] += "  (%d selected)" % length
        self._render_context()

    def _update_search_count(self, text):
        if getattr(self, "search_count_var", None) is None:
            return
        self.search_count_var.set(text)
        label = getattr(self, "search_count_label", None)
        if label is not None:
            label.grid() if text else label.grid_remove()

    def refresh_matches(self):
        self.preview.tag_remove("match", "1.0", "end")
        self.search_hits = []
        self.hit_pos = -1
        needle = self.search_var.get().strip().lower()
        if not needle:
            self._update_search_count("")
            return
        for line, idx in enumerate(self.display_rows, start=1):
            _, text, image = self.rows[idx]
            label = "[IMAGE]" if image else " ".join(text.split()).lower()
            if needle in label or needle == str(idx):
                self.preview.tag_add("match", "%d.0" % line, "%d.end" % line)
                self.search_hits.append(idx)
        self._update_search_count(
            "%d of %d" % (self.hit_pos + 1, len(self.search_hits))
            if self.hit_pos >= 0 else "%d match%s" % (len(self.search_hits),
                                                      "" if len(self.search_hits) == 1 else "es"))

    def find_next(self, step):
        if not self.search_hits:
            return
        self.hit_pos = (self.hit_pos + step) % len(self.search_hits)
        self.select_row(self.search_hits[self.hit_pos], scroll=True)
        self._update_search_count("%d of %d" % (self.hit_pos + 1, len(self.search_hits)))

    # ---------- Search & go-to popup (both panes, live jump) ----------

    def _jump_to_search_result(self, item):
        """Jump the relevant pane to one search result."""
        if not item:
            return
        if item["source"] == "doc":
            idx = item["index"]
            if idx not in self.display_rows and idx in self.code_flags:
                # reveal the folded block containing the match first
                pos = next((k for k, row in enumerate(self.rows) if row[0] == idx), None)
                if pos is not None:
                    while pos > 0 and self.rows[pos - 1][0] in self.code_flags:
                        pos -= 1
                    self.expanded_blocks.add(self.rows[pos][0])
                    self._rebuild_preview_keeping_view()
            self.select_row(idx, scroll=True)
            self._move_caret_to_selected()
            return
        widget = getattr(self, "code_text", None)
        if widget is None:
            return
        needle = self.search_var.get().strip()
        pos = None
        if needle:
            try:
                pos = widget.search(needle, "%d.0" % item["line"],
                                    stopindex="%d.end" % item["line"], nocase=True)
            except Exception:
                pos = None
        widget.tag_remove("sel", "1.0", "end")
        if pos:
            widget.mark_set("insert", pos)
            widget.tag_add("sel", pos, "%s+%dc" % (pos, len(needle)))
        else:
            widget.mark_set("insert", "%d.0" % item["line"])
        widget.see("insert")

    def _move_caret_to_selected(self):
        """Put the preview caret on the selected paragraph's line.

        Without this, the KeyRelease after a jump shortcut lets
        _on_preview_motion re-select the paragraph under the old caret."""
        if self.selected is not None and self.selected in self.display_rows:
            line = self.display_rows.index(self.selected) + 1
            self.preview.mark_set("insert", "%d.0" % line)

    def _jump_heading(self, step):
        """Ctrl+Up/Down: select the previous/next heading (no wrap)."""
        headings = [idx for idx, _t, _i in self.rows
                    if (self.para_info.get(idx, {}).get("style") or "").startswith("Heading")]
        current = self.selected if self.selected is not None else -1
        if step > 0:
            targets = [h for h in headings if h > current]
        else:
            targets = [h for h in headings if h < current]
            targets.reverse()
        if targets:
            self.select_row(targets[0], scroll=True)
            self._move_caret_to_selected()
        return "break"

    def _jump_code_block(self, step):
        """Ctrl+Shift+Up/Down: select the previous/next code block start (no wrap)."""
        starts = []
        previous_code = False
        for idx, _t, _i in self.rows:
            if idx in self.code_flags and not previous_code:
                starts.append(idx)
            previous_code = idx in self.code_flags
        current = self.selected if self.selected is not None else -1
        if step > 0:
            targets = [s for s in starts if s > current]
        else:
            targets = [s for s in starts if s < current]
            targets.reverse()
        if targets:
            self.select_row(targets[0], scroll=True)
            self._move_caret_to_selected()
        return "break"

    def _capture_document_view(self):
        """Remember scroll/selection/expanded blocks for the current document.

        Returns the (capped, most-recent-last) views dict for settings.
        Called from save_settings so every persisted state change also
        refreshes the view of the document being edited."""
        views = getattr(self, "_document_views", None)
        if views is None:
            views = self._document_views = {}
        path = self.doc_var.get().strip() if getattr(self, "doc_var", None) is not None else ""
        if path and os.path.isfile(path) and getattr(self, "rows", None):
            try:
                scroll = float(self.preview.yview()[0])
            except Exception:
                scroll = 0.0
            views.pop(path, None)
            views[path] = {"scroll": scroll, "selected": self.selected,
                           "expanded": sorted(self.expanded_blocks)}
            while len(views) > 10:
                views.pop(next(iter(views)))
        return views

    def _selected_source(self):
        """(source, selected) for quick actions, with a status note if unusable."""
        if self.selected is None:
            self.status.set(i18n._('Click a line in the document preview to choose where to insert.'))
            return None, None
        source = self._current_document_path()
        if not source or not os.path.isfile(source):
            self.status.set(i18n._('Choose a valid Word document first.'))
            return None, None
        return source, self.selected

    def set_selected_style(self, style):
        """Apply a paragraph style to the selected paragraph (runs untouched)."""
        source, selected = self._selected_source()
        if source is None:
            return "break"
        self._record_history(source, "set style")
        try:
            engine.set_paragraph_style(source, selected, style,
                                       backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror(i18n._("Set style"), str(exc))
            return "break"
        self.refresh()
        self.update()
        if selected in self.para_info:
            self.select_row(selected, scroll=True)
        return "break"

    def _shift_selected_heading(self, step):
        ladder = [None, "Heading1", "Heading2", "Heading3", "Heading4", "Heading5", "Heading6"]
        _source, selected = self._selected_source()
        if selected is None:
            return "break"
        current = self.para_info.get(selected, {}).get("style")
        if current not in ladder:
            return "break"
        target = ladder[max(0, min(len(ladder) - 1, ladder.index(current) + step))]
        if target == current:
            return "break"
        return self.set_selected_style(target)

    def promote_selected(self):
        return self._shift_selected_heading(-1)

    def demote_selected(self):
        return self._shift_selected_heading(1)

    def _toggle_page_break(self):
        source, selected = self._selected_source()
        if source is None:
            return "break"
        enabled = bool(self._page_break_var.get())
        self._record_history(source, "page break")
        try:
            engine.set_page_break_before(source, selected, enabled,
                                         backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror(i18n._("Page break before"), str(exc))
            return "break"
        self.refresh()
        self.update()
        if selected in self.para_info:
            self.select_row(selected, scroll=True)
            self._page_break_var.set(
                bool(self.para_info[selected].get("page_break_before")))
        return "break"

    def make_selected_image_inline(self):
        """Convert the selected paragraph's anchored image(s) to inline."""
        source, selected = self._selected_source()
        if source is None:
            return "break"
        self._record_history(source, "make image inline")
        try:
            engine.make_image_inline(source, selected, backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror(i18n._("Make image inline"), str(exc))
            return "break"
        self.refresh()
        self.update()
        if selected in self.para_info:
            self.select_row(selected, scroll=True)
        return "break"

    def move_selected_paragraph(self, step):
        source, selected = self._selected_source()
        if source is None:
            return "break"
        saved_history = list(self.history)
        saved_redo = list(self.redo_stack)
        self._record_history(source, "move paragraph")
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        try:
            engine.move_paragraph(source, selected, step, backup=self.backup_var.get())
        except Exception as exc:
            # nothing changed on disk: keep the redo stack intact
            self.history[:] = saved_history
            self.redo_stack[:] = saved_redo
            messagebox.showerror(i18n._("Move paragraph"), str(exc))
            return "break"
        self.refresh()
        self.update()
        if selected + step in self.para_info:
            self.select_row(selected + step, scroll=True)
            self._move_caret_to_selected()
        return "break"

    def duplicate_selected_paragraph(self):
        source, selected = self._selected_source()
        if source is None:
            return "break"
        self._record_history(source, "duplicate paragraph")
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        try:
            engine.duplicate_paragraph(source, selected, backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror(i18n._("Duplicate paragraph"), str(exc))
            return "break"
        self.refresh()
        self.update()
        if selected + 1 in self.para_info:
            self.select_row(selected + 1, scroll=True)
            self._move_caret_to_selected()
        return "break"

    # ---------- Edit mode: direct editing on the preview ----------

    def _docx_edit_snapshot(self):
        """Pre-render snapshot entries (kinds/indexes); texts are re-read
        from the rendered widget so gutter/badges are accounted for."""
        snapshot = []
        for idx, text, image in self.rows:
            if text == "<sectPr>":
                continue
            info = self.para_info.get(idx, {})
            if image:
                snapshot.append({"index": idx, "kind": "fixed", "text": "[IMAGE]"})
            elif info.get("table_lines"):
                for line in info["table_lines"]:
                    snapshot.append({"index": idx, "kind": "fixed", "text": line})
            elif text == "[TABLE]":
                snapshot.append({"index": idx, "kind": "fixed", "text": "[TABLE]"})
            elif idx in self.code_flags:
                snapshot.append({"index": idx, "kind": "code",
                                 "text": " ".join(text.split("\n"))})
            else:
                snapshot.append({"index": idx, "kind": "plain",
                                 "text": "" if not text.strip() else " ".join(text.split())})
        return snapshot

    def _md_edit_snapshot(self):
        snapshot = []
        for item in self.pdf_view["items"]:
            if item["kind"] == "code":
                for line in item["text"].split("\n"):
                    snapshot.append({"index": None, "kind": "code", "item": item, "text": line})
            else:
                kind = "heading" if item["kind"] == "heading" else "plain"
                snapshot.append({"index": None, "kind": kind, "item": item, "text": item["text"]})
        return snapshot

    @staticmethod
    def _extract_edit_segment(line, kind_hint=None):
        """Editable segment of a rendered preview line (gutter/badges stripped)."""
        import re as _re

        text = line
        match = _re.match(r"^\s*\d+(?: \?|  )", text)
        if match:
            text = text[match.end():]
        if text.startswith("[Page "):
            close = text.find("]  ")
            if close > 0:
                text = text[close + 3:]
        text = _re.sub(r"  \[H[^\]]*\]$", "", text)
        if kind_hint == "code":
            text = _re.sub(r"  \[[^\]]+\]$", "", text)
        if text == "(blank paragraph)":
            return ""
        return text

    def _widget_edit_lines(self, snapshot=None):
        raw = self.preview.get("1.0", "end-1c")
        if raw.endswith("\n"):
            raw = raw[:-1]
        lines = raw.split("\n") if raw else []
        if snapshot is not None and len(lines) == len(snapshot):
            return [self._extract_edit_segment(line, entry["kind"])
                    for line, entry in zip(lines, snapshot)]
        return [self._extract_edit_segment(line) for line in lines]

    def set_preview_edit(self, on):
        """Toggle edit mode (also used by tests); the checkbox calls the same path."""
        self.preview_edit_var.set(bool(on))
        if on:
            self._enter_preview_edit()
        else:
            self._commit_preview_edit()

    def _enter_preview_edit(self):
        from meikadocs.settings import is_markdown_path

        if self.pdf_view and not is_markdown_path(self.pdf_view["path"]):
            self.preview_edit_var.set(False)
            self.status.set(i18n._("The PDF source is read-only in the preview."))
            return
        if self.pdf_view:
            pre = self._md_edit_snapshot()
            self._edit_source_path = self.pdf_view["path"]
        else:
            if not getattr(self, "rows", None):
                self.preview_edit_var.set(False)
                self.status.set(i18n._('Click a line in the document preview to choose where to insert.'))
                return
            pre = self._docx_edit_snapshot()
            self._edit_source_path = self._current_document_path()
        self._edit_snapshot = pre
        self._in_edit_render = True
        try:
            self.rebuild_preview()
        finally:
            self._in_edit_render = False
        # baseline segment texts from the rendered widget (gutter/badges in place)
        if len(self._widget_edit_lines()) == len(pre):
            for entry, segment in zip(pre, self._widget_edit_lines(pre)):
                entry["text"] = segment
        self._edit_snapshot = pre
        self.status.set(i18n._("Editing preview: toggle off to apply changes."))

    def _commit_preview_edit(self):
        snapshot = getattr(self, "_edit_snapshot", None)
        if snapshot is None:
            return
        lines = self._widget_edit_lines(snapshot)
        source = getattr(self, "_edit_source_path", None)
        if not source or not os.path.isfile(source):
            self._edit_snapshot = None
            self.preview_edit_var.set(False)
            return
        if self.pdf_view:
            changed = any(lines[k] != snapshot[k]["text"]
                          for k in range(min(len(lines), len(snapshot)))) \
                or len(lines) != len(snapshot)
            ops = None
        else:
            ops = _plan_edit_ops(snapshot, lines)
            changed = bool(ops["plain_edits"] or ops["deletions"]
                           or ops["insertions"] or ops["code_replacements"])
        if not changed:
            self._edit_snapshot = None
            self._finish_edit_mode(None)
            return
        history_before = len(self.history)
        self._record_history(source, "edit preview")
        snapshot_path = self.history[-1][0] if len(self.history) > history_before else None
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        self._edit_snapshot = None  # allow the rebuilds below; restored on failure
        try:
            if self.pdf_view:
                self._commit_markdown_edit(source, snapshot, lines)
            else:
                self._commit_docx_edit(source, ops)
        except Exception as exc:
            if snapshot_path:
                try:
                    engine.copy_document(snapshot_path, source)
                except Exception:
                    pass
                del self.history[history_before:]
            # keep the draft exactly as typed so the user can retry
            self._edit_snapshot = snapshot
            self.preview_edit_var.set(True)
            messagebox.showerror(i18n._("Edit preview"), str(exc))
            return
        first_changed = None
        if ops and ops["plain_edits"]:
            first_changed = next(iter(ops["plain_edits"]))
        elif snapshot:
            first_changed = snapshot[0]["index"]
        self._finish_edit_mode(first_changed)

    def _finish_edit_mode(self, select_index):
        self.preview_edit_var.set(False)
        if self.pdf_view:
            self.open_pdf_source(getattr(self, "_edit_source_path", None))
        else:
            self.refresh()
        self.update()
        if select_index is not None and select_index in self.para_info:
            self.select_row(select_index, scroll=True)
            self._move_caret_to_selected()

    def _commit_docx_edit(self, source, ops):
        theme, font_name, size, fill = self._style()
        replacements = [
            (start, count, text, engine.guess_language(text), theme, font_name, size, fill)
            for start, count, text in ops["code_replacements"]]
        engine.apply_preview_edits(
            source, plain_edits=ops["plain_edits"], deletions=ops["deletions"],
            insertions=ops["insertions"], code_replacements=replacements,
            backup=self.backup_var.get())

    def _commit_markdown_edit(self, source, snapshot, lines):
        import shutil as _shutil

        with open(source, encoding="utf-8") as fh:
            file_lines = fh.read().split("\n")
        snap_texts = [entry["text"] for entry in snapshot]
        mapping, insertions = _aligned_current_lines(snap_texts, lines)
        # group current lines per item, honouring insertions between its lines
        groups = {}
        order = []
        for pos, entry in enumerate(snapshot):
            item = entry["item"]
            if id(item) not in groups:
                groups[id(item)] = (item, [])
                order.append(item)
            groups[id(item)][1].extend(insertions.get(pos, []))
            if pos in mapping:
                groups[id(item)][1].append(lines[mapping[pos]])
        for pos in sorted(insertions):
            if pos >= len(snapshot):
                groups.setdefault("__end__", (None, []))[1].extend(insertions[pos])
        replacements = []
        for item in order:
            _item, new_lines = groups[id(item)]
            old_lines = [e["text"] for e in snapshot if e["item"] is item]
            if new_lines == old_lines:
                continue
            if item["kind"] == "heading":
                new_lines = ["#" * item.get("level", 1) + " " + (new_lines[0] if new_lines else "")]
            replacements.append((item.get("line_start", 1) - 1,
                                 item.get("line_end", item.get("line_start", 1)), new_lines))
        if "__end__" in groups:
            replacements.append((len(file_lines), len(file_lines), groups["__end__"][1]))
        for start, end, new_lines in sorted(replacements, reverse=True):
            file_lines[start:end] = new_lines
        if self.backup_var.get():
            _shutil.copyfile(source, source + ".bak")
        with open(source, "w", encoding="utf-8") as fh:
            fh.write("\n".join(file_lines))

    def insert_caption(self):
        """Insert a numbered Figure caption below the selected image paragraph."""
        if self.selected is None:
            self.status.set(i18n._('Click a line in the document preview to choose where to insert.'))
            return "break"
        row = next((r for r in self.rows if r[0] == self.selected), None)
        if row is None or not row[2]:
            self.status.set(i18n._("Select an image paragraph first."))
            return "break"
        source = self._current_document_path()
        if not source or not os.path.isfile(source):
            self.status.set(i18n._('Choose a valid Word document first.'))
            return "break"
        numbers = [int(m.group(1)) for _i, text, _im in self.rows
                   if (m := re.match(r"^\s*(?:Figure|Gambar|图)\s*(\d+)\b", text or ""))]
        number = (max(numbers) + 1) if numbers else 1
        caption = i18n._("Figure %d") % number
        self._record_history(source, "insert caption")
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        try:
            engine.insert_text(source, caption, self.selected,
                               backup=self.backup_var.get(), position="after")
        except Exception as exc:
            messagebox.showerror(i18n._("Insert caption"), str(exc))
            return "break"
        self.refresh()
        self.update()
        for pos, (idx, text, _im) in enumerate(self.rows):
            if text == caption and pos > 0 and self.rows[pos - 1][2]:
                self.select_row(idx, scroll=True)
                break
        return "break"

    def _insert_table(self, rows, cols, header=True):
        """Insert a table at the selected paragraph (dialog confirm path)."""
        source, selected = self._selected_source()
        if source is None:
            return "break"
        position = self.place_var.get()
        if position == "replace":
            position = "after"
        row_pos = next((k for k, row in enumerate(self.rows) if row[0] == selected), 0)
        self._record_history(source, "insert table")
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        try:
            engine.insert_table(source, rows, cols, selected,
                                backup=self.backup_var.get(),
                                position=position, header=header)
        except Exception as exc:
            messagebox.showerror(i18n._("Insert table…"), str(exc))
            return "break"
        self.refresh()
        self.update()
        target_pos = row_pos + 1 if position == "after" else row_pos
        if 0 <= target_pos < len(self.rows):
            self.select_row(self.rows[target_pos][0], scroll=True)
        return "break"

    def insert_table_dialog(self):
        """Ask rows/columns/header, then insert the table."""
        if self.selected is None:
            self.status.set(i18n._('Click a line in the document preview to choose where to insert.'))
            return "break"
        top = tk.Toplevel(self)
        top.title(i18n._("Insert table…"))
        top.transient(self)
        frame = ttk.Frame(top, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=i18n._("Rows:")).grid(row=0, column=0, sticky="w", pady=2)
        rows_var = tk.IntVar(value=3)
        ttk.Spinbox(frame, from_=1, to=20, width=6, textvariable=rows_var).grid(
            row=0, column=1, sticky="w", pady=2)
        ttk.Label(frame, text=i18n._("Columns:")).grid(row=1, column=0, sticky="w", pady=2)
        cols_var = tk.IntVar(value=3)
        ttk.Spinbox(frame, from_=1, to=10, width=6, textvariable=cols_var).grid(
            row=1, column=1, sticky="w", pady=2)
        header_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame, text=i18n._("Header row"), variable=header_var).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(6, 2))
        buttons = ttk.Frame(frame)
        buttons.grid(row=3, column=0, columnspan=2, pady=(10, 0))

        def confirm():
            rows, cols = rows_var.get(), cols_var.get()
            top.destroy()
            self._insert_table(rows, cols, header=header_var.get())

        ttk.Button(buttons, text=i18n._("Insert"), command=confirm).pack(side="left")
        ttk.Button(buttons, text=i18n._("Cancel"), command=top.destroy).pack(side="left", padx=(8, 0))
        top._rows_var, top._cols_var, top._header_var = rows_var, cols_var, header_var
        return "break"

    def _insert_plain_text(self, text, out=None, history_label="insert text",
                           error_title=None):
        """Insert plain paragraphs; shared by the menu command and text mode."""
        source, selected = self._selected_source()
        if source is None:
            return False
        position = self.place_var.get()
        row_pos = next((k for k, row in enumerate(self.rows) if row[0] == selected), 0)
        self._record_history(source, history_label)
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        try:
            count, _backup = engine.insert_text(
                source, text, selected, out=out,
                backup=self.backup_var.get(), position=position)
        except Exception as exc:
            messagebox.showerror(error_title or i18n._("Insert text from code box"), str(exc))
            return False
        if out:
            self._activate_document(out, keep_history=True)
            self.mode_var.set("backup")
            self.out_var.set("")
        else:
            self.refresh()
        self.update()
        target_pos = row_pos + 1 if position == "after" else row_pos
        if 0 <= target_pos < len(self.rows):
            self.select_row(self.rows[target_pos][0], scroll=True)
        self.status.set(i18n._("Inserted %d paragraph(s).") % count)
        return True

    def _insert_plain_from_code_box(self, out=None):
        """Insert the code-box content as plain paragraphs (menu and text mode)."""
        text = self._code_without_ghost()
        if not text.strip():
            self.status.set(i18n._("The code box is empty."))
            return False
        return self._insert_plain_text(text, out=out)

    def insert_text_dialog(self):
        """Insert the code-box text as plain paragraphs at the selected paragraph."""
        self._insert_plain_from_code_box()
        return "break"

    def insert_blank_paragraph(self):
        """Insert one empty plain paragraph at the selected paragraph."""
        self._insert_plain_text("", history_label="insert blank paragraph",
                                error_title=i18n._("Insert blank paragraph"))
        return "break"

    def insert_image_dialog(self):
        """Insert an image file as an inline paragraph at the selected paragraph."""
        if self.selected is None:
            self.status.set(i18n._('Click a line in the document preview to choose where to insert.'))
            return
        source = self._current_document_path()
        if not source or not os.path.isfile(source):
            self.status.set(i18n._('Choose a valid Word document first.'))
            return
        chosen = filedialog.askopenfilename(
            title=i18n._("Insert image"),
            filetypes=[(i18n._("Images"), "*.png *.jpg *.jpeg *.gif *.bmp *.tiff *.svg"),
                       (i18n._("All files"), "*.*")],
            parent=self)
        if not chosen:
            return
        position = self.place_var.get()
        if position == "replace":
            position = "after"
        selected_before = self.selected
        row_pos = next((k for k, row in enumerate(self.rows) if row[0] == selected_before), 0)
        self._record_history(source, "insert image")
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        try:
            _backup, svg_only = engine.insert_image(
                source, chosen, selected_before,
                backup=self.backup_var.get(), position=position)
        except Exception as exc:
            messagebox.showerror(i18n._("Insert image"), str(exc))
            return
        self.refresh()
        self.update()
        target_pos = row_pos + 1 if position == "after" else row_pos
        chosen_row = None
        if 0 <= target_pos < len(self.rows) and self.rows[target_pos][2]:
            chosen_row = self.rows[target_pos][0]
        else:
            chosen_row = next((row[0] for row in self.rows if row[2]), None)
        if chosen_row is not None:
            self.select_row(chosen_row, scroll=True)
        if svg_only:
            messagebox.showwarning(i18n._("Insert image"),
                                   i18n._("The SVG was embedded without a PNG fallback."))
        self.status.set(i18n._("Inserted image."))

    def _search_kind_label(self, kind):
        if kind.startswith("heading"):
            return i18n._("Heading %s") % kind[len("heading"):]
        return {"code": i18n._("Code"), "table": i18n._("Table"),
                "paragraph": i18n._("Paragraph")}.get(kind, kind)

    def open_search_popup(self, event=None):
        """Popup listing document + code-box matches (outline when empty).

        Arrow keys move the selection and jump live; Enter closes with
        focus in the jumped-to pane, Esc closes without moving focus."""
        existing = getattr(self, "_search_popup", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_force()
                    return "break"
            except Exception:
                pass
        self._search_popup = None
        top = tk.Toplevel(self)
        top.title(i18n._("Search & go to"))
        top.transient(self)
        top.geometry("560x360")
        top.update_idletasks()
        x = self.winfo_rootx() + max(0, (self.winfo_width() - 560) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - 360) // 2)
        top.geometry("+%d+%d" % (x, y))
        self._search_popup = top
        frame = ttk.Frame(top, padding=10)
        frame.pack(fill="both", expand=True)
        query_var = tk.StringVar(value=self.search_var.get())
        entry = ttk.Entry(frame, textvariable=query_var)
        entry.pack(fill="x", pady=(0, 6))
        results_box = tk.Listbox(frame, exportselection=False, height=12)
        results_box.pack(fill="both", expand=True)
        top._entry = entry
        top._query_var = query_var
        top._results_list = results_box
        top._result_items = []

        def close(focus_target=True):
            item = None
            selection = results_box.curselection()
            if selection:
                item = top._result_items[selection[0]]
            self._search_popup = None
            try:
                top.destroy()
            except Exception:
                pass
            if focus_target:
                try:
                    (self.code_text if item and item["source"] == "code"
                     else self.preview).focus_force()
                except Exception:
                    pass
            return "break"

        def rebuild():
            query = query_var.get()
            if query != self.search_var.get():
                self.search_var.set(query)
            code_lines = []
            if getattr(self, "code_text", None) is not None:
                code_lines = self._code_without_ghost().splitlines()
            found, doc_total, code_total = _collect_search_results(
                getattr(self, "rows", []), getattr(self, "para_info", {}),
                getattr(self, "code_flags", set()), code_lines, query.strip())
            doc_items = [r for r in found if r["source"] == "doc"]
            code_items = [r for r in found if r["source"] == "code"]
            items, labels = [], []

            def add(item, label):
                items.append(item)
                labels.append(label)

            if doc_items:
                add(None, i18n._("Document"))
                for r in doc_items:
                    add(r, "¶%d · %s · %s" % (r["index"],
                                              self._search_kind_label(r["kind"]),
                                              r["snippet"]))
                if doc_total > len(doc_items):
                    add(None, i18n._("+%d more") % (doc_total - len(doc_items)))
            if code_items:
                add(None, i18n._("Code box"))
                for r in code_items:
                    add(r, "Ln %d · %s" % (r["line"], r["snippet"]))
                if code_total > len(code_items):
                    add(None, i18n._("+%d more") % (code_total - len(code_items)))
            if not items:
                add(None, i18n._("No matches"))
            results_box.delete(0, "end")
            for label in labels:
                results_box.insert("end", label)
            top._result_items = items
            first = next((i for i, r in enumerate(items) if r is not None), None)
            if first is not None:
                # preselect only: jumping happens on arrow/click/Enter, so
                # merely opening the popup never changes the selection
                # (which would cancel an in-progress block replacement).
                results_box.selection_set(first)
                results_box.activate(first)

        def move(delta):
            items = top._result_items
            if not items:
                return "break"
            current = results_box.curselection()
            index = current[0] if current else -1
            for _ in range(len(items)):
                index = (index + delta) % len(items)
                if items[index] is not None:
                    break
            else:
                return "break"
            results_box.selection_clear(0, "end")
            results_box.selection_set(index)
            results_box.activate(index)
            results_box.see(index)
            self._jump_to_search_result(items[index])
            return "break"

        def jump_on_select(_event=None):
            selection = results_box.curselection()
            if selection:
                self._jump_to_search_result(top._result_items[selection[0]])

        query_var.trace_add("write", lambda *_: rebuild())
        entry.bind("<Down>", lambda _e: move(1))
        entry.bind("<Up>", lambda _e: move(-1))
        entry.bind("<Return>", lambda _e: close())
        results_box.bind("<Down>", lambda _e: move(1))
        results_box.bind("<Up>", lambda _e: move(-1))
        results_box.bind("<Return>", lambda _e: close())
        results_box.bind("<Double-Button-1>", lambda _e: close())
        results_box.bind("<<ListboxSelect>>", jump_on_select)
        top.bind("<Escape>", lambda _e: close(focus_target=False))
        rebuild()
        entry.focus_force()
        entry.icursor("end")
        return "break"
