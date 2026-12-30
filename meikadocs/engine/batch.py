"""Batch mode: apply one insertion to every .docx matching a glob."""
import glob

from meikadocs.engine.pages import describe_body
from meikadocs.engine.insert import insert_code


def expand(pattern):
    """Every .docx path matching the glob (sorted, recursive patterns allowed)."""
    return sorted(glob.glob(pattern, recursive=True))


def resolve_index(rows, after_index=None, after_text=None):
    """The body index to insert after: an explicit index, else the last text match.

    Raises ValueError with a readable reason when no usable index exists."""
    if after_index is not None:
        idx = after_index
    elif after_text:
        idx = None
        for i, text, _image in rows:
            if after_text in text:
                idx = i
        if idx is None:
            raise ValueError("text not found: %s" % after_text)
    else:
        raise ValueError("choose an insertion point with --after-index or --after-text")
    if not 0 <= idx < len(rows):
        raise ValueError("index out of range: %s" % idx)
    return idx


def insert_many(paths, code, after_index=None, after_text=None, **kwargs):
    """Run insert_code on every path; one failure never stops the others.

    Returns [(path, ok, message, line_count)] in the order given."""
    results = []
    for path in paths:
        try:
            rows = describe_body(path)
            idx = resolve_index(rows, after_index=after_index, after_text=after_text)
            count, _backup = insert_code(path, code, idx, **kwargs)
            results.append((path, True, "inserted %d lines after index %d" % (count, idx), count))
        except Exception as exc:
            results.append((path, False, str(exc), 0))
    return results
