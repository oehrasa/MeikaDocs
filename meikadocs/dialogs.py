"""Toplevel dialogs for the MeikaDocs GUI."""
import os
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from meikadocs import i18n
from meikadocs.engine import document as engine
from meikadocs.settings import default_font
from meikadocs.text_utils import _where
from meikadocs.widgets import Tooltip

NUMBERING_LABELS = [
    ("None", None),
    ("Keep existing", "keep"),
    ("Continue previous", "continue"),
    ("1. 2. 3.", "decimal"),
    ("1) 2) 3)", "1)"),
    ("(a) (b) (c)", "(a)"),
    ("a. b. c.", "a."),
    ("a) b) c)", "lowerLetter"),
    ("A. B. C.", "A."),
    ("A) B) C)", "upperLetter"),
    ("i) ii) iii)", "lowerRoman"),
    ("I. II. III.", "upperRoman"),
    ("1 / 1.1 / 1.1.1 (legal)", "legal"),
    ("• bullet", "bullet"),
]
NUMBERING_MAP = dict(NUMBERING_LABELS)
FORMAT_TO_LABEL = {value: label for label, value in NUMBERING_LABELS
                   if value not in (None, "keep", "continue")}


class StructuredDialog(tk.Toplevel):
    """Compose headings and numbered items in one insertion."""

    def __init__(self, parent, doc, insert_at, styles, info=None, style_info=None):
        super().__init__(parent)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.parent_app = parent
        self.doc = doc
        self.insert_at = insert_at
        self.styles = styles
        self.info = info or {}
        self.style_info = style_info or {}
        self.row_frames = []
        self.tooltips = {}
        self.title(i18n._('Structured text — headings and lists'))
        self.geometry("740x560")
        self.minsize(640, 430)
        self.transient(parent)
        self._build()
        self.add_row({"style": "Normal", "numbering": "A) B) C)", "level": "1"})
        self._apply_mode()

    def _tip(self, widget, text):
        self.tooltips[widget] = text
        Tooltip(widget, text)
        return widget

    def _build(self):
        ttk.Label(self, text=i18n._('Edit the paragraph you selected, or insert new paragraphs after it. '
                                    'Rows are applied in order.'),
                  wraplength=700).pack(anchor="w", padx=12, pady=(10, 4))

        mode_bar = ttk.Frame(self)
        mode_bar.pack(fill="x", padx=12)
        self.mode_var = tk.StringVar(value="edit")
        self._tip(ttk.Radiobutton(mode_bar, text=i18n._('Edit selected paragraph'),
                                  variable=self.mode_var, value="edit",
                                  command=self._apply_mode),
                  i18n._('Restyle or rewrite the paragraph you clicked in the preview')
                  ).pack(side="left")
        self._tip(ttk.Radiobutton(mode_bar, text=i18n._('Insert new paragraphs'),
                                  variable=self.mode_var, value="insert",
                                  command=self._apply_mode),
                  i18n._('Add rows as new paragraphs at the chosen insertion point')
                  ).pack(side="left", padx=12)

        style_bar = ttk.LabelFrame(self, text=i18n._(' Text style '), padding=6)
        style_bar.pack(fill="x", padx=12)
        font_list = ["Consolas", "Courier New", "DejaVu Sans Mono",
                     "Liberation Mono", "Menlo", "Times New Roman",
                     "Calibri", "Arial"]
        ttk.Label(style_bar, text=i18n._('Body font:')).grid(row=0, column=0, sticky="w", padx=(0, 5))
        self.font_var = tk.StringVar(value=self.parent_app.font_var.get() or default_font())
        self._tip(ttk.Combobox(style_bar, textvariable=self.font_var, width=20,
                               values=font_list),
                  i18n._('Font used for body/list rows')).grid(row=0, column=1)
        ttk.Label(style_bar, text=i18n._('Size (pt):')).grid(row=0, column=2, sticky="w", padx=(14, 5))
        self.size_var = tk.StringVar(value=self.parent_app.size_var.get())
        self._tip(ttk.Spinbox(style_bar, from_=8, to=24, textvariable=self.size_var, width=5),
                  i18n._('Font size in points for body/list rows')).grid(row=0, column=3)
        self.bold_var = tk.BooleanVar(value=True)
        self._tip(ttk.Checkbutton(style_bar, text=i18n._('Bold headings'), variable=self.bold_var),
                  i18n._('Make heading rows bold')).grid(row=0, column=4, sticky="w", padx=(14, 0))

        ttk.Label(style_bar, text=i18n._('Heading font:')).grid(row=1, column=0, sticky="w", padx=(0, 5), pady=(6, 0))
        self.heading_font_var = tk.StringVar(value="")
        self._tip(ttk.Combobox(style_bar, textvariable=self.heading_font_var, width=20,
                               values=font_list),
                  i18n._('Fallback font for headings when not matching the document style')
                  ).grid(row=1, column=1, pady=(6, 0))
        ttk.Label(style_bar, text=i18n._('Size (pt):')).grid(row=1, column=2, sticky="w", padx=(14, 5), pady=(6, 0))
        self.heading_size_var = tk.StringVar(value="")
        self._tip(ttk.Spinbox(style_bar, from_=8, to=24,
                              textvariable=self.heading_size_var, width=5),
                  i18n._('Fallback heading size in points')
                  ).grid(row=1, column=3, pady=(6, 0))
        self.use_style_var = tk.BooleanVar(value=True)
        self._tip(ttk.Checkbutton(style_bar, text=i18n._('Match heading style'),
                                  variable=self.use_style_var),
                  i18n._("Use the document's Heading style font and size (e.g. Heading 4 = 13 pt)")
                  ).grid(row=1, column=4, sticky="w", padx=(14, 0), pady=(6, 0))

        ttk.Label(style_bar, text=i18n._('Color:')).grid(row=2, column=0, sticky="w", padx=(0, 5), pady=(6, 0))
        self.color_var = tk.StringVar(value="")
        self._tip(ttk.Entry(style_bar, textvariable=self.color_var, width=12),
                  i18n._('Optional text colour as six hex digits, without #')
                  ).grid(row=2, column=1, sticky="w", pady=(6, 0))
        ttk.Label(style_bar, text=i18n._('optional hex, no #'), foreground="#666666"
                  ).grid(row=2, column=2, columnspan=3, sticky="w", padx=(10, 0), pady=(6, 0))

        head = ttk.Frame(self)
        head.pack(fill="x", padx=12, pady=(10, 2))
        for label, width in ((i18n._("Text"), 36), (i18n._("Style"), 14),
                             (i18n._("Numbering"), 16), (i18n._("Level"), 5)):
            ttk.Label(head, text=label, width=width, anchor="w").pack(side="left", padx=4)
        ttk.Label(head, text="", width=3).pack(side="left")

        area = ttk.Frame(self)
        area.pack(fill="both", expand=True, padx=12, pady=4)
        self.row_canvas = tk.Canvas(area, highlightthickness=0)
        sb = ttk.Scrollbar(area, orient="vertical", command=self.row_canvas.yview)
        self.row_canvas.configure(yscrollcommand=sb.set)
        self.rows_frame = ttk.Frame(self.row_canvas)
        self.canvas_window = self.row_canvas.create_window(
            (0, 0), window=self.rows_frame, anchor="nw")
        self.row_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.rows_frame.bind(
            "<Configure>", lambda e: self.row_canvas.configure(scrollregion=self.row_canvas.bbox("all")))
        self.row_canvas.bind(
            "<Configure>", lambda e: self.row_canvas.itemconfigure(self.canvas_window, width=e.width))

        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=12, pady=(4, 10))
        self.add_btn = self._tip(ttk.Button(buttons, text=i18n._('Add row'),
                                            command=self.add_row),
                                 i18n._('Add another paragraph row'))
        self.add_btn.pack(side="left")
        self._tip(ttk.Button(buttons, text=i18n._('Apply'), command=self.insert),
                  i18n._('Apply this edit or these insertions; save from the main window')
                  ).pack(side="left", padx=8)
        self._tip(ttk.Button(buttons, text=i18n._('Cancel'), command=self.destroy),
                  i18n._('Close without applying')).pack(side="left")

    def _apply_mode(self):
        editing = self.mode_var.get() == "edit"
        self.add_btn.configure(state="disabled" if editing else "normal")
        if editing:
            for row in self.row_frames[1:]:
                row[0].destroy()
            self.row_frames = self.row_frames[:1]
            if not self.row_frames:
                return
            row0 = self.row_frames[0]
            _, text, style, numbering, level = row0[:5]
            start_widget = row0[5] if len(row0) > 5 else None
            text.delete(0, "end")
            text.insert(0, self.info.get("text", ""))
            current_style = self.info.get("style") or "Normal"
            if current_style not in self.styles:
                current_style = "Normal"
            style.set(current_style)
            if self.info.get("num_id") and self.info["num_id"] != "0":
                numbering.set(FORMAT_TO_LABEL.get(self.info.get("format"), "Keep existing"))
            else:
                numbering.set("None")
            level.set(str(int(self.info.get("level", 0)) + 1))
            if start_widget:
                start_widget.set(str(self.info.get("start", 1)))
        elif self.row_frames:
            self.row_frames[0][3].set("A) B) C)")

    def add_row(self, values=None):
        values = values or {}
        f = ttk.Frame(self.rows_frame)
        f.pack(fill="x", pady=2)
        text = ttk.Entry(f, width=36)
        text.insert(0, values.get("text", ""))
        text.pack(side="left", padx=4)
        style = self._tip(ttk.Combobox(f, values=self.styles, width=14,
                                       state="readonly"),
                          i18n._('Paragraph style: Normal or a heading style from the document'))
        style.set(values.get("style", "Normal"))
        style.pack(side="left", padx=4)
        numbering = self._tip(
            ttk.Combobox(f, values=[label for label, _ in NUMBERING_LABELS],
                         width=16, state="readonly"),
            i18n._('Numbering format: None, Keep existing, Continue previous, or a list style'))
        numbering.set(values.get("numbering", "None"))
        numbering.pack(side="left", padx=4)
        level = self._tip(ttk.Spinbox(f, from_=1, to=4, width=4),
                          i18n._('List level 1–4'))
        level.set(values.get("level", "1"))
        level.pack(side="left", padx=4)
        ttk.Label(f, text=i18n._('Start')).pack(side="left", padx=(4, 0))
        start = self._tip(ttk.Spinbox(f, from_=1, to=999, width=4),
                          i18n._('Start number for a new list (default 1)'))
        start.set(str(values.get("start", 1)))
        start.pack(side="left", padx=2)
        ttk.Button(f, text="×", width=3, command=lambda: self.remove_row(f)).pack(side="left")
        self.row_frames.append((f, text, style, numbering, level, start))

    def remove_row(self, frame):
        for i, row in enumerate(self.row_frames):
            if row[0] is frame:
                frame.destroy()
                self.row_frames.pop(i)
                return

    def _font_size(self, style):
        """Return (font, half-point size) suitable for this row's style."""
        body_font = self.font_var.get().strip() or default_font()
        body_size = int(self.size_var.get()) * 2
        heading = bool(style and style.startswith("Heading"))
        if heading and self.use_style_var.get():
            font, size = self.style_info.get(style, (None, None))
            return (font or self.heading_font_var.get().strip() or body_font,
                    size or (int(self.heading_size_var.get() or self.size_var.get()) * 2))
        if heading:
            return (self.heading_font_var.get().strip() or body_font,
                    int(self.heading_size_var.get() or self.size_var.get()) * 2)
        return body_font, body_size

    def _gather(self):
        blocks = []
        for row in self.row_frames:
            _, text, style, numbering, level = row[:5]
            start_widget = row[5] if len(row) > 5 else None
            value = text.get().strip()
            if not value:
                continue
            style_id = None if style.get() == "Normal" else style.get()
            font, size = self._font_size(style_id)
            try:
                start = int(start_widget.get()) if start_widget else 1
            except Exception:
                start = 1
            blocks.append({
                "text": value,
                "style": style_id,
                "numbering": NUMBERING_MAP.get(numbering.get()),
                "level": int(level.get()) - 1,
                "font": font,
                "size": size,
                "start": max(1, start),
            })
        return blocks

    def insert(self):
        """Apply the chosen edit or insertions."""
        blocks = self._gather()
        if not blocks:
            messagebox.showwarning(i18n._('Structured text'), i18n._('Add at least one non-empty row.'))
            return
        editing = self.mode_var.get() == "edit"
        try:
            color = self.color_var.get().strip().lstrip("#") or None
            if color and len(color) != 6:
                raise ValueError("Color must be a 6-digit hex value")
            target = self.parent_app._output_target() or self.doc
            self.parent_app._record_history(
                target, "edit paragraph" if editing else "insert structured text")
            if editing:
                block = blocks[0]
                text_to_apply = (None if block["text"] == self.info.get("text")
                                 else block["text"])
                _, backup_path = engine.edit_paragraph(
                    self.parent_app._current_document_path(), self.insert_at, text=text_to_apply,
                    style=block["style"], numbering=block["numbering"],
                    level=block["level"], font=block["font"], size=block["size"],
                    bold=self.bold_var.get(), color=color,
                    out=self.parent_app._output_target(),
                    backup=self.parent_app.backup_var.get())
                count = None
                summary = "Edited paragraph #%d" % self.insert_at
            else:
                count, backup_path = engine.insert_structured(
                    self.parent_app._current_document_path(), self.insert_at, blocks,
                    out=self.parent_app._output_target(),
                    backup=self.parent_app.backup_var.get(),
                    font=self.font_var.get().strip() or default_font(),
                    size=int(self.size_var.get()) * 2,
                    bold_headings=self.bold_var.get(), color=color,
                    position=self.parent_app.place_var.get())
                summary = "Inserted %d structured paragraph(s)" % count
        except Exception as exc:
            messagebox.showerror(i18n._('Structured text'), str(exc))
            return

        self.parent_app.last_output = self.parent_app._output_target() or self.doc
        self.destroy()
        self.parent_app.status.set(summary)
        self.parent_app.refresh()
        if editing:
            self.parent_app.select_row(self.insert_at)
        else:
            self.parent_app.select_row(min(self.insert_at + count,
                                           len(self.parent_app.rows) - 1))


