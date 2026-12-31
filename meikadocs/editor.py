"""Code editor, highlighting and input handling for the MeikaDocs GUI."""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from pygments.token import Token

from meikadocs.engine import document as engine
from meikadocs import i18n
from meikadocs.languages import EXT_LANG, LANGUAGES
from meikadocs.settings import (LAYOUT_VERSION, default_font, erase_settings,
                                is_markdown_path, write_settings)
from meikadocs.text_utils import KEYBIND_DEFAULTS, _chord_display, _chord_sequence, _normalize_newlines


HIGHLIGHT_MARGIN = 200
LARGE_DOC_LIMIT = 1500
EDITOR_COLORS = {
    Token.Keyword: "#ff7700",
    Token.Name.Function: "#0000ff",
    Token.Name.Class: "#00a0a0",
    Token.Name.Builtin: "#900090",
    Token.Literal.String: "#008000",
    Token.Literal.Number: "#ff4500",
    Token.Comment: "#ff0000",
    Token.Operator: "#000000",
    Token.Punctuation: "#000000",
    Token.Text: "#000000",
}
KEYWORDS = {
    "python": ["def", "class", "return", "import", "from", "if", "elif", "else",
               "for", "while", "in", "not", "and", "or", "try", "except", "pass",
               "self", "print", "len", "str", "int", "isinstance"],
    "c": ["int", "char", "float", "void", "return", "if", "else", "for", "while",
          "include", "define", "struct", "const"],
    "cpp": ["auto", "class", "public", "private", "return", "if", "else", "for",
            "while", "include", "namespace", "template", "struct", "void"],
    "java": ["public", "private", "class", "static", "void", "return", "if", "else",
             "for", "while", "new", "import", "package", "int", "String"],
    "javascript": ["function", "const", "let", "var", "return", "if", "else", "for",
                   "while", "class", "new", "import", "export", "async", "await"],
    "sql": ["SELECT", "FROM", "WHERE", "INSERT", "UPDATE", "DELETE", "JOIN",
            "GROUP", "ORDER", "CREATE", "TABLE", "NULL"],
    "bash": ["echo", "local", "export", "source", "function", "return", "if",
             "then", "else", "elif", "fi", "for", "while", "do", "done",
             "case", "esac", "cd", "ls", "mkdir", "rm", "cp", "mv", "cat",
             "grep", "find", "chmod", "sudo", "tar", "curl", "wget", "read",
             "test", "shift", "declare", "readonly"],
}


