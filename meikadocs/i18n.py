"""Small translation layer for the MeikaDocs UI.

Catalogs are plain dictionaries for now (a gettext ``.po`` pipeline can replace
them later without touching call sites). English is the source language and the
fallback for every missing entry.
"""
LANGUAGES = {
    "English": "en",
    "Bahasa Indonesia": "id",
    "中文（简体）": "zh_CN",
}

CATALOGS = {
    "id": {
        "Insert code": "Sisipkan kode",
        "Replace block": "Ganti blok",
        "Replace %d blocks": "Ganti %d blok",
        "Structured text…": "Teks terstruktur…",
        "Save": "Simpan",
        "Save As…": "Simpan sebagai…",
        "More…": "Lainnya…",
        "Quit": "Keluar",
    },
    "zh_CN": {
        "Insert code": "插入代码",
        "Replace block": "替换代码块",
        "Replace %d blocks": "替换 %d 个代码块",
        "Structured text…": "结构化文本…",
        "Save": "保存",
        "Save As…": "另存为…",
        "More…": "更多…",
        "Quit": "退出",
    },
}

_current = "en"


def set_language(code):
    """Select a UI language (unknown codes fall back to English)."""
    global _current
    _current = code if code in LANGUAGES.values() else "en"
    return _current


def get_language():
    return _current


def language_name(code):
    for name, value in LANGUAGES.items():
        if value == code:
            return name
    return "English"


def language_code(name):
    return LANGUAGES.get(name, "en")


def _(message):
    """Translate a UI message (returns it unchanged when there is no entry)."""
    return CATALOGS.get(_current, {}).get(message, message)
