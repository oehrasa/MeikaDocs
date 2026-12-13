"""UI localization: catalog lookup, wrapped slices, persistence, coverage."""
import ast
import glob
import os

from meikadocs import i18n
from meikadocs.settings import load_settings
from test_gui_editor_undo import ready_app
from test_preview_ux import _docx_with_code

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYMBOLS = {"+", "-", "×", "▶", "◀"}


def _wrapped_sources():
    sources = set()
    for path in glob.glob(os.path.join(ROOT, "meikadocs", "**", "*.py"), recursive=True):
        for node in ast.walk(ast.parse(open(path, encoding="utf-8").read())):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr == "_" and isinstance(node.func.value, ast.Name) \
                    and node.func.value.id == "i18n" and node.args \
                    and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                sources.add(node.args[0].value)
    return sources


def test_every_wrapped_source_has_both_translations():
    sources = _wrapped_sources()
    assert sources, "no wrapped strings found"
    for code in ("id", "zh_CN"):
        missing = sorted(s for s in sources if s not in i18n.CATALOGS[code])
        assert not missing, (code, missing[:5])
    unused = sorted(set(i18n.CATALOGS["id"]) - sources)
    assert not unused, unused[:5]


def test_no_unwrapped_user_visible_literals():
    """A new text=/title=/label=, tooltip, status or messagebox literal must be wrapped."""
    offenders = []
    for path in glob.glob(os.path.join(ROOT, "meikadocs", "**", "*.py"), recursive=True):
        for node in ast.walk(ast.parse(open(path, encoding="utf-8").read())):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else \
                (fn.id if isinstance(fn, ast.Name) else "?")
            values = []
            for kw in node.keywords:
                if kw.arg in ("text", "title", "label") \
                        and isinstance(kw.value, ast.Constant) \
                        and isinstance(kw.value.value, str):
                    values.append(kw.value.value)
            if name == "title" and isinstance(fn, ast.Attribute) and node.args \
                    and isinstance(node.args[0], ast.Constant):
                values.append(node.args[0].value)
            if name == "_tip" and len(node.args) >= 2 \
                    and isinstance(node.args[1], ast.Constant):
                values.append(node.args[1].value)
            for value in values:
                if value.strip() and value not in SYMBOLS:
                    offenders.append((path, node.lineno, value))
    assert not offenders, offenders[:5]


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


def test_language_switch_retranslates_toolbar_menus_and_settings(tmp_path):
    app = ready_app(tmp_path)
    try:
        app.show_editor_settings()
        app.update()
        app.ui_language_name_var.set("Bahasa Indonesia")
        app._on_ui_language()
        app.update()
        assert app.fold_check.cget("text") == "Lipat kode"
        assert app.preview_menu.entrycget(0, "label") == "Salin"
        assert app.more_menu.entrycget(app.menu_index["editor"], "label") == "Pengaturan editor…"
        texts = set()

        def collect(widget):
            try:
                texts.add(widget.cget("text"))
            except Exception:
                pass
            for child in widget.winfo_children():
                collect(child)

        collect(app)
        assert "Label blok terlipat tebal" in texts, sorted(t for t in texts if t)
        app.ui_language_name_var.set("English")
        app._on_ui_language()
        app.update()
        assert app.fold_check.cget("text") == "Fold code"
        assert app.preview_menu.entrycget(0, "label") == "Copy"
    finally:
        i18n.set_language("en")
        app.destroy()


def test_folded_label_is_translated_in_the_preview(tmp_path):
    app = _docx_with_code(tmp_path)
    try:
        app.fold_var.set(True)
        app._on_fold_changed()
        app.update()
        assert "CODE BLOCK" in app.preview.get("1.0", "end")
        app.ui_language_name_var.set("Bahasa Indonesia")
        app._on_ui_language()
        app.update()
        # no manual rebuild: the language switch itself must refresh the preview text
        assert "BLOK KODE" in app.preview.get("1.0", "end")
    finally:
        i18n.set_language("en")
        app.destroy()


def test_placeholder_types_are_preserved_in_both_catalogs():
    import re

    def types(text):
        return re.findall(r"%[#0\- +]*\d*(?:\.\d+)?([diouxXeEfFgGcrsa%])", text)

    for code in ("id", "zh_CN"):
        for source, translated in i18n.CATALOGS[code].items():
            assert types(source) == types(translated), (code, source, translated)


def test_zh_inserted_lines_message_keeps_argument_order():
    key = "Inserted %d highlighted lines after paragraph #%d\ninto %s%s"
    text = i18n.CATALOGS["zh_CN"][key] % (3, 12, "report.docx", "")
    assert text.index("3 行") < text.index("#12"), text
    text_id = i18n.CATALOGS["id"][key] % (3, 12, "report.docx", "")
    assert text_id.index("3 baris") < text_id.index("#12"), text_id


def test_preview_action_buttons_survive_language_round_trip(tmp_path):
    app = ready_app(tmp_path)
    try:
        english = [b.cget("text") for b in app.preview_action_btns]
        for name in ("Bahasa Indonesia", "中文（简体）", "English"):
            app.ui_language_name_var.set(name)
            app._on_ui_language()
            app.update()
        assert [b.cget("text") for b in app.preview_action_btns] == english
    finally:
        i18n.set_language("en")
        app.destroy()


def test_placement_combobox_shows_localized_labels_but_stores_tokens(tmp_path):
    app = ready_app(tmp_path)
    try:
        assert app.place_var.get() == "after"
        assert app.place_display_var.get() == "After"
        app.place_display_var.set("Before")
        app.place_box.event_generate("<<ComboboxSelected>>")
        app.update()
        assert app.place_var.get() == "before"
        app.ui_language_name_var.set("Bahasa Indonesia")
        app._on_ui_language()
        app.update()
        assert "Sebelum" in app.place_box.cget("values")
        assert app.place_display_var.get() == "Sebelum"
        assert app.place_var.get() == "before"
    finally:
        i18n.set_language("en")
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
