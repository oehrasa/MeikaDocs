"""Round 8 item 8.5: repair + normalize a detected foreign block.

Builds on 8.4 detection. Python-only re-indentation; other languages are never
re-indented (a REPAIRERS registry leaves room for them later). Conservative
joined-statement splitting gated on ast.parse.
"""
import ast
import io
import re
import tokenize

REPAIR_WARNING = "indentation could not be repaired, review manually"
PASS_WARNING = "added pass at line %d: the suite had only comments"
ICON_WARNING = "removed icon-font characters, review manually"
_ICON_PREFIX = re.compile(r"^(\s*)[\ue000-\uf8ff\u200b-\u200f\u202a-\u202e\ufeff]+")

ALIGN_OPENERS = ("else", "elif", "except", "finally")
TOP_LEVEL = ("def", "class")
TERMINATORS = ("return", "pass", "raise", "break", "continue")
KNOWN_CALL_OR_KEYWORD = (
    "print", "return", "if", "for", "while", "with", "assert", "raise", "yield", "import", "from",
    "def", "class", "self", "pass", "break", "continue", "elif", "else", "try", "except", "finally",
    "lambda", "global", "nonlocal", "del", "not", "and", "or", "in", "is",
)


def _first_word(text):
    s = text.strip()
    return s.split()[0].rstrip(":") if s.split() else ""


def _indent_of(line):
    return len(line) - len(line.lstrip(" \t"))


def _strip_comment(line):
    """Crude comment stripper for the line fallback only (the tokenizer path is exact)."""
    in_str = None
    for i, ch in enumerate(line):
        if in_str:
            if ch == in_str and (i == 0 or line[i - 1] != "\\"):
                in_str = None
        elif ch in ("'", '"'):
            in_str = ch
        elif ch == "#":
            return line[:i]
    return line


# ------------------------------------------------------------- statements from tokens

def _statements(lines):
    """Logical statements (1-based row spans) from the tokenizer, so a colon inside a
    string, docstring or comment never opens a suite. Falls back to line heuristics
    when the text cannot be tokenized (e.g. inconsistent indentation)."""
    text = "\n".join(lines)
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return _statements_fallback(lines)
    statements, current = [], []
    for tok in tokens:
        ttype = tok.type
        if ttype in (tokenize.ENCODING, tokenize.INDENT, tokenize.DEDENT):
            continue
        if ttype == tokenize.NL:
            if current and all(t.type == tokenize.COMMENT for t in current):
                statements.append(_make_statement(current))   # comment-only line
                current = []
            continue
        if ttype == tokenize.COMMENT:
            current.append(tok)
            continue
        if ttype in (tokenize.NEWLINE, tokenize.ENDMARKER):
            if current:
                statements.append(_make_statement(current))
                current = []
            continue
        current.append(tok)
    if current:
        statements.append(_make_statement(current))
    return statements


def _make_statement(tokens):
    significant = [t for t in tokens if t.type != tokenize.COMMENT]
    first = significant[0].string if significant else ""
    second = significant[1].string if len(significant) > 1 else ""
    last = significant[-1] if significant else None
    opens = bool(last is not None and last.type == tokenize.OP and last.string == ":")
    return {"start": min(t.start[0] for t in tokens),
            "end": max(t.end[0] for t in tokens),
            "first": first, "second": second, "opens": opens, "comment_only": not significant,
            "decorator": first == "@", "add_pass": False}


def _statements_fallback(lines):
    out = []
    for number, raw in enumerate(lines, 1):
        stripped = raw.strip()
        if not stripped:
            continue
        comment_only = stripped.startswith("#")
        code = _strip_comment(stripped).rstrip()
        words = code.split()
        out.append({"start": number, "end": number, "first": _first_word(stripped),
                    "second": words[1] if len(words) > 1 else "",
                    "opens": (not comment_only) and (code.endswith(":") or code.endswith("{")),
                    "comment_only": comment_only, "decorator": stripped.startswith("@"),
                    "add_pass": False})
    return out


