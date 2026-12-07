"""Small text helpers shared by the GUI and its dialogs."""


def _where(item, short=False):
    """Where a code block came from: 'p3' / 'p3-4' for a PDF, 'line 12-20' for Markdown."""
    if "line_start" in item:
        a, b = item["line_start"], item["line_end"]
        span = str(a) if a == b else "%d-%d" % (a, b)
        return ("L" if short else "line ") + span
    a, b = item["page_start"] + 1, item["page_end"] + 1
    return "p%d" % a if short else ("p%d-%d" % (a, b))
