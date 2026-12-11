"""Flattened Python must not be silently re-scoped: keep the original with a warning."""
import ast

from code_repair import REPAIR_WARNING, repair_python_indent

def test_call_after_function_keeps_module_scope():
    lines = ["def f():", "return 1", "print(f())"]
    repaired, warnings = repair_python_indent(lines)
    # whatever the indentation, the last statement must stay at module scope
    last = [l for l in repaired if l.strip() == "print(f())"][0]
    assert not last.startswith(" "), repaired
    # or, if it can't be determined, the original comes back with a warning
    if repaired == lines:
        assert REPAIR_WARNING in warnings

def test_call_after_class_keeps_module_scope():
    lines = ["class C:", "def m(self):", "return 1", "c = C()"]
    repaired, warnings = repair_python_indent(lines)
    last = [l for l in repaired if l.strip() == "c = C()"][0]
    assert not last.startswith(" "), repaired


def test_a_comment_mentioning_the_class_does_not_block_repair():
    lines = ["class A:", "def m(self):", "return 1", "# A is explained here", "def n(self):", "return 2"]
    repaired, warnings = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    assert any("# A is explained here" in line for line in repaired)
