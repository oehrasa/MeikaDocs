"""UI localization: catalog lookup, the first wrapped slice, persistence."""
from meikadocs import i18n
from meikadocs.settings import load_settings
from test_gui_editor_undo import ready_app


def test_catalog_lookup_and_english_fallback():
    try:
        i18n.set_language("en")
        assert i18n._("Save") == "Save"
        assert i18n._("not translated") == "not translated"
        i18n.set_language("id")
        assert i18n._("Save") == "Simpan"
        i18n.set_language("zh_CN")
        assert i18n._("Save") == "保存"
        i18n.set_language("xx")             # unknown -> English
        assert i18n._("Save") == "Save"
    finally:
        i18n.set_language("en")


def test_language_setting_changes_the_main_actions_and_persists(tmp_path):
    app = ready_app(tmp_path)
    try:
        app.ui_language_name_var.set("Bahasa Indonesia")
        app._on_ui_language()
        assert app.save_btn.cget("text") == "Simpan"
        assert app.quit_btn.cget("text") == "Keluar"
        assert load_settings().get("ui_language") == "id"
    finally:
        app.destroy()


def test_saved_language_is_applied_at_startup(tmp_path):
    first = ready_app(tmp_path)
    try:
        first.ui_language_name_var.set("中文（简体）")
        first._on_ui_language()
    finally:
        first.destroy()
    second = ready_app(tmp_path)
    try:
        assert second.save_btn.cget("text") == "保存"
    finally:
        second.destroy()
