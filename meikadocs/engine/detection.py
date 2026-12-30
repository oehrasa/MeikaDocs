"""Document-relative code detection: scoring, block assembly and language guessing."""
import ast
import functools
import json
import re
import unicodedata

from lxml import etree
from meikadocs.engine.xmlsafe import fromstring as _safe_xml
from pygments.lexers import guess_lexer

from meikadocs.languages import LANGUAGES
from meikadocs.engine.ooxml import (
    STYLES_PART, _FORMAT_MEMO, qn, _para_text, _para_size, _para_color, _para_colors,
    _para_props, _shaded, _bordered, _leading_whitespace, _has_noise_ref, read_style_fonts,
    paragraph_lines_text)

SHELL_COMMANDS = frozenset("""ls cd rm mkdir cp mv cat grep find chmod echo git pip pip3 python
python3 apt apt-get sudo tar zip unzip head tail nano vi vim touch pwd curl wget ssh scp make gcc npm
node docker brew conda source export history man less more diff sort uniq wc du df ps kill mount
umount ping ip ifconfig systemctl service local rsync umask stat touch chown chgrp ln tee
xargs awk sed cut tr sleep wait exit read seq date whoami id groups useradd groupadd usermod
passwd su printf getent""".split())


_SHELL_FIRST = re.compile(r"^\s*(?:\$\s+|>\s+|#\s+)?([A-Za-z0-9_.-]+)")


_MARKUP_START = re.compile(r"^\s*<(?:!doctype|\?xml|html|head|body|div|span|p|table|ul|ol|script|style)\b",
                           re.I | re.M)


# Python signals strong enough to win even when the indentation is broken. A bare
# word like "self" is not one of them: CSS says `align-self:end`.
_PY_HINT = re.compile(
    r"\b(?:def|class)\s+\w|\bimport\s+\w|\bfrom\s+\w+\s+import\b|\bself\.\w|\belif\b|\blambda\b"
)


_SQL_HINT = re.compile(
    r"^\s*(select\b.+|insert\s+into\b|update\s+\w+\s+set\b|delete\s+from\b|create\s+(table|index|view)\b|"
    r"alter\s+table\b|drop\s+(table|index|view)\b)", re.I | re.M)


_CSS_HINT = re.compile(r"[.#]?[A-Za-z][\w-]*[^\n{};]*\{[^{}]*:[^{}]*\}", re.M)


_LANG_MARKERS = (
    ("cpp", re.compile(r"std::|namespace\s+\w+\s*\{|template\s*<|#include\s*<iostream>")),
    ("c", re.compile(r"^\s*#(?:include|define)\s*[<\"(]|\bstruct\s+\w+\s*\{|\bint\s+main\s*\(",
                     re.M)),
    ("java", re.compile(r"\bpublic\s+(?:final\s+)?class\b|^\s*package\s+[\w.]+;|"
                        r"public\s+static\s+void\s+main|System\.out\.print|@Override\b|"
                        r"\bnew\s+\w+<[^>]*>\(\)|^\s*public\s+[\w<>\[\], ?]+\s+\w+\s*\(", re.M)),
    ("go", re.compile(r"^\s*package\s+\w+\s*$|\bfunc\s+(?:\w+\s+)?\w*\s*\(", re.M)),
    ("php", re.compile(r"<\?php")),
    ("javascript", re.compile(r"^\s*(?:const|let|var)\s+\w+\s*=|=>|\bfunction\s*\w*\s*\(", re.M)),
)


_OBSCURE_MARKERS = {
    "objective-c": r"@interface|@implementation|@property|@end|#import|NSString|NSObject",
    "scdoc": r"^\s*=",
    "transact-sql": r"\b(select|from|where|insert|update|delete|create|join|order\s+by|group\s+by)\b",
}


MONO_FONT_HINTS = ("mono", "courier", "consol", "menlo", "monaco", "fira", "jetbrains",
                   "cascadia", "liberation mono", "dejavu sans mono", "source code")


CODE_FONTS = {
    "Consolas", "Courier New", "DejaVu Sans Mono", "Liberation Mono", "Menlo",
    "Monaco", "Monospace", "Courier", "Source Code", "SourceCode Pro",
    "Fira Code", "Fira Mono", "JetBrains Mono", "Cascadia Code", "Cascadia Mono",
    "Lucida Console", "Lucida Sans Typewriter", "Andale Mono", "PT Mono",
}


DETECTION_WEIGHTS = {
    "content": 0.55,
    "monospace": 0.18,
    "size_smaller": 0.12,
    "color": 0.12,
    "style": 0.10,
    "shading": 0.10,
    "border": 0.06,
    "one_cell_table": 0.10,
    "tight_spacing": 0.05,
    "consistency": 0.07,
    "leading_whitespace": 0.05,
    "neighbour_code": 0.25,      # same look as an adjacent strong code paragraph (pass, }, output lines)
}


DETECTION_THRESHOLD = 0.35


STRONG_CODE = 0.5


CODE_STYLE_HINTS = ("code", "source", "preformatted", "listing", "verbatim")


