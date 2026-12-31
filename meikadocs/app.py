#!/usr/bin/env python3
"""Graphical front-end for insert_highlighted_code.py.

Usage:
  python3 insert_code_gui.py

Requires: pip install lxml pygments tkinterdnd2
(tkinter is built into Python; tkinterdnd2 enables file drag & drop)
"""
import ast
import collections
import datetime
import os
import platform
import re
import sys
import time
import tkinter as tk

from tkinter import (colorchooser, messagebox, ttk,
                     font as tkfont)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pygments.token import Token  # noqa: E402
from meikadocs.engine import document as engine  # noqa: E402
from meikadocs.settings import (  # noqa: E402
    LAYOUT_VERSION, MARKDOWN_EXTS, VERSION, config_path, default_font, erase_settings,
    is_markdown_path, load_settings, reset_settings, write_settings)
from meikadocs.settings import resource_path as _resource_path  # noqa: E402
from meikadocs.dialogs import (  # noqa: E402
    FORMAT_TO_LABEL, NUMBERING_LABELS, NUMBERING_MAP, BackupDialog, PagePreviewWindow,
    PdfBlockDialog, ReplaceDialog, StructuredDialog, TableCellDialog)
from meikadocs.text_utils import KEYBIND_DEFAULTS, _validate_keybind, _where  # noqa: E402
from meikadocs.widgets import Tooltip  # noqa: E402
from meikadocs.pdf_view import PdfViewMixin, _remove_noise_occurrences  # noqa: E402
from meikadocs.preview import PreviewMixin  # noqa: E402
from meikadocs.languages import LANGUAGES  # noqa: E402
from meikadocs import i18n  # noqa: E402
from meikadocs.sessions import SessionStore, sessions_root  # noqa: E402
from meikadocs.language_colors import DEFAULT_LANGUAGE_COLOR, LANGUAGE_COLORS, ensure_contrast  # noqa: E402
from meikadocs.editor import EditorMixin  # noqa: E402

# compatibility facade: tests and launchers import these from insert_code_gui
__all__ = ["VERSION", "MARKDOWN_EXTS", "config_path", "load_settings", "write_settings",
           "erase_settings", "reset_settings", "default_font", "is_markdown_path",
           "_resource_path", "Tooltip", "_where", "_remove_noise_occurrences", "NUMBERING_LABELS", "NUMBERING_MAP",
           "FORMAT_TO_LABEL", "StructuredDialog", "PdfBlockDialog",
           "BackupDialog", "ReplaceDialog", "TableCellDialog", "PagePreviewWindow", "App",
           "main", "LANGUAGES", "LAYOUT_VERSION", "messagebox", "_enable_windows_dpi_awareness"]

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_AVAILABLE = True
except ImportError:  # drag & drop simply stays disabled
    DND_AVAILABLE = False


# IDLE-like editor colours, applied through Pygments token types.


# monospace families, including CJK-capable ones for Chinese/Japanese/Korean text
FONT_CHOICES = ["Consolas", "Courier New", "DejaVu Sans Mono", "Liberation Mono", "Menlo",
                "Noto Sans Mono CJK SC", "Noto Sans Mono CJK TC", "Sarasa Mono SC",
                "WenQuanYi Micro Hei Mono", "Microsoft YaHei UI", "MS Gothic",
                "Times New Roman", "Monospace"]

PREVIEW_LIGHT_COLORS = {
    "bg": "#FFFFFF", "fg": "#000000", "insert": "#000000",
    "gutter": "#888888", "image": "#8A5000", "blank": "#AAAAAA",
    "match_bg": "#FFF2A8", "current_bg": "#DDEBF7", "multi_bg": "#D5F5D5",
    "code": "#1A5FB4", "lang": "#888888",
    "sel_bg": "#8AB8E6", "sel_fg": "#000000", "sel_inactive": "#C9DDF2",
    "focus_border": "#D0D0D0", "focus_ring": "#1A5FB4", "code_band": "#F7F7F7",
    "badge": "#777777",
    "headings": ["#1a5fb4", "#c01c28", "#26a269", "#813d9c", "#9a6700", "#3584e4"],
}
PREVIEW_DARK_COLORS = {
    "bg": "#1E1E1E", "fg": "#D4D4D4", "insert": "#FFFFFF",
    "gutter": "#7A7A7A", "image": "#D19A66", "blank": "#8A8A8A",
    "match_bg": "#5A4A00", "current_bg": "#264F78", "multi_bg": "#2D4A2D",
    "code": "#9CDCFE", "lang": "#8A8A8A",
    "sel_bg": "#3A6EA5", "sel_fg": "#FFFFFF", "sel_inactive": "#2A2A2A",
    "focus_border": "#3A3A3A", "focus_ring": "#6CB6FF", "code_band": "#252526",
    "badge": "#9A9A9A",
    "headings": ["#6CB6FF", "#FF8A8A", "#7EE787", "#D2A8FF", "#E3B341", "#79C0FF"],
}


def _enable_windows_dpi_awareness():
    """Windows: render at the monitor's real DPI instead of a scaled bitmap (no-op elsewhere)."""
    if platform.system() != "Windows":
        return False
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)   # per-monitor aware
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
        return True
    except Exception:
        return False


