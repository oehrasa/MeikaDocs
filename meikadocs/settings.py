"""Settings, version and small path helpers for MeikaDocs.

Deliberately headless (no Tk import) so tools and tests can import it without a
display.
"""
import json
import os
import platform
import sys

VERSION = "1.20.0"
LAYOUT_VERSION = 3

MARKDOWN_EXTS = (".md", ".markdown", ".mdown", ".mkd")


def config_path():
    """Per-user JSON settings file, platform appropriate."""
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    elif system == "Darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.join(os.path.expanduser("~"), ".config"))
    return os.path.join(base, "meikadocs", "settings.json")


def load_settings():
    try:
        with open(config_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_settings(data):
    try:
        path = config_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass  # failing to remember settings must never break the tool


def erase_settings():
    try:
        os.remove(config_path())
    except OSError:
        pass


def reset_settings():
    erase_settings()


def default_font():
    """Pick a monospace font that ships with the current OS."""
    system = platform.system()
    if system == "Windows":
        return "Consolas"
    if system == "Darwin":
        return "Menlo"
    return "DejaVu Sans Mono"


def is_markdown_path(path):
    return os.path.splitext(str(path))[1].lower() in MARKDOWN_EXTS


def resource_path(name):
    """A data file from the PyInstaller bundle, the installed package or the checkout."""
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        return os.path.join(bundle, name)
    here = os.path.dirname(os.path.abspath(__file__))
    for base in (here, os.path.dirname(here)):
        candidate = os.path.join(base, name)
        if os.path.exists(candidate):
            return candidate
    return os.path.join(os.path.dirname(here), name)