def _pop_both(stack, opened):
    stack.pop()
    opened.pop()


def _pop_to_class(stack, opened):
    """Pop suites until the innermost open suite is a class (or none)."""
    while stack and stack[-1] != "class":
        _pop_both(stack, opened)


def _close_zero_level_suites(statement, kind, decorated, lines, stack, opened, use_zero):
    """Mixed column-0/indented documents: a column-0 statement closes all suites."""
    if (use_zero and not statement["decorator"] and kind not in ALIGN_OPENERS
            and statement["first"] != "case" and not decorated
            and _indent_of(lines[statement["start"] - 1]) == 0):
        stack.clear()
        opened.clear()


def _level_for_top_level(statement, kind, stack, opened):
    _pop_to_class(stack, opened)
    if kind == "class":
        while stack and stack[-1] == "class":
            _pop_both(stack, opened)
    level = len(stack)
    if statement["opens"]:
        stack.append("class" if kind == "class" else "block")
        opened.append(kind)
    return level


def _level_for_align(statement, first, stack, opened):
    # align with the opener that owns this clause, past any blocks its body opened
    wanted = {"except": ("try",), "finally": ("try",),
              "else": ("if", "for", "while", "try"), "elif": ("if",)}[first]
    while opened and opened[-1] not in wanted:
        _pop_both(stack, opened)
    if stack:
        _pop_both(stack, opened)
    level = len(stack)
    if statement["opens"]:
        stack.append("block")
        opened.append(first)
    return level


def _level_for_case(statement, stack, opened):
    while opened and opened[-1] != "match":   # back to the match that owns the case
        _pop_both(stack, opened)
    level = len(stack)
    if statement["opens"]:
        stack.append("block")
        opened.append("case")
    return level


def _assign_levels(statements, lines=None):
    """4-space levels from suite openers; def/class return to their class or the top.

    When the document itself mixes column-0 and indented lines (the PDF-to-DOCX
    shape), a column-0 statement also closes every open suite: top level has none,
    everything else has some indentation. Decorated definitions and else/elif/
    except/finally are exempt (they align structurally)."""
    levels = []
    stack = []                                   # "class" | "block" for each open suite
    opened = []                                  # the first word that opened each suite
    use_zero = False
    if lines:
        indents = [_indent_of(lines[st["start"] - 1]) for st in statements if not st["comment_only"]]
        use_zero = any(indents) and any(i == 0 for i in indents)
    previous = None
    for statement in statements:
        first = statement["first"]
        second = statement.get("second", "")
        kind = second if first == "async" and second in ("def", "for", "with") else first
        if statement["comment_only"]:
            levels.append(len(stack))
            previous = statement
            continue
        decorated = previous is not None and previous["decorator"]
        _close_zero_level_suites(statement, kind, decorated, lines, stack, opened, use_zero)
        if statement["decorator"]:
            _pop_to_class(stack, opened)  # align with the definition that follows
            levels.append(len(stack))
        elif kind in TOP_LEVEL:
            levels.append(_level_for_top_level(statement, kind, stack, opened))
        elif first in ALIGN_OPENERS:
            levels.append(_level_for_align(statement, first, stack, opened))
        elif first == "case":
            levels.append(_level_for_case(statement, stack, opened))
        else:
            levels.append(len(stack))
            if statement["opens"]:
                stack.append("block")
                opened.append(kind)
        previous = statement
    return levels


def _mark_comment_only_suites(statements, levels, warnings):
    """A suite with comments but no statement gets a `pass` (and a warning)."""
    for k, statement in enumerate(statements):
        if not statement["opens"]:
            continue
        j = k + 1
        last_comment = None
        while j < len(statements) and statements[j]["comment_only"]:
            last_comment = j
            j += 1
        has_body = any(not statements[m]["comment_only"] and levels[m] > levels[k]
                       for m in range(k + 1, j))
        if has_body:
            continue
        if j < len(statements) and levels[j] > levels[k]:
            continue                            # the next statement is indented into it
        if last_comment is not None:
            statements[last_comment]["add_pass"] = True
            warnings.append(PASS_WARNING % statements[last_comment]["start"])