class PdfBlockDialog(tk.Toplevel):
    """Pick one of the code blocks found in a PDF."""

    def __init__(self, parent, blocks, filename):
        super().__init__(parent)
        self.blocks = blocks
        self.choice = None
        self.title("Code in " + filename)
        self.geometry("720x380")
        self.transient(parent)
        ttk.Label(self, text="%d code blocks found. Double-click or press Load to use one." % len(blocks),
                  padding=(12, 10, 12, 4)).pack(anchor="w")
        frame = ttk.Frame(self, padding=(12, 0))
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=("pages", "language", "lines", "first"),
                                 show="headings", height=10)
        markdown = bool(blocks) and "line_start" in blocks[0]
        for col, text, width in (("pages", "Lines" if markdown else "Pages", 70), ("language", "Language", 90),
                                 ("lines", "Lines", 60), ("first", "First line", 440)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w")
        self.tree.pack(side="left", fill="both", expand=True)
        for i, b in enumerate(blocks):
            pages = _where(b).replace("line ", "").replace("p", "")
            self.tree.insert("", "end", iid=str(i), values=(
                pages, b["language"], len(b["text"].splitlines()), b["first_line"][:70]))
        # the longest block is usually the one wanted
        best = max(range(len(blocks)), key=lambda i: len(blocks[i]["text"]))
        self.tree.selection_set(str(best))
        self.tree.focus(str(best))
        self.tree.bind("<Double-1>", lambda _e: self.accept())
        self.bind("<Return>", lambda _e: self.accept())
        self.bind("<Escape>", lambda _e: self.destroy())
        bar = ttk.Frame(self, padding=12)
        bar.pack(fill="x")
        ttk.Button(bar, text=i18n._('Load'), command=self.accept).pack(side="left")
        ttk.Button(bar, text=i18n._('Cancel'), command=self.destroy).pack(side="left", padx=8)
        self.grab_set()

    def accept(self):
        sel = self.tree.selection()
        if sel:
            self.choice = int(sel[0])
            self.destroy()


class BackupDialog(tk.Toplevel):
    """List retained backups and restore a chosen one."""

    def __init__(self, parent, target, backups):
        super().__init__(parent)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.parent_app = parent
        self.target = target
        self.backups = backups
        self.title("Backups — " + os.path.basename(target))
        self.geometry("660x360")
        self.transient(parent)

        ttk.Label(self, text=i18n._('Newest first. Restoring keeps a snapshot of the current file.'),
                  padding=(12, 10, 12, 4)).pack(anchor="w")
        frame = ttk.Frame(self, padding=(12, 0))
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=("name", "when", "label"),
                                 show="headings", height=10)
        for col, text, width in (("name", "Backup file", 300),
                                 ("when", "Saved", 160), ("label", "Label", 130)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        import datetime
        for i, item in enumerate(backups):
            when = datetime.datetime.fromtimestamp(item["time"]).strftime("%Y-%m-%d %H:%M:%S")
            self.tree.insert("", "end", iid=str(i),
                             values=(item["name"], when, item["label"]))

        bar = ttk.Frame(self, padding=12)
        bar.pack(fill="x")
        ttk.Button(bar, text=i18n._('Restore selected'), command=self.restore).pack(side="left")
        ttk.Button(bar, text=i18n._('Cancel'), command=self.destroy).pack(side="left", padx=8)

    def restore(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning(i18n._('Backups'), i18n._('Choose a backup first.'))
            return
        item = self.backups[int(sel[0])]
        if not messagebox.askyesno(
                i18n._('Restore'), "Replace the current document with\n" + item["name"] + "?"):
            return
        self.parent_app._record_history(self.target, "restore backup")
        try:
            engine.copy_document(item["path"], self.target)
        except Exception as exc:
            messagebox.showerror(i18n._('Restore'), str(exc))
            return
        self.parent_app.last_output = self.target
        self.parent_app.refresh()
        self.parent_app.status.set(i18n._('Restored %s') % item["name"])
        self.destroy()


class ReplaceDialog(tk.Toplevel):
    """Find/replace across the document text."""

    def __init__(self, parent):
        super().__init__(parent)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.parent_app = parent
        self.title(i18n._('Replace text'))
        self.geometry("420x190")
        self.transient(parent)
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=i18n._('Find:')).grid(row=0, column=0, sticky="w")
        self.find_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.find_var, width=36).grid(row=0, column=1, pady=3)
        ttk.Label(f, text=i18n._('Replace with:')).grid(row=1, column=0, sticky="w")
        self.replace_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.replace_var, width=36).grid(row=1, column=1, pady=3)
        self.case_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text=i18n._('Match case'), variable=self.case_var
                        ).grid(row=2, column=1, sticky="w", pady=4)
        bar = ttk.Frame(f)
        bar.grid(row=3, column=0, columnspan=2, pady=(10, 0))
        ttk.Button(bar, text=i18n._('Replace all'), command=self.apply).pack(side="left")
        ttk.Button(bar, text=i18n._('Cancel'), command=self.destroy).pack(side="left", padx=8)

    def apply(self):
        old = self.find_var.get()
        if not old:
            messagebox.showwarning(i18n._('Replace'), i18n._('Enter text to find.'))
            return
        parent = self.parent_app
        source = parent.last_output or parent.doc_var.get().strip()
        parent._record_history(source, "replace text")
        try:
            changed, backup_path = engine.replace_text(
                source, old, self.replace_var.get(),
                out=parent._output_target(), backup=parent.backup_var.get(),
                match_case=self.case_var.get())
        except Exception as exc:
            messagebox.showerror(i18n._('Replace'), str(exc))
            return
        parent.last_output = parent._output_target() or source
        parent.refresh()
        parent.status.set(i18n._('Replaced %d text node(s)') % changed)
        self.destroy()


