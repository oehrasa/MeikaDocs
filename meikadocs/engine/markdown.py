"""Read a Markdown file (README.md and friends) as ordered prose and code blocks.

Read-only and dependency-free. The result has the same shape as pdf_code.extract_pdf_items so the
preview can show either: items are {"kind": "text"|"heading"|"code", "text", ...}; code items also carry
language / first_line / parses / line_start / line_end (1-based, inclusive) and page_start/page_end
(= line_start - 1 / line_end - 1, kept so callers written for PDF blocks keep working).

Supported: fenced blocks (``` and ~~~, any length >= 3, closing fence must match), indented code blocks
(only where Markdown allows them: after a blank line and not inside a list), ATX and setext headings,
YAML front matter (skipped), and plain paragraphs. Inline markup is flattened for display.
"""
import ast
import os
import re
import shutil
import tempfile

_FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
_ATX = re.compile(r"^ {0,3}(#{1,6})(?:\s+(.*?))?(?:\s+#+\s*)?$")
_SETEXT = re.compile(r"^ {0,3}(=+|-+)\s*$")
_LIST = re.compile(r"^\s*(?:[-*+]|\d{1,9}[.)])\s+")
_RULE = re.compile(r"^ {0,3}([-*_])(?:\s*\1){2,}\s*$")

# info-string names people actually write -> names this tool uses
_ALIASES = {
    "py": "python", "python3": "python", "py3": "python", "js": "javascript", "node": "javascript",
    "jsx": "javascript", "ts": "typescript", "tsx": "typescript", "sh": "bash", "shell": "bash",
    "zsh": "bash", "console": "bash", "terminal": "bash", "c++": "cpp", "cc": "cpp", "cxx": "cpp",
    "h": "c", "rb": "ruby", "rs": "rust", "golang": "go", "htm": "html", "yml": "yaml",
    "postgresql": "sql", "mysql": "sql", "sqlite": "sql", "jsonc": "json",
}


def _language(info, text):
    word = (info or "").strip().split()[0].strip("{}.").lower() if (info or "").strip() else ""
    word = word.split("{")[0].split(",")[0]
    if word:
        return _ALIASES.get(word, word)
    from meikadocs.engine.document import guess_language
    return guess_language(text, "text")


def _inline(text):
    """Flatten inline Markdown for display: links, emphasis and code spans lose their markers.
    Code spans are protected first, so `*x*` or `[a](b)` inside them stays literal."""
    spans = []

    def protect(match):
        spans.append(match.group(2).strip())
        return "\x00%d\x00" % (len(spans) - 1)

    text = re.sub(r"(`+)(.+?)\1", protect, text)          # code spans first
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"!\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\((?:[^()]|\([^()]*\))*\)", r"\1", text)
    text = re.sub(r"(\*\*|__)(.+?)\1", r"\2", text)
    text = re.sub(r"(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])", r"\1", text)
    text = re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], text)
    return text.strip()


def _unquote(line):
    """Strip one leading blockquote marker (up to 3 spaces, '>', one space)."""
    m = re.match(r"^ {0,3}> ?", line)
    return line[m.end():] if m else line


def _strip_front_matter(lines):
    """Skip YAML front matter only: `---` ... `---` whose body looks like YAML keys.
    A leading thematic break followed by prose is left alone (it is a rule/setext)."""
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() in ("---", "..."):
                block = lines[1:i]
                looks_yaml = all(
                    (not ln.strip()) or ln.strip().startswith(("#", "- ")) or ln[:1] in (" ", "\t")
                    or re.match(r"^[\w.-]+\s*:", ln.strip())
                    for ln in block)
                has_key = any(re.match(r"^[\w.-]+\s*:", ln.strip()) for ln in block)
                return i + 1 if looks_yaml and has_key else 0
    return 0


def _block(lines, start, language_info, fenced=False):
    """A code item from `lines` (already dedented) beginning at 1-based line `start`."""
    text = "\n".join(lines)
    language = _language(language_info, text)
    first = next((ln.strip() for ln in lines if ln.strip()), "")
    parses = None
    if language == "python":
        try:
            ast.parse(text)
            parses = True
        except SyntaxError:
            parses = False
    end = start + len(lines) - 1
    return {"kind": "code", "text": text, "language": language, "first_line": first, "parses": parses,
            "fenced": fenced,
            "line_start": start, "line_end": end, "page": 0,
            "page_start": start - 1, "page_end": end - 1}


