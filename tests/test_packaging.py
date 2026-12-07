"""Packaging metadata stays in sync with the code."""
import importlib
import os
import re
try:
    import tomllib
except ImportError:                     # Python < 3.11
    import tomli as tomllib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _pyproject():
    with open(os.path.join(REPO, "pyproject.toml"), "rb") as fh:
        return tomllib.load(fh)


def _requirement_names(text):
    return {re.split(r"[<>=!~ ]", r)[0].strip().lower() for r in text.split() if r.strip()}


def test_version_matches_the_gui():
    import meikadocs.app as insert_code_gui
    assert _pyproject()["project"]["version"] == insert_code_gui.VERSION


def test_console_scripts_point_at_real_functions():
    scripts = _pyproject()["project"]["scripts"]
    assert scripts
    for target in scripts.values():
        module, function = target.split(":")
        assert hasattr(importlib.import_module(module), function), target


def test_runtime_dependencies_match_requirements_txt():
    requirements = open(os.path.join(REPO, "requirements.txt"), encoding="utf-8").read()
    declared = _requirement_names(" ".join(_pyproject()["project"]["dependencies"]))
    assert _requirement_names(requirements) == declared