_CODE_START = re.compile(
    r"""^\s*(
        def\s+\w+\s*\(|class\s+\w+\s*[(:{]?|import\s+[\w.*{]|from\s+[\w.]+\s+import\b|
        elif\b.*:\s*$|else\s*:|else\s*\{|\}\s*else\b|try\s*[:{]|except\b.*:\s*$|finally\s*[:{]|
        if\s*\(|if\s+.+:\s*$|for\s*\(|for\s+[\w,() ]+\s+in\s+.+:\s*$|while\s*\(|while\s+.+:\s*$|
        with\s+.+:\s*$|return\b\s*[\w(\[{'"\-]|return\s*;?\s*$|raise\s+\w|assert\s+\w|yield\b|lambda\b|
        pass\s*$|break\s*;?\s*$|continue\s*;?\s*$|
        @[\w.]+(?:\(.*\))?\s*$|\#include\b|\#define\b|function\s*\w*\s*\(|(const|let|var)\s+\w+\s*=|
        (public|private|protected|static)\s+[\w<]|
        (select|insert\s+into|update|delete\s+from|create\s+(table|index)|alter\s+table|drop\s+table)\b.*(\bfrom\b|\binto\b|\bset\b|\btable\b|\bindex\b)|
        (echo|cd|git|npm|pip3?|sudo|apt(-get)?|mkdir|chmod|export|python3?)\s+[-\w./~$]|
        (print|printf|console\.log|System\.out\.println?)\s*\(|
        [\w.\[\]'"]+\s*(=|\+=|-=|\*=|/=)(?!=)\s*\S|
        [\w.]+\([^()]*\)\s*;?\s*(\#.*|//.*)?$|
        [{}\[\]]\s*[;,]?\s*$|\)\s*[;{:]?\s*$
    )""", re.X | re.I)


_KEYWORD_START = re.compile(
    r"^\s*(def\s+\w+\s*\(|class\s+\w+|import\s+[\w.*{]|from\s+[\w.]+\s+import\b|elif\b.*:\s*$|else\s*:|"
    r"try\s*:|except\b.*:\s*$|finally\s*:|with\s+.+:\s*$|raise\s+\w|assert\s+\w|pass\s*$|break\s*;?\s*$|"
    r"continue\s*;?\s*$|@\w+\s*$|\#include\b|function\s*\w*\s*\()", re.I)


_COMMENT_START = re.compile(r"^\s*(\#|//|--\s|/\*|\*\s|<!--)\s*\S")


_LIST_PREFIX = re.compile(r"^\s*(\d+[.)]|[A-Za-z][.)]|[\u25cf\u25cb\u2022\u25aa\u25a0\u2013\-*])\s+[A-Za-z(]")


_CODE_PUNCT = re.compile(r"[={}\[\];]|->|=>|\w\(|::|\+\+|&&|\|\|")


_PLAIN_WORD = re.compile(r"^[^\W\d_]{2,}[.,:;!?]?$")


_SQL_START = re.compile(
    r"^\s*(SELECT\b|FROM\s+\w|WHERE\s+\w|JOIN\s+\w|(LEFT|RIGHT|INNER|OUTER)\s+JOIN\b|GROUP\s+BY\b|"
    r"ORDER\s+BY\b|HAVING\s+\w|INSERT\s+INTO\b|UPDATE\s+\w+\s+SET\b|DELETE\s+FROM\b|"
    r"CREATE\s+(TABLE|INDEX|VIEW|DATABASE)\b|ALTER\s+TABLE\b|DROP\s+(TABLE|INDEX|VIEW)\b|VALUES\s*\()")


_MARKUP_LINE = re.compile(r"^\s*(<[!?/]?[A-Za-z][^<>]*>.*|<[!?/]?[A-Za-z][^<>]*)$")


_SHELL_PROMPT = re.compile(r"^\s*(\$\s+[a-z./~]|>>>\s+\S|\.\.\.\s+\S)")


_WEAK_SQL = re.compile(r"^\s*(FROM|WHERE|JOIN|HAVING|VALUES)\b")


_SHELL_CMD = re.compile(
    r"^\s*(pip3?|npm|npx|yarn|git|sudo|cd|ls|mkdir|rm|cp|mv|cat|echo|python3?|java|javac|node|docker|"
    r"apt(-get)?|brew|cargo|curl|wget|chmod|export|source|make|gcc|dotnet)\s+[-./~$\w]\S*")


_CONFIG_KEY = re.compile(r"^\s*(-\s+)?[a-z_][\w.-]*\s*:(\s+\S.{0,40})?$")


_CLOSER_ONLY = re.compile(r"^[\]\)\}]+[;,]?$")


OUTPUT_LABEL_MAX = 60          # a caption between a listing and its output ("Output:", "Hasil:") is short


OUTPUT_MIN_LINES = 3


_MANUAL_CODE = set()


_MANUAL_NOT_CODE = set()


def _looks_json(code):
    stripped = code.strip()
    if stripped[:1] not in ("{", "["):
        return False
    try:
        return isinstance(json.loads(stripped), (dict, list))
    except Exception:
        return False


_SHELL_KEYWORD = re.compile(
    r"^\s*(?:(?:for|while|if|case|until)\b|(?:do|done|then|fi|else|elif|esac)\b|function\b)")


def _looks_shell(code):
    """Most lines start with a shell command (or the file has a shell shebang)."""
    lines = [l for l in code.splitlines() if l.strip()]
    if not lines:
        return False
    if lines[0].startswith("#!") and re.search(r"\b(?:ba|z|k)?sh\b", lines[0]):
        return True
    hits = 0
    command_hits = 0
    for line in lines:
        stripped = _strip_invisible_prefix(line)
        m = _SHELL_FIRST.match(stripped)
        if m and m.group(1).lower() in SHELL_COMMANDS:
            hits += 1
            command_hits += 1
        elif re.match(r"\s*[A-Za-z_][\w-]*\s*\(\s*\)\s*\{", stripped):
            hits += 1
            command_hits += 1  # bash function definition: name() {
        elif _SHELL_KEYWORD.match(stripped):
            hits += 1          # for/then/done/... only counts alongside real commands
    if command_hits == 0:
        return False           # keywords alone are not evidence (a Python for loop)
    return hits >= max(1, int(0.6 * len(lines) + 0.5))


