"""Markdown (README.md) support: parsing, the preview source view, and importing a block into the code box."""
import md_code
from test_editor_advanced import ready_app

README = """---
title: demo
---
# Demo *project*

Install it with **pip** and read the [docs](http://example.com).

## Install
```bash
pip install demo
```

Then run:

~~~python
def main():
    return 1
~~~

- first item
  continued here
- second item

Setext heading
--------------

    x = 1
    y = 2

````md
```
nested fence
```
````
```js
const a = 1;
"""


def _items():
    return md_code.parse_markdown(README)


def test_kinds_and_levels():
    items = _items()
    heads = [(i["level"], i["text"]) for i in items if i["kind"] == "heading"]
    assert heads == [(1, "Demo project"), (2, "Install"), (2, "Setext heading")]
    assert [i["text"] for i in items if i["kind"] == "text"][:1] == ["Install it with pip and read the docs."]
    assert "- first item continued here" in [i["text"] for i in items]


def test_code_blocks_languages_and_lines():
    code = [i for i in _items() if i["kind"] == "code"]
    assert [(c["language"], c["text"]) for c in code][:2] == [
        ("bash", "pip install demo"), ("python", "def main():\n    return 1")]
    assert code[0]["line_start"] == 10 and code[0]["line_end"] == 10 and code[0]["page_start"] == 9
    assert code[1]["parses"] is True
    assert code[2]["text"] == "x = 1\ny = 2"                       # indented block after a blank line
    assert code[3]["language"] == "md" and "```\nnested fence\n```" == code[3]["text"]
    assert code[4]["language"] == "javascript" and code[4]["text"] == "const a = 1;"   # unclosed fence runs to the end


def test_unfenced_blocks_guess_like_docx():
    java = md_code.parse_markdown("```\nimport java.util.List;\npublic class Main {}\n```\n")
    assert [i["language"] for i in java if i["kind"] == "code"] == ["java"]
    bash = md_code.parse_markdown("```\ndeploy() {\n  local env=$1\n  rsync -av dist/ \"$env:/srv/app\"\n}\n```\n")
    assert [i["language"] for i in bash if i["kind"] == "code"] == ["bash"]


def test_set_fence_language_rewrites_info_string(tmp_path):
    md = tmp_path / "note.md"
    md.write_text("# T\n\n```python\nx = 1\n```\n\n    indented = 2\n", encoding="utf-8")
    items = md_code.parse_markdown(md.read_text(encoding="utf-8"))
    code = [i for i in items if i["kind"] == "code"]
    fenced, indented = code[0], code[1]
    assert fenced.get("fenced") is True
    assert indented.get("fenced") in (False, None)
    assert md_code.set_fence_language(str(md), fenced, "bash") is True
    assert md.read_text(encoding="utf-8").split("\n")[2] == "```bash"
    assert md_code.set_fence_language(str(md), fenced, None) is True
    assert md.read_text(encoding="utf-8").split("\n")[2] == "```"
    before = md.read_text(encoding="utf-8")
    assert md_code.set_fence_language(str(md), indented, "bash") is False
    assert md.read_text(encoding="utf-8") == before


def test_set_fence_language_noop_and_crlf_preserved(tmp_path):
    md = tmp_path / "crlf.md"
    md.write_bytes(b"# T\r\n\r\n```python\r\nx = 1\r\n```\r\n")
    items = md_code.parse_markdown(md.read_bytes().decode("utf-8"))
    code = [i for i in items if i["kind"] == "code"][0]
    assert md_code.set_fence_language(str(md), code, "python") is True
    assert md.read_bytes() == b"# T\r\n\r\n```python\r\nx = 1\r\n```\r\n"  # unchanged
    assert md_code.set_fence_language(str(md), code, "bash") is True
    data = md.read_bytes()
    assert b"```bash\r\n" in data and data.count(b"\r\n") == 5