def _flush_paragraph(items, paragraph, start=None, end=None):
    """Append the buffered paragraph as a text item; returns the empty buffer.

    `start`/`end` are the 0-based source lines of the paragraph's first
    and last contributing lines (they differ when comment lines inside
    the paragraph were skipped); the item carries 1-based spans."""
    if paragraph:
        text = _inline(" ".join(s.strip() for s in paragraph))
        if text:
            item = {"kind": "text", "text": text, "page": 0}
            if start is not None:
                item["line_start"] = start + 1
                item["line_end"] = (end + 1) if end is not None else start + len(paragraph)
            items.append(item)
    return []


def _unquote_all(line):
    """Strip nested blockquote markers; returns (line, depth)."""
    depth = 0
    while _unquote(line) != line:
        line = _unquote(line)
        depth += 1
    return line, depth


def _strip_html_comment(line, in_comment):
    """Apply HTML-comment state to one line.

    Returns (line, in_comment); line is None while still inside a comment
    (the caller then skips the line entirely)."""
    if in_comment:
        if "-->" in line:
            line = line.split("-->", 1)[1]
            in_comment = False
        else:
            return None, True
    if "<!--" in line:
        head, _, rest = line.partition("<!--")
        if "-->" in rest:
            line = head + rest.split("-->", 1)[1]
        else:
            line = head
            in_comment = True
    return line, in_comment


def _fence_at(line, in_list):
    """Fence match at this line (list-indented fences allowed), or (None, 0)."""
    fence = _FENCE.match(line)
    offset = 0
    if fence is None and in_list:
        # a fenced block inside a list item is indented to the item's content
        lead = len(line) - len(line.lstrip(" "))
        if lead >= 4:
            fence = _FENCE.match(line[lead:])
            offset = lead if fence else 0
    if fence and fence.group(2)[0] == "`" and "`" in fence.group(3):
        fence = None                       # a backtick info string cannot hold a backtick
    return fence, offset


def _consume_fenced(lines, i, fence, offset, depth):
    """Consume a fenced block starting at line i; returns (item, next_index)."""
    n = len(lines)
    indent = offset + len(fence.group(1))
    mark, info = fence.group(2), fence.group(3)
    body, start, j = [], i + 2, i + 1
    while j < n:
        raw = lines[j].expandtabs(4)
        for _ in range(depth):
            raw = _unquote(raw)
        stripped = raw.lstrip(" ")
        close = re.match(r"^(%s+)\s*$" % re.escape(mark[0]), stripped)
        if (close and len(close.group(1)) >= len(mark)
                and len(raw) - len(stripped) <= offset + 3):
            break
        body.append(raw[min(indent, len(raw) - len(raw.lstrip(" "))):])
        j += 1
    while body and not body[-1].strip():
        body.pop()
    if body:
        item = _block(body, start, info, fenced=True)
    else:                                  # an empty fenced block is still a block
        item = {"kind": "code", "text": "", "language": _language(info, ""),
                "first_line": "", "parses": None, "fenced": True, "line_start": start,
                "line_end": start - 1, "page": 0,
                "page_start": start - 1, "page_end": start - 2}
    return item, j + 1                       # past the closing fence (unclosed runs to the end)


def _consume_indented(lines, i, in_list, paragraph):
    """Indented code run after blank lines, or None when the context forbids it.

    Returns (body_lines, next_index); body may be empty only when the run
    was all blank, which the caller's conditions already exclude."""
    n = len(lines)
    j = i + 1
    while j < n and not lines[j].strip():
        j += 1
    if not (j < n and not in_list and not paragraph
            and re.match(r"^( {4}|\t)", lines[j]) and not _LIST.match(lines[j])):
        return None
    body, k = [], j
    while k < n and (not lines[k].strip() or re.match(r"^( {4}|\t)", lines[k])):
        body.append(lines[k].expandtabs(4)[4:] if lines[k].strip() else "")
        k += 1
    while body and not body[-1].strip():
        body.pop()
    return body, k, j


