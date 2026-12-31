import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _null(*args, **kwargs):
    return None


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch, tmp_path):
    """Isolate every test's settings in a temp dir (never the real home)."""
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("HOME", str(home))


@pytest.fixture(autouse=True)
def _no_blocking_dialogs(monkeypatch):
    """Mock every messagebox / simpledialog / filedialog so no test can block."""
    from tkinter import filedialog, messagebox, simpledialog

    for name in (
        "showinfo", "showwarning", "showerror", "_show",
        "askyesno", "askyesnocancel", "askokcancel", "askretrycancel",
        "askquestion",
    ):
        if hasattr(messagebox, name):
            if name.startswith("ask"):
                value = True
            else:
                value = None
            monkeypatch.setattr(messagebox, name, lambda *a, _v=value, **k: _v)

    monkeypatch.setattr(simpledialog, "askstring", lambda *a, **k: "")
    monkeypatch.setattr(simpledialog, "askinteger", lambda *a, **k: 1)
    monkeypatch.setattr(simpledialog, "askfloat", lambda *a, **k: 1.0)

    monkeypatch.setattr(filedialog, "askopenfilename", lambda *a, **k: "")
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda *a, **k: ())
    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda *a, **k: "")
    monkeypatch.setattr(filedialog, "askdirectory", lambda *a, **k: "")
    monkeypatch.setattr(filedialog, "askopenfile", lambda *a, **k: None)
    monkeypatch.setattr(filedialog, "askopenfiles", lambda *a, **k: [])
    monkeypatch.setattr(filedialog, "asksaveasfile", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _clean_manual_marks():
    """Element-based manual marks are session state: never let one test's marks reach another."""
    yield
    import insert_highlighted_code
    insert_highlighted_code.clear_manual_marks()


# Module markers mirroring the engine split, so a refactor's blast radius is
# a targeted run (e.g. `pytest -m detection`) instead of the full suite.
_FILE_MARKERS = {
    "test_language_guess.py": ["detection"],
    "test_detector_matrix.py": ["detection"],
    "test_detector_performance.py": ["detection"],
    "test_detector_single_line.py": ["detection"],
    "test_detector_language_stress.py": ["detection"],
    "test_likely_code.py": ["detection"],
    "test_other_languages_and_layouts.py": ["detection"],
    "test_write_safety.py": ["package"],
    "test_zip_safety.py": ["package"],
    "test_run_sandbox.py": ["editor"],
    "test_xml_safety.py": ["package"],
    "test_sessions.py": ["package"],
    "test_session_recovery.py": ["package", "preview"],
    "test_save_model.py": ["package", "preview"],
    "test_validate_docx.py": ["package"],
    "test_text_insert.py": ["insert"],
    "test_table_insert.py": ["insert"],
    "test_image_insert.py": ["insert"],
    "test_batch_insert.py": ["insert"],
    "test_engine_edits.py": ["edit"],
    "test_edit_transaction.py": ["edit"],
    "test_block_language_override.py": ["edit"],
    "test_block_language_persist.py": ["edit"],
    "test_style_actions.py": ["edit"],
    "test_page_numbers.py": ["pages"],
    "test_heading_styles.py": ["pages", "preview"],
    "test_preview_ux.py": ["preview"],
    "test_preview_edit.py": ["preview", "edit"],
    "test_preview_selection.py": ["preview"],
    "test_search_popup.py": ["preview"],
    "test_editor_keys.py": ["editor"],
    "test_editor_features.py": ["editor"],
    "test_highlighting.py": ["editor"],
    "test_ui_audit.py": ["preview", "editor"],
    "test_ui_paths.py": ["insert", "editor"],
}


def pytest_collection_modifyitems(config, items):
    for item in items:
        for marker in _FILE_MARKERS.get(item.path.name, []):
            item.add_marker(getattr(pytest.mark, marker))