class App(EditorMixin, PreviewMixin, PdfViewMixin, TkinterDnD.Tk if DND_AVAILABLE else tk.Tk):
    def __init__(self):
        _enable_windows_dpi_awareness()          # must run before Tk starts
        super().__init__()
        self.title(i18n._('MeikaDocs'))
        try:
            self._icon_image = tk.PhotoImage(file=_resource_path("icon.png"))
            self.iconphoto(True, self._icon_image)
        except Exception:
            self._icon_image = None  # logo is decorative; never block startup
        self.geometry("1120x680")
        self.minsize(900, 560)

        self.rows = []           # (body_index, text, is_image) for every element
        self.display_rows = []   # body indexes actually shown in the preview
        self.selected = None
        self.multi_selection = set()  # Ctrl+click paragraph indexes
        self.search_hits = []
        self.hit_pos = -1
        self.last_output = None   # path written by the most recent insert/edit
        self._loaded_doc_path = ""  # document currently loaded in the GUI
        self.code_block_target = None  # (start, count) of a block being edited
        self.code_batch = []           # several blocks loaded for a batch insert
        self.ghost_word = ""
        self._run_result = None
        self._run_poll_after = None
        self._token_cache = collections.OrderedDict()
        self._gutter_line_count = None
        self._editor_after = None
        self._highlight_pending = False
        self._highlight_next_line = 1
        self.para_info = {}           # index -> style/numId info for preview badges
        self.code_flags = set()       # indexes of inserted code-block paragraphs
        self.folded_rows = {}         # display line -> first index of folded block
        self.expanded_blocks = set()  # blocks forced open while folding is on
        self.history = []             # snapshots for Undo
        self.redo_stack = []          # snapshots for Redo
        self.log_history = []         # timestamped status messages
        self.tooltips = {}            # widget -> help text
        self._document_views = {}     # path -> {scroll, selected, expanded}
        self._work_path = None
        self._work_dir = None
        self._doc_original = None
        self._saved_hash = None
        self._md_work_path = None
        self._md_work_dir = None
        self._md_original_path = None
        self._md_saved_hash = None
        self._session_store = SessionStore()
        self._work_sessions = {}      # working-copy folder (str) -> sessions.Session
        self._keybinds = dict(KEYBIND_DEFAULTS)
        self._bound_keybinds = {}
        self._tooltip_objs = []       # Tooltip instances (for retranslation)
        self._settings_ready = False
        self._syntax_after = None

        # Dock the button bar first so it can never be clipped.
        i18n.set_language(load_settings().get("ui_language", "en"))
        self._build_bottom()
        self._build_main()

        # Restore preferences (theme first, then any custom background).
        saved = load_settings()
        self.batch_headers_var = tk.BooleanVar(value=bool(saved.get("batch_headers", True)))
        self.batch_insert_var = tk.BooleanVar(value=bool(saved.get("batch_insert", False)))
        self.ui_language_name_var = tk.StringVar(
            value=i18n.language_name(saved.get("ui_language", "en")))
        self.bold_code_var = tk.BooleanVar(value=bool(saved.get("bold_code", False)))
        self.bold_fold_label_var = tk.BooleanVar(value=bool(saved.get("bold_fold_label", True)))
        _saved_font_mode = saved.get("preview_font_mode", "follow")
        self.preview_font_var = tk.StringVar(
            value=_saved_font_mode if _saved_font_mode in ("follow", "ui") else "follow")
        self.preview_font_name_var = tk.StringVar(
            value=self._preview_font_labels()[0 if self.preview_font_var.get() == "follow" else 1])
        self.preview_font_var.trace_add("write", lambda *_: self._sync_preview_font_display())
        self.code_label_color_var = tk.StringVar(value=saved.get("code_label_color", "auto"))
        self.code_label_auto_var = tk.BooleanVar(
            value=str(saved.get("code_label_color", "auto")).lower() == "auto")
        self.theme_var.set(saved.get("theme", "Editor (Geany-like)"))
        self._on_theme()
        self.font_var.set(saved.get("font", default_font()))
        self.lang_var.set(saved.get("language", "python"))
        self.place_var.set(saved.get("placement", "after"))
        self.size_var.set(str(saved.get("size", 10)))
        if saved.get("background"):
            self.bg_var.set(saved["background"])
        self.mode_var.set(saved.get("mode", "backup"))
        self.backup_var.set(bool(saved.get("backup", True)))
        self.skip_var.set(bool(saved.get("hide_blanks", False)))
        self.show_page_numbers_var.set(bool(saved.get("show_page_numbers", False)))
        self.fold_var.set(bool(saved.get("fold", False)))
        self.editor_highlight_var = tk.BooleanVar(
            value=bool(saved.get("editor_highlight", True)))
        self.editor_lines_var = tk.BooleanVar(
            value=bool(saved.get("editor_lines", True)))
        self.editor_autopair_var = tk.BooleanVar(
            value=bool(saved.get("editor_autopair", True)))
        self.editor_indent_var = tk.IntVar(value=int(saved.get("editor_indent", 4)))
        self.editor_run_var = tk.BooleanVar(value=bool(saved.get("editor_run", True)))
        self.run_sandbox_var = tk.BooleanVar(value=bool(saved.get("run_sandbox", True)))
        self.editor_ghost_var = tk.BooleanVar(
            value=bool(saved.get("editor_ghost", saved.get("editor_autocomplete", False))))
        self.preview_highlight_var = tk.BooleanVar(
            value=bool(saved.get("preview_highlight", True)))
        try:
            self.context_lines_var = tk.IntVar(value=int(saved.get("context_lines", 2)))
        except (TypeError, ValueError):
            self.context_lines_var = tk.IntVar(value=2)
        self._configure_editor_tags()
        self._apply_editor_settings()
        self.rebuild_preview()
        try:
            self.preview_zoom_var.set(int(saved.get("preview_zoom", 9)))
        except (TypeError, ValueError):
            self.preview_zoom_var.set(9)
        self._apply_preview_zoom()
        self.recent_documents = [p for p in saved.get("recent_documents", [])
                                 if isinstance(p, str)]
        saved_views = saved.get("document_views")
        self._document_views = saved_views if isinstance(saved_views, dict) else {}
        saved_binds = saved.get("keybinds")
        if isinstance(saved_binds, dict):
            for action, sequence in saved_binds.items():
                if action in self._keybinds and (not sequence or _validate_keybind(sequence)):
                    self._keybinds[action] = sequence
        self._rebuild_recent_menu()
        self._last_doc_dir = saved.get("last_doc_dir") or None
        self._last_code_dir = saved.get("last_code_dir") or None
        self._restore_view(saved)
        self.after_idle(self._apply_default_pane_split)

        # Persist changes made after startup.
        for var in (self.theme_var, self.font_var, self.lang_var, self.place_var,
                    self.size_var, self.bg_var, self.mode_var, self.backup_var,
                    self.out_var, self.fold_var, self.skip_var,
                    self.preview_zoom_var, self.show_page_numbers_var, self.editor_highlight_var,
                    self.editor_lines_var, self.editor_autopair_var,
                    self.editor_ghost_var, self.preview_highlight_var,
                    self.context_lines_var, self.editor_indent_var,
                    self.editor_run_var, self.run_sandbox_var, self.batch_headers_var,
                    self.batch_insert_var, self.bold_code_var,
                    self.bold_fold_label_var, self.preview_font_var, self.code_label_color_var,
                    self.ui_language_name_var):
            var.trace_add("write", lambda *_: self.save_settings())
        self.status.trace_add("write", lambda *_: self._on_status_changed())
        self._update_code_block_state()
        self._on_status_changed()
        self._settings_ready = True

        if DND_AVAILABLE:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self.on_drop)
        for sequence, command in (
                ("<Control-s>", lambda e: self.save()),
                ("<Control-Shift-S>", lambda e: self.save_as()),
                ("<Control-r>", lambda e: self.reload_document()),
                ("<Control-f>", lambda e: self._focus_search()),
                ("<Control-Shift-F>", lambda e: self.open_search_popup()),
                ("<Control-z>", lambda e: self._maybe_document_undo()),
                ("<Control-y>", lambda e: self._maybe_document_redo()),
                ("<Control-Shift-Z>", lambda e: self._maybe_document_redo())):
            self.bind(sequence, command)
        self._apply_keybinds()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._schedule_syntax_check()
        self._update_action_states()
        self._offer_session_recovery()

    def _offer_session_recovery(self):
        """Offer unsaved working copies left behind by a crashed instance."""
        try:
            stale = self._session_store.scan_stale()
        except Exception:
            return
        for session in stale:
            manifest = session.manifest
            name = os.path.basename(manifest.get("original") or session.work_path.name)
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(manifest.get("created_at") or 0))
            if messagebox.askyesno(
                    i18n._("Recover"),
                    i18n._("Recover unsaved changes to %s (from %s)?") % (name, when)):
                self._adopt_session(session)
            else:
                session.discard()

    def _adopt_session(self, session):
        """Reopen a recovered session as the current document (unsaved edits intact)."""
        manifest = session.manifest
        original = manifest.get("original") or ""
        folder = str(session.folder)
        self._work_sessions[folder] = session
        if manifest.get("kind") == "md":
            self._md_work_path = str(session.work_path)
            self._md_work_dir = folder
            self._md_original_path = original
            self._md_saved_hash = manifest.get("saved_hash")
            self._reload_md_source()
        else:
            self._work_path = str(session.work_path)
            self._work_dir = folder
            self._doc_original = original
            self._saved_hash = manifest.get("saved_hash")
            self.doc_var.set(original)
            self.refresh()
        self.status.set(i18n._("Recovered unsaved changes to %s") % os.path.basename(original))
        self.update()

    def _focus_in_text_input(self):
        """True only when focus is inside an EDITABLE text-entry widget.

        Read-only text (preview/log/run-output, state != normal) does not block
        document undo/redo. Editable: Text with state normal, Entry, Combobox, Spinbox.
        """
        widget = self.focus_get()
        if widget is None:
            return False
        try:
            cls = widget.winfo_class()
        except Exception:
            return False
        if cls in ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox", "TkSpinbox"):
            return True
        if cls == "Text":
            if widget is getattr(self, "preview", None) \
                    and getattr(self, "preview_edit_var", None) is not None \
                    and self.preview_edit_var.get():
                return True  # draft undo belongs to the widget, not the document
            if getattr(widget, "_readonly", False):
                return False
            try:
                return str(widget.cget("state")) == "normal"
            except Exception:
                return True
        return False

    def _maybe_document_undo(self):
        """Document undo fires only when no text input has focus."""
        if self._focus_in_text_input():
            return
        self.undo()

    def _maybe_document_redo(self):
        """Document redo fires only when no text input has focus."""
        if self._focus_in_text_input():
            return
        self.redo()

    def _restore_view(self, saved):
        geometry = saved.get("geometry")
        match = re.match(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$", geometry or "")
        if match:
            width, height = int(match.group(1)), int(match.group(2))
            if (900 <= width <= self.winfo_screenwidth()
                    and 560 <= height <= self.winfo_screenheight()):
                self.geometry(geometry)
        self._sash_restored = False
        sash = saved.get("sash") if saved.get("layout_version", 1) >= LAYOUT_VERSION else None
        panes = getattr(self, "panes", None)
        if panes is not None and isinstance(sash, list):
            try:
                for i, value in enumerate(sash[:max(0, len(panes.panes()) - 1)]):
                    panes.sashpos(i, int(value))
                self._sash_restored = True
            except Exception:
                pass

    def _apply_default_pane_split(self):
        if getattr(self, "_sash_restored", False):
            return
        sashpos = getattr(self.panes, "sashpos", None)
        if sashpos is None:
            return
        width = self.panes.winfo_width()
        if width > 100:
            sashpos(0, int(width * 0.38))

    def _tip(self, widget, text):
        self.tooltips[widget] = text
        self._tooltip_objs.append(Tooltip(widget, text))
        return widget

    def _on_status_changed(self):
        message = self.status.get().strip()
        if not message:
            return
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_history.append("%s  %s" % (stamp, message))
        if hasattr(self, "status_text"):
            self.status_text.configure(state="normal")
            self.status_text.delete("1.0", "end")
            self.status_text.insert("1.0", message)
            self.status_text.configure(state="disabled")
        self._update_action_states()

    def show_log(self):
        top = tk.Toplevel(self)
        self._bind_escape(top)
        top.title(i18n._('Session log'))
        top.geometry("700x360")
        top.transient(self)
        frame = ttk.Frame(top, padding=10)
        frame.pack(fill="both", expand=True)
        top.log_text = tk.Text(frame, wrap="word", font=("TkDefaultFont", 9))
        sb = ttk.Scrollbar(frame, orient="vertical", command=top.log_text.yview)
        top.log_text.configure(yscrollcommand=sb.set)
        top.log_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        top.log_text.insert("1.0", "\n".join(self.log_history))
        top.log_text.configure(state="disabled")

        bar = ttk.Frame(top, padding=10)
        bar.pack(fill="x")

        def clear():
            self.log_history.clear()
            self.status.set(i18n._('Log cleared'))
            top.log_text.configure(state="normal")
            top.log_text.delete("1.0", "end")
            top.log_text.insert("1.0", "\n".join(self.log_history))
            top.log_text.configure(state="disabled")

        def copy():
            self.clipboard_clear()
            self.clipboard_append("\n".join(self.log_history))

        top.clear_log = clear
        top.copy_log = copy
        ttk.Button(bar, text=i18n._('Clear'), command=clear).pack(side="left")
        ttk.Button(bar, text=i18n._('Copy'), command=copy).pack(side="left", padx=8)
        ttk.Button(bar, text=i18n._('Close'), command=top.destroy).pack(side="left")

    def change_preview_zoom(self, delta):
        value = max(7, min(14, self.preview_zoom_var.get() + delta))
        self.preview_zoom_var.set(value)
        self._apply_preview_zoom()

    def _apply_preview_zoom(self):
        if not hasattr(self, "preview"):
            return
        size = max(7, min(14, self.preview_zoom_var.get()))
        self.preview.configure(font=("TkDefaultFont", size))
        self.preview.tag_configure("gutter", foreground="#888888",
                                   font=("TkDefaultFont", size))
        self.preview.tag_configure("image", foreground="#8a5000",
                                   font=("TkDefaultFont", size, "bold"))
        self.preview.tag_configure("blank", foreground="#aaaaaa",
                                   font=("TkDefaultFont", size, "italic"))
        self.preview.tag_configure("code", foreground="#1a5fb4",
                                   font=("TkDefaultFont", size, "bold"))
        for tag in ("match", "current", "multi"):
            self.preview.tag_configure(tag, font=("TkDefaultFont", size))
        for tag in self.preview.tag_names():
            if tag.startswith("h_"):
                self.preview.tag_configure(tag, font=("TkDefaultFont", size, "bold"))
        self._restyle_folded_label_tags()
        self._refresh_paragraph_font_tags()
        if getattr(self, "preview_edit_text", None) is not None:
            self.preview_edit_text.configure(font=("TkDefaultFont", size))
            self.preview_gutter.configure(font=("TkDefaultFont", size))
        bold_code = bool(getattr(self, "bold_code_var", None) and self.bold_code_var.get())
        self.preview.tag_configure("codeband", font=("TkDefaultFont", size,
                                                     "bold" if bold_code else "normal"))

    RECENT_LIMIT = 5

    def _remember_recent(self, path):
        path = os.path.abspath(path)
        recent = [p for p in getattr(self, "recent_documents", []) if p != path]
        recent.insert(0, path)
        self.recent_documents = recent[:self.RECENT_LIMIT]
        self.save_settings()
        self._rebuild_recent_menu()

    def _clear_recent(self):
        self.recent_documents = []
        self.save_settings()
        self._rebuild_recent_menu()

    def _rebuild_recent_menu(self):
        menu = getattr(self, "recent_menu", None)
        if menu is None:
            return
        menu.delete(0, "end")
        recent = getattr(self, "recent_documents", [])
        if not recent:
            menu.add_command(label=i18n._('No recent documents'), state="disabled")
            return
        for path in recent:
            menu.add_command(
                label="%s  (%s)" % (os.path.basename(path), os.path.dirname(path) or "."),
                command=lambda p=path: self._open_document(p))
        menu.add_separator()
        menu.add_command(label=i18n._('Clear recent documents'), command=self._clear_recent)

    def show_about(self):
        top = tk.Toplevel(self)
        self._bind_escape(top)
        top.title(i18n._('About MeikaDocs'))
        top.geometry("420x220")
        top.transient(self)
        top.about_text = tk.Text(top, wrap="word", padx=14, pady=14,
                                 font=("TkDefaultFont", 10))
        top.about_text.insert(
            "1.0",
            i18n._(
                'MeikaDocs\nVersion %s\n\nCross-platform editor for lab rep'
                'orts: highlighted code blocks,\nheadings and lists, tabl'
                'e cells, backups and undo/redo.\n\nMIT License — see LICE'
                'NSE.') % VERSION)
        top.about_text.configure(state="disabled")
        top.about_text.pack(fill="both", expand=True)
        ttk.Button(top, text=i18n._('Close'), command=top.destroy).pack(pady=8)

    def _update_code_block_state(self):
        if getattr(self, "code_batch", None):
            self.insert_btn.configure(text=i18n._("Replace %d blocks") % len(self.code_batch))
        elif getattr(self, "code_block_target", None):
            self.insert_btn.configure(text=i18n._("Replace block"))
        elif self.lang_var.get() == "text":
            self.insert_btn.configure(text=i18n._("Insert text"))
        else:
            self.insert_btn.configure(text=i18n._("Insert code"))

    def _on_ui_language(self):
        """Switch the UI language: static labels, menus and tooltips update live."""
        previous = i18n.get_language()
        i18n.set_language(i18n.language_code(self.ui_language_name_var.get()))
        self._retranslate_static_ui(previous)
        self.save_settings()

    _PLACEMENT_TOKENS = ("after", "before", "replace")

    _PREVIEW_FONT_TOKENS = ("follow", "ui")

    def _preview_font_labels(self):
        """Localized preview-font labels aligned with _PREVIEW_FONT_TOKENS."""
        return [i18n._("Follow document"), i18n._("UI font")]

    def _sync_preview_font_display(self):
        display = getattr(self, "preview_font_name_var", None)
        if display is None:
            return
        token = self.preview_font_var.get()
        if token in self._PREVIEW_FONT_TOKENS:
            display.set(self._preview_font_labels()[self._PREVIEW_FONT_TOKENS.index(token)])

    def _on_preview_font_selected(self, _event=None):
        label = self.preview_font_name_var.get()
        labels = self._preview_font_labels()
        if label in labels:
            self.preview_font_var.set(self._PREVIEW_FONT_TOKENS[labels.index(label)])
            self._rebuild_preview_keeping_view(anchor=self.selected)

    def _placement_labels(self):
        """Localized combobox labels aligned with _PLACEMENT_TOKENS."""
        return [i18n._("After"), i18n._("Before"), i18n._("Replace")]

    def _sync_placement_display(self):
        """Show the localized label for the current placement token."""
        display = getattr(self, "place_display_var", None)
        if display is None:
            return
        token = self.place_var.get()
        if token in self._PLACEMENT_TOKENS:
            display.set(self._placement_labels()[self._PLACEMENT_TOKENS.index(token)])

    def _on_placement_selected(self, _event=None):
        """Store the token for the label chosen in the combobox."""
        label = self.place_display_var.get()
        labels = self._placement_labels()
        if label in labels:
            self.place_var.set(self._PLACEMENT_TOKENS[labels.index(label)])

    def _apply_keybinds(self):
        def toggle_edit():
            self.set_preview_edit(not self.preview_edit_var.get())

        def toggle_page():
            self.show_page_numbers_var.set(not self.show_page_numbers_var.get())
            self._on_page_numbers_toggled()

        def toggle_fold():
            self.fold_var.set(not self.fold_var.get())
            self._on_fold_changed()

        handlers = {"edit_mode": lambda e: toggle_edit(),
                    "page_number": lambda e: toggle_page(),
                    "fold": lambda e: toggle_fold(),
                    "block_language": lambda e: self._show_block_language_menu_at_caret()}
        for action, sequence in list(getattr(self, "_keybinds", {}).items()):
            old = self._bound_keybinds.get(action)
            if old:
                try:
                    self.unbind(old)
                except Exception:
                    pass
                self._bound_keybinds.pop(action, None)
            if sequence and action in handlers:
                self.bind(sequence, handlers[action])
                self._bound_keybinds[action] = sequence

    def _set_keybind(self, action, sequence):
        """Validate and apply one keybind; False when reserved/invalid."""
        if action not in KEYBIND_DEFAULTS or not _validate_keybind(sequence):
            return False
        self._keybinds[action] = sequence
        self._apply_keybinds()
        self.save_settings()
        return True

    def _source_lookup(self, previous_code=None):
        """Map a currently displayed string back to its English source.

        Reverse catalog lookup (unambiguous entries only); strings that
        are already English sources map to themselves."""
        catalog = i18n.CATALOGS.get(previous_code or i18n.get_language(), {})
        known_sources = set()
        for entries in i18n.CATALOGS.values():
            known_sources.update(entries)
        reverse = {}
        ambiguous = set()
        for source, translated in catalog.items():
            if translated in reverse and reverse[translated] != source:
                ambiguous.add(translated)
            reverse[translated] = source
        for translated in ambiguous:
            reverse.pop(translated, None)

        def source_of(current):
            if current in reverse:
                return reverse[current]
            return current if current in known_sources else None

        return source_of

    def _retranslate_widget(self, child, source_of):
        """Re-apply the language to one non-menu widget's static text."""
        try:
            bound = child.cget("textvariable")
        except Exception:
            bound = ""
        if bound:
            return
        try:
            current = child.cget("text")
        except Exception:
            current = ""
        source = source_of(current) if current else None
        if source is not None:
            try:
                child.configure(text=i18n._(source))
            except Exception:
                pass

    def _walk_retranslate(self, widget, source_of):
        try:
            children = widget.winfo_children()
        except Exception:
            return
        for child in children:
            try:
                if not child.winfo_exists():
                    continue
            except Exception:
                continue
            if child.winfo_class() == "Menu":
                self._retranslate_menu(child, source_of)
            else:
                self._retranslate_widget(child, source_of)
            self._walk_retranslate(child, source_of)

    def _retranslate_static_ui(self, previous_code=None):
        """Re-apply the current language to every visible static text.

        Widgets store only their current text, so the English source is
        recovered by reverse catalog lookup (unambiguous entries only);
        dynamic texts (paths, counts) are left alone. The state-dependent
        Insert button is refreshed first by _update_code_block_state().
        """
        self._update_code_block_state()
        source_of = self._source_lookup(previous_code)
        self._walk_retranslate(self, source_of)
        for tooltip in getattr(self, "_tooltip_objs", []):
            source = source_of(tooltip.text)
            if source is not None:
                tooltip.text = i18n._(source)
                self.tooltips[tooltip.widget] = tooltip.text
        for button, source in zip(getattr(self, "preview_action_btns", []),
                                  getattr(self, "_preview_action_sources", [])):
            try:
                button.configure(text=i18n._(source))
            except Exception:
                pass
        self._rebuild_recent_menu()
        if getattr(self, "place_box", None) is not None:
            try:
                self.place_box.configure(values=self._placement_labels())
            except Exception:
                pass
            self._sync_placement_display()
        if getattr(self, "preview", None) is not None and getattr(self, "rows", None):
            try:
                self._rebuild_preview_keeping_view()
            except Exception:
                pass

    def _retranslate_menu(self, menu, source_of):
        try:
            last = menu.index("end")
        except Exception:
            return
        if last is None:
            return
        for index in range(last + 1):
            try:
                current = menu.entrycget(index, "label")
            except Exception:
                continue
            source = source_of(current)
            if source is not None:
                try:
                    menu.entryconfigure(index, label=i18n._(source))
                except Exception:
                    pass

    def _update_action_states(self):
        doc = self.doc_var.get().strip()
        has_doc = bool(doc) and os.path.isfile(doc)
        has_code = bool(self.code_text.get("1.0", "end-1c").strip())

        def state(widget, enabled):
            widget.configure(state="normal" if enabled else "disabled")

        state(self.insert_btn, has_doc and has_code)
        state(self.save_btn, has_doc)
        state(self.saveas_btn, has_doc)
        for key, enabled in (
                ("refresh", has_doc),
                ("open", has_doc),
                ("preview", has_code),
                ("undo", bool(self.history)),
                ("redo", bool(self.redo_stack)),
                ("restore", bool(has_doc and os.path.isfile(doc + ".bak"))),
        ):
            self.more_menu.entryconfigure(
                self.menu_index[key], state="normal" if enabled else "disabled")

    def _focus_search(self):
        if getattr(self, "search_entry", None) is not None:
            self.search_entry.focus_set()
            self.search_entry.select_range(0, "end")

    def destroy(self):
        """Cancel pending timers and save view settings before closing."""
        try:
            self.save_settings()
        except Exception:
            pass
        for attr in ("_syntax_after", "_editor_after", "_highlight_after",
                     "_run_poll_after", "after_id"):
            pending = getattr(self, attr, None)
            if pending is not None:
                try:
                    self.after_cancel(pending)
                except Exception:
                    pass
                setattr(self, attr, None)
        super().destroy()

    # ---------- layout ----------

    def _build_main(self):
        main = ttk.Frame(self, padding=(10, 6, 10, 4))
        main.pack(fill="both", expand=True)

        self.panes = main
        main.columnconfigure(0, weight=35, uniform="columns")
        main.columnconfigure(1, weight=65, uniform="columns")
        main.rowconfigure(0, weight=1)
        main.rowconfigure(1, weight=0)
        main.rowconfigure(2, weight=0)

        left = ttk.Frame(main, padding=(4, 0, 8, 0))
        right = ttk.Frame(main, padding=(8, 0, 4, 0))
        self.left_pane, self.right_pane = left, right
        left.grid(row=0, column=0, sticky="nsew")
        right.grid(row=0, column=1, sticky="nsew")

        self._build_doc_frame(left)
        self._build_code_frame(left)
        self._build_preview_frame(right)
        self._build_style_frame(main)
        self._build_output_frame(main)

    def _build_doc_frame(self, parent):
        f = ttk.LabelFrame(parent, text=i18n._(' 1 · Word document '), padding=6)
        f.pack(fill="x")
        self.doc_var = tk.StringVar()
        self.doc_entry = ttk.Entry(f, textvariable=self.doc_var, width=28)
        self.doc_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.doc_entry.bind("<Return>", self._open_document_from_entry)
        self.doc_entry.bind("<FocusOut>", self._open_document_from_entry)
        ttk.Button(f, text=i18n._('Browse…'), command=self.browse_doc).pack(side="left")
        self.pdf_view = None
        self.pdf_button = ttk.Button(f, text=i18n._('PDF / MD source…'), command=self.open_pdf_source)
        self.pdf_button.pack(side="left", padx=(6, 0))
        self._tip(self.pdf_button,
                  i18n._('Show a PDF or Markdown (README.md) file in the preview: its code blocks '
                         'become clickable, double-click one to load it into the code box. '
                         'The PDF is never changed.'))

    def _build_code_frame(self, parent):
        f = ttk.LabelFrame(parent, text=i18n._(' 2 · Python code — paste here or load a .py file '),
                           padding=6)
        f.pack(fill="both", expand=True, pady=(8, 0))

        # one grid row: the combobox shrinks so every button stays visible at the minimum size
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(0, 6))
        bar.columnconfigure(0, weight=1)
        self.lang_var = tk.StringVar(value="python")
        self.lang_combo = self._tip(
            ttk.Combobox(bar, textvariable=self.lang_var, values=LANGUAGES,
                         width=11, state="readonly"),
            i18n._('Language of the code in the box'))
        self.lang_combo.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.load_btn = self._tip(
            ttk.Button(bar, text=i18n._('Load…'), width=5, command=self.load_code_file),
            i18n._('Load a source file into the code box; language is detected from its extension'))
        self.load_btn.grid(row=0, column=1, padx=(0, 4))
        self.pdf_code_btn = self._tip(
            ttk.Button(bar, text=i18n._('PDF/MD…'), width=7, command=self.import_code_from_pdf),
            i18n._('Find the code blocks in a PDF or Markdown file and load one '
                   'into the code box (source files are only read)'))
        self.pdf_code_btn.grid(row=0, column=2, padx=(0, 4))
        self.clear_btn = self._tip(ttk.Button(bar, text=i18n._('Clear'), width=5, command=self.clear_code),
                                   i18n._('Empty the code box (also in the right-click menu)'))
        self.clear_btn.grid(row=0, column=3, padx=(0, 4))
        self.run_btn = self._tip(ttk.Button(bar, text=i18n._('Run'), width=3, command=self.run_code),
                                 i18n._('Run the current Python code in a temporary directory'))
        self.run_btn.grid(row=0, column=4)
        self.run_output_frame = ttk.LabelFrame(f, text=i18n._('Run output'), padding=4)
        self.run_output_text = tk.Text(self.run_output_frame, height=4, wrap="none",
                                       font=(default_font(), 9), padx=6, pady=4,
                                       state="disabled")
        self.run_output_sb = ttk.Scrollbar(self.run_output_frame, orient="vertical",
                                           command=self.run_output_text.yview)
        self.run_output_text.configure(yscrollcommand=self.run_output_sb.set)
        self.run_output_text.pack(side="left", fill="both", expand=True)
        self.run_output_sb.pack(side="right", fill="y")

        wrap = ttk.Frame(f)
        wrap.pack(fill="both", expand=True)
        self.gutter_text = tk.Text(wrap, width=4, height=8, wrap="none",
                                   font=(default_font(), 10), background="#f0f0f0",
                                   relief="flat", padx=4, pady=6, takefocus=0)
        self.gutter_text.configure(state="disabled")
        self.code_text = tk.Text(wrap, wrap="none", font=(default_font(), 10),
                                 undo=True, width=45, height=8, padx=8, pady=6,
                                 highlightthickness=1, highlightbackground="#D0D0D0",
                                 highlightcolor="#1A5FB4")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self._on_code_scroll)
        self.code_scrollbar = sb
        self.code_text.configure(yscrollcommand=self._on_code_yscroll)
        hsb = ttk.Scrollbar(wrap, orient="horizontal", command=self.code_text.xview)
        self.code_hscroll = hsb
        self.code_text.configure(xscrollcommand=hsb.set)

        self.gutter_text.pack(side="left", fill="y")
        self.code_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")

        self.code_text.bind("<KeyRelease>", self._on_code_editor_key)
        self.code_text.bind("<<Modified>>", self._on_text_modified)
        self.code_text.bind("<ButtonRelease>", lambda e: (self._update_current_line(),
                                                          self._update_bracket_match()))
        self.code_text.bind("<Return>", self._auto_indent)
        self.code_text.bind("<BackSpace>", self._smart_backspace)
        self.code_text.bind("<Key>", self._auto_pair)
        self.code_text.bind("<Tab>", self._accept_ghost)
        self.code_text.bind("<Shift-Tab>", self._unindent_selection)
        self.code_text.bind("<Escape>", self._dismiss_ghost)
        self.code_text.bind("<Control-slash>", self._toggle_comment)
        self.code_text.bind("<Control-f>", self._find_in_code_prompt)
        self.code_text.bind("<Control-g>", self._goto_line_prompt)
        self.code_text.bind("<Control-a>", self._select_all_code)
        self.code_text.bind("<<Paste>>", self._paste_code)
        self.code_text.bind("<Button-3>", self._show_code_menu)
        self.code_menu = tk.Menu(self.code_text, tearoff=0)
        self.code_menu.add_command(label=i18n._('Import code from PDF…'), command=self.import_code_from_pdf)
        self.code_menu.add_command(label=i18n._('Import code from Markdown…'), command=self.import_code_from_markdown)
        self.code_menu.add_separator()
        self.code_menu.add_command(label=i18n._('Select all (Ctrl+A)'), command=self._select_all_code)
        self.code_menu.add_command(label=i18n._('Copy all code'), command=self._copy_all_code)
        self.code_menu.add_command(label=i18n._('Clear code box'), command=self.clear_code)
        self.lang_var.trace_add("write", lambda *_: self._on_language_changed())

        info = ttk.Frame(f)
        info.pack(fill="x", pady=(6, 0))
        self.code_source = tk.StringVar(value="Source: none")
        self.syntax_var = tk.StringVar(value="Syntax: empty")
        self.code_position_var = tk.StringVar(value="Ln 1, Col 1")
        self._tip(ttk.Label(info, textvariable=self.code_source, foreground="#666666"),
                  i18n._('Where the code in the box came from')).pack(side="left")
        self._tip(ttk.Label(info, textvariable=self.code_position_var,
                            foreground="#666666"),
                  i18n._('Current cursor position')).pack(side="left", padx=(12, 0))
        self.syntax_label = ttk.Label(info, textvariable=self.syntax_var)
        self._tip(self.syntax_label,
                  i18n._('Python syntax is checked live; other languages are not checked')
                  ).pack(side="right")
        self.syntax_label.bind("<Button-1>", self._syntax_clicked)

    def _build_preview_frame(self, parent):
        f = ttk.LabelFrame(parent, text=i18n._(' 3 · Insertion point — click a paragraph '),
                           padding=6)
        f.pack(fill="both", expand=True)

        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(0, 6))
        bar.columnconfigure(0, weight=1)          # the search entry absorbs the width
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_matches())
        self.search_count_var = tk.StringVar(value="")
        self.search_entry = ttk.Entry(bar, textvariable=self.search_var, width=18)
        self._tip(self.search_entry,
                  i18n._('Search paragraph text or type a paragraph number')).grid(
                      row=0, column=0, sticky="ew", padx=(0, 4))
        self.search_entry.bind("<Return>", lambda *_: self.find_next(1))
        self.search_entry.bind("<Shift-Return>", lambda *_: self.find_next(-1))
        self.search_count_label = ttk.Label(bar, textvariable=self.search_count_var, width=8)
        self.search_count_label.grid(row=0, column=1, padx=(0, 4))
        self.search_count_label.grid_remove()      # no space until there is a search
        self._tip(ttk.Button(bar, text="◀", width=2,
                             command=lambda: self.find_next(-1)),
                  i18n._('Previous match (or Shift+Enter in Find)')).grid(row=0, column=2)
        self._tip(ttk.Button(bar, text="▶", width=2,
                             command=lambda: self.find_next(1)),
                  i18n._('Next match (or Enter in Find)')).grid(row=0, column=3)
        self._tip(ttk.Button(bar, text=i18n._("Go to…"), width=7,
                             command=self.open_search_popup),
                  i18n._('Search both panes and jump to a result (Ctrl+Shift+F)')).grid(
                      row=0, column=4, padx=(12, 4))

        self.preview_zoom_var = tk.IntVar(value=9)
        self.zoom_out_btn = self._tip(
            ttk.Button(bar, text="-", width=2,
                       command=lambda: self.change_preview_zoom(-1)),
            i18n._('Make the preview text smaller'))
        self.zoom_out_btn.grid(row=0, column=5, padx=(0, 2))
        self.zoom_in_btn = self._tip(
            ttk.Button(bar, text="+", width=2,
                       command=lambda: self.change_preview_zoom(1)),
            i18n._('Make the preview text larger'))
        self.zoom_in_btn.grid(row=0, column=6)

        self.place_var = tk.StringVar(value="after")
        self.place_display_var = tk.StringVar(value=i18n._("After"))
        self.place_var.trace_add("write", lambda *_: self._sync_placement_display())
        self.place_box = self._tip(
            ttk.Combobox(bar, textvariable=self.place_display_var,
                         values=self._placement_labels(), width=8, state="readonly"),
            i18n._('Insert new content after or before the clicked paragraph; '
                   'choose Replace to overwrite the clicked paragraph'))
        self.place_box.bind("<<ComboboxSelected>>", self._on_placement_selected)
        self.place_box.grid(row=0, column=7, padx=(12, 8))
        self.fold_var = tk.BooleanVar(value=False)
        self.fold_check = self._tip(
            ttk.Checkbutton(bar, text=i18n._('Fold code'), variable=self.fold_var,
                            command=self._on_fold_changed),
            i18n._('Collapse inserted code blocks in this preview only'))
        self.fold_check.grid(row=0, column=8, padx=(0, 8))
        self.skip_var = tk.BooleanVar(value=False)
        self.skip_check = self._tip(
            ttk.Checkbutton(bar, text=i18n._('Hide blank'), variable=self.skip_var,
                            command=self.rebuild_preview),
            i18n._('Hide empty paragraphs in this preview only'))
        self.skip_check.grid(row=0, column=9)
        self.show_page_numbers_var = tk.BooleanVar(value=False)
        self.page_check = self._tip(
            ttk.Checkbutton(bar, text=i18n._('Page number'),
                            variable=self.show_page_numbers_var,
                            command=self._on_page_numbers_toggled),
            i18n._('Show a page badge on the first paragraph of each page '
                   '(from the stored page breaks)'))
        self.page_check.grid(row=0, column=10, padx=(12, 0))
        self._page_break_var = tk.BooleanVar(value=False)
        self.preview_edit_var = tk.BooleanVar(value=False)
        self.edit_check = self._tip(
            ttk.Checkbutton(bar, text=i18n._('Edit mode'),
                            variable=self.preview_edit_var,
                            command=lambda: self.set_preview_edit(self.preview_edit_var.get())),
            i18n._('Edit the preview text directly; toggle off to apply '
                   '(Ctrl+Z undoes the applied edit)'))
        self.edit_check.grid(row=0, column=11, padx=(12, 0))

        options = ttk.Frame(f)
        options.pack(fill="x", pady=(0, 6))
        self.preview_action_btns = []
        specs = (
                (i18n._("Edit block"), 10, self.edit_code_block,
                 i18n._("Load the clicked code block into the editor; Insert code then replaces it")),
                (i18n._("Insert text"), 10, self.insert_text_dialog,
                 i18n._("Insert the code-box text as plain paragraphs at the selected paragraph")),
                (i18n._("Match head"), 10, self.match_previous_heading,
                 i18n._("Connect the selected heading to the previous heading's list")),
                (i18n._("Fix heads"), 9, self.fix_heading_lists,
                 i18n._("Unify every heading style onto one numbering list")),
                (i18n._("Copy style"), 10, self.copy_style_to_selected,
                 i18n._("Apply the selected paragraph's style to Ctrl+click selections")),
                (i18n._("Table cell"), 10, self.open_table_cell,
                 i18n._("Edit or insert code next to a paragraph inside a table")),
        )
        # English sources kept for retranslation: some labels share a
        # translation with other strings, so reverse lookup is ambiguous.
        self._preview_action_sources = ["Edit block", "Insert text", "Match head", "Fix heads",
                                        "Copy style", "Table cell"]
        for column, (label, width, command, tip) in enumerate(specs):
            button = self._tip(ttk.Button(options, text=label, width=width,
                                          command=command), tip)
            button.grid(row=0, column=column, sticky="w",
                        padx=(0, 6 if column < len(specs) - 1 else 0))
            self.preview_action_btns.append(button)

        wrap = ttk.Frame(f)
        wrap.pack(fill="both", expand=True)
        self.preview = tk.Text(wrap, wrap="word", font=("TkDefaultFont", 9),
                               height=10, padx=6, pady=4, cursor="xterm",
                               undo=True, autoseparators=True)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.preview.yview)
        self.preview_scrollbar = sb
        self.preview.configure(yscrollcommand=sb.set)
        self.preview.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # Edit-mode editor pair (like the code pane): gutter + plain text,
        # swapped in for the normal preview while editing. Not packed
        # until edit mode is turned on.
        self.preview_edit_frame = ttk.Frame(wrap)
        self.preview_gutter = tk.Text(self.preview_edit_frame, width=6, wrap="none",
                                      font=("TkDefaultFont", 9), background="#f0f0f0",
                                      relief="flat", padx=4, pady=4, state="disabled")
        self.preview_edit_text = tk.Text(self.preview_edit_frame, wrap="none",
                                         font=("TkDefaultFont", 9), padx=6, pady=4,
                                         cursor="xterm", undo=True, autoseparators=True)
        self.preview_edit_scrollbar = ttk.Scrollbar(
            self.preview_edit_frame, orient="vertical", command=self._on_edit_scroll)
        self.preview_edit_text.configure(yscrollcommand=self._on_edit_yscroll)
        self.preview_gutter.configure(yscrollcommand=self._on_edit_yscroll)
        self.preview_gutter.pack(side="left", fill="y")
        self.preview_edit_text.pack(side="left", fill="both", expand=True)
        self.preview_edit_scrollbar.pack(side="right", fill="y")
        self.preview_edit_text.bind("<KeyRelease>", self._on_edit_motion)
        self.preview_gutter.bind("<Button-1>", self._on_edit_gutter_click)
        self.preview_edit_text.bind("<Escape>", lambda e: self._discard_edit_draft())
        self.edit_lang_menu = tk.Menu(self.preview_edit_text, tearoff=0)
        self.preview_edit_text.bind("<Button-3>", self._show_edit_lang_menu)

        self.preview._readonly = True          # selectable, but never treated as an editable input
        self._preview_token_tags = {}          # tag -> token type (for theme changes)
        self._apply_preview_palette()
        self.preview.bind("<Button-1>", self.on_preview_click)
        self.preview.bind("<Double-Button-1>", self._on_preview_double)
        self.preview.bind("<Button-3>", self._show_preview_menu)
        self.preview.bind("<Escape>", lambda e: self.deselect())
        # read-only, but still selectable and copyable (state stays normal; edits are blocked)
        self.preview.bind("<Key>", self._preview_readonly_key)
        self.preview.bind("<KeyRelease>", self._on_preview_motion)
        self.preview.bind("<Return>", self._on_preview_enter)
        self.preview.bind("<Control-Up>", lambda e: self._jump_heading(-1))
        self.preview.bind("<Control-Down>", lambda e: self._jump_heading(1))
        self.preview.bind("<Control-Shift-Up>", lambda e: self._jump_code_block(-1))
        self.preview.bind("<Control-Shift-Down>", lambda e: self._jump_code_block(1))
        self.preview.bind("<Control-bracketleft>", lambda e: self.promote_selected())
        self.preview.bind("<Control-bracketright>", lambda e: self.demote_selected())
        self.preview.bind("<Alt-Up>", lambda e: self.move_selected_paragraph(-1))
        self.preview.bind("<Alt-Down>", lambda e: self.move_selected_paragraph(1))
        self.preview.bind("<ButtonRelease-1>", self._update_preview_selection_status)
        for sequence in ("<<Paste>>", "<<Cut>>", "<<PasteSelection>>"):
            self.preview.bind(sequence, self._preview_block_edit)
        self.search_entry.bind("<Escape>", lambda e: self.deselect(), add="+")
        self.preview_menu = tk.Menu(self.preview, tearoff=0)
        self.preview_menu.add_command(label=i18n._('Copy'), command=self._copy_preview_selection)
        self.preview_menu.add_command(label=i18n._('Copy paragraph'), command=self._copy_selected_paragraph)
        self.preview_menu.add_command(label=i18n._('Copy block'), command=self._copy_selected_block)
        self.preview_menu.add_separator()
        self.lang_menu = tk.Menu(self.preview_menu, tearoff=0)
        self.preview_menu.add_cascade(label=i18n._('Set block language'), menu=self.lang_menu)
        self.preview_menu.add_command(label=i18n._('Mark selection as code'), command=self._mark_preview_as_code)
        self.preview_menu.add_command(label=i18n._('Not code'), command=self._mark_preview_not_code)
        self.preview_menu.add_command(label=i18n._('Deselect (Esc)'), command=self.deselect)
        self.preview_menu.add_separator()
        self.preview_menu.add_command(label=i18n._('Edit block (open in code box)'), command=self.edit_code_block)
        self.preview_menu.add_command(label=i18n._('Normalize this block…'), command=self.normalize_current_block)
        self.preview_menu.add_command(label=i18n._('Replace'), command=self.replace_normalized_block)
        self.preview_menu.add_separator()
        self.preview_menu.add_command(label=i18n._('Load table text into code box'), command=self.load_table_as_code)
        self.preview_menu.add_separator()
        self.style_menu = tk.Menu(self.preview_menu, tearoff=0)
        self.preview_menu.add_cascade(label=i18n._("Set style"), menu=self.style_menu)
        self.preview_menu.add_command(label=i18n._("Promote heading"), command=self.promote_selected)
        self.preview_menu.add_command(label=i18n._("Demote heading"), command=self.demote_selected)
        self.preview_menu.add_checkbutton(label=i18n._("Page break before"),
                                          variable=self._page_break_var,
                                          command=self._toggle_page_break)
        self.preview_menu.add_command(label=i18n._('Insert text from code box'), command=self.insert_text_dialog)
        self.preview_menu.add_command(label=i18n._('Insert blank paragraph'), command=self.insert_blank_paragraph)
        self.preview_menu.add_command(label=i18n._('Insert image…'), command=self.insert_image_dialog)
        self.preview_menu.add_command(label=i18n._('Insert caption'), command=self.insert_caption)
        self.preview_menu.add_command(label=i18n._('Make image inline'), command=self.make_selected_image_inline)
        self._make_inline_index = self.preview_menu.index("end")
        self.preview_menu.add_command(label=i18n._('Insert table…'), command=self.insert_table_dialog)
        self.preview_menu.add_command(label=i18n._("Move paragraph up"),
                                      command=lambda: self.move_selected_paragraph(-1))
        self.preview_menu.add_command(label=i18n._("Move paragraph down"),
                                      command=lambda: self.move_selected_paragraph(1))
        self.preview_menu.add_command(label=i18n._("Duplicate paragraph"),
                                      command=self.duplicate_selected_paragraph)
        self.preview_menu.add_command(label=i18n._('Load this PDF block into code box'), command=self.edit_code_block)
        self.preview_menu.add_command(label=i18n._('Save all PDF blocks as files…'), command=self.save_pdf_blocks)
        self.preview_menu.add_command(label=i18n._('Back to the Word document'), command=self.close_pdf_source)
        self._manual_code_idx = set()
        self._manual_not_code_idx = set()

        self.context_var = tk.StringVar(value="No paragraph selected")
        self.context_full = ["No paragraph selected", "", ""]
        self.context_font = tkfont.Font(font=("TkDefaultFont", 9))
        line_height = self.context_font.metrics("linespace")
        self._context_heights = (line_height + 6, line_height * 3 + 8)    # nothing selected / selected
        self.context_frame = ttk.Frame(f, height=self._context_heights[0])
        self.context_frame.pack(side="bottom", fill="x", pady=(4, 0))
        self.context_frame.pack_propagate(False)
        self.context_label = ttk.Label(self.context_frame, textvariable=self.context_var,
                                       foreground="#444444", anchor="w",
                                       justify="left", width=1, wraplength=0,
                                       font=self.context_font)
        self.context_label.pack(fill="x", anchor="w")
        self.context_tip = Tooltip(self.context_label, "Paragraph context")
        self.context_frame.bind(
            "<Configure>", lambda e: self._render_context(), add="+")
        f.bind("<Configure>", lambda e: self._refresh_context_width(), add="+")

    def _build_style_frame(self, parent):
        f = ttk.LabelFrame(parent, text=i18n._(' 4 · Code style '), padding=(10, 4, 4, 4))
        self.style_frame = f
        f.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        ttk.Label(f, text=i18n._('Theme:')).grid(row=0, column=0, sticky="w", padx=(0, 4))
        self.theme_var = tk.StringVar()
        self._tip(ttk.Combobox(f, textvariable=self.theme_var,
                               values=list(engine.THEMES), state="readonly", width=17),
                  i18n._('Colour palette for highlighted code')).grid(row=0, column=1)
        self.theme_var.trace_add("write", lambda *_: self._on_theme())

        ttk.Label(f, text=i18n._('Font:')).grid(row=0, column=2, sticky="w", padx=(12, 4))
        self.font_var = tk.StringVar(value=default_font())
        self._tip(ttk.Combobox(f, textvariable=self.font_var, width=16,
                               values=FONT_CHOICES),
                  i18n._('Font used for inserted code')).grid(row=0, column=3)

        ttk.Label(f, text=i18n._('Size:')).grid(row=0, column=4, sticky="w", padx=(12, 4))
        self.size_var = tk.StringVar(value="10")
        self._tip(ttk.Spinbox(f, from_=8, to=18, textvariable=self.size_var, width=5),
                  i18n._('Font size in points; Word stores half-points')).grid(row=0, column=5)

        ttk.Label(f, text=i18n._('BG:')).grid(row=0, column=6, sticky="w", padx=(12, 4))
        self.bg_var = tk.StringVar(value="F7F7F7")
        self._tip(ttk.Entry(f, textvariable=self.bg_var, width=12),
                  i18n._('Background hex colour without #')).grid(row=0, column=7, sticky="w")
        self._tip(ttk.Button(f, text=i18n._('Pick…'), command=self.pick_color),
                  i18n._('Choose the background colour')).grid(row=0, column=8, sticky="w", padx=(4, 0))

        self._tip(ttk.Button(f, text=i18n._('Export preset'), command=self.export_preset),
                  i18n._('Save this style as a JSON preset')).grid(row=0, column=9, padx=(12, 0))
        self._tip(ttk.Button(f, text=i18n._('Import preset'), command=self.import_preset),
                  i18n._('Load a style preset')).grid(row=0, column=10, padx=(6, 0))
        self.reset_settings_btn = self._tip(
            ttk.Button(f, text=i18n._('Reset settings'), command=self.reset_settings),
            i18n._('Delete saved preferences'))
        self.reset_settings_btn.grid(row=0, column=11, padx=(12, 0))

    def _build_output_frame(self, parent):
        f = ttk.LabelFrame(parent, text=i18n._(' 5 · Output '), padding=(10, 2, 10, 2))
        f.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        self.mode_var = tk.StringVar(value="backup")
        ttk.Radiobutton(f, text=i18n._('Overwrite document'),
                        variable=self.mode_var, value="backup"
                        ).grid(row=0, column=0, sticky="w")
        self.backup_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text=i18n._('Create .bak backup'), variable=self.backup_var
                        ).grid(row=0, column=1, sticky="w", padx=(18, 0))

        ttk.Radiobutton(f, text=i18n._('Save as:'),
                        variable=self.mode_var, value="saveas"
                        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        self.out_var = tk.StringVar()
        self.out_entry = ttk.Entry(f, textvariable=self.out_var, width=30)
        self.out_entry.grid(row=1, column=1, sticky="ew", padx=(2, 0), pady=(2, 0))

        self.browse_out_btn = self._tip(
            ttk.Button(f, text=i18n._('Browse…'), command=self.browse_out),
            i18n._('Choose the Save As path'))
        self.browse_out_btn.grid(row=1, column=2, sticky="w", padx=(10, 0), pady=(2, 0))
        self.page_preview_btn = self._tip(
            ttk.Button(f, text=i18n._('Page preview'), command=self.open_page_preview),
            i18n._('Render the document pages through LibreOffice'))
        self.page_preview_btn.grid(row=1, column=3, sticky="w", padx=(10, 0), pady=(2, 0))
        self.log_btn = self._tip(ttk.Button(f, text=i18n._('Log…'), command=self.show_log),
                                 i18n._('Open the full session log with Clear and Copy buttons'))
        self.log_btn.grid(row=1, column=4, sticky="w", padx=(10, 0), pady=(2, 0))

        self.status = tk.StringVar(value="Ready, choose a document and paste or load some code.")
        self.status_text = tk.Text(f, height=2, width=38, wrap="word",
                                   font=("TkDefaultFont", 9), padx=5, pady=3,
                                   background="#f7f7f7", relief="sunken")
        self.status_text.configure(state="disabled")
        self._tip(self.status_text,
                  i18n._('Latest status message — use Log… for the full session history')
                  ).grid(row=1, column=5, sticky="ew", padx=(10, 0), pady=(6, 0))
        f.columnconfigure(1, weight=1)

    def _build_bottom(self):
        f = ttk.Frame(self, padding=(12, 4, 12, 6))
        f.pack(side="bottom", fill="x")
        self.insert_btn = self._tip(
            ttk.Button(f, text=i18n._("Insert code"), command=self.insert),
            i18n._('Insert the code box at the chosen paragraph (before or after)'))
        self.insert_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.structured_btn = self._tip(
            ttk.Button(f, text=i18n._("Structured text…"), command=self.open_structured),
            i18n._('Add headings and numbered lists, or edit the selected paragraph'))
        self.structured_btn.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.save_btn = self._tip(ttk.Button(f, text=i18n._("Save"), command=self.save),
                                  i18n._('Save the current result to its output path (Ctrl+S)'))
        self.save_btn.grid(row=0, column=2, sticky="ew", padx=(0, 6))
        self.saveas_btn = self._tip(
            ttk.Button(f, text=i18n._("Save As…"), command=self.save_as),
            i18n._('Save a copy of the current document to a new file (Ctrl+Shift+S)'))
        self.saveas_btn.grid(row=0, column=3, sticky="ew", padx=(0, 6))

        self.more_menu = tk.Menu(self, tearoff=0)
        self.menu_index = {}
        entries = (
            (i18n._("Editor settings…"), self.show_editor_settings, "editor"),
            (i18n._("Preview colors"), self.preview_colors, "preview"),
            (i18n._("Refresh"), self.reload_document, "refresh"),
            (i18n._("Undo"), self.undo, "undo"),
            (i18n._("Redo"), self.redo, "redo"),
            (i18n._("Restore .bak"), self.restore_backup, "restore"),
            (i18n._("Replace…"), self.open_replace, "replace"),
            (i18n._("Open result"), self.open_result_action, "open"),
            (i18n._("Page preview"), self.open_page_preview, "pages"),
            (i18n._("Help / shortcuts"), self.show_help, "help"),
            (i18n._("About…"), self.show_about, "about"),
        )
        for label, command, key in entries:
            self.more_menu.add_command(label=label, command=command)
            self.menu_index[key] = self.more_menu.index("end")
        self.more_btn = self._tip(
            ttk.Menubutton(f, text=i18n._("Settings"), menu=self.more_menu),
            i18n._('Settings: Editor settings, Preview colors, Refresh, Undo/Redo, '
                   'Open the result, Restore, Replace, Help, About'))
        self.more_btn.grid(row=0, column=4, sticky="ew", padx=(0, 6))
        self.more_menu.add_separator()
        self.recent_menu = tk.Menu(self.more_menu, tearoff=0)
        self.more_menu.add_cascade(label=i18n._('Recent documents'), menu=self.recent_menu)
        self.quit_btn = self._tip(ttk.Button(f, text=i18n._("Quit"), command=self.destroy),
                                  i18n._('Close the tool'))
        self.quit_btn.grid(row=0, column=5, sticky="ew")
        for column in range(6):
            f.columnconfigure(column, weight=1)

    def _show_preview_menu(self, event):
        lang_menu = getattr(self, "lang_menu", None)
        if lang_menu is not None:
            self._fill_block_language_menu(
                lang_menu, lambda lang: (lambda l=lang: self._set_selected_block_language(l)))
        style_menu = getattr(self, "style_menu", None)
        if style_menu is not None:
            style_menu.delete(0, "end")
            style_menu.add_command(label=i18n._("Normal"),
                                   command=lambda: self.set_selected_style(None))
            for level in range(1, 7):
                style_menu.add_command(label="Heading %d" % level,
                                       command=lambda s="Heading%d" % level: self.set_selected_style(s))
            style_menu.add_command(label=i18n._("Title"),
                                   command=lambda: self.set_selected_style("Title"))
        if self.selected in getattr(self, "para_info", {}):
            self._page_break_var.set(
                bool(self.para_info[self.selected].get("page_break_before")))
            anchored = bool(self.para_info[self.selected].get("image_anchor"))
            try:
                self.preview_menu.entryconfigure(
                    self._make_inline_index, state="normal" if anchored else "disabled")
            except Exception:
                pass
        try:
            self.preview_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.preview_menu.grab_release()

    def _selected_para_index(self):
        """Body index of the paragraph under the pointer in the preview."""
        try:
            line = int(self.preview.index(tk.CURRENT).split(".")[0])
            if 1 <= line <= len(self.display_rows):
                return self.display_rows[line - 1]
        except Exception:
            pass
        return self.selected if self.selected is not None else 0

    def _mark_preview(self, as_code):
        if self.pdf_view:
            return
        i = self._selected_para_index()
        keep, drop = ((self._manual_code_idx, self._manual_not_code_idx) if as_code
                      else (self._manual_not_code_idx, self._manual_code_idx))
        drop.discard(i)
        keep.add(i)
        self.refresh()                      # detection runs again with the mark applied
        self.status.set(i18n._('Paragraph #%d marked as %s (until the document changes)')
                        % (i, "code" if as_code else "not code"))

    def _mark_preview_as_code(self):
        self._mark_preview(True)

    def _mark_preview_not_code(self):
        self._mark_preview(False)

    def load_table_as_code(self):
        """A listing kept in a one-cell table: copy its lines into the code box (the table is not edited)."""
        idx = self.selected if self.selected is not None else self._selected_para_index()
        try:
            _, data = engine.load(self._current_document_path())
            text = engine.table_code_text(data, idx)
        except Exception as exc:
            messagebox.showerror(i18n._('Load table'), str(exc))
            return False
        if text is None:
            messagebox.showinfo(i18n._('Load table'), i18n._('Select a row that is a one-column table first.'))
            return False
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", text)
        self.code_block_target = None
        self._normalize_noise = []
        self._normalize_noise_occurrences = []
        try:
            self._update_code_block_state()
        except Exception:
            pass
        self.status.set(i18n._('Loaded the table text into the code box (the table itself is unchanged).'))
        self._schedule_editor_refresh()
        return True

    # ---------- style, preview, insertion ----------

    def _preview_theme_name(self):
        # the preview is built before the style frame creates theme_var
        return self.theme_var.get() if getattr(self, "theme_var", None) is not None else ""

    def _preview_palette(self):
        return PREVIEW_DARK_COLORS if self._preview_theme_name() == "Dark" else PREVIEW_LIGHT_COLORS

    def _code_label_color(self):
        """[CODE BLOCK] colour: the saved colour, or the theme's keyword colour."""
        var = getattr(self, "code_label_color_var", None)
        value = (var.get() if var is not None else "auto") or "auto"
        if value.strip().lower() != "auto":
            value = value.strip()
            return value if value.startswith("#") else "#" + value
        return "#" + engine.color_for(Token.Keyword, self._preview_theme_colors())

    def _manual_code_label_color(self):
        """The user's explicit label colour, or None for auto (per language)."""
        var = getattr(self, "code_label_color_var", None)
        value = ((var.get() if var is not None else "auto") or "auto").strip()
        if value.lower() == "auto":
            return None
        return value if value.startswith("#") else "#" + value

    def _language_label_color(self, language):
        """Language identity colour (Linguist), contrast-adjusted; manual setting wins."""
        manual = self._manual_code_label_color()
        try:
            background = self.preview.cget("background")
        except Exception:
            background = "#FFFFFF"
        cache = getattr(self, "_lang_label_cache", None)
        if cache is None:
            cache = self._lang_label_cache = {}
        key = (language, background, manual)
        if key not in cache:
            base = manual or LANGUAGE_COLORS.get((language or "").lower(), DEFAULT_LANGUAGE_COLOR)
            cache[key] = ensure_contrast(base, background)
        return cache[key]

    def _update_code_label_button(self):
        button = getattr(self, "code_label_button", None)
        if button is not None:
            try:
                button.configure(background=self._code_label_color())
            except Exception:
                pass

    def _on_code_label_color(self):
        if self.code_label_auto_var.get():
            self.code_label_color_var.set("auto")
        elif str(self.code_label_color_var.get()).strip().lower() == "auto":
            # unchecking "Auto" freezes the colour currently shown for the theme
            self.code_label_color_var.set(self._code_label_color())
        self._update_code_label_button()
        self._apply_preview_palette()
        self._rebuild_preview_preserving_top()
        self.save_settings()

    def _pick_code_label_color(self):
        chosen = colorchooser.askcolor(title=i18n._('Code block label colour'),
                                       color=self._code_label_color())[1]
        if chosen:
            self.code_label_auto_var.set(False)
            self.code_label_color_var.set(chosen)
            self._on_code_label_color()

    def _heading_palette(self):
        """Heading colours that never collide with the active syntax colours."""
        base = list(self._preview_palette()["headings"])
        colors = self._preview_theme_colors()
        token_rgb = []
        for ttype in (Token.Keyword, Token.Name.Function, Token.Name.Class,
                      Token.Literal.String, Token.Literal.Number, Token.Comment):
            value = engine.color_for(ttype, colors)
            if value:
                token_rgb.append(tuple(int(value[i:i + 2], 16) for i in (0, 2, 4)))

        from meikadocs.language_colors import LANGUAGE_COLORS
        others = list(token_rgb) + [tuple(int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
                                    for c in LANGUAGE_COLORS.values()]

        def far(hex_color):
            rgb = tuple(int(hex_color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
            return all(sum((a - b) ** 2 for a, b in zip(rgb, other)) >= 60 ** 2
                       for other in others)
        kept = [color for color in base if far(color)]
        return kept or base

    def _preview_theme_colors(self):
        return engine.THEMES.get(self._preview_theme_name(), engine.THEMES["Editor (Geany-like)"])

    def _preview_font_size(self):
        var = getattr(self, "preview_zoom_var", None)
        try:
            size = int(var.get()) if var is not None else 9
        except Exception:
            size = 9
        return max(7, min(14, size))

    def _fold_label_font(self):
        """Font for a folded-block label: bold follows its own setting."""
        bold = bool(getattr(self, "bold_fold_label_var", None) is None
                    or self.bold_fold_label_var.get())
        return ("TkDefaultFont", self._preview_font_size(),
                "bold" if bold else "normal")

    def _restyle_folded_label_tags(self):
        """Update fonts of existing per-language folded-label tags (live toggle)."""
        if getattr(self, "preview", None) is None:
            return
        for tag in self.preview.tag_names():
            if tag.startswith("lang_"):
                self.preview.tag_configure(tag, font=self._fold_label_font())

    def _apply_preview_palette(self):
        if getattr(self, "preview", None) is None:
            return
        pal = self._preview_palette()
        self.preview.configure(background=pal["bg"], foreground=pal["fg"],
                               insertbackground=pal["insert"],
                               selectbackground=pal["sel_bg"], selectforeground=pal["sel_fg"],
                               inactiveselectbackground=pal["sel_inactive"])
        self.preview.tag_configure("gutter", foreground=pal["gutter"])
        self.preview.tag_configure("image", foreground=pal["image"],
                                   font=("TkDefaultFont", 9, "bold"))
        self.preview.tag_configure("blank", foreground=pal["blank"],
                                   font=("TkDefaultFont", 9, "italic"))
        self.preview.tag_configure("match", background=pal["match_bg"])
        self.preview.tag_configure("current", background=pal["current_bg"])
        self.preview.tag_configure("multi", background=pal["multi_bg"])
        self.preview.tag_configure("code", foreground=pal["code"],
                                   font=("TkDefaultFont", 9, "bold"))
        self.preview.tag_configure("lang", foreground=pal["lang"])
        bold_code = bool(getattr(self, "bold_code_var", None) and self.bold_code_var.get())
        self.preview.tag_configure("codeband", background=pal["code_band"],
                                   font=("TkDefaultFont", self._preview_font_size(),
                                         "bold" if bold_code else "normal"))
        self.preview.tag_configure("hbadge", foreground=pal["badge"],
                                   font=("TkDefaultFont", 8))
        self.preview.tag_configure("pagebadge", background=pal["match_bg"],
                                   foreground=pal["fg"],
                                   font=("TkDefaultFont", self._preview_font_size(), "bold"))
        self._restyle_folded_label_tags()
        self.preview.configure(highlightthickness=1,
                               highlightbackground=pal["focus_border"],
                               highlightcolor=pal["focus_ring"])
        self.preview.tag_configure("sel", background=pal["sel_bg"], foreground=pal["sel_fg"])
        for tag, ttype in getattr(self, "_preview_token_tags", {}).items():
            self.preview.tag_configure(tag, foreground="#" + engine.color_for(ttype, self._preview_theme_colors()))
        self.preview.tag_raise("current")
        self.preview.tag_raise("sel")

    def _preview_token_tag(self, ttype):
        tag = "ptok_" + str(ttype).replace("Token.", "").replace(".", "_")
        if tag not in self._preview_token_tags:
            self._preview_token_tags[tag] = ttype
            for widget in (self.preview, getattr(self, "preview_edit_text", None),
                           getattr(self, "preview_gutter", None)):
                if widget is not None:
                    widget.tag_configure(
                        tag, foreground="#" + engine.color_for(ttype, self._preview_theme_colors()))
        return tag

    def _on_theme(self, *_):
        theme = self.theme_var.get()
        if theme == "Dark":
            self.bg_var.set("1E1E1E")
        elif theme == "Plain black":
            self.bg_var.set("FFFFFF")
        elif theme == "Editor (Geany-like)":
            self.bg_var.set("F7F7F7")
        if getattr(self, "preview", None) is not None:
            self._apply_preview_palette()
            self._rebuild_preview_preserving_top()

    def pick_color(self):
        chosen = colorchooser.askcolor(
            title=i18n._('Code background color'),
            initialcolor="#" + (self.bg_var.get() or "F7F7F7"))
        if chosen and chosen[1]:
            self.bg_var.set(chosen[1].lstrip("#").upper())

    def _style(self):
        theme = self.theme_var.get()
        try:
            size = int(self.size_var.get())
        except ValueError:
            raise ValueError("Font size must be a whole number")
        fill = self.bg_var.get().strip().lstrip("#")
        if len(fill) != 6:
            raise ValueError("Background must be a 6-digit hex color, e.g. F7F7F7")
        return theme, self.font_var.get().strip() or default_font(), size * 2, fill

    def open_structured(self):
        if self.pdf_view:
            messagebox.showinfo(i18n._('Structured text'),
                                i18n._('Structured editing of Word is unavailable while a PDF source is open.'))
            return
        doc = self._current_document_path()
        if not doc or not os.path.isfile(doc):
            messagebox.showerror(i18n._('Structured text'), i18n._('Choose a valid Word document first.'))
            return
        if self.selected is None:
            messagebox.showerror(
                i18n._('Structured text'), i18n._('Click a line in the preview to choose where to insert.'))
            return
        try:
            _, data = engine.load(doc)
            styles = ["Normal"] + engine.read_heading_styles(data)
            info = engine.paragraph_info(data, self.selected)
            style_info = engine.read_style_fonts(data)
        except Exception as exc:
            messagebox.showerror(i18n._('Structured text'), str(exc))
            return
        StructuredDialog(self, doc, self.selected, styles, info, style_info)

    def preview_colors(self):
        try:
            code = self._code()
            theme, font_name, size, fill = self._style()
        except Exception as exc:
            messagebox.showerror(i18n._('Preview error'), str(exc))
            return

        top = tk.Toplevel(self)
        self._bind_escape(top)
        top.title("Preview — " + theme)
        top.geometry("820x620")
        colors = engine.THEMES.get(theme, {})
        base_pt = max(6, size // 2)
        normal = tkfont.Font(family=font_name, size=base_pt)
        italic = normal.copy()
        italic.configure(slant="italic")

        text = tk.Text(top, wrap="none", font=normal, background="#" + fill,
                       foreground="#000000" if theme != "Dark" else "#D4D4D4",
                       padx=10, pady=10)
        sb = ttk.Scrollbar(top, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=sb.set)
        text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        configured = set()
        for line in engine.tokenize_lines(code, self.lang_var.get()):
            for value, ttype in line:
                color = engine.color_for(ttype, colors)
                tag = "tok_" + color
                if tag not in configured:
                    text.tag_configure(tag, foreground="#" + color,
                                       font=italic if engine.is_comment(ttype) else normal)
                    configured.add(tag)
                text.insert("end", value, tag)
            text.insert("end", "\n")
        text.configure(state="disabled")
        ttk.Button(top, text=i18n._('Close'), command=top.destroy).pack(pady=6)

    BATCH_HEADER = "# >>> block %d · paragraph #%d"
    BATCH_FOOTER = "# <<< block %d"

    def _apply_bold_settings(self):
        """Apply the two bold toggles and remember them."""
        self._apply_preview_palette()
        self.save_settings()

    def _on_batch_setting(self):
        """Batch toggles take effect (and persist) immediately."""
        self.save_settings()
        self._update_action_states()

    def _reset_code_batch(self):
        self.code_batch = []

    def _render_code_batch(self):
        parts = []
        for n, entry in enumerate(self.code_batch, 1):
            if self.batch_headers_var.get():
                parts.append(self.BATCH_HEADER % (n, entry["start"]))
            parts.append(entry["text"].rstrip("\n"))
            if self.batch_headers_var.get():
                parts.append(self.BATCH_FOOTER % n)
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", "\n".join(parts) + "\n")

    def _split_code_batch(self):
        """The code box split back into one segment per queued block, or None."""
        code = self._code_without_ghost()
        header = re.compile(r"^# >>> block (\d+) · paragraph #(\d+)\s*$", re.M)
        found = list(header.finditer(code))
        if len(found) == len(self.code_batch):
            segments = []
            for n, match in enumerate(found):
                end = found[n + 1].start() if n + 1 < len(found) else len(code)
                segment = code[match.end():end]
                segment = re.split(r"^# <<< block \d+\s*$", segment, maxsplit=1, flags=re.M)[0]
                segments.append(segment.strip("\n"))
            return segments
        counts = [entry["lines"] for entry in self.code_batch]
        lines = code.rstrip("\n").split("\n")
        if len(lines) != sum(counts):
            return None                       # edited across blocks without headers
        segments, position = [], 0
        for size in counts:
            segments.append("\n".join(lines[position:position + size]))
            position += size
        return segments

    def _confirm_python_syntax(self, code):
        """True to go on: not Python, it parses, or the user accepts the warning."""
        if self.lang_var.get() != "python":
            return True
        try:
            ast.parse(code)
            return True
        except SyntaxError as exc:
            return bool(messagebox.askyesno(
                i18n._('Syntax warning'),
                i18n._('The code has a syntax error on line %s:\n%s\n\nInsert anyway?')
                % (exc.lineno, exc.msg)))

    def _write_replaced_block(self, source, start, old_count, code, out, theme, font_name, size, fill):
        return engine.replace_code_block(
            source, start, old_count, code, out=out, theme=theme,
            font=font_name, size=size, fill=fill,
            backup=self.backup_var.get(), timestamped=False, language=self.lang_var.get())

    def _write_replaced_paragraph(self, source, inserted_at, code, out, font_name, size):
        info = self.para_info.get(self.selected, {}) or {}
        changed, backup_path = engine.edit_paragraph(
            source, inserted_at, text=code, style=info.get("style") or None,
            numbering="keep", level=int(info.get("ilvl") or 0),
            font=font_name, size=size, bold=False, color=None, italic=False,
            out=out, backup=self.backup_var.get(), timestamped=False)
        return (1 if changed else 0), backup_path

    def _write_new_block(self, doc, code, inserted_at, out, theme, font_name, size, fill):
        return engine.insert_code(
            doc, code, inserted_at, out=out, theme=theme, font=font_name,
            size=size, fill=fill, backup=self.backup_var.get(), timestamped=False,
            language=self.lang_var.get(), position=self.place_var.get())

    def _insert_code_batch(self, source, out, theme, font_name, size, fill):
        segments = self._split_code_batch()
        if segments is None:
            messagebox.showerror(
                i18n._('Batch insert'),
                i18n._('The blocks were edited across their boundaries. Keep the block headers intact '
                       '(Editor settings) or undo the edits.'))
            return None
        self._record_history(source, "batch insert")
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        pairs = sorted(zip(self.code_batch, segments),
                       key=lambda pair: pair[0]["start"], reverse=True)
        total = 0
        for n, (entry, segment) in enumerate(pairs):
            count, _backup = engine.replace_code_block(
                source, entry["start"], entry["count"], segment, out=out, theme=theme,
                font=font_name, size=size, fill=fill,
                backup=self.backup_var.get(), timestamped=False and n == 0,
                language=self.lang_var.get())
            total += count
        return total

    def insert(self):
        self._busy_begin(i18n._("Working…"))
        try:
            return self._insert_impl()
        finally:
            self._busy_end()

    def _insert_impl(self):
        if self.pdf_view:
            messagebox.showinfo(
                i18n._('Insert'),
                i18n._('The preview shows a PDF (read-only). Use "Back to the Word document" first, '
                       'then choose where to insert.'))
            return
        doc = self._current_document_path()
        if not doc or not os.path.isfile(doc):
            messagebox.showerror(i18n._('Insert'), i18n._('Choose a valid Word document first.'))
            return
        if self.selected is None:
            messagebox.showerror(
                i18n._('Insert'),
                i18n._('Click a line in the document preview to choose where to insert.'))
            return
        inserted_at = self.selected
        if self.lang_var.get() == "text" and not self.code_block_target:
            if self.code_batch:
                self.status.set(i18n._("Batch insert works with code blocks only."))
                return
            self._insert_plain_from_code_box(out=None)  # working copy; Save decides
            return
        replacing = self.code_block_target is not None
        start = self.code_block_target[0] if replacing else None
        old_count = self.code_block_target[1] if replacing else None
        source = doc
        try:
            code = self._code()
            if not self._confirm_python_syntax(code):
                return
            theme, font_name, size, fill = self._style()
            out = None  # working copy; Save decides the on-disk target
            if not self.batch_insert_var.get():
                self.code_batch = []
            batch_done = bool(self.code_batch)
            batch_blocks = len(self.code_batch)
            if batch_done:
                count = self._insert_code_batch(source, out, theme, font_name, size, fill)
                if count is None:
                    return
                backup_path = None
                self.code_block_target = None
                self._reset_code_batch()
            elif replacing and not self._confirm_replace_with_diff(source, start, old_count, code):
                return
            self._record_history(source, "replace code block" if replacing else "insert code")
            self._manual_code_idx.clear()           # body indexes shift after an edit
            self._manual_not_code_idx.clear()
            if replacing and not batch_done:
                count, backup_path = self._write_replaced_block(
                    source, start, old_count, code, out, theme, font_name, size, fill)
            elif self.place_var.get() == "replace":
                count, backup_path = self._write_replaced_paragraph(
                    source, inserted_at, code, out, font_name, size)
            else:
                count, backup_path = self._write_new_block(
                    doc, code, inserted_at, out, theme, font_name, size, fill)
        except Exception as exc:
            messagebox.showerror(i18n._('Insert failed'), str(exc))
            return

        target = out or source
        if out:
            self._activate_document(target, keep_history=True)
            self.mode_var.set("backup")
            self.out_var.set("")
        else:
            self.last_output = None
            # doc_var keeps showing the original path; source may be the
            # session working copy, which refresh() reads through.
            self.code_block_target = None
            self._update_code_block_state()
            self.refresh()
        extra = ""
        if backup_path and not str(backup_path).startswith(sessions_root()):
            # A session working-copy backup lives in the crash-recovery scratch
            # folder; naming it would show an internal temp path to the user.
            extra = "\nBackup saved as " + backup_path
        if batch_done:
            messagebox.showinfo(i18n._('Done'), i18n._('Replaced %d code blocks%s') % (batch_blocks, extra))
            self.status.set(i18n._('Replaced %d code blocks') % batch_blocks)
        elif replacing:
            messagebox.showinfo(
                i18n._('Done'), i18n._('Replaced code block #%d with %d highlighted lines%s')
                % (start, count, extra))
            self.status.set(i18n._('Replaced code block #%d (%d lines)') % (start, count))
            self.select_row(min(start + 1, len(self.rows) - 1), scroll=True)
            return
        if self.place_var.get() == "replace":
            messagebox.showinfo(i18n._('Done'), i18n._('Replaced paragraph #%d with inserted content%s')
                                % (inserted_at, extra))
            self.status.set(i18n._('Replaced paragraph #%d') % inserted_at)
            self.select_row(inserted_at, scroll=True)
            return
        messagebox.showinfo(i18n._('Done'), i18n._('Inserted %d highlighted lines after paragraph #%d\ninto %s%s')
                            % (count, inserted_at, self._display_path(target), extra))
        self.status.set(i18n._('Inserted %d lines into %s') % (count, os.path.basename(target)))
        self.select_row(inserted_at + 1, scroll=True)


def main():
    try:
        App().mainloop()
    except tk.TclError as exc:
        print("Cannot start the GUI (no display available?):", exc)
        print("Use the command-line tool instead:")
        print("  python3 insert_highlighted_code.py --list report.docx")


if __name__ == "__main__":
    main()
