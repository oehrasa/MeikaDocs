"""Round 8 item 8.5: code_repair.py."""
import ast
import os
import sys

import pytest

import insert_highlighted_code as engine
from code_repair import (
    REPAIR_WARNING,
    normalize_block,
    repair_python_indent,
    split_joined_statements,
    split_joined_statements_in_block,
)

SYNTHETIC_LOST = [
    "class Foo:",
    "def a(self):",
    "return 1",
    "def b(self):",
    "return 2",
]

JS = ["function f(){", "return 1;", "}", "const x=2;"]


def test_synthetic_python_reindents_parses_and_roundtrips():
    repaired, warnings = repair_python_indent(SYNTHETIC_LOST)
    assert warnings == []
    text = "\n".join(repaired)
    ast.parse(text)  # parses
    # round-trip through the engine produces a valid insertable block
    blocks = engine.tokenize_lines(text, "python")
    assert blocks
    reparsed, w2 = repair_python_indent(text.split("\n"))
    assert "\n".join(reparsed) == text  # round-trips stable


def test_colon_opens_block_and_align_else_elif_except_finally():
    lines = ["if x:", "y()", "else:", "z()"]
    repaired, w = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    txt = "\n".join(repaired)
    assert "else:" in txt
    # else aligns with if (same indent)
    ifl = [l for l in repaired if l.strip() == "if x:"][0]
    el = [l for l in repaired if l.strip() == "else:"][0]
    assert (len(ifl) - len(ifl.lstrip())) == (len(el) - len(el.lstrip()))
    # try/except/finally align
    t = repair_python_indent(["try:", "a()", "except:", "b()", "finally:", "c()"])[0]
    ast.parse("\n".join(t))


def test_unrepairable_returns_original_plus_warning():
    bad = ["def f(:", "    return", "}}}", "   x = ", "class"]
    repaired, warnings = repair_python_indent(bad)
    assert repaired == bad
    assert REPAIR_WARNING in warnings
    assert warnings == ["indentation could not be repaired, review manually"]


def test_javascript_is_never_reindented():
    out, warnings, removed = normalize_block("\n".join(JS), language="javascript")
    assert out == "\n".join(JS)
    assert warnings == []


def test_decorators_align_with_following_def():
    lines = ["class C:", "@deco", "def m(self):", "return 1"]
    repaired, w = repair_python_indent(lines)
    ast.parse("\n".join(repaired))  # parses
    assert any("@deco" in l for l in repaired)


def test_split_joined_statements_conservative_and_gated_on_ast():
    line = "print(1)    print(2)"
    halves = split_joined_statements(line)
    assert halves == ["print(1)", "print(2)"]
    # already-parses block not split
    out = split_joined_statements_in_block(["print(1)", "print(2)"])
    assert out == ["print(1)", "print(2)"]
    # not split when halves aren't known calls/keywords
    assert split_joined_statements("hello    world") == ["hello    world"]
    # not split when already parses
    assert split_joined_statements_in_block(["x = 1    # comment two  spaces"]) == ["x = 1    # comment two  spaces"]


def test_normalize_lists_noise_and_removes_only_after_confirmation():
    code = "def f():\n    Page header text\n    return 1\n    Page header text"
    kept, _, removed = normalize_block(code, language="python", noise_indexes=[1, 3], apply_noise_removal=False)
    assert removed == [] and "Page header text" in kept          # nothing is removed without confirmation
    out, _, removed = normalize_block(code, language="python", noise_indexes=[1, 3, 99], apply_noise_removal=True)
    assert removed == [1, 3] and out == "def f():\n    return 1"      # out-of-range indexes are ignored


def test_noise_removal_also_applies_to_other_languages():
    code = "int main() {\nFooter 3\n  return 0;\n}"
    out, _, removed = normalize_block(code, language="c", noise_indexes=[1], apply_noise_removal=True)
    assert removed == [1] and out == "int main() {\n  return 0;\n}"


# --- repair quality (group 2) ---