def python_parses(code):
    """True when the code is valid Python after dropping icon-font prefixes.

    PDF-to-DOCX conversions prefix lines with private-use glyphs; ast.parse
    rejects those as non-printable even though the line is fine."""
    try:
        ast.parse("\n".join(_strip_invisible_prefix(line) for line in code.splitlines()))
        return True
    except SyntaxError:
        return False


def _plausible_language(name, code):
    marker = _OBSCURE_MARKERS.get(name)
    return True if marker is None else bool(re.search(marker, code, re.I | re.M))


@functools.lru_cache(maxsize=512)
def guess_language(code, fallback="python"):
    """Guess a Pygments language name for preview highlighting.

    Pure function of its arguments (Pygments' guess_lexer is the slow part, ~1.3 ms per block), so
    results are cached: every refresh re-guesses the same blocks."""
    if _looks_shell(code):
        return "bash"                       # before ast: "ls -a" parses as a Python expression
    if _MARKUP_START.match(code.lstrip()):
        return "html"                       # markup first: before the keyword hint (HTML has class= etc.)
    if _looks_json(code):
        return "json"                       # before ast: JSON objects parse as Python expressions
    for language, marker in _LANG_MARKERS:
        if marker.search(code):
            return language                 # before the keyword hint: Java/Go imports say "import" too
    if _MARKUP_START.search(code):
        return "html"                       # markup elsewhere (e.g. after a JS template literal? JS won above)
    if _PY_HINT.search(code):
        return "python"                     # also when the indentation is broken
    try:
        ast.parse(code)
        return "python"
    except SyntaxError:
        pass
    if _SQL_HINT.match("\n".join(_strip_invisible_prefix(line) for line in code.splitlines())):
        return "sql"
    if _CSS_HINT.search(code):
        return "css"                         # selector{prop:value} without a py hint above
    try:
        name = guess_lexer(code).name.lower().split()[0]
    except Exception:
        return fallback
    if not _plausible_language(name, code):
        return "text"
    # Pygments will happily name an obscure lexer ("s" for a directory
    # tree); only languages this app supports may label a block.
    if name not in LANGUAGES and name not in ("c++", "c#"):
        return "text"
    return name


def _monospace(p, context):
    cache = getattr(context, "mono_cache", None) if context is not None else None
    if cache is not None:
        hit = cache.get(id(p))
        if hit is not None and hit[0] is p:
            return hit[1]
    rec = _para_props(p)                    # the walk is shared with the other readers
    fonts = rec.fonts
    if context is not None and rec.pstyle and rec.pstyle in context.style_fonts:
        f = context.style_fonts[rec.pstyle][0]
        if f:
            fonts = fonts | {f}
    result = any(f in CODE_FONTS or any(k in f.lower() for k in MONO_FONT_HINTS) for f in fonts)
    if cache is not None:
        cache[id(p)] = (p, result)
    return result


@functools.lru_cache(maxsize=8192)
def _sentence_like(text):
    """True for a line shaped like a sentence: several plain words and no code punctuation."""
    s = text.strip()
    tokens = s.split()
    if len(tokens) < 4 or _KEYWORD_START.match(s):
        return False
    if s.endswith(":") and re.match(r"(for|while|if|elif|with|except)\b", s):
        return False                     # `for item in items:` is a statement (prose capitalises: "If ...")
    plain = sum(1 for t in tokens if _PLAIN_WORD.match(t))
    return plain / len(tokens) >= 0.6 and not _CODE_PUNCT.search(s)


def _line_content(s):
    s = s.strip()
    if _CLOSER_ONLY.match(s):
        return 0.7
    if _SQL_START.match(s):
        weak = _WEAK_SQL.match(s)
        if not weak or ((len(s.split()) <= 4 or re.search(r"[=.(,;<>]", s)) and "?" not in s
                        and not (s.endswith(".") and len(s.split()) > 4)):
            return 0.75
    if _MARKUP_LINE.match(s):
        return 0.75
    if _SHELL_PROMPT.match(s):
        return 0.8
    if _SHELL_CMD.match(s) and not s.endswith("."):
        return 0.7
    if _CONFIG_KEY.match(s) and len(s.split()) <= 4:
        return 0.45
    return None


def _content_score(text):
    """Average line evidence for a paragraph that holds several lines (Shift+Enter)."""
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if len(lines) > 1:
        return sum(_content_score_line(ln) for ln in lines) / len(lines)
    return _content_score_line(text)


def _strip_invisible_prefix(text):
    """Drop leading icon-font/format/control characters (U+E000..U+F8FF etc.).

    PDF-to-DOCX conversions often prefix code lines with a private-use glyph from
    an icon font; the anchored code patterns must see the real first character."""
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in "\t\n\r":
            break
        if unicodedata.category(ch) in ("Co", "Cf", "Cc"):
            i += 1
            continue
        break
    return text[i:]


