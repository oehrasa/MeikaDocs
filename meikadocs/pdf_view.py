"""PDF (and Markdown) source view for the MeikaDocs preview."""
import difflib
import hashlib
import os
import shutil
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from meikadocs.engine.xmlsafe import fromstring as _safe_xml
from PIL import Image, ImageTk

from meikadocs import i18n
from meikadocs.engine import document as engine
from meikadocs.dialogs import PdfBlockDialog
from meikadocs.languages import LANGUAGES
from meikadocs.settings import is_markdown_path
from meikadocs.text_utils import _where


def _remove_noise_occurrences(lines, noise):
    """Remove exactly the marked occurrences: `noise` is [(stripped text, nth occurrence)].
    Equal lines elsewhere in the block are kept."""
    wanted = set(noise)
    seen = {}
    out = []
    for line in lines:
        key = line.strip()
        seen[key] = seen.get(key, 0) + 1
        if (key, seen[key]) in wanted:
            continue
        out.append(line)
    return out


def _file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class PdfViewMixin:
    # ------------------------------------------------------------ PDF as a source view

    def open_pdf_source(self, path=None):
        """Show a whole PDF (or Markdown file) in the preview: prose as paragraphs, every code block clickable."""
        if not path:
            path = filedialog.askopenfilename(
                title=i18n._('Choose a PDF or Markdown file'), initialdir=self._last_code_dir,
                filetypes=[(i18n._("PDF or Markdown"), "*.pdf *.md *.markdown"), (i18n._("PDF"), "*.pdf"),
                           (i18n._("Markdown"), "*.md *.markdown"), (i18n._("All files"), "*.*")])
        if not path:
            return False
        if is_markdown_path(path):
            return self._open_markdown_source(path)
        try:
            from meikadocs.engine import pdf as pdf_code
            pdf_code._fitz()
        except Exception as exc:
            messagebox.showerror(i18n._('PDF source'), str(exc) if "PyMuPDF" in str(exc)
                                 else "PyMuPDF is not installed; run `pip install PyMuPDF`.\n%s" % exc)
            return False
        try:
            items = pdf_code.extract_pdf_items(path)
        except Exception as exc:
            messagebox.showerror(i18n._('PDF source'), i18n._('Could not read this PDF.\n%s') % exc)
            return False
        if not items:
            messagebox.showinfo(i18n._('PDF source'), i18n._('No text found. Scanned pages have no text to read.'))
            return False
        n = sum(1 for i in items if i["kind"] == "code")
        return self._show_source_items(path, items, "PDF %s: %d code block(s). Click a block, then double-click "
                                       "(or right-click) to load it into the code box. Read-only."
                                       % (os.path.basename(path), n))

    def _open_markdown_source(self, path):
        self._cleanup_md_work()
        try:
            work, folder = self._make_work_copy(path, kind="md")
        except Exception as exc:
            messagebox.showerror(i18n._('Markdown source'), i18n._('Could not read this Markdown file.\n%s') % exc)
            return False
        self._md_work_path, self._md_work_dir = work, folder
        self._md_original_path = os.path.abspath(path)
        try:
            self._md_saved_hash = _file_hash(path)
        except Exception:
            self._md_saved_hash = None
        try:
            from meikadocs.engine import markdown as md_code
            items = md_code.extract_markdown_items(work)
        except Exception as exc:
            messagebox.showerror(i18n._('Markdown source'), i18n._('Could not read this Markdown file.\n%s') % exc)
            return False
        if not items:
            messagebox.showinfo(i18n._('Markdown source'), i18n._('This file is empty.'))
            return False
        n = sum(1 for i in items if i["kind"] == "code")
        return self._show_source_items(path, items, "Markdown %s: %d code block(s). Click a block, then "
                                       "double-click (or right-click) to load it into the code box. Read-only."
                                       % (os.path.basename(path), n))

    def _show_source_items(self, path, items, message):
        rows, flags, owner = [], set(), {}
        for item in items:
            if item["kind"] == "code":
                for line in item["text"].split("\n"):
                    owner[len(rows)] = item
                    flags.add(len(rows))
                    rows.append((len(rows), line, False))
            else:
                rows.append((len(rows), item["text"], False))
        self.pdf_view = {"path": path, "items": items, "owner": owner}
        self.rows, self.para_info, self.code_flags = rows, {}, flags
        self.selected = None
        self.code_block_target = None
        self.multi_selection.clear()
        self.expanded_blocks.clear()
        if hasattr(self, "_clear_block_lang_overrides"):
            self._clear_block_lang_overrides()
        self._last_code_dir = os.path.dirname(path) or self._last_code_dir
        self.rebuild_preview()
        self.pdf_button.configure(text=i18n._('Back to document'), command=self.close_pdf_source)
        self.status.set(message)
        return True

    def _ensure_work_copy(self, path):
        """Create the working copy for `path` if this document has none yet.

        Covers flows that load by setting doc_var + refresh() directly
        instead of going through _activate_document."""
        if not path or not os.path.isfile(path):
            return
        if getattr(self, "_work_path", None) and os.path.abspath(path) == os.path.abspath(self._work_path):
            return  # already the working copy (post-insert doc_var)
        original = getattr(self, "_doc_original", None)
        if original and os.path.abspath(original) == os.path.abspath(path) \
                and getattr(self, "_work_path", None) and os.path.isfile(self._work_path):
            return
        self._cleanup_work()
        try:
            self._work_path, self._work_dir = self._make_work_copy(os.path.abspath(path))
            self._doc_original = os.path.abspath(path)
            self._saved_hash = _file_hash(path)
        except Exception:
            self._work_path = self._work_dir = None
            self._doc_original = os.path.abspath(path)
            self._saved_hash = None

    def _make_work_copy(self, path, kind="docx"):
        """Working copy inside a crash-recoverable session folder."""
        session = self._session_store.create(path, kind=kind)
        self._work_sessions[str(session.folder)] = session
        return str(session.work_path), str(session.folder)

    def _touch_session(self, folder, saved_hash):
        """Record that the working copy was saved (no recovery prompt later)."""
        session = getattr(self, "_work_sessions", {}).get(str(folder))
        if session is not None and saved_hash:
            try:
                session.update_saved_hash(saved_hash)
            except Exception:
                pass

    def _discard_work_folder(self, folder):
        """End a working-copy session: normal cleanup deletes it entirely."""
        session = getattr(self, "_work_sessions", {}).pop(str(folder), None)
        if session is not None:
            session.discard()
        else:
            shutil.rmtree(folder, ignore_errors=True)

    def _cleanup_work(self):
        for attr in ("_work_dir", "_md_work_dir"):
            folder = getattr(self, attr, None)
            if folder:
                self._discard_work_folder(folder)
                setattr(self, attr, None)
        self._work_path = None
        self._md_work_path = None

    def _cleanup_md_work(self):
        folder = getattr(self, "_md_work_dir", None)
        if folder:
            self._discard_work_folder(folder)
            self._md_work_dir = None
        self._md_work_path = None

    def _is_dirty(self):
        try:
            if getattr(self, "pdf_view", None) and getattr(self, "_md_work_path", None):
                return _file_hash(self._md_work_path) != getattr(self, "_md_saved_hash", None)
            if getattr(self, "_work_path", None):
                return _file_hash(self._work_path) != getattr(self, "_saved_hash", None)
        except Exception:
            pass
        return False

    def _confirm_unsaved(self):
        """True to proceed (saved or discarded); False to abort the switch/close."""
        if not self._is_dirty():
            return True
        result = messagebox.askyesnocancel(
            i18n._("Unsaved changes"),
            i18n._("The document has unsaved changes. Save them now?"))
        if result is None:
            return False
        if result:
            self.save()
            return not self._is_dirty()
        return True

    def _reload_md_source(self):
        from meikadocs.engine import markdown as md_code

        items = md_code.extract_markdown_items(self._md_work_path)
        n = sum(1 for i in items if i["kind"] == "code")
        original = getattr(self, "_md_original_path", None) or self.pdf_view["path"]
        return self._show_source_items(
            original, items,
            "Markdown %s: %d code block(s). Click a block, then "
            "double-click (or right-click) to load it into the code box. Read-only."
            % (os.path.basename(original), n))

    def close_pdf_source(self):
        if not self.pdf_view:
            return
        if self.pdf_view and getattr(self, "_md_work_path", None) \
                and not self._confirm_unsaved():
            return
        self._cleanup_md_work()
        # 13.x: commit mode + rows together; on refresh failure clear all preview state
        prev_view = self.pdf_view
        prev_rows = self.rows
        prev_info = self.para_info
        prev_flags = self.code_flags
        self.pdf_view = None
        self.pdf_button.configure(text=i18n._('PDF / MD source…'), command=self.open_pdf_source)
        self.selected = None
        path = self.doc_var.get().strip()
        try:
            if path and os.path.isfile(path):
                self.refresh()
            else:
                self.rows, self.para_info, self.code_flags = [], {}, set()
                self.rebuild_preview()
                self.status.set(i18n._('Back to the document view.'))
        except Exception:
            self.pdf_view = prev_view
            self.rows, self.para_info, self.code_flags = prev_rows, prev_info, prev_flags
            self.rebuild_preview()
            raise

    def _pdf_item_at(self, idx):
        if not self.pdf_view or idx is None:
            return None
        return self.pdf_view["owner"].get(idx)

    def _load_pdf_block(self, idx):
        item = self._pdf_item_at(idx)
        if item is None:
            messagebox.showinfo(i18n._('PDF source'), i18n._('Click a line inside a code block first.'))
            return False
        text = item["text"].replace("\r\n", "\n").replace("\r", "\n")
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", text)
        if item["language"] in LANGUAGES:
            self.lang_var.set(item["language"])
        self.status.set(i18n._('Loaded %s block %s [%s]: %s') % (
            "Markdown" if "line_start" in item else "PDF", _where(item), item["language"], item["first_line"][:60]))
        self.code_block_target = None
        self._normalize_noise = []
        self._normalize_noise_occurrences = []
        try:
            self._update_code_block_state()
        except Exception:
            pass
        self._schedule_editor_refresh()
        return True

    def _on_preview_double(self, event):
        try:
            line = int(self.preview.index("@%d,%d" % (event.x, event.y)).split(".")[0])
        except Exception:
            return None
        if not (1 <= line <= len(self.display_rows)):
            return None
        idx = self.display_rows[line - 1]
        if self.pdf_view:
            if self._pdf_item_at(idx) is not None:
                self._load_pdf_block(idx)
                return "break"
            return None
        # DOCX: double-click toggles folding for the clicked block
        # (single click always selects — see on_preview_click).
        if self.fold_var.get() and idx in self.code_flags:
            found = self._code_block_start_for(idx)
            if found:
                anchor = found[0]
                if not self._toggle_fold_block(anchor):
                    if anchor in self.expanded_blocks:
                        self.expanded_blocks.discard(anchor)
                    else:
                        self.expanded_blocks.add(anchor)
                    self._rebuild_preview_keeping_view(anchor=anchor)
                return "break"
        return None

    def save_pdf_blocks(self, folder=None):
        """Write every code block of the PDF in view to its own file (extension from the language)."""
        if not self.pdf_view:
            messagebox.showinfo(
                i18n._('Save blocks'),
                i18n._('Open a PDF or Markdown file with "PDF / MD source…" first.'))
            return 0
        blocks = [i for i in self.pdf_view["items"] if i["kind"] == "code"]
        if not blocks:
            messagebox.showinfo(i18n._('Save blocks'), i18n._('This PDF has no code blocks.'))
            return 0
        folder = folder or filedialog.askdirectory(
            title=i18n._('Save PDF code blocks to…'), initialdir=self._last_code_dir)
        if not folder:
            return 0
        ext = {"python": "py", "javascript": "js", "java": "java", "c": "c", "cpp": "cpp", "sql": "sql",
               "html": "html", "json": "json", "bash": "sh"}
        for n, item in enumerate(blocks, 1):
            name = "block_%02d_%s.%s" % (n, _where(item, short=True), ext.get(item["language"], "txt"))
            dest = os.path.join(folder, name)
            k = 1
            while os.path.exists(dest):              # never truncate an existing file
                k += 1
                root, dot, e = name.rpartition(".")
                dest = os.path.join(folder, "%s_%d.%s" % (root, k, e))
            with open(dest, "w", encoding="utf-8", newline="\n", errors="strict") as fh:
                fh.write(item["text"].rstrip("\n") + "\n")
        self.status.set(i18n._('Saved %d block(s) to %s') % (len(blocks), folder))
        return len(blocks)

    def _block_is_certain(self, idx):
        """True when every paragraph of the detected block scored 1.0 (explicit code style),
        False for a likely block matched by content score only."""
        det = getattr(self, "_detection", None) or {}
        scores = det.get("scores") or {}
        found = self._detected_range(idx) or self._block_at(idx)
        if not found:
            return True
        start, count = found[0], found[1]
        return all(scores.get(i, 1.0) >= 1.0 for i in range(start, start + count))

    def _detected_range(self, idx):
        """(start, count, noise_positions) of the detected block containing body index idx."""
        if idx is None:
            return None
        det = getattr(self, "_detection", None) or {}
        for start, count, incl in det.get("ranges", []):
            if start <= idx < start + count:
                noise = [i for i in incl if i in det.get("noise", ())]
                return start, count, noise
        return None

    def _replace_diff(self, old, new, context=1, limit=16):
        lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(),
                                          fromfile="current", tofile="new",
                                          lineterm="", n=context))
        if len(lines) > limit:
            lines = lines[:limit] + ["… (%d more lines)" % (len(lines) - limit)]
        return "\n".join(lines)

    def _confirm_replace_with_diff(self, source, start, count, code):
        """Ask before overwriting a block, showing what changes (no dialog when identical)."""
        try:
            _, data = engine.load(source)
            detection = getattr(self, "_detection", None) or {}
            noise = {i for i in (detection.get("noise") or ()) if start <= i < start + count}
            old_text = engine.code_block_text(data, start, count, skip_indexes=noise)
        except Exception:
            return True                        # cannot read the old text: keep the old behaviour
        if old_text.rstrip("\n").splitlines() == code.rstrip("\n").splitlines():
            return True                        # only line endings differ
        return messagebox.askyesno(
            i18n._('Replace code block #%d?') % start,
            i18n._('This replaces code block #%d.\n\n%s') % (start, self._replace_diff(old_text, code)))

    def _repair_language(self, text):
        """Language for Normalize: what the text actually looks like, not the dropdown."""
        return engine.guess_language(text)

    def normalize_current_block(self):
        """Load the selected block (found by the detector, any origin) into the code box, repaired.
        Replace then writes it back; noise paragraphs are only dropped after a confirmation."""
        from meikadocs.engine import repair as code_repair
        if self.pdf_view:
            if not self._load_pdf_block(self.selected):
                return None
        found = None if self.pdf_view else self._detected_range(self.selected)
        self._normalize_noise = []
        self._normalize_noise_occurrences = []
        if found and not self._block_is_certain(self.selected):
            if not messagebox.askyesno(
                    i18n._('Likely code block'),
                    i18n._('This block was matched by content score, not by an explicit code style. '
                           'Normalize it anyway?')):
                return None
        if found:
            start, count, noise = found
            source = self._current_document_path()
            try:
                _, data = engine.load(source)
                text = engine.code_block_text(data, start, count, skip_indexes=noise)
                noise_texts = []
                root = _safe_xml(data["word/document.xml"])
                body = root.find(engine.qn("w:body"))
                if body is not None:
                    for i in noise:
                        if start <= i < start + count and i < len(body):
                            seg = engine.paragraph_lines_text(body[i]).split("\n")
                            noise_texts.extend(seg)
            except Exception as exc:
                messagebox.showerror(i18n._('Normalize'), str(exc))
                return None
            block_lines = text.split("\n")
            self._normalize_noise = [ln.strip() for ln in noise_texts if ln.strip()]
            # exact occurrences (text, nth) so Replace removes the noise lines, not equal code lines
            occurrences = []
            noise_set = set(noise)
            kept_indexes = [j for j in range(start, start + count) if j not in noise_set]
            for i in noise:
                if i not in kept_indexes:
                    continue
                pos = kept_indexes.index(i)          # position in the filtered text
                key = block_lines[pos].strip()
                if key:
                    nth = sum(1 for t in block_lines[:pos + 1] if t.strip() == key)
                    occurrences.append((key, nth))
            self._normalize_noise_occurrences = occurrences
            self.code_block_target = (start, count)
            self.code_source.set("Source: code block #%d" % start)
            self._update_code_block_state()
        else:
            text = self.code_text.get("1.0", "end-1c")
        language = self._repair_language(text)
        repaired, warnings, _ = code_repair.normalize_block(text, language=language)
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", repaired)
        self._schedule_editor_refresh()
        msg = "Normalized block." + ((" Warnings: " + "; ".join(warnings)) if warnings else "")
        if self._normalize_noise:
            msg += (" %d possible noise line(s) found; Replace will ask before removing them."
                    % len(self._normalize_noise))
        self.status.set(msg)
        return repaired, warnings, list(self._normalize_noise)

    def replace_normalized_block(self):
        """Write the normalized block back over the original (one undo step, usual backup)."""
        if self.pdf_view:
            messagebox.showinfo(
                i18n._('Replace'),
                i18n._('A PDF cannot be changed. Go back to the Word document to replace a block.'))
            return False
        if not self.code_block_target:
            messagebox.showinfo(
                i18n._('Replace'),
                i18n._('Use "Normalize this block…" on a block in the preview first.'))
            return False
        noise_text = list(getattr(self, "_normalize_noise", []) or [])
        noise = list(getattr(self, "_normalize_noise_occurrences", []) or [])
        if noise_text:
            # the noise paragraphs are part of the range Replace overwrites: ask before losing them
            if not messagebox.askyesno(
                    i18n._('Remove noise'), i18n._('Remove %d line(s) that look like pasted page noise?\n\n%s')
                    % (len(noise_text), "\n".join(t.strip()[:70] for t in noise_text[:5]))):
                return False                        # declining cancels the replace
            lines = self.code_text.get("1.0", "end-1c").split("\n")
            keys = {k for k, _ in noise}
            if any(ln.strip() in keys for ln in lines):
                out = _remove_noise_occurrences(lines, noise)
                self.code_text.delete("1.0", "end")
                self.code_text.insert("1.0", "\n".join(out))
        self._normalize_noise = []
        self._normalize_noise_occurrences = []
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        self.insert()
        return True

    def _show_code_menu(self, event):
        try:
            self.code_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.code_menu.grab_release()

    def import_code_from_markdown(self, path=None):
        """Read the fenced/indented code blocks of a Markdown file and load one into the code box."""
        if not path:
            path = filedialog.askopenfilename(
                title=i18n._('Choose a Markdown file with code'), initialdir=self._last_code_dir,
                filetypes=[(i18n._("Markdown"), "*.md *.markdown"), (i18n._("All files"), "*.*")])
        if not path:
            return
        try:
            from meikadocs.engine import markdown as md_code
            blocks = md_code.extract_markdown_code(path)
        except Exception as exc:
            messagebox.showerror(i18n._('Import code from Markdown'), i18n._('Could not read this file.\n%s') % exc)
            return
        if not blocks:
            messagebox.showinfo(i18n._('Import code from Markdown'), i18n._('No code blocks found in this file.'))
            return
        index = 0 if len(blocks) == 1 else self._choose_pdf_block(blocks, path)
        if index is None:
            return
        block = blocks[index]
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", block["text"])
        if block["language"] in LANGUAGES:
            self.lang_var.set(block["language"])
        self._last_code_dir = os.path.dirname(path) or self._last_code_dir
        self.status.set(i18n._('Imported Markdown block %s [%s]: %s') % (
            _where(block), block["language"], block["first_line"][:60]))
        self._schedule_editor_refresh()

    def import_code_from_pdf(self, path=None):
        """Read code blocks out of a PDF and load one into the code box (read-only: PDFs are never edited)."""
        if path and is_markdown_path(path):
            return self.import_code_from_markdown(path)
        try:
            from meikadocs.engine import pdf as pdf_code
            pdf_code._fitz()
        except Exception as exc:
            messagebox.showerror(i18n._('Import code from PDF'), str(exc) if "PyMuPDF" in str(exc)
                                 else "PyMuPDF is not installed; run `pip install PyMuPDF`.\n%s" % exc)
            return
        if not path:
            path = filedialog.askopenfilename(
                title=i18n._('Choose a PDF or Markdown file with code'), initialdir=self._last_code_dir,
                filetypes=[(i18n._("PDF or Markdown"), "*.pdf *.md *.markdown"), (i18n._("PDF"), "*.pdf"),
                           (i18n._("Markdown"), "*.md *.markdown"), (i18n._("All files"), "*.*")])
        if not path:
            return
        if is_markdown_path(path):
            return self.import_code_from_markdown(path)
        try:
            blocks = pdf_code.extract_pdf_code(path)
        except Exception as exc:
            messagebox.showerror(i18n._('Import code from PDF'), i18n._('Could not read this PDF.\n%s') % exc)
            return
        if not blocks:
            messagebox.showinfo(i18n._('Import code from PDF'),
                                i18n._('No code blocks detected. Scanned pages have no text to read.'))
            return
        index = 0 if len(blocks) == 1 else self._choose_pdf_block(blocks, path)
        if index is None:
            return
        block = blocks[index]
        text = block["text"].replace("\r\n", "\n").replace("\r", "\n")      # tabs are kept
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", text)
        if block["language"] in LANGUAGES:
            self.lang_var.set(block["language"])
        self._last_code_dir = os.path.dirname(path) or self._last_code_dir
        self.status.set(i18n._('Imported PDF block %s [%s]: %s') % (
            _where(block), block["language"], block["first_line"][:60]))
        self._schedule_editor_refresh()

    def _choose_pdf_block(self, blocks, path):
        """Modal chooser; returns the index of the chosen block or None."""
        dialog = PdfBlockDialog(self, blocks, os.path.basename(path))
        self.wait_window(dialog)
        return dialog.choice

    def _bind_escape(self, top):
        """Esc closes a popup (one rule for every Toplevel)."""
        top._on_escape = top.destroy
        top.bind("<Escape>", lambda _e: top._on_escape())

    def open_image_preview(self, idx):
        """Show the picture embedded in body child `idx` in a scaled popup (read-only)."""
        path = self._current_document_path()
        if not path or not os.path.isfile(path):
            messagebox.showerror(i18n._('Image preview'), i18n._('Choose a valid Word document first.'))
            return None
        try:
            _, data = engine.load(path)
            images = engine.image_info(data, idx)
        except Exception as exc:
            messagebox.showerror(i18n._('Image preview'), str(exc))
            return None
        if not images:
            messagebox.showinfo(i18n._('Image preview'), i18n._('No embedded image found in this paragraph.'))
            return None
        info = images[0]
        if info.get("data") is None:
            messagebox.showerror(i18n._('Image preview'),
                                 i18n._('The image part is missing from the document: %s') % info.get("part"))
            return None
        try:
            from io import BytesIO
            image = Image.open(BytesIO(info["data"]))
            image.load()
            source_size = image.size
            max_w = max(200, int(self.winfo_screenwidth() * 0.8))
            max_h = max(200, int(self.winfo_screenheight() * 0.8))
            image.thumbnail((max_w, max_h), Image.LANCZOS)
            photo = ImageTk.PhotoImage(image, master=self)
        except Exception as exc:
            messagebox.showerror(i18n._('Image preview'), i18n._('Cannot display this image.\n%s') % exc)
            return None
        top = tk.Toplevel(self)
        top.title(i18n._('Image preview'))
        top.transient(self)
        top._photo = photo                     # Tk drops the image without a live reference
        tk.Label(top, image=photo, bd=1, relief="solid").pack(padx=10, pady=(10, 4))
        tk.Label(top, text="%s · %dx%d px · %s" % (
            info.get("name") or "image", source_size[0], source_size[1], info.get("target")),
            foreground="#666666").pack(padx=10)
        ttk.Button(top, text=i18n._('Close'), command=top.destroy).pack(pady=8)
        self._bind_escape(top)
        return top

    def _output_target(self):
        # Dialog apply paths honor saveas mode by writing there directly;
        # the main Insert paths always write the working copy (Save decides).
        return self.out_var.get().strip() if self.mode_var.get() == "saveas" else None

    def _current_document_path(self):
        work = getattr(self, "_work_path", None)
        if work and os.path.isfile(work):
            return work
        path = self.doc_var.get().strip()
        return path if path and os.path.isfile(path) else self.doc_var.get().strip()

    def _display_path(self, path):
        """Path to name in the UI: never the crash-recovery working copy."""
        work = getattr(self, "_work_path", None)
        if work and path and os.path.abspath(str(path)) == os.path.abspath(str(work)):
            shown = self.doc_var.get().strip()
            if shown:
                return shown
        return str(path)

    def _activate_document(self, path, keep_history=False):
        path = os.path.abspath(path)
        self._cleanup_work()
        try:
            self._work_path, self._work_dir = self._make_work_copy(path)
            self._doc_original = path
            self._saved_hash = _file_hash(path)
        except Exception:
            self._work_path = self._work_dir = None
            self._doc_original = path
            self._saved_hash = None
        self.expanded_blocks.clear()        # body indexes belong to the previous document
        if hasattr(self, "_clear_block_lang_overrides"):
            self._clear_block_lang_overrides()
        self.last_output = None
        self._loaded_doc_path = path
        self.doc_var.set(path)
        self.code_block_target = None
        self.multi_selection.clear()
        if not keep_history:
            self.history.clear()
            self.redo_stack.clear()
        self.refresh()
        self._remember_recent(path)

    def _on_close(self):
        if not self._confirm_unsaved():
            return
        self._cleanup_work()
        self.destroy()

    def _open_document(self, path, keep_history=None):
        path = path.strip()
        if not path or not os.path.isfile(path):
            self.status.set(i18n._('Document not found: %s') % path)
            return
        current_original = getattr(self, "_doc_original", None) or self.doc_var.get().strip()
        if current_original and os.path.abspath(path) != os.path.abspath(current_original) \
                and not self._confirm_unsaved():
            return
        self._last_doc_dir = os.path.dirname(path)
        if keep_history is None:
            # Reopening the same file keeps in-memory history; a new file resets it.
            current = self.doc_var.get().strip()
            keep_history = (
                os.path.abspath(path) == self._loaded_doc_path
                or (bool(current) and os.path.abspath(path) == os.path.abspath(current))
            )
        self._activate_document(path, keep_history=keep_history)
        self.save_settings()

    def _open_document_from_entry(self, event=None):
        if event is not None and getattr(event, "keysym", None) == "Return":
            self._open_document(self.doc_var.get().strip())
            return
        path = self.doc_var.get().strip()
        if path != self._loaded_doc_path:
            self._open_document(path)

    def _doc_dir(self):
        doc = self.doc_var.get().strip()
        if doc and os.path.isfile(doc):
            return os.path.dirname(doc)
        return self._last_doc_dir