def _render(lines, statements, levels):
    owner = {}
    for k, statement in enumerate(statements):
        for row in range(statement["start"], statement["end"] + 1):
            owner[row] = k
    out = []
    for row, raw in enumerate(lines, 1):
        if row not in owner:
            out.append("")
            continue
        k = owner[row]
        statement = statements[k]
        if row == statement["start"]:
            out.append("    " * levels[k] + raw.lstrip(" \t"))
        else:
            out.append(raw)                     # continuation keeps its text (string content!)
        if row == statement["end"] and statement["add_pass"]:
            out.append("    " * levels[k] + "pass")
    return "\n".join(out)


def _statement_at(statements, line):
    for k, statement in enumerate(statements):
        if statement["start"] <= line <= statement["end"]:
            return k
    return None


def _retry_parse(lines, statements, levels):
    """Bounded, error-guided retry. Returns parseable text or None."""
    for _ in range(10):
        text = _render(lines, statements, levels)
        try:
            ast.parse(text)
            return text
        except IndentationError as exc:
            index = _statement_at(statements, exc.lineno or 0)
            if index is None:
                return None
            message = (exc.msg or "").lower()
            if "expected an indented block" in message:
                # do not pull a following sibling definition into the suite
                if (statements[index]["first"] in TOP_LEVEL or statements[index]["decorator"]
                        or statements[index]["first"] in ALIGN_OPENERS):
                    return None
                levels[index] = (levels[index - 1] if index else 0) + 1
            elif "unindent does not match" in message or "unexpected indent" in message:
                levels[index] = max(0, levels[index] - 1)
            else:
                return None
        except SyntaxError:
            # a joined statement ("raise X  self.y = z") is the other common damage
            split = split_joined_statements_in_block(text.split("\n"))
            if split == text.split("\n"):
                return None
            try:
                ast.parse("\n".join(split))
                return "\n".join(split)
            except SyntaxError:
                return None
    return None


def repair_python_indent(lines):
    """Re-indent a detected block whose depth was lost (top level or one level only).

    Output is 4-space Python. If a candidate parses (and does not move a
    module-scope statement into a suite) it is returned; otherwise the original
    lines plus REPAIR_WARNING. A suite holding only comments gets a `pass` and a
    warning. Python only.
    """
    original = [l.rstrip("\n").rstrip("\r") for l in lines]
    try:
        ast.parse("\n".join(original))
        return original, []                     # already valid; nothing to repair
    except SyntaxError:
        pass
    cleaned = [_ICON_PREFIX.sub(r"\1", line) for line in original]
    if cleaned != original:
        repaired, warnings = _repair_lines(cleaned)
        if repaired is not None:
            return repaired, [ICON_WARNING] + warnings
    repaired, warnings = _repair_lines(original)
    if repaired is None:
        return original, [REPAIR_WARNING]
    return repaired, warnings


def _repair_lines(original):
    statements = _statements(original)
    if not statements:
        return original, [REPAIR_WARNING]
    levels = _assign_levels(statements, original)
    warnings = []
    _mark_comment_only_suites(statements, levels, warnings)
    repaired = _retry_parse(original, statements, levels)
    if repaired is None:
        return None, [REPAIR_WARNING]
    parsed = ast.parse(repaired)
    if _swallows_module_scope(original, parsed, statements, levels):
        # flattened input cannot tell whether a line is inside or outside a suite
        return None, [REPAIR_WARNING]
    return repaired.split("\n"), warnings