def test_set_fence_language_rejects_non_utf8_without_corruption(tmp_path):
    import pytest

    md = tmp_path / "latin.md"
    raw = b"# Caf\xe9\n\n```python\nx = 1\n```\n"  # Latin-1 byte, invalid UTF-8
    md.write_bytes(raw)
    items = md_code.parse_markdown(raw.decode("utf-8", errors="replace"))
    code = [i for i in items if i["kind"] == "code"][0]
    with pytest.raises(UnicodeDecodeError):
        md_code.set_fence_language(str(md), code, "bash")
    assert md.read_bytes() == raw


def test_set_fence_language_preserves_mode_and_symlink(tmp_path):
    import os

    if os.name == "nt":
        import pytest

        pytest.skip("POSIX permission bits only")

    real = tmp_path / "real.md"
    real.write_text("# T\n\n```python\nx = 1\n```\n", encoding="utf-8")
    os.chmod(real, 0o640)
    link = tmp_path / "link.md"
    os.symlink(real, link)
    items = md_code.parse_markdown(real.read_text(encoding="utf-8"))
    code = [i for i in items if i["kind"] == "code"][0]
    assert md_code.set_fence_language(str(link), code, "bash") is True
    assert link.is_symlink()
    assert "```bash" in real.read_text(encoding="utf-8")
    assert os.stat(real).st_mode & 0o777 == 0o640


def test_indented_text_inside_a_list_is_not_code():
    items = md_code.parse_markdown("- one\n\n    still the list item\n\nAfter.\n")
    assert not [i for i in items if i["kind"] == "code"]


def test_hash_bang_and_comments_are_not_headings():
    items = md_code.parse_markdown("```sh\n#!/bin/sh\n# comment\n```\n#!notaheading\n")
    assert [i["kind"] for i in items] == ["code", "text"]
    assert items[0]["text"] == "#!/bin/sh\n# comment"


def test_empty_and_unicode(tmp_path):
    assert md_code.parse_markdown("") == []
    path = tmp_path / "u.md"
    path.write_text("﻿# Judul\n\n```python\nprint('héllo')\n```\n", encoding="utf-8")
    items = md_code.extract_markdown_items(str(path))
    assert items[0]["text"] == "Judul" and items[1]["text"] == "print('héllo')"


def test_source_view_shows_blocks_and_loads_one(tmp_path):
    path = tmp_path / "README.md"
    path.write_text(README, encoding="utf-8")
    app = ready_app(tmp_path)
    assert app.open_pdf_source(str(path)) is True
    assert app.pdf_view and app.pdf_button.cget("text") == "Back to document"
    assert "Markdown README.md: 5 code block(s)" in app.status.get()
    first = min(app.code_flags)
    assert app.rows[first][1] == "pip install demo"
    assert app._load_pdf_block(first) is True
    assert app.code_text.get("1.0", "end-1c") == "pip install demo"
    assert app.lang_var.get() == "bash"
    assert "line 10" in app.status.get()
    app.close_pdf_source()
    assert app.pdf_view is None
    app.destroy()


def test_import_into_the_code_box_with_a_single_block_and_save_all(tmp_path):
    one = tmp_path / "one.md"
    one.write_text("# T\n```python\nprint(1)\n```\n", encoding="utf-8")
    app = ready_app(tmp_path)
    app.import_code_from_markdown(str(one))
    assert app.code_text.get("1.0", "end-1c") == "print(1)" and app.lang_var.get() == "python"
    many = tmp_path / "README.md"
    many.write_text(README, encoding="utf-8")
    app.open_pdf_source(str(many))
    out = tmp_path / "out"
    out.mkdir()
    assert app.save_pdf_blocks(str(out)) == 5
    names = sorted(p.name for p in out.iterdir())
    assert names[0].startswith("block_01_L10.") and names[0].endswith(".sh")
    app.destroy()


def test_dropping_a_markdown_file_opens_it(tmp_path):
    path = tmp_path / "README.md"
    path.write_text(README, encoding="utf-8")
    app = ready_app(tmp_path)

    class Event:
        data = "{" + str(path) + "}"
    app.on_drop(Event())
    assert app.pdf_view and app.pdf_view["path"] == str(path)
    app.destroy()