def test_comment_only_suite_gets_a_pass_so_the_block_parses():
    lines = ["class A:", "def m(self):", "# only a comment", "def n(self):", "return 1"]
    repaired, warnings = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    assert any("pass" in w for w in warnings), warnings


def test_colon_inside_a_multiline_string_does_not_open_a_suite():
    lines = ['text = """', "if this: looks like code", '"""', "x = 1"]
    repaired, warnings = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    assert repaired[1] == "if this: looks like code"      # string content untouched


def test_registry_dispatches_python_and_never_touches_other_languages():
    from code_repair import REPAIRERS, normalize_block
    assert "python" in REPAIRERS
    js = "function f(){\nreturn 1;\n}"
    assert normalize_block(js, language="javascript")[0] == js
    out = normalize_block("def f():\nreturn 1", language="python")[0]
    assert "    return 1" in out


def test_joined_statements_are_split_when_the_candidate_still_fails():
    lines = ["def set(self, nilai):", "if nilai <= 0:", "raise ValueError('bad')  self._nilai = nilai"]
    repaired, warnings = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    assert any("raise ValueError" in l for l in repaired)
    assert any(l.strip() == "self._nilai = nilai" for l in repaired)


def test_zero_indent_lines_return_to_module_scope():
    # the sample's shape: class at column 0, members at one space, a call at column 0
    lines = ["class A:", " def m(self):", "  return 1", "A()"]
    repaired, warnings = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    assert repaired[-1] == "A()", repaired


def test_async_methods_return_to_class_level():
    lines = ["class A:", "async def m(self):", "return 1", "async def n(self):", "return 2"]
    repaired, warnings = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    assert repaired[1].startswith("    async def m")
    assert repaired[3].startswith("    async def n")


@pytest.mark.skipif(sys.version_info < (3, 10), reason="match statement needs Python 3.10+")
def test_case_aligns_with_its_match():
    lines = ["match x:", "case 1:", "a()", "case 2:", "b()"]
    repaired, warnings = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    cases = [l for l in repaired if l.strip().startswith("case")]
    assert {len(l) - len(l.lstrip()) for l in cases} == {4}, repaired


@pytest.mark.skipif(not os.environ.get("INSERT_CODE_SAMPLES"), reason="no local sample folder")
def test_local_samples_repair_python_blocks():
    """Optional golden run over a local folder of real DOCX samples (never committed).

    Set INSERT_CODE_SAMPLES=/path/to/docx_Sample. Only Python-labelled blocks are
    counted; the threshold is deliberately modest because a few samples are limited.
    """
    import glob
    import insert_highlighted_code as engine
    folder = os.environ["INSERT_CODE_SAMPLES"]
    total = ok = 0
    for path in sorted(glob.glob(os.path.join(folder, "*.docx"))):
        _, data = engine.load(path)
        ranges, noise, _, _ = engine.detect_code_block_ranges(data)
        for start, count, _ in ranges:
            text = engine.code_block_text(data, start, count, skip_indexes=noise)
            if engine.guess_language(text) != "python":
                continue
            total += 1
            repaired, _ = repair_python_indent(text.split("\n"))
            try:
                ast.parse("\n".join(repaired))
                ok += 1
            except SyntaxError:
                pass
    assert total
    rate = ok / total
    print("local samples: %d/%d python blocks repaired (%.2f)" % (ok, total, rate))
    assert rate >= 0.8


def test_icon_font_prefix_is_removed_when_repairing():
    lines = ["\uec03def f(x):", "\uec03    if x:", "\uec03        return x + 1"]
    repaired, warnings = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    assert all("\uec03" not in line for line in repaired), repaired
    assert any("icon" in warning for warning in warnings), warnings


def test_except_aligns_with_try_even_after_nested_blocks():
    lines = ["def f():", "try:", "if x:", "raise ValueError('x')", "except ValueError:", "pass"]
    repaired, warnings = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    text = repaired
    assert text[1].startswith("    try:") and text[4].startswith("    except"), text