@functools.lru_cache(maxsize=8192)
def _content_score_line(text):
    """0..1 evidence that a line is code, language neutral: statement shapes (keyword + the
    punctuation that goes with it, assignments, calls, braces, comment markers) against the shape of
    a sentence (several plain words, no code punctuation, a list marker or a capitalised sentence)."""
    s = _strip_invisible_prefix(text.strip())
    if not s:
        return 0.0
    tokens = s.split()
    sentence_like = _sentence_like(s)
    if _COMMENT_START.match(s):
        return 0.7                           # comment text is prose but the marker is code
    shaped = _line_content(s)
    if shaped is not None and not (s.endswith(".") and len(tokens) > 6):
        return shaped
    score = 0.0
    if _CODE_START.match(s):
        score += 0.55
        if not sentence_like:
            score += 0.15
    if s[-1] in "{;" or s.endswith(("});", "};", ");", "=>", ") {")):
        score += 0.25
    if s[-1] == ":" and len(tokens) <= 8 and not sentence_like:
        score += 0.15
    if _CODE_PUNCT.search(s) and not sentence_like:
        score += min(0.25, 0.08 * len(_CODE_PUNCT.findall(s)))
    symbols = sum(1 for ch in s if not ch.isalnum() and not ch.isspace())
    score += min(0.15, symbols / max(1, len(s)))
    if sentence_like:
        score *= 0.25
    if _LIST_PREFIX.match(s) and score < 0.6:
        score *= 0.5
    return max(0.0, min(1.0, score))


def _is_noise_paragraph(text, context):
    """A pasted running header: the same non-code sentence repeated three or more times. A repeated
    one-word code line such as `pass` or `}` is code, never noise."""
    stripped = text.strip()
    if not stripped:
        return False
    if context.repeated.get(stripped, 0) < 3:
        return False
    words = stripped.split()
    if len(words) < 2 or _CODE_START.match(stripped) or _COMMENT_START.match(stripped):
        return False
    return _content_score(stripped) < 0.3


class _DetectContext:
    def __init__(self):
        self.body_font_size = None
        self.body_color = None
        self.body_spacing = None
        self.repeated = {}
        self.style_fonts = {}
        self.style_names = {}
        self.manual_code = set()
        self.manual_not_code = set()
        self.learned_colors = set()
        self.learned_size = None
        # per-paragraph neighbour signals filled during scoring
        self.neighbor_props = {}
        self.para_text_cache = {}
        # per-paragraph properties walked once per pass (id(p) -> (p, value);
        # the element reference keeps a recycled id from answering for a new one)
        self.fmt_memo = {}
        self.mono_cache = {}