class TableCellDialog(tk.Toplevel):
    """Work with paragraphs inside document tables."""

    def __init__(self, parent, source, cells):
        super().__init__(parent)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.parent_app = parent
        self.source = source
        self.cells = cells
        self.title("Table cells — " + os.path.basename(source))
        self.geometry("620x420")
        self.transient(parent)
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(f, columns=("cell", "text"), show="headings", height=10)
        self.tree.heading("cell", text=i18n._('Table / row / cell / para'))
        self.tree.heading("text", text=i18n._('Text'))
        self.tree.column("cell", width=150, anchor="w")
        self.tree.column("text", anchor="w")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for i, cell in enumerate(cells):
            loc = cell["location"]
            self.tree.insert("", "end", iid=str(i),
                             values=("%d / %d / %d / %d" % loc, cell["text"][:80]))
        self.tree.selection_set("0")

        form = ttk.LabelFrame(self, text=i18n._(' Replace selected cell paragraph '), padding=8)
        form.pack(fill="x", padx=12, pady=8)
        self.text_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.text_var, width=52).pack(side="left", padx=(0, 8))
        self.style_var = tk.StringVar(value="Normal")
        ttk.Combobox(form, textvariable=self.style_var, values=["Normal", "Heading4"],
                     width=12, state="readonly").pack(side="left")

        bar = ttk.Frame(self, padding=12)
        bar.pack(fill="x")
        ttk.Button(bar, text=i18n._('Insert code here'), command=self.insert_code).pack(side="left")
        ttk.Button(bar, text=i18n._('Replace text'), command=self.replace_text).pack(side="left", padx=8)
        ttk.Button(bar, text=i18n._('Cancel'), command=self.destroy).pack(side="left")

    def selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning(i18n._('Table cell'), i18n._('Select a cell paragraph first.'))
            return None
        return self.cells[int(sel[0])]["location"]

    def insert_code(self):
        location = self.selected()
        if location is None:
            return
        parent = self.parent_app
        try:
            code = parent._code()
            theme, font, size, fill = parent._style()
            parent._record_history(self.source, "insert code in table cell")
            count, _ = engine.table_insert_code(
                parent._current_document_path(), location, code, out=parent._output_target(),
                theme=theme, font=font, size=size, fill=fill,
                backup=parent.backup_var.get(), language=parent.lang_var.get())
        except Exception as exc:
            messagebox.showerror(i18n._('Table cell'), str(exc))
            return
        parent.last_output = parent._output_target() or self.source
        parent.refresh()
        parent.status.set(i18n._('Inserted %d line(s) in table cell') % count)
        self.destroy()

    def replace_text(self):
        location = self.selected()
        if location is None:
            return
        parent = self.parent_app
        style = None if self.style_var.get() == "Normal" else self.style_var.get()
        try:
            parent._record_history(self.source, "replace table cell text")
            out = parent._output_target()
            engine.table_edit_paragraph(
                parent._current_document_path(), location, text=self.text_var.get(), style=style,
                numbering=None, font=parent.font_var.get(),
                size=int(parent.size_var.get()) * 2, backup=parent.backup_var.get(),
                out=out)
        except Exception as exc:
            messagebox.showerror(i18n._('Table cell'), str(exc))
            return
        parent.last_output = out or self.source
        if out:
            parent._activate_document(out, keep_history=True)
        parent.refresh()
        parent.status.set(i18n._('Replaced table cell paragraph'))
        self.destroy()


class PagePreviewWindow(tk.Toplevel):
    """Show PDF-rendered pages of the document (opt-in)."""

    def __init__(self, parent, images):
        super().__init__(parent)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.title("Page preview — %d page(s)" % len(images))
        self.geometry("900x700")
        self.transient(parent)
        self.photos = []
        canvas = tk.Canvas(self, background="#555555", highlightthickness=0)
        bar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        y = 12
        widest = 0
        for path in images:
            image = Image.open(path)
            photo = ImageTk.PhotoImage(image)
            self.photos.append(photo)
            canvas.create_image(12, y, anchor="nw", image=photo)
            widest = max(widest, image.width)
            y += image.height + 24
        canvas.configure(scrollregion=(0, 0, widest + 24, y))
