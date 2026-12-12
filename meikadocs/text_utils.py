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


def display_text(text):
    """Hide icon-font (private use) and format characters that have no visible glyph."""
    return "".join(ch for ch in text if unicodedata.category(ch) not in ("Co", "Cf"))
