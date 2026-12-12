"""Small reusable Tk widgets for the MeikaDocs GUI."""
import tkinter as tk


class Tooltip:
    """Small hover help for a widget."""

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.window = None
        self.after_id = None
        self.pending_xy = None
        widget.bind("<Enter>", self.schedule_show)
        widget.bind("<Leave>", self.hide)

    def schedule_show(self, event=None):
        """Delay showing so passing over a menu cannot flash a tooltip."""
        self.hide()
        x = getattr(event, "x_root", 0)
        y = getattr(event, "y_root", 0)
        if x <= 0 or y <= 0:
            x, y = self.widget.winfo_pointerx(), self.widget.winfo_pointery()
        if x <= 0 or y <= 0:
            return
        self.pending_xy = (x, y)
        try:
            self.after_id = self.widget.after(350, self.show)
        except Exception:
            self.show()

    def show(self, event=None):
        self.after_id = None
        if self.window is not None:
            return
        if self.pending_xy:
            x, y = self.pending_xy
        else:
            x = getattr(event, "x_root", 0)
            y = getattr(event, "y_root", 0)
        if x <= 0 or y <= 0:
            return
        x += 16
        y += 18

        # Create hidden: a fresh Toplevel would otherwise flash at (0,0)
        # before wm_geometry is applied.
        self.window = tk.Toplevel(self.widget)
        self.window.withdraw()
        self.window.wm_overrideredirect(True)
        label = tk.Label(self.window, text=self.text, justify="left",
                         wraplength=320, background="#ffffe0", relief="solid",
                         borderwidth=1, font=("TkDefaultFont", 9), padx=5, pady=3)
        label.pack()
        self.window.update_idletasks()

        width = self.window.winfo_reqwidth()
        height = self.window.winfo_reqheight()
        screen_x = self.widget.winfo_screenwidth()
        screen_y = self.widget.winfo_screenheight()
        if x + width > screen_x:
            x = max(0, screen_x - width - 4)
        if y + height > screen_y:
            y = max(0, screen_y - height - 4)
        self.window.wm_geometry("+%d+%d" % (x, y))
        self.window.deiconify()

    def hide(self, event=None):
        if self.after_id is not None:
            try:
                self.widget.after_cancel(self.after_id)
            except Exception:
                pass
            self.after_id = None
        self.pending_xy = None
        if self.window is not None:
            self.window.destroy()
            self.window = None
