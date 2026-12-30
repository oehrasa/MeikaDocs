"""Small text helpers shared by the GUI and its dialogs."""
import unicodedata


def _where(item, short=False):
    """Where a code block came from: 'p3' / 'p3-4' for a PDF, 'line 12-20' for Markdown."""
    if "line_start" in item:
        a, b = item["line_start"], item["line_end"]
        span = str(a) if a == b else "%d-%d" % (a, b)
        return ("L" if short else "line ") + span
    a, b = item["page_start"] + 1, item["page_end"] + 1
    return "p%d" % a if short else ("p%d-%d" % (a, b))


def _normalize_newlines(text):
    """Normalize CRLF and CR to LF."""
    return str(text).replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))


KEYBIND_DEFAULTS = {
    "edit_mode": "<Control-Shift-E>",
    "page_number": "<Control-Shift-P>",
    "fold": "",
    "block_language": "<Control-Shift-L>",
}
_RESERVED_KEYBINDS = {
    "<control-s>", "<control-z>", "<control-y>", "<control-c>",
    "<control-a>", "<control-f>", "<control-r>",
    "<control-shift-z>", "<control-shift-s>",
}


def _chord_sequence(state, keysym):
    """Tk binding sequence for a key event, or None without a modifier."""
    if not keysym:
        return None
    mods = []
    if state & 0x4:
        mods.append("Control")
    if state & 0x1:
        mods.append("Shift")
    if state & 0x8 or state & 0x20000:
        mods.append("Alt")
    if not mods:
        return None
    key = keysym
    if len(key) == 1:
        key = key.upper() if "Shift" in mods else key.lower()
    return "<" + "-".join(mods + [key]) + ">"


def _chord_display(sequence):
    """Human-readable chord for a binding sequence ('Ctrl+Shift+E')."""
    if not sequence:
        return ""
    parts = sequence.strip("<>").split("-")
    mapped = [{"Control": "Ctrl", "Shift": "Shift", "Alt": "Alt"}.get(p, p) for p in parts]
    if len(mapped[-1]) == 1:
        mapped[-1] = mapped[-1].upper()
    return "+".join(mapped)


def _validate_keybind(sequence):
    """A keybind needs a modifier and must not shadow a reserved shortcut."""
    return bool(sequence and "-" in sequence
                and sequence.lower() not in _RESERVED_KEYBINDS)


_DISPLAY_TEXT_CACHE = {}
_DISPLAY_TEXT_CACHE_MAX = 4096


def display_text(text):
    """Hide icon-font (private use) and format characters that have no visible glyph.

    Rendering asks for this once per preview row, so plain ASCII text (the common
    case) returns without a per-character category look-up, and repeated strings
    are remembered."""
    if not text:
        return text
    if text.isascii():
        return text
    hit = _DISPLAY_TEXT_CACHE.get(text)
    if hit is not None:
        return hit
    cleaned = "".join(ch for ch in text if unicodedata.category(ch) not in ("Co", "Cf"))
    if len(_DISPLAY_TEXT_CACHE) < _DISPLAY_TEXT_CACHE_MAX:
        _DISPLAY_TEXT_CACHE[text] = cleaned
    return cleaned