def parse_markdown(source):
    """Parse Markdown text into the ordered item list described in the module docstring."""
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    items = []
    paragraph = []
    in_list = False
    i = _strip_front_matter(lines)

    paragraph_start = None
    paragraph_last = None

    def flush():
        nonlocal paragraph, paragraph_start, paragraph_last
        paragraph = _flush_paragraph(items, paragraph, paragraph_start, paragraph_last)
        paragraph_start = None
        paragraph_last = None

    n = len(lines)
    in_comment = False
    while i < n:
        line = lines[i].expandtabs(4)
        # nested blockquotes -> parse their content
        line, depth = _unquote_all(line)
        line, in_comment = _strip_html_comment(line, in_comment)
        if line is None:
            i += 1
            continue
        fence, offset = _fence_at(line, in_list)
        if fence:
            flush()
            item, i = _consume_fenced(lines, i, fence, offset, depth)
            items.append(item)
            in_list = False
            continue
        if not line.strip():
            flush()
            # an indented run after a blank line is code, unless we are inside a list
            consumed = _consume_indented(lines, i, in_list, paragraph)
            if consumed is not None:
                body, i, start = consumed
                if body:
                    items.append(_block(body, start + 1, ""))
                continue
            i += 1
            continue
        atx = _ATX.match(line)
        if atx and not line.startswith("    "):
            flush()
            text = _inline(atx.group(2) or "")
            if text:
                items.append({"kind": "heading", "text": text, "page": 0, "level": len(atx.group(1)),
                              "line_start": i + 1, "line_end": i + 1})
            in_list = False
            i += 1
            continue
        setext = _SETEXT.match(line)
        if setext and paragraph:
            text = _inline(" ".join(s.strip() for s in paragraph))
            start0 = paragraph_start
            paragraph = []
            paragraph_start = None
            paragraph_last = None
            if text:
                item = {"kind": "heading", "text": text, "page": 0,
                        "level": 1 if line.strip()[0] == "=" else 2}
                if start0 is not None:
                    item["line_start"] = start0 + 1
                    item["line_end"] = i + 1
                items.append(item)
            i += 1
            continue
        if _RULE.match(line):
            flush()
            i += 1
            continue
        if _LIST.match(line):
            flush()
            in_list = True
            paragraph_start = i
            paragraph_last = i
            paragraph = [line.strip()]
            flush()
            i += 1
            continue
        if line.startswith((" ", "\t")) and in_list:
            # continuation of the previous list item
            if items and items[-1]["kind"] == "text":
                items[-1]["text"] += " " + _inline(line)
                if "line_end" in items[-1]:
                    items[-1]["line_end"] = i + 1
            i += 1
            continue
        in_list = False
        if not paragraph:
            paragraph_start = i
        paragraph_last = i
        paragraph.append(line)
        i += 1
    flush()
    return items


def extract_markdown_items(path):
    """The whole Markdown file as an ordered list for the preview (prose, headings, code blocks)."""
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        return parse_markdown(fh.read())


def _fence_line(lines, item):
    """(index, match, line) of the item's opening fence, or (None, None, None)."""
    if not item or not item.get("fenced"):
        return None, None, None
    fence_idx = item["line_start"] - 2  # 0-based line of the opening fence
    if not 0 <= fence_idx < len(lines):
        return None, None, None
    match = re.search(r"(`{3,}|~{3,})", lines[fence_idx])
    if not match:
        return None, None, None
    return fence_idx, match, lines[fence_idx]


def fence_info_word(path, item):
    """Current info-string word of a fenced item in `path` ('' when bare),
    or None when the item is not fenced / cannot be located."""
    if not item or not item.get("fenced"):
        return None
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
        lines = fh.read().split("\n")
    _idx, match, line = _fence_line(lines, item)
    if match is None:
        return None
    rest = line[match.end():].strip()
    return rest.split()[0] if rest.split() else ""


def set_fence_language(path, item, language):
    """Rewrite a fenced block's info string in the file at `path`.

    `language` None clears it to a bare fence. Indented (fenceless) items
    have nowhere to store a language: returns False and leaves the file
    untouched. Already-equal info strings are a no-op (file untouched).
    Line endings (CRLF/LF) and a BOM are preserved. Writes atomically."""
    if not item or not item.get("fenced"):
        return False
    if language is not None and not re.fullmatch(r"[A-Za-z0-9_+-]+", language or ""):
        raise ValueError("Invalid fence language: %r" % (language,))
    # Strict decoding: rewriting with errors="replace" would silently
    # corrupt unrelated non-UTF-8 content (e.g. Latin-1 accents).
    with open(path, "r", encoding="utf-8", newline="") as fh:
        lines = fh.read().split("\n")
    fence_idx, match, line = _fence_line(lines, item)
    if match is None:
        return False
    rest = line[match.end():].strip()
    current = rest.split()[0] if rest.split() else ""
    if current == (language or ""):
        return True  # already stored: no rewrite, no churn
    crlf = line.endswith("\r")
    lines[fence_idx] = line[:match.start()] + match.group(1) + (language or "") + ("\r" if crlf else "")
    # Write through symlinks and keep the target's permission bits
    # (mkstemp alone would replace the link with a private regular file).
    target = os.path.realpath(path)
    folder = os.path.dirname(target) or "."
    fd, tmp = tempfile.mkstemp(prefix=".meikadocs-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write("\n".join(lines))
        try:
            shutil.copymode(target, tmp)
        except OSError:
            pass
        os.replace(tmp, target)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return True


def extract_markdown_code(path):
    """Only the code blocks, in document order: [{text, language, line_start, line_end, first_line, parses, ...}]."""
    return [item for item in extract_markdown_items(path) if item["kind"] == "code"]
