"""Settings lifecycle: every persisted var saves on toggle and resets to default."""
from tkinter import messagebox

from meikadocs import i18n
from meikadocs.settings import load_settings
from test_editor_advanced import ready_app


def test_batch_toggles_persist_without_another_save(tmp_path):
    app = ready_app(tmp_path)
    try:
        app.batch_insert_var.set(True)
        app.batch_headers_var.set(False)
        app.update()
        saved = load_settings()
        assert saved.get("batch_insert") is True, saved
        assert saved.get("batch_headers") is False, saved
    finally:
        app.destroy()


def test_reset_restores_newer_settings_and_they_stay_reset(tmp_path):
    app = ready_app(tmp_path)
    try:
        app.bold_code_var.set(True)
        app.bold_fold_label_var.set(False)
        app.batch_insert_var.set(True)
        app.batch_headers_var.set(False)
        app.code_label_color_var.set("#123456")
        app.code_label_auto_var.set(False)
        app.ui_language_name_var.set("Bahasa Indonesia")
        app._on_ui_language()
        app.save_settings()
        original = messagebox.askyesno
        messagebox.askyesno = lambda *a, **k: True
        try:
            app.reset_settings()
        finally:
            messagebox.askyesno = original
        app.update()
        assert app.bold_code_var.get() is False
        assert app.bold_fold_label_var.get() is True
        assert app.batch_insert_var.get() is False
        assert app.batch_headers_var.get() is True
        assert app.code_label_color_var.get() == "auto"
        assert app.code_label_auto_var.get() is True
        assert app.ui_language_name_var.get() == "English"
        assert i18n.get_language() == "en"
        # a later save (caused by any traced var) must not resurrect old values
        app.backup_var.set(False)
        app.update()
        saved = load_settings()
        assert saved.get("bold_code") is False, saved
        assert saved.get("bold_fold_label") is True, saved
        assert saved.get("batch_insert") is False, saved
        assert saved.get("batch_headers") is True, saved
        assert saved.get("code_label_color") == "auto", saved
        assert saved.get("ui_language") == "en", saved
    finally:
        i18n.set_language("en")
        app.destroy()
