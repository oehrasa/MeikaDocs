#!/usr/bin/env python3
"""Insert a syntax-highlighted Python file into a .docx document.

This module is the engine shared by the command-line tool and the GUI.

CLI usage:
  python3 insert_highlighted_code.py --list report.docx
  python3 insert_highlighted_code.py report.docx snippet.py --after-index 12
  python3 insert_highlighted_code.py report.docx snippet.py --after-text "Introduction"
  python3 insert_highlighted_code.py report.docx snippet.py --after-index 12 --no-backup

Dependencies: pip install lxml pygments PyMuPDF
"""
import argparse
import sys

from meikadocs.settings import VERSION
from meikadocs.engine.pages import describe_body
from meikadocs.engine.insert import insert_code
from meikadocs.engine import (
    batch as _batch_module,
    detection as _detection_module,
    edit as _edit_module,
    insert as _insert_module,
    numbering as _numbering_module,
    ooxml as _ooxml_module,
    package as _package_module,
    pages as _pages_module,
)

# Re-export every moved helper: the root facades merge vars(document) and
# tests/tools patch engine.<name> directly, so this namespace must stay a
# superset of the pre-split module's.
for _module in (_ooxml_module, _detection_module, _package_module, _numbering_module,
                _insert_module, _edit_module, _pages_module, _batch_module):
    globals().update({_name: _value for _name, _value in vars(_module).items()
                      if not _name.startswith("__") and _name not in globals()})
del _module


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version", action="version", version="MeikaDocs %s" % VERSION)
    ap.add_argument("docx", help="target .docx file")
    ap.add_argument("code", nargs="?", help="Python source file to insert")
    ap.add_argument("--list", action="store_true", help="list body indexes")
    ap.add_argument("--after-index", type=int, help="insert after this body-child index")
    ap.add_argument("--after-text", help="insert after the paragraph containing this text")
    ap.add_argument("--out", help="output path (default: overwrite the input)")
    ap.add_argument("--theme", default="Editor (Geany-like)",
                    help="colour theme name")
    ap.add_argument("--font", default="Consolas", help="code font family")
    ap.add_argument("--size", type=int, default=10, help="font size in points")
    ap.add_argument("--background", default="F7F7F7",
                    help="code background hex colour (without #)")
    ap.add_argument("--language", default="python", help="Pygments language name")
    ap.add_argument("--no-backup", action="store_true",
                    help="do not create a .bak when overwriting the original")
    ap.add_argument("--batch", action="store_true",
                    help="treat docx as a glob and apply the same insertion to every match")
    args = ap.parse_args()

    if args.batch:
        return _run_batch(args, ap)

    rows = describe_body(args.docx)
    if args.list:
        for i, text, image in rows:
            marker = " [IMAGE]" if image else ""
            print("%3d  %s%s" % (i, text[:90].replace("\n", " "), marker))
        return

    if not args.code:
        ap.error("a Python source file is required unless --list is used")

    idx = None
    if args.after_index is not None:
        idx = args.after_index
    elif args.after_text:
        for i, text, _ in rows:
            if args.after_text in text:
                idx = i
        if idx is None:
            ap.error("--after-text not found in document")
    else:
        ap.error("choose an insertion point with --after-index or --after-text")
    if not 0 <= idx < len(rows):
        ap.error("index out of range")

    with open(args.code, encoding="utf-8") as f:
        code = f.read()
    count, backup_path = insert_code(
        args.docx, code, idx, out=args.out, backup=not args.no_backup,
        theme=args.theme, font=args.font, size=args.size * 2,
        fill=args.background, language=args.language)
    print("Inserted %d highlighted lines after index %d into %s"
          % (count, idx, args.out or args.docx))
    if backup_path:
        print("Backup:", backup_path)


def _run_batch(args, ap):
    """--batch: run the same insertion on every .docx matching the glob.

    One failing document never stops the others; returns the failure count."""
    if args.list:
        ap.error("--list cannot be combined with --batch")
    if args.out:
        ap.error("--out cannot be combined with --batch")
    if not args.code:
        ap.error("a Python source file is required unless --list is used")
    if args.after_index is None and not args.after_text:
        ap.error("choose an insertion point with --after-index or --after-text")
    paths = _batch_module.expand(args.docx)
    if not paths:
        ap.error("no documents match %s" % args.docx)
    with open(args.code, encoding="utf-8") as f:
        code = f.read()
    results = _batch_module.insert_many(
        paths, code, after_index=args.after_index, after_text=args.after_text,
        backup=not args.no_backup, theme=args.theme, font=args.font,
        size=args.size * 2, fill=args.background, language=args.language)
    failures = 0
    for path, ok, message, _count in results:
        if not ok:
            failures += 1
        print("%s %s: %s" % ("ok  " if ok else "FAIL", path, message))
    print("Updated %d of %d documents" % (len(results) - failures, len(results)))
    return failures


if __name__ == "__main__":
    sys.exit(main())