def test_a_bad_markdown_file_reports_instead_of_crashing(tmp_path, monkeypatch):
    import meikadocs.app as gui
    errors = []
    app = ready_app(tmp_path)
    monkeypatch.setattr(gui.messagebox, "showerror", lambda title, text, **k: errors.append(text))
    assert app.open_pdf_source(str(tmp_path / "missing.md")) is False
    assert errors
    app.destroy()


def test_the_projects_own_readme_parses_without_losing_code():
    import os
    path = os.path.join(os.path.dirname(__file__), "..", "README.md")
    items = md_code.extract_markdown_items(path)
    assert any(i["kind"] == "heading" for i in items)
    raw = open(path, encoding="utf-8").read()
    fences = sum(1 for line in raw.splitlines() if line.lstrip().startswith("```"))
    assert len([i for i in items if i["kind"] == "code"]) <= fences // 2 + 1


# --- review regressions ---

def test_front_matter_needs_yaml_content():
    # a leading thematic break + prose must not be eaten as front matter
    items = md_code.parse_markdown("---\nSome text\n---\n# Head\n")
    assert any("Some text" in i["text"] for i in items), items
    # real front matter is still skipped
    items = md_code.parse_markdown("---\ntitle: demo\ntags:\n  - a\n---\n# Head\n")
    assert not any("title: demo" in i["text"] for i in items), items


def test_inline_code_is_untouched_by_other_inline_rules():
    assert md_code._inline("Use `[a](b)` and `*x*` here") == "Use [a](b) and *x* here"
    assert md_code._inline("span ``a`b`` end") == "span a`b end"


def test_link_url_with_parentheses():
    assert md_code._inline("See [x](http://a/b(c)) end") == "See x end"


def test_tilde_fence_info_may_contain_a_backtick():
    items = md_code.parse_markdown("~~~ `x`\nbody\n~~~\n")
    assert items and items[0]["kind"] == "code" and items[0]["text"] == "body", items


def test_fenced_code_indented_inside_a_list_item():
    items = md_code.parse_markdown("1. item\n\n    ```python\n    x = 1\n    ```\n")
    code = [i for i in items if i["kind"] == "code"]
    assert code and code[0]["text"] == "x = 1", items


def test_blockquote_with_leading_spaces():
    items = md_code.parse_markdown("  > quoted\n")
    assert items[0]["text"] == "quoted", items


def test_nested_blockquote_fenced_code_keeps_its_depth():
    items = md_code.parse_markdown("> > ```python\n> > x = 1\n> > ```\n\nAfter\n")
    code = [i for i in items if i["kind"] == "code"]
    assert code and code[0]["text"] == "x = 1", items
    assert code[0]["parses"] is True, items
    assert any(i["kind"] == "text" and i["text"] == "After" for i in items), items


def test_blockquote_fenced_code_preserves_literal_gt():
    items = md_code.parse_markdown("> ```python\n> a > b\n> ```\n")
    code = [i for i in items if i["kind"] == "code"]
    assert code and code[0]["text"] == "a > b", items


def test_html_comment_is_not_prose():
    items = md_code.parse_markdown("<!-- note -->\ntext\n")
    assert all("<!--" not in i["text"] for i in items), items


# --- group 4: remaining mediums ---

def test_heading_inside_a_blockquote():
    items = md_code.parse_markdown("> # Quoted heading\n> prose line\n")
    assert any(i["kind"] == "heading" and i["text"] == "Quoted heading" for i in items), items


def test_multiline_blockquote_joins_its_lines():
    items = md_code.parse_markdown("> first line\n> second line\n")
    assert items[0]["text"] == "first line second line", items


def test_empty_fenced_block_is_kept():
    items = md_code.parse_markdown("```python\n```\n")
    assert [i["kind"] for i in items] == ["code"], items
    assert items[0]["text"] == ""


def test_html_comment_spanning_paragraphs_is_dropped():
    items = md_code.parse_markdown("before\n\n<!-- hidden\n\nstill hidden -->\n\nafter\n")
    assert [i["text"] for i in items] == ["before", "after"], items