class EditorMixin:
    # ---------- settings, drag & drop, code input ----------

    def save_settings(self):
        if not getattr(self, "_settings_ready", False):
            return
        write_settings({
            "layout_version": LAYOUT_VERSION,
            "theme": self.theme_var.get(),
            "font": self.font_var.get(),
            "language": self.lang_var.get(),
            "placement": self.place_var.get(),
            "preview_zoom": self.preview_zoom_var.get(),
            "size": self.size_var.get(),
            "background": self.bg_var.get(),
            "mode": self.mode_var.get(),
            "backup": self.backup_var.get(),
            "fold": self.fold_var.get(),
            "hide_blanks": self.skip_var.get(),
            "show_page_numbers": self.show_page_numbers_var.get(),
            "editor_highlight": self.editor_highlight_var.get(),
            "editor_lines": self.editor_lines_var.get(),
            "editor_autopair": self.editor_autopair_var.get(),
            "editor_ghost": self.editor_ghost_var.get(),
            "editor_indent": self.editor_indent_var.get(),
            "editor_run": self.editor_run_var.get(),
            "run_sandbox": self.run_sandbox_var.get(),
            "preview_highlight": self.preview_highlight_var.get(),
            "context_lines": self.context_lines_var.get(),
            "last_doc_dir": self._last_doc_dir,
            "last_code_dir": self._last_code_dir,
            "geometry": self.geometry(),
            "code_label_color": self.code_label_color_var.get(),
            "batch_headers": self.batch_headers_var.get(),
            "batch_insert": self.batch_insert_var.get(),
            "bold_code": self.bold_code_var.get(),
            "bold_fold_label": self.bold_fold_label_var.get(),
            "preview_font_mode": self.preview_font_var.get(),
            "keybinds": getattr(self, "_keybinds", {}),
            "ui_language": i18n.language_code(self.ui_language_name_var.get()),
            "recent_documents": getattr(self, "recent_documents", []),
            "document_views": self._capture_document_view(),
        })

    def on_drop(self, event):
        """Handle files dropped anywhere on the window."""
        try:
            paths = self.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]
        messages = []
        for raw in paths:
            path = raw.strip().strip("{}")
            if not os.path.isfile(path):
                continue
            try:
                ext = os.path.splitext(path)[1].lower()
                if ext == ".docx":
                    self._open_document(path)
                    self._last_doc_dir = os.path.dirname(path)
                    messages.append("document: " + os.path.basename(path))
                elif ext == ".pdf":
                    self.open_pdf_source(path)
                    messages.append("pdf: " + os.path.basename(path))
                elif is_markdown_path(path):
                    self.open_pdf_source(path)
                    messages.append("markdown: " + os.path.basename(path))
                elif ext in EXT_LANG or ext == ".txt" or ext == "":
                    self._load_code(path)
                    messages.append("code: " + os.path.basename(path))
                else:
                    messages.append("ignored: " + os.path.basename(path))
            except Exception as exc:
                messages.append("error: %s (%s)" % (os.path.basename(path), exc))
        if messages:
            self.status.set(i18n._('Dropped %s') % ", ".join(messages))
            self.save_settings()

    def _load_code(self, path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                code = f.read()
            used_encoding = "utf-8-sig"
        except UnicodeDecodeError:
            with open(path, encoding="latin-1") as f:
                code = f.read()
            used_encoding = "latin-1"
        self.code_text.replace("1.0", "end", _normalize_newlines(code))
        self.code_source.set("Source: " + os.path.basename(path))
        language = EXT_LANG.get(os.path.splitext(path)[1].lower())
        if language:
            self.lang_var.set(language)
        self._last_code_dir = os.path.dirname(path)
        self.code_block_target = None
        self._update_code_block_state()
        self._schedule_syntax_check()
        self._schedule_highlight()
        self.status.set(i18n._('Loaded %s (encoding %s)') % (os.path.basename(path), used_encoding))

    def browse_doc(self):
        path = filedialog.askopenfilename(
            title=i18n._('Choose a Word document'), initialdir=self._last_doc_dir,
            filetypes=[(i18n._("Word document"), "*.docx")])
        if path:
            self._open_document(path)
            self._last_doc_dir = os.path.dirname(path)
            self.save_settings()

    def browse_out(self):
        path = filedialog.asksaveasfilename(
            title=i18n._('Save result as'), defaultextension=".docx",
            initialdir=self._doc_dir(),
            filetypes=[(i18n._("Word document"), "*.docx")])
        if path:
            self.out_var.set(path)
            self.mode_var.set("saveas")

    def _preset_data(self):
        return {
            "theme": self.theme_var.get(),
            "font": self.font_var.get(),
            "language": self.lang_var.get(),
            "placement": self.place_var.get(),
            "preview_zoom": self.preview_zoom_var.get(),
            "size": self.size_var.get(),
            "background": self.bg_var.get(),
            "mode": self.mode_var.get(),
            "backup": self.backup_var.get(),
        }

    def export_preset(self, path=None):
        path = path or filedialog.asksaveasfilename(
            title=i18n._('Export style preset'), defaultextension=".json",
            filetypes=[(i18n._("JSON preset"), "*.json")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._preset_data(), f, indent=2)
        except Exception as exc:
            messagebox.showerror(i18n._('Export preset'), str(exc))
            return
        self.status.set(i18n._('Exported preset to %s') % path)

    def import_preset(self, path=None):
        path = path or filedialog.askopenfilename(
            title=i18n._('Import style preset'), filetypes=[(i18n._("JSON preset"), "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if data.get("theme") in engine.THEMES:
                self.theme_var.set(data["theme"])
            if data.get("font"):
                self.font_var.set(data["font"])
            if data.get("language") in LANGUAGES:
                self.lang_var.set(data["language"])
            if data.get("placement") in ("after", "before"):
                self.place_var.set(data["placement"])
            if str(data.get("size", "")).isdigit():
                self.size_var.set(str(data["size"]))
            if re.fullmatch(r"[0-9A-Fa-f]{6}", str(data.get("background", ""))):
                self.bg_var.set(data["background"])
            if data.get("mode") in ("backup", "saveas"):
                self.mode_var.set(data["mode"])
            if "backup" in data:
                self.backup_var.set(bool(data["backup"]))
        except Exception as exc:
            messagebox.showerror(i18n._('Import preset'), str(exc))
            return
        self.status.set(i18n._('Imported preset from %s') % path)

    def reset_settings(self):
        if not messagebox.askyesno(
                i18n._('Reset settings'),
                i18n._('Delete saved preferences and return to defaults?')):
            return
        self._settings_ready = False
        erase_settings()
        self.theme_var.set("Editor (Geany-like)")
        self._on_theme()
        self.font_var.set(default_font())
        self.lang_var.set("python")
        self.place_var.set("after")
        self.size_var.set("10")
        self.bg_var.set("F7F7F7")
        self.mode_var.set("backup")
        self.backup_var.set(True)
        self.fold_var.set(False)
        self.skip_var.set(False)
        self.show_page_numbers_var.set(False)
        self.preview_zoom_var.set(9)
        self.editor_highlight_var.set(True)
        self.editor_lines_var.set(True)
        self.editor_autopair_var.set(True)
        self.editor_ghost_var.set(False)
        self.editor_indent_var.set(4)
        self.editor_run_var.set(True)
        self.run_sandbox_var.set(True)
        self.preview_highlight_var.set(True)
        self.context_lines_var.set(2)
        self.bold_code_var.set(False)
        self.bold_fold_label_var.set(True)
        self.batch_headers_var.set(True)
        self.batch_insert_var.set(False)
        self.code_label_color_var.set("auto")
        self.code_label_auto_var.set(True)
        self._document_views = {}
        self.preview_font_var.set("follow")
        self._keybinds = dict(KEYBIND_DEFAULTS)
        self._apply_keybinds()
        self.ui_language_name_var.set("English")
        previous_language = i18n.get_language()
        i18n.set_language("en")
        self._update_code_label_button()
        self._apply_preview_palette()
        self._retranslate_static_ui(previous_language)
        self._apply_preview_zoom()
        self._update_action_states()
        self.status.set(i18n._('Settings reset to defaults'))
        self._settings_ready = True

    def _backup_folder_for(self, source):
        """Backups folder for a snapshot of `source` (beside the original
        document when `source` is the session working copy, so snapshots
        survive working-dir cleanup and undo keeps working after reopen)."""
        if getattr(self, "_work_path", None) and getattr(self, "_doc_original", None) \
                and os.path.abspath(source) == os.path.abspath(self._work_path):
            return os.path.join(os.path.dirname(os.path.abspath(self._doc_original)), "backups")
        return None

    def _record_history(self, source, description):
        """Keep a permanent timestamped snapshot before a change."""
        if not source or not os.path.isfile(source):
            return
        try:
            path = engine.create_backup(source, description,
                                        folder=self._backup_folder_for(source))
        except Exception:
            return
        self.history.append((path, description))
        self.redo_stack.clear()

    def _undo_target(self):
        """File an undo/redo restore applies to (Markdown edit sessions included)."""
        if getattr(self, "pdf_view", None) and getattr(self, "_md_work_path", None):
            return self._md_work_path
        return self._current_document_path()

    def _after_history_restore(self):
        # Restored snapshots may differ in block indexes/markers: session
        # overrides no longer describe the document reliably.
        if hasattr(self, "_clear_block_lang_overrides"):
            self._clear_block_lang_overrides()
        if getattr(self, "pdf_view", None):
            if getattr(self, "_md_work_path", None):
                self._reload_md_source()
            else:
                self.open_pdf_source(self.pdf_view["path"])
        else:
            self.refresh()

    def undo(self):
        """Restore the most recent pre-change snapshot."""
        if not self.history:
            messagebox.showwarning(i18n._('Undo'), i18n._('Nothing to undo in this session.'))
            return
        path, description = self.history.pop()
        target = self._undo_target()
        try:
            redo_path = engine.create_backup(target, "before-redo",
                                             folder=self._backup_folder_for(target))
            self.redo_stack.append((redo_path, "redo point"))
            engine.copy_document(path, target)
        except Exception as exc:
            messagebox.showerror(i18n._('Undo'), str(exc))
            return
        self._after_history_restore()
        self.status.set(i18n._('Undid: %s') % description)

    def redo(self):
        """Re-apply the most recent undone change."""
        if not self.redo_stack:
            messagebox.showwarning(i18n._('Redo'), i18n._('Nothing to redo.'))
            return
        path, _ = self.redo_stack.pop()
        target = self._undo_target()
        try:
            snapshot = engine.create_backup(target, "before-redo-restore",
                                            folder=self._backup_folder_for(target))
            self.history.append((snapshot, "before redo"))
            engine.copy_document(path, target)
        except Exception as exc:
            messagebox.showerror(i18n._('Redo'), str(exc))
            return
        self._after_history_restore()
        self.status.set(i18n._('Redone last change'))

    def open_result_action(self):
        """Open the last written document in the OS default application."""
        target = self._current_document_path()
        if not target or not os.path.isfile(target):
            messagebox.showwarning(i18n._('Open result'), i18n._('No saved document to open.'))
            return
        try:
            engine.open_document(target)
        except Exception as exc:
            messagebox.showerror(i18n._('Open result'), str(exc))
            return
        self.status.set(i18n._('Opened %s') % os.path.basename(target))

    def show_help(self):
        """One-page help for buttons, badges and shortcuts."""
        top = tk.Toplevel(self)
        self._bind_escape(top)
        top.title(i18n._('Help — buttons and shortcuts'))
        top.geometry("560x420")
        text = (
            i18n._(
                'Insertion point\n  Click a paragraph in the preview. New'
                " content goes after it by\n  default; choose 'before' in"
                ' the Insert dropdown if needed.\n\nHeadings\n  [H4 · N7] ='
                ' Heading 4 on numbering list 7. Same colour and N\n  mea'
                'ns the headings share one list. Use Match heading or Fi'
                'x headings.\n\nKeyboard\n  Ctrl+S  Save        Ctrl+Shift+'
                'S  Save As\n  Ctrl+R  Refresh      Ctrl+F  Find\n  Esc   '
                '  Deselect the paragraph (or click the empty area under'
                ' the list)\n\nSearch & jump\n  Go to… / Ctrl+Shift+F  sear'
                'ch both panes; arrows jump live\n  Ctrl+Up/Down  previou'
                's/next heading\n  Ctrl+Shift+Up/Down  previous/next code'
                ' block\n  Ctrl+[ / Ctrl+]  promote/demote heading\n  Alt+'
                'Up/Down  move paragraph\n  Edit mode  toggle edits text '
                'in place (toggle off applies)\n\nButtons\n  Insert code   '
                '    add highlighted code at the chosen location\n  Struc'
                'tured text   add headings/lists or edit the selected pa'
                'ragraph\n  Settings             editor settings, preview'
                ' colours, undo/redo, open result, help\n\nEverything is w'
                'ritten atomically; backups are kept in backups/.')
        )
        widget = tk.Text(top, wrap="word", padx=12, pady=12,
                         font=("TkDefaultFont", 10))
        widget.insert("1.0", text)
        widget.configure(state="disabled")
        widget.pack(fill="both", expand=True)
        ttk.Button(top, text=i18n._('Close'), command=top.destroy).pack(pady=8)

    def restore_backup(self):
        """Replace the current document with its .bak copy."""
        target = self._current_document_path()
        backup = target + ".bak" if target else ""
        if not backup or not os.path.isfile(backup):
            messagebox.showwarning(i18n._('Restore'), i18n._('No .bak file for this document.'))
            return
        if not messagebox.askyesno(
                i18n._('Restore'), i18n._('Replace the current document with its .bak backup?')):
            return
        self._record_history(target, "before restore")
        try:
            engine.copy_document(backup, target)
        except Exception as exc:
            messagebox.showerror(i18n._('Restore'), str(exc))
            return
        self.refresh()
        self.status.set(i18n._('Restored from %s') % os.path.basename(backup))

    def reload_document(self):
        """Re-read the current document from disk (picks up external edits)."""
        if getattr(self, "pdf_view", None):
            original = getattr(self, "_md_original_path", None) or self.pdf_view["path"]
            if not original or not os.path.isfile(original):
                messagebox.showwarning(i18n._('Refresh'), i18n._('No document on disk to reload.'))
                return
            self._cleanup_md_work()
            self.open_pdf_source(original)
            self.status.set(i18n._('Reloaded %s') % os.path.basename(original))
            return
        # Reload from the ORIGINAL file: the working copy would just be
        # re-copied and (worse) adopted as the new "original" temp path.
        path = getattr(self, "_doc_original", None) or self.doc_var.get().strip()
        if getattr(self, "_work_path", None) and os.path.abspath(path or "") == \
                os.path.abspath(self._work_path):
            path = self.doc_var.get().strip()
        if not path or not os.path.isfile(path):
            messagebox.showwarning(i18n._('Refresh'), i18n._('No document on disk to reload.'))
            return
        self._activate_document(path, keep_history=True)
        self.status.set(i18n._('Reloaded %s') % os.path.basename(path))

    def _confirm_overwrite_external(self, original, saved_hash):
        """Guard Save against clobbering external edits to the original file.

        Returns True (unchanged/unverifiable, or user chose Overwrite),
        False (user chose Reload) or None (user cancelled)."""
        if not saved_hash or not original or not os.path.isfile(original):
            return True
        try:
            from meikadocs.pdf_view import _file_hash

            if _file_hash(original) == saved_hash:
                return True
        except Exception:
            return True
        return messagebox.askyesnocancel(
            i18n._('Save'),
            i18n._('The file changed on disk since you opened it. Overwrite the on-disk '
                   'version with your working copy? (No reloads the on-disk version, '
                   'discarding working-copy edits.)'))

    def _confirm_not_locked(self, path):
        """False only when the user declines to write a file open elsewhere."""
        locks = engine.locks_present(path)
        if not locks:
            return True
        return bool(messagebox.askyesno(
            i18n._('Save'),
            i18n._('This file appears open in LibreOffice or Word (%s). Continue anyway?')
            % ", ".join(os.path.basename(p) for p in locks)))

    def _backup_before_save(self, original, work=None):
        """Refresh the single rolling `.bak` beside the original — only when
        the save will actually change the file and the `.bak` is stale. No
        timestamped copies from this path, so repeated Saves stay quiet."""
        try:
            from meikadocs.pdf_view import _file_hash

            if work and os.path.isfile(work) and _file_hash(work) == _file_hash(original):
                return  # nothing will change: no backup churn
            bak = original + ".bak"
            if os.path.isfile(bak) and _file_hash(bak) == _file_hash(original):
                return
            engine.copy_document(original, bak, ignore_locks=True)
        except Exception:
            pass

    def save(self):
        """Copy the working copy over the original (or the Save-as target)."""
        if getattr(self, "preview_edit_var", None) is not None and self.preview_edit_var.get() \
                and getattr(self, "_edit_snapshot", None) is not None:
            self._commit_preview_edit()
            if self.preview_edit_var.get():
                return  # commit failed; draft kept, nothing saved
        if getattr(self, "pdf_view", None):
            from meikadocs.settings import is_markdown_path

            original = self.pdf_view["path"]
            work = getattr(self, "_md_work_path", None)
            if not is_markdown_path(original) or not work or not os.path.isfile(work):
                messagebox.showerror(i18n._('Save'),
                                     i18n._("The PDF source is read-only in the preview."))
                return
            choice = self._confirm_overwrite_external(original, getattr(self, "_md_saved_hash", None))
            if choice is None:
                self.status.set(i18n._('Save cancelled.'))
                return
            if choice is False:
                self._cleanup_md_work()
                self.open_pdf_source(original)
                return
            if not self._confirm_not_locked(original):
                self.status.set(i18n._('Save cancelled.'))
                return
            if self.backup_var.get():
                self._backup_before_save(original, work)
            try:
                engine.copy_document(work, original, ignore_locks=True)
                from meikadocs.pdf_view import _file_hash

                self._md_saved_hash = _file_hash(original)
                self._touch_session(getattr(self, "_md_work_dir", None), self._md_saved_hash)
            except Exception as exc:
                messagebox.showerror(i18n._('Save'), str(exc))
                return
            self.status.set(i18n._('Saved %s') % original)
            return
        original = getattr(self, "_doc_original", None) or self.doc_var.get().strip()
        if not original or not os.path.isfile(original):
            messagebox.showerror(i18n._('Save'), i18n._('No saved document to write to.'))
            return
        work = getattr(self, "_work_path", None) or original
        target = original
        if self.mode_var.get() == "saveas" and self.out_var.get().strip():
            target = self.out_var.get().strip()
        confirmed_original = False
        if os.path.abspath(target) == os.path.abspath(original):
            choice = self._confirm_overwrite_external(original, getattr(self, "_saved_hash", None))
            if choice is None:
                self.status.set(i18n._('Save cancelled.'))
                return
            if choice is False:
                self.reload_document()
                return
            if not self._confirm_not_locked(original):
                self.status.set(i18n._('Save cancelled.'))
                return
            if self.backup_var.get():
                self._backup_before_save(original, work)
            confirmed_original = True

        try:
            engine.copy_document(work, target, ignore_locks=confirmed_original)
        except Exception as exc:
            messagebox.showerror(i18n._('Save'), str(exc))
            return
        if os.path.abspath(target) != os.path.abspath(original):
            self.mode_var.set("backup")
            self.out_var.set("")
            self._activate_document(target, keep_history=True)
        else:
            from meikadocs.pdf_view import _file_hash

            self._saved_hash = _file_hash(target)
            self._touch_session(getattr(self, "_work_dir", None), self._saved_hash)
        self.status.set(i18n._('Saved %s') % target)

    def save_as(self):
        """Copy the current document to a new file without changing it."""
        doc = self._current_document_path()
        if not doc or not os.path.isfile(doc):
            messagebox.showerror(i18n._('Save As'), i18n._('Choose a valid Word document first.'))
            return
        path = filedialog.asksaveasfilename(
            title=i18n._('Save a copy of the current document'), defaultextension=".docx",
            initialdir=self._doc_dir(),
            filetypes=[(i18n._("Word document"), "*.docx")])
        if not path:
            return
        try:
            engine.copy_document(doc, path)
        except Exception as exc:
            messagebox.showerror(i18n._('Save As'), str(exc))
            return
        self._activate_document(path, keep_history=True)
        self.mode_var.set("backup")
        self.out_var.set("")
        self.status.set(i18n._('Saved copy to %s; active document is now %s')
                        % (path, path))

    def load_code_file(self):
        path = filedialog.askopenfilename(
            title=i18n._('Choose a Python file'), initialdir=self._last_code_dir,
            filetypes=[(i18n._("Python source"), "*.py"), (i18n._("All files"), "*.*")])
        if not path:
            return
        try:
            self._load_code(path)
            self.status.set(i18n._('Loaded code from %s') % path)
            self.save_settings()
        except Exception as exc:
            messagebox.showerror(i18n._('Load code'), str(exc))

    def _select_all_code(self, event=None):
        """Select the whole code box (Ctrl+A; on X11 Tk defaults to line start)."""
        self.code_text.tag_add("sel", "1.0", "end-1c")
        self.code_text.mark_set("insert", "end-1c")
        self.code_text.see("insert")
        self._update_current_line()
        return "break"

    def _copy_all_code(self):
        code = self.code_text.get("1.0", "end-1c")
        if not code:
            self.status.set(i18n._('The code box is empty.'))
            return False
        self.clipboard_clear()
        self.clipboard_append(code)
        self.status.set(i18n._('Copied all %d characters from the code box.') % len(code))
        return True

    # ---------- rectangular (column) selection ----------

    def _rect_start_at(self, line, column):
        self._rect_anchor_point = (int(line), int(column))
        self._rect = (int(line), int(column), int(line), int(column))
        self.code_text.tag_remove("rectsel", "1.0", "end")

    def _rect_drag_to(self, line, column):
        anchor = getattr(self, "_rect_anchor_point", None)
        if anchor is None:
            return None
        top, bottom = sorted((anchor[0], int(line)))
        left, right = sorted((anchor[1], int(column)))
        self._rect = (top, left, bottom, right)
        self.code_text.tag_remove("rectsel", "1.0", "end")
        for ln in range(top, bottom + 1):
            length = len(self.code_text.get("%d.0" % ln, "%d.end" % ln))
            start, end = min(left, length), min(right + 1, length)
            if end > start:
                self.code_text.tag_add("rectsel", "%d.%d" % (ln, start), "%d.%d" % (ln, end))
        return self._rect

    def _rect_lines(self):
        rect = getattr(self, "_rect", None)
        if not rect:
            return []
        top, left, bottom, right = rect
        return [(ln, self.code_text.get("%d.%d" % (ln, left), "%d.%d" % (ln, right + 1)))
                for ln in range(top, bottom + 1)]

    def _rect_copy(self):
        text = "\n".join(t for _, t in self._rect_lines())
        if not text:
            return ""
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.set(i18n._('Copied %d characters (column selection).') % len(text))
        return text

    def _rect_delete(self):
        rect = getattr(self, "_rect", None)
        for line, text in reversed(self._rect_lines()):
            if text:
                start = "%d.%d" % (line, rect[1])
                self.code_text.delete(start, "%s+%dc" % (start, len(text)))
        self._rect_clear()

    def _rect_cut(self):
        text = "\n".join(t for _, t in self._rect_lines())
        self._rect_copy()
        self._rect_delete()
        return text

    def _rect_replace(self, char):
        rect = getattr(self, "_rect", None)
        for line, text in reversed(self._rect_lines()):
            start = "%d.%d" % (line, rect[1])
            if text:
                self.code_text.delete(start, "%s+%dc" % (start, len(text)))
            self.code_text.insert(start, char)
        self._rect_clear()

    def _rect_clear(self):
        if getattr(self, "code_text", None) is not None:
            self.code_text.tag_remove("rectsel", "1.0", "end")
        self._rect = None
        self._rect_anchor_point = None

    def _rect_press(self, event):
        line, col = (int(v) for v in self.code_text.index("@%d,%d" % (event.x, event.y)).split("."))
        self._rect_start_at(line, col)
        return "break"

    def _rect_motion(self, event):
        line, col = (int(v) for v in self.code_text.index("@%d,%d" % (event.x, event.y)).split("."))
        self._rect_drag_to(line, col)
        return "break"

    def _rect_copy_event(self, event=None):
        return "break" if getattr(self, "_rect", None) and self._rect_copy() else None

    def _rect_cut_event(self, event=None):
        if not getattr(self, "_rect", None):
            return None
        self._rect_cut()
        return "break"

    def _rect_delete_event(self, event=None):
        if not getattr(self, "_rect", None):
            return None
        self._rect_delete()
        return "break"

    def clear_code(self):
        self.code_text.delete("1.0", "end")
        self.code_source.set("Source: none")
        self.gutter_text.configure(state="normal")
        self.gutter_text.delete("1.0", "end")
        self.gutter_text.configure(state="disabled")
        self._gutter_line_count = None
        self.code_block_target = None
        self._reset_code_batch()
        self._update_code_block_state()
        self._schedule_editor_refresh()   # clearing text must also clear/rebuild highlighting
        self._update_action_states()

    def _editor_token_tag(self, ttype):
        for key in EDITOR_COLORS:
            if ttype in key:
                return "tok_" + str(key).replace("Token.", "").replace(".", "_")
        return "tok_Text"

    def _editor_color(self, ttype):
        best, depth = "#000000", -1
        for key, color in EDITOR_COLORS.items():
            if ttype in key:
                d = len(str(key).split("."))
                if d > depth:
                    best, depth = color, d
        return best

    def _configure_editor_tags(self):
        self._editor_tags = set()
        widgets = []
        for attr in ("code_text", "preview"):
            widget = getattr(self, attr, None)
            if widget is not None:
                widgets.append(widget)
        for token, color in EDITOR_COLORS.items():
            tag = self._editor_token_tag(token)
            for widget in widgets:
                widget.tag_configure(tag, foreground=color)
            self._editor_tags.add(tag)
        for widget in widgets:
            widget.tag_configure("currentline", background="#e8f2ff")
            widget.tag_configure("bracketmatch", background="#d7e8ff")
            widget.tag_configure("search", background="#FFF2A8")
            # selection must stay visible over syntax colours and line highlights
            widget.configure(selectbackground="#8AB8E6", selectforeground="#000000",
                             inactiveselectbackground="#C9DDF2")
            widget.tag_configure("sel", background="#8AB8E6", foreground="#000000")
            widget.tag_raise("sel")
            if widget is getattr(self, "code_text", None):
                widget.tag_configure("rectsel", background="#CFE3FF")
                widget.tag_raise("rectsel")
        if getattr(self, "code_text", None) is not None:
            self.code_text.tag_configure("ghost", foreground="#888888",
                                         font=(default_font(), 10, "italic"))

    def _apply_editor_settings(self):
        if not getattr(self, "gutter_text", None):
            return
        if self.editor_lines_var.get():
            self.gutter_text.pack(side="left", fill="y", before=self.code_text)
            self._update_gutter()
        else:
            self.gutter_text.pack_forget()
        if self.editor_run_var.get():
            self.run_btn.grid()
            if not self.run_output_frame.winfo_manager():
                self.run_output_frame.pack(fill="x", pady=(6, 0))
        else:
            self.run_btn.grid_remove()
            if self.run_output_frame.winfo_manager():
                self.run_output_frame.pack_forget()
        self._highlight_code()

    def _on_code_scroll(self, *args):
        self.code_text.yview(*args)
        self.gutter_text.yview(*args)
        self._schedule_highlight()

    def _on_code_yscroll(self, *args):
        self.code_scrollbar.set(*args)
        self.gutter_text.yview("moveto", args[0])
        self._schedule_highlight()

    def _on_code_editor_key(self, event=None):
        self._on_code_edited(event)
        self._update_gutter()
        self._update_current_line()
        self._update_bracket_match()
        self._schedule_highlight()
        if event is not None and event.keysym in ("Tab", "Escape"):
            return
        self._clear_ghost()
        self._maybe_ghost()

    def _on_language_changed(self):
        self._update_action_states()
        self._update_code_block_state()
        self._schedule_highlight()

    def _tokens_for(self, code, language, upto=None):
        """Return tokenized lines, materializing incrementally up to `upto`.

        For backward compat, returns the lines list when upto is None;
        returns (lines, done) when upto is given.
        """
        key = (language, code)
        cached = self._token_cache.get(key)
        if cached is None:
            lexer = engine._get_lexer(language)
            it = iter(engine.lex(code, lexer))
            cached = {"lines": [[]], "iter": it, "done": False}
            self._token_cache[key] = cached
            while len(self._token_cache) > 8:
                self._token_cache.popitem(last=False)
        else:
            self._token_cache.move_to_end(key)
        want_upto = 10**9 if upto is None else upto
        lines = cached["lines"]
        if not cached["done"] and len(lines) < want_upto:
            it = cached["iter"]
            for ttype, value in it:
                parts = value.split("\n")
                for i, part in enumerate(parts):
                    if i:
                        lines.append([])
                    if part:
                        lines[-1].append((part, ttype))
                if len(lines) >= want_upto:
                    break
            else:
                cached["done"] = True
                if lines and not lines[-1]:
                    lines.pop()
        if upto is None:
            # fully materialize for backward compat
            if not cached["done"]:
                return self._tokens_for(code, language, upto=10**9)[0]
            return lines
        return lines, cached["done"]

    def _schedule_highlight(self):
        self._schedule_editor_refresh()

    def _schedule_editor_refresh(self):
        for attr in ("_highlight_after", "_syntax_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except Exception:
                    pass
            setattr(self, attr, None)
        self._editor_after = self.after(150, self._refresh_editor)

    def _refresh_editor(self):
        self._editor_after = None
        self._highlight_code()
        self._schedule_syntax_idle()

    def _schedule_syntax_idle(self):
        # syntax check runs in idle time, not synchronously
        pending = getattr(self, "_syntax_after", None)
        if pending is not None:
            try:
                self.after_cancel(pending)
            except Exception:
                pass
        self._syntax_after = self.after_idle(self._check_syntax)

    def _hl_visible_window(self, total_lines):
        """(first_line, last_line, vis_start) for the visible region (+ margins)."""
        first_line = 1
        try:
            first_line = max(1, int(self.code_text.index("visible").split(".")[0]))
        except Exception:
            first_line = 1
        last_line = total_lines
        if last_line > 1:
            try:
                _top, bottom = self.code_text.yview()
                last_line = max(first_line, min(last_line, int(round(float(bottom) * (last_line - 1))) + 1))
                if total_lines > LARGE_DOC_LIMIT:
                    last_line = max(first_line, min(total_lines, last_line + HIGHLIGHT_MARGIN))
            except Exception:
                last_line = total_lines
        # also include margin above visible for scroll-up cases
        vis_start = first_line
        if total_lines > LARGE_DOC_LIMIT:
            vis_start = max(1, first_line - HIGHLIGHT_MARGIN)
        return first_line, last_line, vis_start

    def _hl_target_range(self, fresh, pending, vis_start, last_line, total_lines):
        """Which lines to highlight this pass: (target_start, target_end)."""
        tagged = self._hl_tagged
        vis_first_untagged = None
        for i in range(max(1, vis_start), min(last_line, len(tagged) - 1) + 1):
            if not tagged[i]:
                vis_first_untagged = i
                break
        if fresh or not pending or vis_first_untagged is not None:
            target_start = vis_start if vis_first_untagged is None else vis_first_untagged
            if fresh:
                target_start = vis_start
            target_end = last_line
        else:
            target_start = getattr(self, "_highlight_next_line", 1) or 1
            target_end = min(total_lines, max(last_line, target_start + HIGHLIGHT_MARGIN))
        return target_start, target_end

    def _hl_apply_tokens(self, lines, target_start, target_end, fresh):
        """Tag tokens on untagged lines in the target range; returns end_limit."""
        tagged = self._hl_tagged
        slice_cap = 40 if fresh else 80
        end_limit = min(len(lines), target_end, max(1, target_start) + slice_cap)
        for line_no in range(max(1, target_start), end_limit + 1):
            if line_no < len(tagged) and tagged[line_no]:
                continue
            tokens = lines[line_no - 1] if line_no - 1 < len(lines) else []
            column = 0
            for text, ttype in tokens:
                if not text:
                    continue
                tag = self._editor_token_tag(ttype)
                end = column + len(text)
                self.code_text.tag_add(tag, "%d.%d" % (line_no, column),
                                       "%d.%d" % (line_no, end))
                column = end
            if line_no < len(tagged):
                tagged[line_no] = 1
        return end_limit

    def _hl_next_untagged(self, actual_total, end_limit):
        """First untagged line after the applied range (or any gap), else None."""
        tagged = self._hl_tagged
        scan_to = min(actual_total, len(tagged) - 1)
        for i in range(end_limit + 1, scan_to + 1):
            if not tagged[i]:
                return i
        for i in range(1, scan_to + 1):
            if not tagged[i]:
                return i
        return None

    def _hl_finish(self, end_limit, vis_start, done, next_untagged):
        """Update pending/scheduling state after one highlighting pass."""
        tagged = self._hl_tagged
        all_done = next_untagged is None and done
        visible_covered = all(tagged[i] for i in range(max(1, vis_start), min(
            end_limit, len(tagged) - 1) + 1)) if end_limit >= vis_start else True
        if all_done:
            self._highlight_pending = False
            self._highlight_next_line = None
            self._highlight_after = None
        elif not visible_covered:
            # visible window not fully covered yet - continue immediately-ish
            self._highlight_pending = True
            self._highlight_next_line = next_untagged or (end_limit + 1)
            self._highlight_after = self.after(40, self._highlight_code)
        elif next_untagged is not None:
            self._highlight_pending = True
            self._highlight_next_line = next_untagged
            self._highlight_after = self.after(40, self._highlight_code)
        else:
            self._highlight_pending = False
            self._highlight_next_line = None
            self._highlight_after = None

    def _highlight_code(self):
        self._highlight_after = None
        if not getattr(self, "code_text", None):
            return
        code = self._code_without_ghost()
        if not self.editor_highlight_var.get() or not code.strip():
            self._last_highlight_key = None
            self._hl_tagged = bytearray()
            self._hl_total = 0
            for tag in self._editor_tags:
                self.code_text.tag_remove(tag, "1.0", "end")
            return
        key = (self.lang_var.get(), code)
        pending = bool(self._highlight_pending)
        total_lines = code.count("\n") + 1
        # 5.2c: if text unchanged but tags lost, re-highlight
        tags_lost = False
        if (not pending and key == getattr(self, "_last_highlight_key", None)):
            # check actual tag state
            if not any(self.code_text.tag_ranges(t) for t in self._editor_tags):
                tags_lost = True
            else:
                return
        fresh = (key != getattr(self, "_last_highlight_key", None)) or tags_lost
        if fresh:
            for tag in self._editor_tags:
                if self.code_text.tag_ranges(tag):
                    self.code_text.tag_remove(tag, "1.0", "end")
            self._hl_tagged = bytearray(total_lines + 2)
            self._hl_total = total_lines
            self._last_highlight_key = key
            self._highlight_pending = False
        else:
            # ensure tagged array matches current total
            if len(getattr(self, "_hl_tagged", bytearray())) != total_lines + 2:
                self._hl_tagged = bytearray(total_lines + 2)
            self._hl_total = total_lines

        # determine visible window and which lines to highlight this pass
        first_line, last_line, vis_start = self._hl_visible_window(total_lines)
        target_start, target_end = self._hl_target_range(
            fresh, pending, vis_start, last_line, total_lines)

        # materialize tokens up to target_end
        lines, done = self._tokens_for(code, self.lang_var.get(), upto=target_end + 1)
        actual_total = total_lines
        if done:
            actual_total = len(lines)

        # highlight untagged lines in [target_start, target_end], bounded per slice
        end_limit = self._hl_apply_tokens(lines, target_start, target_end, fresh)

        # determine if there are untagged lines remaining, then finish/schedule
        next_untagged = self._hl_next_untagged(actual_total, end_limit)
        self._hl_finish(end_limit, vis_start, done, next_untagged)

    def _on_text_modified(self, event=None):
        widget = event.widget if event is not None else self.code_text
        try:
            widget.edit_modified(False)
        except Exception:
            pass
        self._update_gutter()

    def _update_gutter(self):
        if not getattr(self, "gutter_text", None):
            return
        code = self.code_text.get("1.0", "end-1c")
        lines = code.count("\n") + 1 if code else 0
        if self._gutter_line_count == lines:
            return
        self._gutter_line_count = lines
        self.gutter_text.configure(state="normal")
        self.gutter_text.delete("1.0", "end")
        self.gutter_text.insert("1.0", "\n".join(str(i) for i in range(1, lines + 1)))
        self.gutter_text.configure(state="disabled")
        # keep scroll positions identical to the code box
        try:
            top = self.code_text.yview()[0]
            self.gutter_text.yview("moveto", top)
        except Exception:
            pass

    def _update_current_line(self):
        widget = getattr(self, "code_text", None)
        if not widget:
            return
        widget.tag_remove("currentline", "1.0", "end")
        line, column = widget.index("insert").split(".")
        widget.tag_add("currentline", "%s.0" % line, "%s.end" % line)
        selected = self._selection_length(widget)
        self.code_position_var.set("Ln %s, Col %d" % (line, int(column) + 1)
                                   + ("  (%d selected)" % selected if selected else ""))

    def _indent_size(self):
        try:
            return max(1, min(8, int(self.editor_indent_var.get())))
        except (TypeError, ValueError):
            return 4

    def _previous_nonempty_line(self, widget, line):
        number = int(line)
        while number > 1:
            number -= 1
            text = widget.get("%s.0" % number, "%s.end" % number)
            if self._mask_code_line(text).strip():
                return text, number
        return "", 0

    def _mask_code_line(self, line):
        chars = list(line)
        n = len(line)
        i = 0
        quote = None
        while i < n:
            ch = line[i]
            if quote is not None:
                if ch == "\\":
                    chars[i] = " "
                    if i + 1 < n:
                        chars[i + 1] = " "
                    i += 2
                    continue
                if len(quote) == 3 and line.startswith(quote, i):
                    for j in range(3):
                        if i + j < n:
                            chars[i + j] = " "
                    quote = None
                    i += 3
                    continue
                if ch == quote[0]:
                    for j in range(len(quote)):
                        if i + j < n:
                            chars[i + j] = " "
                    q = quote
                    quote = None
                    i += len(q)
                    continue
                chars[i] = " "
                i += 1
                continue
            window = line[i:i + 3]
            if window in ('"' + '"' * 2, "'" + "'" * 2):
                for j in range(3):
                    if i + j < n:
                        chars[i + j] = " "
                quote = window
                i += 3
                continue
            if ch in ('"', "'"):
                quote = ch * 3 if window == ch * 3 else ch
                chars[i] = " "
                i += len(quote)
                continue
            if ch == "#":
                j = i
                while j < n and line[j] != chr(10):
                    chars[j] = " "
                    j += 1
                break
            if ch == "/" and line[i:i + 2] == "//":
                j = i
                while j < n and line[j] != chr(10):
                    chars[j] = " "
                    j += 1
                break
            i += 1
        return "".join(chars)

    def _computed_indent(self, language, stripped, indent, previous_masked, size):
        previous_indent = re.match(r"^[ \t]*", previous_masked).group(0)
        if language == "python":
            if not stripped and previous_masked.rstrip().endswith(":"):
                return previous_indent + " " * size
            if stripped.endswith(":"):
                return indent + " " * size
            if (stripped.split(None, 1)[0:1]
                    and stripped.split(None, 1)[0] in {"return", "pass", "break",
                                                       "continue", "raise", "elif",
                                                       "else", "except", "finally"}
                    and len(indent) > len(previous_indent)):
                return previous_indent
            return indent
        result = indent
        if stripped.endswith("{"):
            result = indent + " " * size
        if stripped.startswith(("}", ")", "]")) and len(result) > len(previous_indent):
            result = previous_indent
        return result

    def _auto_indent(self, event=None):
        if not self.editor_autopair_var.get():
            return None
        widget = event.widget if event else self.code_text
        selection = widget.tag_ranges("sel")
        if selection:
            start, end = str(selection[0]), str(selection[1])
            line = int(start.split(".")[0])
            line_start = "%d.0" % line
            current = widget.get(line_start, start)
            indent = re.match(r"^[ \t]*", current).group(0)
            stripped = self._mask_code_line(current).rstrip()
            language = self.lang_var.get()
            size = self._indent_size()
            previous, _previous_line = self._previous_nonempty_line(widget, line)
            indent = self._computed_indent(language, stripped, indent,
                                           self._mask_code_line(previous), size)
            widget.replace(start, end, "\n" + indent)
            widget.mark_set("insert", start)
            return "break"
        index = widget.index("insert")
        line = int(index.split(".")[0])
        current = widget.get("%s.0" % line, index)
        indent = re.match(r"^[ \t]*", current).group(0)
        stripped = self._mask_code_line(current).rstrip()
        language = self.lang_var.get()
        size = self._indent_size()
        previous, _previous_line = self._previous_nonempty_line(widget, line)
        indent = self._computed_indent(language, stripped, indent,
                                       self._mask_code_line(previous), size)
        widget.insert("insert", "\n" + indent)
        return "break"

    def _smart_backspace(self, event=None):
        if getattr(self, "_rect", None):
            self._rect_delete()
            self._update_current_line()
            return "break"
        if not self.editor_autopair_var.get():
            return None
        widget = event.widget if event else self.code_text
        index = widget.index("insert")
        before = widget.get("%s-1c" % index, index)
        after = widget.get(index, "%s+1c" % index)
        pairs = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}
        if before in pairs and pairs[before] == after:
            widget.delete("%s-1c" % index, "%s+1c" % index)
            return "break"
        line = int(index.split(".")[0])
        line_start = "%d.0" % line
        prefix = widget.get(line_start, index)
        if not prefix.strip():
            line_text = widget.get(line_start, "%d.end" % line)
            current_indent = line_text[:len(line_text) - len(line_text.lstrip(" \t"))]
            previous_text, _number = self._previous_nonempty_line(widget, max(1, line - 1))
            previous_masked = self._mask_code_line(previous_text)
            previous_indent = re.match(r"^[ \t]*", previous_text).group(0) if previous_masked.strip() else ""
            remove = len(current_indent) - len(previous_indent)
            if remove > 0:
                widget.delete(line_start, "%d.%d" % (line, remove))
                return "break"
        return None

    def _paste_code(self, event=None):
        try:
            text = self.code_text.clipboard_get()
        except Exception:
            return None
        text = _normalize_newlines(text)
        if self.code_text.tag_ranges("sel"):
            self.code_text.replace("sel.first", "sel.last", text)
        else:
            self.code_text.insert("insert", text)
        self._adapt_language_to_paste()
        self._on_code_edited()
        return "break"

    def _adapt_language_to_paste(self):
        """Pasted code that is clearly another language follows the paste.

        The dropdown stays when the text still parses as Python or guesses as
        plain text, and a single line never flips it (the detector's one-liner
        rule): a stray `align-self:end` is prose until proven otherwise."""
        if (self.lang_var.get() or "").lower() not in ("python", "py", "python3"):
            return
        code = self._code_without_ghost()
        lines = [line for line in code.splitlines() if line.strip()]
        if len(lines) < 2 or engine.python_parses(code):
            return
        guessed = engine.guess_language(code)
        if guessed in ("python", "text") or guessed not in LANGUAGES:
            return
        self.lang_var.set(guessed)
        self.status.set(i18n._('Language switched to %s.') % guessed)

    def _index_to_offset(self, text, index):
        line, column = index.split(".")
        lines = text.splitlines(True)
        return sum(len(value) for value in lines[:int(line) - 1]) + int(column)

    def _update_bracket_match(self):
        widget = getattr(self, "code_text", None)
        if not widget:
            return
        widget.tag_remove("bracketmatch", "1.0", "end")
        index = widget.index("insert")
        pairs = {"(": ")", "[": "]", "{": "}"}
        closers = {")": "(", "]": "[", "}": "{"}
        previous = widget.get("%s-1c" % index, index)
        following = widget.get(index, "%s+1c" % index)
        if previous in closers:
            target = previous
            matching = closers[target]
            forward = False
            closer = widget.index("%s-1c" % index)
        elif following in pairs:
            target = following
            matching = pairs[target]
            forward = True
        else:
            return
        text = widget.get("1.0", "end-1c")
        masked = self._mask_code_line(text)
        if forward:
            opener_off = self._index_to_offset(text, index)
            depth = 0
            opener_off_final = opener_off
            i = opener_off
            while i < len(masked):
                ch = masked[i]
                if ch == target:
                    if depth == 0:
                        opener_off_final = i
                    depth += 1
                elif ch == matching:
                    if depth == 1:
                        first = self._offset_to_index(text, opener_off_final)
                        second = self._offset_to_index(text, i)
                        widget.tag_add("bracketmatch", first, "%s+1c" % first)
                        widget.tag_add("bracketmatch", second, "%s+1c" % second)
                        return
                    depth -= 1
                i += 1
        else:
            closer_off = self._index_to_offset(text, closer)
            depth = 0
            i = closer_off
            while i >= 0:
                ch = masked[i]
                if ch == target:
                    depth += 1
                elif ch == matching:
                    if depth == 1:
                        first = self._offset_to_index(text, i)
                        second = self._offset_to_index(text, closer_off)
                        widget.tag_add("bracketmatch", first, "%s+1c" % first)
                        widget.tag_add("bracketmatch", second, "%s+1c" % second)
                        return
                    depth -= 1
                i -= 1

    def _offset_to_index(self, text, offset):
        lines = text.split(chr(10))
        pos = 0
        for i, line in enumerate(lines):
            end = pos + len(line)
            if offset < end:
                return "%d.%d" % (i + 1, max(0, offset - pos))
            pos = end + 1
        return "%d.%d" % (len(lines), 0)

    def _find_in_code(self, needle, direction=1):
        widget = getattr(self, "code_text", None)
        if not widget or not needle:
            return
        start = widget.index("insert")
        if direction > 0:
            pos = widget.search(needle, start, stopindex="end")
            if not pos:
                pos = widget.search(needle, "1.0", stopindex=start)
        else:
            try:
                pos = widget.search(needle, "%s-1c" % start, backwards=True,
                                    stopindex="1.0")
            except Exception:
                pos = None
            if not pos:
                try:
                    pos = widget.search(needle, "end-1c", backwards=True,
                                        stopindex=start)
                except Exception:
                    pos = None
        if pos:
            widget.tag_remove("search", "1.0", "end")
            widget.tag_add("search", pos, "%s+%dc" % (pos, len(needle)))
            widget.mark_set("insert", pos)
            widget.see(pos)

    def _syntax_clicked(self, event=None):
        """Clicking 'Syntax: OK' does nothing; clicking an error jumps to it."""
        if not getattr(self, "_syntax_error_line", 0):
            return
        self._goto_line(self._syntax_error_line)

    def _goto_line(self, line):
        widget = getattr(self, "code_text", None)
        if not widget:
            return
        count = widget.get("1.0", "end-1c").count("\n") + 1
        try:
            line = int(line)
        except (TypeError, ValueError):
            return
        line = max(1, min(line, count))
        widget.mark_set("insert", "%d.0" % line)
        widget.see("insert")
        widget.focus_force()
        self._update_current_line()
        self._update_bracket_match()

    _PAIR_CLOSERS = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}

    def _auto_pair(self, event=None):
        if getattr(self, "_rect", None) and getattr(event, "char", ""):
            self._rect_replace(event.char)
            self._update_current_line()
            return "break"
        if not self.editor_autopair_var.get() or not getattr(event, "char", ""):
            return None
        char = event.char
        widget = event.widget if event is not None else self.code_text
        index = widget.index("insert")
        if widget.tag_ranges("sel"):
            return self._pair_selection(widget, char)
        before = widget.get("%s-1c" % index, index)
        after = widget.get(index, "%s+1c" % index)
        if after == char and char in {")", "]", "}", '"', "'"}:
            return self._move_over_closer(widget, char, index, before)
        if char in {'"', "'"}:
            return self._quote_key(widget, char, index, before)
        if char in {"(", "[", "{"}:
            widget.insert(index, char + self._PAIR_CLOSERS[char])
            widget.mark_set("insert", "insert-1c")
            return "break"
        return None

    def _pair_selection(self, widget, char):
        """Wrap the selection in the matching pair (nothing for other characters)."""
        closer = self._PAIR_CLOSERS.get(char)
        if closer is None:
            return None
        start, end = widget.tag_ranges("sel")
        selected = widget.get(start, end)
        widget.delete(start, end)
        widget.insert(start, char + selected + closer)
        widget.tag_add("sel", "%s+%dc" % (start, 1), "%s+%dc" % (start, 1 + len(selected)))
        return "break"

    def _move_over_closer(self, widget, char, index, before):
        """Typing a closer that is already next moves over it; quotes keep triple-quote rules."""
        if char in {'"', "'"}:
            before2 = widget.get("%s-2c" % index, "%s-1c" % index)
            if before == char and before2 == char:
                before3 = widget.get("%s-3c" % index, "%s-2c" % index)
                if before3 == char:                     # """|""" -> move over
                    widget.mark_set("insert", "insert+1c")
                    return "break"
                widget.insert(index, char * 3)           # ""|" -> """|"""
                widget.mark_set("insert", "insert-2c")
                return "break"
        widget.mark_set("insert", "insert+1c")
        return "break"

    def _quote_key(self, widget, char, index, before):
        """Quote typing: triple quotes, never inside a string, prefixes only for Python."""
        before2 = widget.get("%s-2c" % index, "%s-1c" % index)
        if before == char and before2 == char:           # typing the 3rd quote
            widget.insert(index, char * 4)
            widget.mark_set("insert", "%s+1c" % index)
            return "break"
        if before in {'"', "'"}:
            return "break"
        if (before.isalnum() or before == "_") and not self._quote_prefix_allowed(widget, index, before):
            return None
        if self._in_string_before(widget, index):
            return None
        widget.insert(index, char + char)
        widget.mark_set("insert", "insert-1c")
        return "break"

    def _quote_prefix_allowed(self, widget, index, before):
        """True for a Python string prefix (r, b, f, u, rb, br, fr, rf) before a quote."""
        if (self.lang_var.get() or "").lower() != "python":
            return False
        b1 = before.lower()
        if b1 not in "rbfu":
            return False
        b2 = widget.get("%s-2c" % index, "%s-1c" % index)
        if b2 == "" or not (b2.isalnum() or b2 == "_"):
            return True
        if (b2.lower() + b1) in ("rb", "br", "fr", "rf"):
            b3 = widget.get("%s-3c" % index, "%s-2c" % index)
            return b3 == "" or not (b3.isalnum() or b3 == "_")
        return False

    def _in_string_before(self, widget, index):
        """True if `index` sits inside an open string (masked scan)."""
        text = widget.get("1.0", index)
        sentinel = chr(0)
        masked = self._mask_code_line(text + sentinel)
        return len(masked) > 0 and masked[-1] != sentinel

    def _comment_prefix(self):
        """Comment prefix for the current language (# Python, // C/C++/Java/JS/TS/Go/Rust/PHP)."""
        lang = (self.lang_var.get() or "").lower()
        if lang in ("c", "cpp", "c++", "java", "javascript", "typescript",
                    "go", "rust", "php", "csharp", "c#", "scala", "kotlin",
                    "swift", "dart"):
            return "//"
        return "#"

    def _toggle_comment(self, event=None):
        widget = self.code_text
        prefix = self._comment_prefix()
        selection = widget.tag_ranges("sel")
        saved_selection = None
        if selection:
            start, end = selection
            saved_selection = (str(start), str(end))
            first = int(str(start).split(".")[0])
            last = int(str(end).split(".")[0])
            if str(end).endswith(".0") and last > first:
                last -= 1
        else:
            first = last = int(widget.index("insert").split(".")[0])
        marker = prefix + " "
        original_lines = []
        for line in range(first, last + 1):
            original_lines.append(widget.get("%d.0" % line, "%d.end" % line))
        # Comment all selected lines unless every non-blank line is already
        # commented; then uncomment all. Blank lines are skipped.
        non_blank = [t for t in original_lines if t.strip()]
        all_commented = bool(non_blank) and all(
            t.lstrip(" \t").startswith(prefix) for t in non_blank)
        new_lines = []
        for text in original_lines:
            if not text.strip():
                new_lines.append(text)  # skip blank lines
                continue
            leading = len(text) - len(text.lstrip(" "))
            body = text[leading:]
            if all_commented:
                if body.startswith(marker):
                    new_text = text[:leading] + body[len(marker):]
                elif body.startswith(prefix):
                    new_text = text[:leading] + body[len(prefix):].lstrip(" ")
                else:
                    new_text = text
                new_lines.append(new_text)
            else:
                new_lines.append(text[:leading] + marker + text[leading:])
        # one undo step for the whole toggle
        widget.edit_separator()
        widget.replace("%d.0" % first, "%d.end" % last, chr(10).join(new_lines))
        widget.edit_separator()
        if saved_selection is not None:
            widget.tag_remove("sel", "1.0", "end")
            widget.tag_add("sel", saved_selection[0], saved_selection[1])
        return "break"

    def _find_in_code_prompt(self, event=None):
        # Ctrl+F in the code box opens the unified Search & go-to popup.
        return self.open_search_popup(event)

    def _goto_line_prompt(self, event=None):
        number = simpledialog.askinteger("Go to line", "Line number:",
                                         parent=self.code_text)
        if number is not None:
            self._goto_line(number)
        return "break"

    def run_code(self):
        if self.lang_var.get() == "text":
            messagebox.showwarning(i18n._('Run code'),
                                   i18n._('Plain text cannot be run.'))
            return
        if not getattr(self, "editor_run_var", tk.BooleanVar(value=True)).get():
            messagebox.showwarning(i18n._('Run code'),
                                   i18n._('Enable Run code in Editor settings first.'))
            return
        if not getattr(self, "_run_warned", False):
            if not messagebox.askokcancel(
                    i18n._('Run code'),
                    i18n._('This runs the code with your full user privileges. Continue?')):
                return
            self._run_warned = True
        try:
            code = self._code()
        except ValueError:
            code = ""
        if not code.strip():
            self.run_output_text.configure(state="normal")
            self.run_output_text.delete("1.0", "end")
            self.run_output_text.insert("1.0", "No code to run.")
            self.run_output_text.configure(state="disabled")
            self.status.set(i18n._('No code to run'))
            return
        self.run_btn.configure(state="disabled")
        self.status.set(i18n._('Running code...'))
        self.run_output_text.configure(state="normal")
        self.run_output_text.delete("1.0", "end")
        self.run_output_text.insert("1.0", "Running...")
        self.run_output_text.configure(state="disabled")
        self._run_result = None
        self._run_poll_after = self.after(50, self._poll_run_code)

        sandbox = (
            getattr(self, "run_sandbox_var", tk.BooleanVar(value=True)).get()
            and shutil.which("bwrap") is not None
        )

        def worker():
            try:
                with tempfile.TemporaryDirectory(prefix="meikadocs-run-") as wd:
                    result = subprocess.run(
                        _run_command(wd, code, sandbox), cwd=wd,
                        capture_output=True, text=True, timeout=10)
                output = "exit %d\n" % result.returncode
                if result.stdout:
                    output += result.stdout
                if result.stderr:
                    output += result.stderr
            except subprocess.TimeoutExpired:
                output = "Timed out after 10 seconds."
            except Exception as exc:
                output = "Error: %s" % exc
            self._run_result = output

        threading.Thread(target=worker, daemon=True).start()

    def _poll_run_code(self):
        self._run_poll_after = None
        if self._run_result is None:
            self._run_poll_after = self.after(50, self._poll_run_code)
            return
        self._finish_run(self._run_result)
        self._run_result = None

    def _finish_run(self, output):
        self.run_output_text.configure(state="normal")
        self.run_output_text.delete("1.0", "end")
        self.run_output_text.insert("1.0", output)
        self.run_output_text.configure(state="disabled")
        self.status.set(i18n._('Run finished'))
        if getattr(self, "editor_run_var", None) and self.editor_run_var.get():
            self.run_btn.configure(state="normal")
        self._apply_editor_settings()
        self._update_action_states()

    def _code_without_ghost(self):
        text = self.code_text.get("1.0", "end-1c")
        widget = self.code_text
        if ("ghost_start" in widget.mark_names()
                and "ghost_end" in widget.mark_names()):
            start = self._index_to_offset(text, widget.index("ghost_start"))
            end = self._index_to_offset(text, widget.index("ghost_end"))
            text = text[:start] + text[end:]
        return text

    def _clear_ghost(self):
        widget = self.code_text
        if ("ghost_start" in widget.mark_names()
                and "ghost_end" in widget.mark_names()):
            widget.delete("ghost_start", "ghost_end")
            widget.mark_unset("ghost_start")
            widget.mark_unset("ghost_end")
        self.ghost_word = ""

    def _maybe_ghost(self):
        if not self.editor_ghost_var.get() or not getattr(self, "code_text", None):
            return
        if self.lang_var.get() == "text":
            return
        line = self.code_text.get("insert linestart", "insert")
        match = re.search(r"(?<![A-Za-z_0-9])[A-Za-z_][A-Za-z_0-9]*$", line)
        if not match or len(match.group(0)) < 2:
            return
        following = self.code_text.get("insert", "insert+1c")
        if following and (following.isalnum() or following == "_"):
            return
        prefix = match.group(0)
        words = KEYWORDS.get(self.lang_var.get())
        if not words:
            return  # no keyword list for this language: never suggest another one's
        suggestion = next((word for word in words
                           if word.lower().startswith(prefix.lower())
                           and len(word) > len(prefix)), None)
        if suggestion is None:
            return
        widget = self.code_text
        widget.mark_set("ghost_start", "insert")
        widget.mark_gravity("ghost_start", "left")
        widget.insert("insert", suggestion[len(prefix):], "ghost")
        widget.mark_gravity("ghost_start", "right")
        widget.mark_set("ghost_end", "insert")
        widget.mark_gravity("ghost_end", "left")
        widget.mark_set("insert", "ghost_start")
        self.ghost_word = suggestion

    def _dismiss_ghost(self, event=None):
        if getattr(self, "ghost_word", ""):
            self._clear_ghost()
            return "break"
        return None

    def _unindent_selection(self, event=None):
        widget = self.code_text
        size = self._indent_size()
        selection = widget.tag_ranges("sel")
        if selection:
            start, end = selection
            first = int(str(start).split(".")[0])
            last = int(str(end).split(".")[0])
            if str(end).endswith(".0") and last > first:
                last -= 1
        else:
            first = last = int(widget.index("insert").split(".")[0])
        for line in range(first, last + 1):
            text = widget.get("%d.0" % line, "%d.end" % line)
            remove = min(size, len(text) - len(text.lstrip(" ")))
            if remove:
                widget.delete("%d.0" % line, "%d.%d" % (line, remove))
        return "break"

    def _accept_ghost(self, event=None):
        if not getattr(self, "ghost_word", ""):
            size = self._indent_size()
            widget = self.code_text
            if widget.tag_ranges("sel"):
                start, end = widget.tag_ranges("sel")
                first = int(str(start).split(".")[0])
                last = int(str(end).split(".")[0])
                end_str = str(end)
                if end_str.endswith(".0") and last > first:
                    last -= 1
                for line in range(last, first - 1, -1):
                    widget.insert("%d.0" % line, " " * size)
            else:
                widget.insert("insert", " " * size)
            return "break"
        widget = self.code_text
        prefix = widget.get("insert linestart", "insert")
        match = re.search(r"[A-Za-z_][A-Za-z_0-9]*$", prefix)
        prefix = match.group(0) if match else ""
        word = self.ghost_word
        self._clear_ghost()
        if prefix:
            widget.delete("insert-%dc" % len(prefix), "insert")
        widget.insert("insert", word)
        self._on_code_edited()
        self._update_gutter()
        self._schedule_highlight()
        return "break"

    def show_editor_settings(self):
        top = tk.Toplevel(self)
        self._bind_escape(top)
        top.title(i18n._('Editor settings'))
        top.transient(self)
        frame = ttk.LabelFrame(top, text=i18n._(' Editor '), padding=10)
        frame.pack(fill="x", padx=10, pady=10)
        for row, (label, var) in enumerate((
                (i18n._("Live syntax highlighting"), self.editor_highlight_var),
                (i18n._("Line numbers + current line"), self.editor_lines_var),
                (i18n._("Auto-indent and pairing"), self.editor_autopair_var),
                (i18n._("Inline ghost suggestions (Tab to accept)"), self.editor_ghost_var),
                (i18n._("Highlight code blocks in preview"), self.preview_highlight_var),
                (i18n._("Enable Run code"), self.editor_run_var),
        )):
            ttk.Checkbutton(frame, text=label, variable=var,
                            command=self._apply_editor_settings
                            ).grid(row=row, column=0, sticky="w")
        ttk.Checkbutton(frame, text=i18n._("Sandbox (no network, read-only files)"),
                        variable=self.run_sandbox_var
                        ).grid(row=5, column=1, sticky="w")
        ttk.Label(frame, text=i18n._('Indent size:')).grid(row=6, column=0, sticky="w", pady=(8, 0))
        ttk.Spinbox(frame, from_=2, to=8, width=4,
                    textvariable=self.editor_indent_var
                    ).grid(row=6, column=1, sticky="w", pady=(8, 0))
        ttk.Label(frame, text=i18n._('Context lines:')).grid(row=7, column=0, sticky="w", pady=(8, 0))
        ttk.Spinbox(frame, from_=0, to=4, width=4,
                    textvariable=self.context_lines_var,
                    command=lambda: (self._refresh_context_width(), self._rebuild_preview_preserving_top())
                    ).grid(row=7, column=1, sticky="w", pady=(8, 0))
        ttk.Label(frame, text=i18n._('Code block label:')).grid(row=8, column=0, sticky="w", pady=(8, 0))
        colour = ttk.Frame(frame)
        colour.grid(row=8, column=1, sticky="w", pady=(8, 0))
        self.code_label_button = tk.Button(colour, text=i18n._('Colour…'),
                                           command=self._pick_code_label_color)
        self.code_label_button.pack(side="left")
        ttk.Checkbutton(colour, text=i18n._('Auto (theme)'), variable=self.code_label_auto_var,
                        command=self._on_code_label_color).pack(side="left", padx=(6, 0))
        self._update_code_label_button()
        ttk.Checkbutton(frame, text=i18n._('Batch block headers'), variable=self.batch_headers_var,
                        command=self._on_batch_setting).grid(
            row=9, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Checkbutton(frame, text=i18n._('Enable batch code-block editing'), variable=self.batch_insert_var,
                        command=self._on_batch_setting).grid(
            row=10, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(frame, text=i18n._('Bold code blocks'), variable=self.bold_code_var,
                        command=self._apply_bold_settings).grid(row=11, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(frame, text=i18n._('Bold folded-block label'), variable=self.bold_fold_label_var,
                        command=self._apply_bold_settings).grid(row=12, column=0, columnspan=2, sticky="w")
        ttk.Label(frame, text=i18n._('UI language:')).grid(row=13, column=0, sticky="w", pady=(8, 0))
        language_box = ttk.Combobox(frame, textvariable=self.ui_language_name_var,
                                    values=list(i18n.LANGUAGES), state="readonly", width=18)
        language_box.grid(row=13, column=1, sticky="w", pady=(8, 0))
        language_box.bind("<<ComboboxSelected>>", lambda _e: self._on_ui_language())
        ttk.Label(frame, text=i18n._("Preview font:")).grid(row=14, column=0, sticky="w", pady=(8, 0))
        font_box = ttk.Combobox(frame, textvariable=self.preview_font_name_var,
                                values=self._preview_font_labels(), state="readonly", width=18)
        font_box.grid(row=14, column=1, sticky="w", pady=(8, 0))
        font_box.bind("<<ComboboxSelected>>", self._on_preview_font_selected)
        for offset, (action, label) in enumerate((
                ("edit_mode", i18n._("Edit mode key:")),
                ("page_number", i18n._("Page number key:")),
                ("fold", i18n._("Fold code key:")),
                ("block_language", i18n._("Block language key:")))):
            row = 15 + offset
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=(8, 0))
            chord_var = tk.StringVar(value=_chord_display(self._keybinds.get(action, "")))
            chord_entry = ttk.Entry(frame, textvariable=chord_var, state="readonly", width=18)
            chord_entry.grid(row=row, column=1, sticky="w", pady=(8, 0))

            def _arm(entry=chord_entry, var=chord_var, act=action):
                def on_key(event):
                    entry.unbind("<KeyPress>", funcid)
                    sequence = _chord_sequence(event.state, event.keysym)
                    if sequence and self._set_keybind(act, sequence):
                        var.set(_chord_display(sequence))
                    else:
                        var.set(_chord_display(self._keybinds.get(act, "")))
                    return "break"

                funcid = entry.bind("<KeyPress>", on_key)

            chord_entry.bind("<FocusIn>", lambda _e, f=_arm: f())
        ttk.Button(top, text=i18n._('Close'), command=top.destroy).pack(pady=8)

    def _on_code_edited(self, event=None):
        if self.code_source.get().startswith("Source: none"):
            self.code_source.set("Source: pasted here")
        self._schedule_syntax_check()
        self._schedule_highlight()
        self._update_action_states()

    def _schedule_syntax_check(self):
        self._schedule_syntax_idle()

    def _check_syntax(self):
        self._syntax_after = None
        self._update_current_line()
        code = self._code_without_ghost()
        self._syntax_error_line = 0
        if not code.strip():
            self.syntax_var.set("Syntax: empty")
            self.syntax_label.configure(foreground="#666666")
            return
        if self.lang_var.get() == "text":
            self.syntax_var.set(i18n._("Plain text"))
            self.syntax_label.configure(foreground="#666666")
            return
        if self.lang_var.get() != "python":
            self.syntax_var.set("Syntax: " + self.lang_var.get() + " (not checked)")
            self.syntax_label.configure(foreground="#666666")
            return
        try:
            ast.parse(code)
        except SyntaxError as exc:
            self._syntax_error_line = exc.lineno or 0
            self.syntax_var.set("Syntax: error (line %s)" % exc.lineno)
            self.syntax_label.configure(foreground="#c00000")
        else:
            self.syntax_var.set("Syntax: OK")
            self.syntax_label.configure(foreground="#008000")

    def _code(self):
        code = self._code_without_ghost()
        if not code.strip():
            raise ValueError("Paste Python code in the box or load a .py file first.")
        return code


def _run_command(workdir, code, sandbox):
    """Command for running a user snippet. With sandbox, bwrap gives it no
    network, a read-only filesystem and only the temp workdir writable."""
    if not sandbox:
        return [sys.executable, "-c", code]
    return [
        "bwrap", "--unshare-all", "--die-with-parent",
        "--proc", "/proc", "--dev", "/dev",
        "--ro-bind", "/", "/",
        "--bind", workdir, workdir, "--chdir", workdir,
        "--setenv", "HOME", workdir,
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
        sys.executable, "-c", code,
    ]