def _build_detect_context(data, body):
    ctx = _DetectContext()
    # The size/colour walk below is remembered on the context: the detection
    # pass that follows reads the same paragraphs and must not walk them again.
    token = _FORMAT_MEMO.set(ctx.fmt_memo)
    try:
        children = list(body)
        size_counts = {}
        color_counts = {}
        spacing = []
        repeated = {}
        try:
            if STYLES_PART in data:
                sroot = _safe_xml(data[STYLES_PART])
                ctx.style_fonts = read_style_fonts(data, sroot)
                for st in sroot.iter(qn("w:style")):
                    sid = st.get(qn("w:styleId"))
                    nm = st.find(qn("w:name"))
                    if sid:
                        ctx.style_names[sid] = (nm.get(qn("w:val")) if nm is not None else sid)
        except Exception:
            pass
        for p in children:
            if p.tag != qn("w:p"):
                continue
            text = _para_text(p, ctx.para_text_cache)
            if text.strip():
                repeated[text.strip()] = repeated.get(text.strip(), 0) + 1
            sz = _para_size(p)
            n = max(1, len(text))
            if sz is not None:
                size_counts[sz] = size_counts.get(sz, 0) + n
            col = _para_color(p)
            if col:
                color_counts[col] = color_counts.get(col, 0) + n
            before = _para_props(p).before
            if before is not None:
                spacing.append(before)
        if size_counts:
            ctx.body_font_size = max(size_counts, key=size_counts.get)
        if color_counts:
            ctx.body_color = max(color_counts, key=color_counts.get)
        if spacing:
            spacing.sort()
            ctx.body_spacing = spacing[len(spacing) // 2]
        ctx.repeated = repeated
    finally:
        _FORMAT_MEMO.reset(token)
    ctx.manual_code = set(_MANUAL_CODE)
    ctx.manual_not_code = set(_MANUAL_NOT_CODE)
    return ctx


def _score_additive_signals(p, context, text, content, mono, shaded, pstyle_val):
    """Additive detector signals in their established order (do not reorder)."""
    score = 0.0
    w = DETECTION_WEIGHTS
    score += w["content"] * content
    if mono:
        score += w["monospace"]
    # size smaller than body (hint only, no fixed point values)
    sz = _para_size(p)
    if sz is not None and context.body_font_size and sz <= context.body_font_size - 2:
        score += w["size_smaller"]
    # colour (relative to the document's own body colour, no palette): several distinct non-body colours
    # inside one short paragraph is what syntax colouring looks like; neighbours sharing them confirm it
    own = {c for c in _para_colors(p) if c != context.body_color}
    if len(own) >= 2:
        score += w["color"]
    elif len(own) == 1:
        score += w["color"] * 0.3
    if len(context.neighbor_props.get(id(p), {}).get("colors", set())) >= 3 and own:
        score += w["color"] * 0.3
    # learned from manual marks: same size and colour set as a paragraph the user called code
    if context.learned_size is not None and sz == context.learned_size:
        score += w["consistency"] * 0.5
    if context.learned_colors and own & context.learned_colors:
        score += w["consistency"] * 0.5
    # style name hints
    style_name = ""
    if pstyle_val:
        style_name = (context.style_names.get(pstyle_val, pstyle_val) or "").lower()
    style_hit = any(h in style_name for h in CODE_STYLE_HINTS)
    id_hit = bool(pstyle_val) and any(h in pstyle_val.lower() for h in CODE_STYLE_HINTS)
    if style_hit or id_hit:
        score += w["style"]
    rec = _para_props(p)
    if shaded:
        score += w["shading"]
    if rec.bordered:
        score += w["border"]
    # tight spacing relative to body spacing
    if rec.line is not None and context.body_spacing and rec.line <= context.body_spacing:
        score += w["tight_spacing"]
    # leading whitespace differs from body
    if _leading_whitespace(p, text):
        score += w["leading_whitespace"]
    # neighbour consistency (size/spacing/colour) - consistency counts more
    if context.neighbor_props.get(id(p), {}).get("consistent"):
        score += w["consistency"]
    return score


def _score_caps(p, text, content, mono, shaded, pstyle_val, score):
    """Prose guards: cap inline-code and numbered-prose paragraphs below threshold."""
    # inline code NOT a block: monospace under 50% of a prose paragraph
    if mono and content < 0.2 and not shaded and pstyle_val != "CodeBlock":
        total_len = len(text)
        mono_len = 0
        for r in p.findall(qn("w:r")):
            rpr = r.find(qn("w:rPr"))
            rf = rpr.find(qn("w:rFonts")) if rpr is not None else None
            if rf is not None:
                v = rf.get(qn("w:ascii")) or rf.get(qn("w:hAnsi")) or ""
                if v in CODE_FONTS or "mono" in v.lower() or "courier" in v.lower():
                    mono_len += len("".join(t.text or "" for t in r.findall(qn("w:t"))))
        if total_len and mono_len / total_len < 0.5 and content < 0.2:
            score = min(score, DETECTION_THRESHOLD - 0.01)
    # numbered/bulleted prose list is not code
    if _para_props(p).numpr and content < 0.25:
        score = min(score, DETECTION_THRESHOLD - 0.01)
    return score


def _code_score(p, context):
    """8.4: 0..1 score for a single paragraph. 1.0 certain for CodeBlock or shaded+monospace."""
    if p.tag != qn("w:p"):
        return 0.0
    pstyle_val = _para_props(p).pstyle
    if pstyle_val == "CodeBlock":
        return 1.0
    text = _para_text(p, context.para_text_cache if context is not None else None)
    if not text.strip():
        return 0.0
    mono = _monospace(p, context)
    shaded = _shaded(p)
    if shaded and mono:
        return 1.0
    content = _content_score(text)
    score = _score_additive_signals(p, context, text, content, mono, shaded, pstyle_val)
    score = _score_caps(p, text, content, mono, shaded, pstyle_val, score)
    # manual session controls on top
    if p in context.manual_code:
        return 1.0
    if p in context.manual_not_code:
        return 0.0
    return max(0.0, min(1.0, score))


def _look_alike(a, b, body_size, ctx=None):
    """Same run size and paragraph style, and that size sits below the document body size (or both are
    set in a fixed-pitch font)."""
    sa, sb = _para_size(a), _para_size(b)
    if sa is None or sa != sb:
        return False

    def style(p):
        ppr = p.find(qn("w:pPr"))
        ps = ppr.find(qn("w:pStyle")) if ppr is not None else None
        return ps.get(qn("w:val")) if ps is not None else None
    if style(a) != style(b):
        return False
    if body_size and sa <= body_size - 2:
        return True
    return ctx is not None and _monospace(a, ctx) and _monospace(b, ctx)


def detect_code_block_ranges(data, context=None, manual_code=(), manual_not_code=(), root=None):
    """8.4: group scored members into (start,count) blocks; bridge one empty/noise gap;
    drop noise; return (ranges, noise_indexes, member_indexes, scores).
    `root` is an already parsed document.xml (saves a second parse)."""
    token = _FORMAT_MEMO.set({})
    try:
        return _detect_code_block_ranges(data, context, manual_code, manual_not_code, root)
    finally:
        _FORMAT_MEMO.reset(token)         # the memo holds elements: never let it outlive the pass


def _para_style_id(p):
    return _para_props(p).pstyle


def _prose_line(text):
    """Prose for the output-run rule: a sentence, or a short line of plain words with no
    digit and no code punctuation ("is explained in", "the next section"). Output lines
    usually carry a number or a symbol ("Total: 10", "KeyError: 'x'")."""
    s = text.strip()
    if not s:
        return False
    if _sentence_like(s):
        return True
    if re.search(r"\d", s) or re.search(r"[=_{}\[\]();<>/\\|&*#@$%^~+]", s):
        return False
    words = s.split()
    return len(words) >= 2 and all(re.fullmatch(r"[A-Za-z][A-Za-z,.';:!?\-]*", w) for w in words)


def _output_code_size(children, strong):
    """(code_size, strong_paras) from the strong lines, or (None, paras) if too few."""
    strong_paras = [children[i] for i in strong if children[i].tag == qn("w:p")]
    sizes = [z for z in (_para_size(p) for p in strong_paras) if z]
    if len(sizes) < 3:
        return None, strong_paras
    return max(set(sizes), key=sizes.count), strong_paras


def _output_prose_size(children, scores, strong, ctx):
    """The document's prose size, read from its own long sentence-like paragraphs."""
    prose = []
    for i in scores:
        if i in strong:
            continue
        text = _para_text(children[i], ctx.para_text_cache).strip()
        if len(text) >= 40 and _sentence_like(text):
            size = _para_size(children[i])
            if size:
                prose.append(size)
    return max(set(prose), key=prose.count) if prose else ctx.body_font_size


def _is_output_candidate(p, code_size, code_style, ctx):
    return (_para_size(p) == code_size and _para_style_id(p) == code_style
            and p not in ctx.manual_not_code
            and not (_para_style_id(p) or "").startswith(("Heading", "Title")))


def _collect_candidate_run(children, i, scores, strong, noise, ctx, code_size, code_style):
    """Candidate run starting at i (noise and blanks transparent); returns (run, next_index)."""
    n = len(children)
    run, j = [], i
    while j < n and children[j].tag == qn("w:p"):
        q = children[j]
        if j in noise or not _para_text(q, ctx.para_text_cache).strip():
            j += 1
            continue
        if j in scores and _is_output_candidate(q, code_size, code_style, ctx) and j not in strong:
            run.append(j)
            j += 1
            continue
        break
    return run, j


def _run_promotable(run, texts, last_strong, gap):
    prose = sum(1 for t in texts if _prose_line(t))
    return (last_strong is not None and len(gap) <= 2 and len(run) >= OUTPUT_MIN_LINES
            and prose * 2 <= len(run) and max(len(t) for t in texts) <= 120)


def _promote_output_runs(children, scores, strong, noise, ctx):
    """Program output pasted in the listing's own small size: after a code block and a short label line,
    a run of lines set exactly like that code (same size and style, below the body size) belongs to
    the block even though each line alone says little ("Total: 100").

    Evidence is the document's own: the code size is that of its strong code lines, a run needs at
    least OUTPUT_MIN_LINES such lines, most of them not sentences, and it must follow a strong code line
    with at most two short label paragraphs between. Nothing else is promoted."""
    code_size, strong_paras = _output_code_size(children, strong)
    if code_size is None:
        return
    # The document's prose size is read from its own sentences: code can outnumber prose, which
    # would make the most common size (ctx.body_font_size) the code size itself.
    prose_size = _output_prose_size(children, scores, strong, ctx)
    if not prose_size or code_size >= prose_size:
        return                                  # any amount below the body size counts
    styles = [_para_style_id(p) for p in strong_paras if _para_size(p) == code_size]
    code_style = max(set(styles), key=styles.count)

    n = len(children)
    i = 0
    last_strong = None                      # body index of the latest strong code line
    gap = []                                # label paragraphs seen since it
    while i < n:
        el = children[i]
        if el.tag != qn("w:p"):
            last_strong, gap = None, []
            i += 1
            continue
        if i in noise or not _para_text(el, ctx.para_text_cache).strip():
            i += 1
            continue
        if i in strong:
            last_strong, gap = i, []
            i += 1
            continue
        # a run of candidates starting here (noise and blanks are transparent, anything else ends it)
        run, j = _collect_candidate_run(children, i, scores, strong, noise, ctx,
                                        code_size, code_style)
        if run:
            texts = [_para_text(children[k], ctx.para_text_cache).strip() for k in run]
            if _run_promotable(run, texts, last_strong, gap):
                for k in run:
                    scores[k] = max(scores[k], DETECTION_THRESHOLD)
            last_strong, gap = None, []
            i = j
            continue
        text = _para_text(el, ctx.para_text_cache).strip()
        if last_strong is not None and len(text) <= OUTPUT_LABEL_MAX and len(gap) < 2:
            gap.append(i)                  # a short caption between the listing and what follows
        else:
            last_strong, gap = None, []
        i += 1


def _apply_manual_marks(ctx, children, manual_code, manual_not_code):
    """Body-index marks -> elements, and learn this document's signature from them."""
    ctx.manual_code = set(ctx.manual_code) | {children[i] for i in manual_code if 0 <= i < len(children)}
    ctx.manual_not_code = set(ctx.manual_not_code) | {children[i] for i in manual_not_code if 0 <= i < len(children)}
    marked = [children[i] for i in manual_code if 0 <= i < len(children) and children[i].tag == qn("w:p")]
    if not marked:
        return
    sizes = [size for size in (_para_size(p) for p in marked) if size]
    colors = set()
    for p in marked:
        colors |= set(_para_colors(p))
    if sizes:
        ctx.learned_size = max(set(sizes), key=sizes.count)
    ctx.learned_colors = colors


def _collect_neighbour_props(ctx, paras):
    """Per paragraph: the colours and size consistency of itself and its neighbours."""
    for k, (i, p) in enumerate(paras):
        colors = set()
        sizes = []
        for j in range(max(0, k - 1), min(len(paras), k + 2)):
            color = _para_color(paras[j][1])
            if color:
                colors.add(color)
            size = _para_size(paras[j][1])
            if size is not None:
                sizes.append(size)
        ctx.neighbor_props[id(p)] = {
            "colors": colors,
            "consistent": len(sizes) >= 2 and len(set(sizes)) == 1 and len(colors) <= 1,
        }


def _score_paragraphs(paras, ctx):
    """Score every non-noise paragraph; noise indexes are collected separately."""
    scores = {}
    noise = set()
    for i, p in paras:
        text = _para_text(p, ctx.para_text_cache)
        if _is_noise_paragraph(text, ctx):
            noise.add(i)
            continue
        scores[i] = _code_score(p, ctx)
    return scores, noise


def _promote_neighbour_code(scores, paras, ctx):
    """A paragraph shaped like a strong code neighbour joins that block.

    Returns the strong indexes as they were *before* the promotion (the output-run
    rule later uses that same snapshot)."""
    para_at = dict(paras)
    order = [i for i, _ in paras if i in scores]
    strong = {i for i in order if scores[i] >= STRONG_CODE}
    body_size = ctx.body_font_size
    # Promote in passes: a promoted line is strong for the next pass, so a
    # run of sub-threshold lines (e.g. SQL column definitions inside a
    # triple-quoted string) joins the block line by line instead of
    # splitting it. Bounded passes keep pathological docs linear-ish.
    for _pass in range(8):
        current_strong = {i for i in order if scores[i] >= STRONG_CODE}
        changed = False
        for pos, i in enumerate(order):
            if (scores[i] >= DETECTION_THRESHOLD
                    or not _para_text(para_at[i], ctx.para_text_cache).strip()
                    or para_at[i] in ctx.manual_not_code):
                continue
            for step in (-1, 1):
                q = pos + step
                hops = 0
                while (0 <= q < len(order) and hops < 3
                       and not _para_text(para_at[order[q]], ctx.para_text_cache).strip()):
                    q += step
                    hops += 1
                if not (0 <= q < len(order)) or order[q] not in current_strong:
                    continue
                a, b = para_at[i], para_at[order[q]]
                # Monospace lines are never prose, whatever their word shapes
                # (SQL fragments like "id INTEGER PRIMARY KEY AUTOINCREMENT,").
                if (_look_alike(a, b, body_size, ctx)
                        and not (_prose_line(_para_text(a, ctx.para_text_cache))
                                 and not _monospace(a, ctx))):
                    scores[i] = min(1.0, scores[i] + DETECTION_WEIGHTS["neighbour_code"])
                    changed = True
                    break
        if not changed:
            break
    _promote_mono_runs(scores, paras, ctx)
    return strong


def _promote_mono_runs(scores, paras, ctx):
    """A uniform monospace run containing strong code lines is a listing.

    Bridges interior lines the content scorer reads as prose-ish (SQL column
    definitions, struct fields, tagged lines) without letting a marginal
    lone line recruit its neighbours: a run is only promoted when at least
    one line in it is genuinely strong.
    """
    para_at = dict(paras)
    order = [i for i, _ in paras if i in scores]
    pos = 0
    while pos < len(order):
        p = para_at[order[pos]]
        if not _para_text(p, ctx.para_text_cache).strip() or not _monospace(p, ctx):
            pos += 1
            continue
        size, style = _para_size(p), _para_style_id(p)
        run = []
        q = pos
        while q < len(order):
            kp = para_at[order[q]]
            if not _para_text(kp, ctx.para_text_cache).strip():
                r = q + 1
                while r < len(order) and not _para_text(para_at[order[r]],
                                                        ctx.para_text_cache).strip():
                    r += 1
                if (r < len(order) and _monospace(para_at[order[r]], ctx)
                        and _para_size(para_at[order[r]]) == size
                        and _para_style_id(para_at[order[r]]) == style):
                    q = r
                    continue
                break
            if (not _monospace(kp, ctx) or _para_size(kp) != size
                    or _para_style_id(kp) != style):
                break
            run.append(order[q])
            q += 1
        if run and any(scores[k] >= STRONG_CODE for k in run):
            for k in run:
                if scores[k] >= 0.15:  # floor: never drag in near-empty lines
                    scores[k] = max(scores[k], DETECTION_THRESHOLD)
        pos = max(q, pos + 1)


def _noise_before_paragraphs(paras, noise, ctx):
    """An empty spacer with a large spaceBefore right before a noise paragraph is noise too."""
    extra = set()
    for k, (i, _p) in enumerate(paras):
        if i not in noise or k == 0:
            continue
        prev_i, prev = paras[k - 1]
        if _para_text(prev, ctx.para_text_cache).strip():
            continue
        ppr = prev.find(qn("w:pPr"))
        if ppr is None:
            continue
        spacing = ppr.find(qn("w:spacing"))
        if spacing is None or not spacing.get(qn("w:before")):
            continue
        try:
            if int(spacing.get(qn("w:before"))) >= 400:
                extra.add(prev_i)
        except ValueError:
            pass
    return extra


def _assemble_blocks(idxs, children, ctx, members, noise):
    """Merge members into blocks, bridging one gap (blank lines or one noise paragraph)."""
    blocks = []
    i = 0
    while i < len(idxs):
        start = idxs[i]
        end = idxs[i] + 1
        extra = set()
        j = i
        while j + 1 < len(idxs):
            nxt = idxs[j + 1]
            gap = nxt - end
            if gap == 0:
                end = nxt + 1
                j += 1
                continue
            if 1 <= gap <= 3:
                between = list(range(end, nxt))

                def _blank(k):
                    return (k not in members and k < len(children) and children[k].tag == qn("w:p")
                            and not _para_text(children[k], ctx.para_text_cache).strip())

                def _clean_blank(k):
                    # really empty: not a paragraph whose text is only page furniture (a page number)
                    return (_blank(k) and not paragraph_lines_text(children[k]).strip()
                            and not _has_noise_ref(children[k]))

                def _matches_code(k, reference):
                    return (reference is not None and _clean_blank(k)
                            and _para_size(children[k]) == _para_size(children[reference])
                            and _para_style_id(children[k]) == _para_style_id(children[reference]))

                # a listing interrupted by ONE pasted page noise paragraph (plus blanks) stays
                # one block; a blank-only gap needs the blank to look like the code
                nonblank = [k for k in between if not _blank(k)]
                if all(k in noise or _blank(k) for k in between) and len(nonblank) <= 1:
                    if not nonblank and not all(_matches_code(k, end - 1) or _matches_code(k, nxt)
                                                for k in between):
                        break
                    extra.update(between)
                    end = nxt + 1
                    j += 1
                    continue
            break
        blocks.append((start, end, extra))
        i = j + 1
    return blocks


def _promote_bridged_blanks(blocks, children, ctx, members, noise):
    """Blanks bridged inside a listing become members, so folds/edits see one block."""
    for start, stop, _extra in blocks:
        for k in range(start, stop):
            if k in members or k in noise or k >= len(children):
                continue
            if children[k].tag != qn("w:p") or _para_text(children[k], ctx.para_text_cache).strip():
                continue
            if paragraph_lines_text(children[k]).strip() or _has_noise_ref(children[k]):
                continue                    # page furniture, not a blank code line
            previous = next((m for m in range(k - 1, start - 1, -1) if m in members), None)
            following = next((m for m in range(k + 1, stop) if m in members), None)
            reference = previous if previous is not None else following
            if (reference is not None
                    and _para_size(children[k]) == _para_size(children[reference])
                    and _para_style_id(children[k]) == _para_style_id(children[reference])):
                members.add(k)


def _ranges_from_blocks(blocks, noise):
    ranges = []
    for start, end, extra in blocks:
        incl = set(range(start, end))
        incl |= (extra & noise)
        ranges.append((start, len(incl), sorted(incl)))
    return ranges


def _detect_code_block_ranges(data, context, manual_code, manual_not_code, root):
    """One detection pass: marks, scoring, neighbour/output promotion, then block ranges."""
    if root is None:
        root = _safe_xml(data["word/document.xml"])
    body = root.find(qn("w:body"))
    children = list(body)
    ctx = context or _build_detect_context(data, children)
    if _FORMAT_MEMO.get() is not ctx.fmt_memo:
        _FORMAT_MEMO.set(ctx.fmt_memo)      # reuse the walk the context build already did
    _apply_manual_marks(ctx, children, manual_code, manual_not_code)
    paras = [(i, ch) for i, ch in enumerate(children) if ch.tag == qn("w:p")]
    _collect_neighbour_props(ctx, paras)
    scores, noise = _score_paragraphs(paras, ctx)
    strong = _promote_neighbour_code(scores, paras, ctx)
    _promote_output_runs(children, scores, strong, noise, ctx)
    members = {i for i, score in scores.items() if score >= DETECTION_THRESHOLD}
    _drop_numbered_prose(members, children, ctx, scores)
    noise |= _noise_before_paragraphs(paras, noise, ctx)
    blocks = _assemble_blocks(sorted(members), children, ctx, members, noise)
    _promote_bridged_blanks(blocks, children, ctx, members, noise)
    blocks = _drop_isolated_text_singles(blocks, children, ctx, members, scores)
    return _ranges_from_blocks(blocks, noise), sorted(noise), sorted(members), scores


_NUMBERED_PROSE = re.compile(r"^\s*\d{1,2}[.)]\s+\S")
_BRACKET_PLACEHOLDER = re.compile(r"^\[[^\[\]\n]+\]$")


def _drop_numbered_prose(members, children, ctx, scores):
    """Instruction lists ("1. Buat ...", "2. Setel ...") are prose even when
    formatted in the listing's monospace font and promoted by the output-run
    rule. Only lines that guess as plain text and are not certain (1.0) drops."""
    for k in list(members):
        if scores.get(k, 0.0) >= 1.0 or children[k] in ctx.manual_code:
            continue
        text = _para_text(children[k], ctx.para_text_cache).strip()
        if _NUMBERED_PROSE.match(text) and guess_language(text) == "text":
            members.discard(k)


def _drop_isolated_text_singles(blocks, children, ctx, members, scores):
    """Drop one-paragraph blocks whose text guesses as plain prose and whose
    evidence is not certain: either a marginal score, or a long multi-word
    line (prose sentences can score strong from keyword-like starts plus
    size/mono signals). Real one-liners guess as a language, are short, or
    score strong without being long; certain signals (CodeBlock style,
    shading+mono, manual marks) score 1.0 and always keep."""
    kept = []
    for start, end, extra in blocks:
        block_members = [k for k in range(start, end) if k in members]
        if len(block_members) == 1 and end - start == 1:
            idx = block_members[0]
            score = scores.get(idx, 0.0)
            if children[idx] not in ctx.manual_code:
                text = _para_text(children[idx], ctx.para_text_cache).strip()
                placeholder = (_BRACKET_PLACEHOLDER.match(text)
                               and len(text.split()) >= 3
                               and _para_style_id(children[idx]) != "CodeBlock"
                               and guess_language(text) == "text")
                if placeholder:
                    members.discard(idx)   # "[perintah atau skrip]" fill-in box
                    continue
                if score < 1.0 and guess_language(text) == "text" and (
                        score < STRONG_CODE or len(text.split()) > 6):
                    members.discard(idx)
                    continue
        kept.append((start, end, extra))
    return kept


def detect_code_blocks(data):
    """Return the indexes of paragraphs belonging to a code block (8.4 keeps index-set API)."""
    ranges, noise, members, _ = detect_code_block_ranges(data)
    return set(members)


def clear_manual_marks():
    """Forget every element-based manual mark (the GUI switches documents or finishes an edit)."""
    _MANUAL_CODE.clear()
    _MANUAL_NOT_CODE.clear()


def mark_selection_as_code(p):
    _MANUAL_CODE.add(p)
    _MANUAL_NOT_CODE.discard(p)


def mark_selection_not_code(p):
    _MANUAL_NOT_CODE.add(p)
    _MANUAL_CODE.discard(p)
