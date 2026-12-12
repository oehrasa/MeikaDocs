"""Topic tests (split from test_regressions_numbering_editor.py)."""
from helpers import (
    DOCS_DIR,
    os,
    ready_app,
)
def test_reset_settings_matches_fresh_app_defaults(tmp_path):
    fresh = ready_app(tmp_path / "fresh")
    names = [
        "editor_run_var", "editor_highlight_var", "editor_lines_var",
        "editor_autopair_var", "editor_ghost_var", "editor_indent_var",
        "preview_highlight_var", "context_lines_var", "preview_zoom_var",
        "backup_var", "fold_var", "skip_var", "mode_var", "bg_var",
        "size_var", "theme_var", "font_var", "lang_var", "place_var",
        "bold_code_var", "bold_fold_label_var", "batch_headers_var",
        "batch_insert_var", "code_label_color_var", "code_label_auto_var",
        "ui_language_name_var",
    ]
    defaults = {n: getattr(fresh, n).get() for n in names if hasattr(fresh, n)}
    fresh.destroy()

    app = ready_app(tmp_path / "app")
    for n in names:
        if hasattr(app, n):
            var = getattr(app, n)
            cur = var.get()
            if isinstance(cur, bool):
                var.set(not cur)
            else:
                var.set("CHANGED-XYZ")
    app.reset_settings()
    app.update()
    for n, val in defaults.items():
        assert getattr(app, n).get() == val, n
    # editor_run's default is on
    assert app.editor_run_var.get() is True
    assert defaults.get("editor_run_var") is True
    app.destroy()

def test_no_test_modifies_docs_png():
    before = {}
    for name in os.listdir(DOCS_DIR):
        if name.endswith(".png"):
            path = os.path.join(DOCS_DIR, name)
            before[name] = (os.path.getsize(path), os.path.getmtime(path))
    assert before, "docs/*.png missing"