def _swallows_module_scope(original, parsed, statements=None, levels=None):
    """True when a flattened line that likely runs at module scope ends up nested.

    Ambiguous only when: a suite opener (def/class) is followed (still before the next
    def/class/@) by a line that references the opener's name, *after* the suite already
    hit a terminator (return/pass/raise/break/continue), **and** the repair put that
    line deeper than the opener. Example: `def f(): / return 1 / print(f())`.
    A recursive call, or a call that stays at module scope, is not flagged.
    """
    lines = [l.rstrip() for l in original]
    for i, line in enumerate(lines):
        m = re.match(r"\s*(def|class)\s+(\w+)", line)
        if not m:
            continue
        name = m.group(2)
        opener = _statement_at(statements, i + 1) if statements else None
        terminated = False
        for j in range(i + 1, len(lines)):
            st = lines[j].strip()
            if not st or st.startswith("#"):
                continue                    # comments are not statements
            if m.group(1) == "class":
                if st.startswith("class "):
                    break
            elif re.match(r"(@|def |class )", st):
                break
            if terminated and re.search(r"\b%s\b" % re.escape(name), st):
                if statements is None or levels is None:
                    return True
                owner = _statement_at(statements, j + 1)
                if owner is not None and opener is not None and levels[owner] > levels[opener]:
                    return True
            if st.split()[0].rstrip(":") in TERMINATORS:
                terminated = True
    return False


def _half_starts_known(text):
    s = text.strip()
    if not s:
        return False
    first = s.split()[0]
    base = first.split("(")[0].rstrip(".").split(".")[-1]
    root = first.split("(")[0].split(".")[0]
    return (base in KNOWN_CALL_OR_KEYWORD or root in KNOWN_CALL_OR_KEYWORD
            or first in KNOWN_CALL_OR_KEYWORD)


def split_joined_statements(line):
    """Conservative split of one line holding two statements joined by 2+ spaces.

    Only applied by callers when ast.parse of whole block fails before and
    succeeds after. Here returns split halves if BOTH halves begin with a known
    call/keyword; otherwise returns [line].
    """
    # find 2+ space separator not inside strings
    in_str = None
    i = 0
    n = len(line)
    while i < n - 1:
        ch = line[i]
        if in_str:
            if ch == in_str and line[i - 1] != "\\":
                in_str = None
        elif ch in ("'", '"'):
            in_str = ch
        elif ch == " " and line[i + 1] == " ":
            left = line[:i].rstrip()
            right = line[i:].lstrip()
            if left and right and _half_starts_known(left) and _half_starts_known(right):
                lead = line[:len(line) - len(line.lstrip(" \t"))]
                left_content = left.strip()
                right_content = right.strip()
                return [lead + left_content, lead + right_content]
        i += 1
    return [line]


def split_joined_statements_in_block(lines):
    """Apply split_joined_statements only if ast.parse fails before & succeeds after."""
    text = "\n".join(lines)
    try:
        ast.parse(text)
        return lines  # already parses; don't split
    except SyntaxError:
        pass
    out = []
    for line in lines:
        out.extend(split_joined_statements(line))
    try:
        ast.parse("\n".join(out))
        return out
    except SyntaxError:
        return lines


# a language name maps to its repairer; other languages are left untouched for now
REPAIRERS = {"python": repair_python_indent}


def _repairer(language):
    lang = (language or "").lower()
    lang = {"py": "python", "python3": "python"}.get(lang, lang)
    return REPAIRERS.get(lang)


def normalize_block(code, language="python", noise_indexes=None, apply_noise_removal=False):
    """Return (repaired_code, warnings, removed_noise_indexes).

    Only languages in REPAIRERS are re-indented. Noise paragraphs are listed;
    removal happens only when apply_noise_removal=True.
    """
    warnings = []
    lines = code.split("\n")
    removed = []
    if noise_indexes and apply_noise_removal:
        # indexes are line positions in `code`; the caller passes this only after the user confirmed
        removed = sorted({i for i in noise_indexes if 0 <= i < len(lines)})
        lines = [ln for i, ln in enumerate(lines) if i not in set(removed)]
        code = "\n".join(lines)
    repair = _repairer(language)
    if repair is not None:
        repaired, w = repair(lines)
        warnings.extend(w)
        if (language or "").lower() in ("python", "py", "python3"):
            repaired = split_joined_statements_in_block(repaired)
        return "\n".join(repaired), warnings, removed
    return code, warnings, removed
