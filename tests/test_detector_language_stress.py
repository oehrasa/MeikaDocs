"""Cross-language detector stress matrix.

Every listing contains deliberately "weak" interior lines (bare braces,
closing punctuation, long string lines, comments) that must not split the
block into fragments the way the SQLite column lines did.
"""
import io
import zipfile

import pytest
from lxml import etree

import insert_highlighted_code as engine

docx = pytest.importorskip("docx")

PROSE = ["In this section we explain how the algorithm works and why it matters.",
         "The following listing shows the full implementation of the idea."]

CASES = {
    "python_embedded_sql": ("python", [
        "def init_db(conn):",
        '    conn.execute("""',
        "        CREATE TABLE IF NOT EXISTS karyawan (",
        "        id INTEGER PRIMARY KEY AUTOINCREMENT,",
        "        nama TEXT NOT NULL,",
        "        gaji_pokok REAL DEFAULT 0",
        "    )",
        '    """)',
        "    conn.commit()",
    ]),
    "python_embedded_json": ("python", [
        "def dump(payload):",
        "    body = {",
        '        "name": payload.name,',
        '        "items": [',
        '            {"id": x.id, "label": x.label}',
        "            for x in payload.items",
        "        ],",
        "    }",
        "    return body",
    ]),
    "javascript_template_literal": ("javascript", [
        "function render(user) {",
        "  const html = `",
        "    <div class=\"card\">",
        "      <p>${user.name}</p>",
        "    </div>",
        "  `;",
        "  return html;",
        "}",
    ]),
    "java_generics_annotations": ("java", [
        "@Override",
        "public Map<String, List<Item>> group(List<Item> items) {",
        "    Map<String, List<Item>> out = new HashMap<>();",
        "    for (Item item : items) {",
        "        out.computeIfAbsent(item.kind(), k -> new ArrayList<>()).add(item);",
        "    }",
        "    return out;",
        "}",
    ]),
    "c_macro_struct_init": ("c", [
        "#define MAX(a, b) ((a) > (b) ? (a) : (b))",
        "struct point {",
        "    int x;",
        "    int y;",
        "};",
        "int main(void) {",
        "    struct point p = {",
        "        .x = 1,",
        "        .y = 2,",
        "    };",
        "    return MAX(p.x, p.y);",
        "}",
    ]),
    "go_struct_tags": ("go", [
        "package main",
        "type User struct {",
        '    Name string `json:"name"`',
        '    Age  int    `json:"age"`',
        "}",
        "func (u User) String() string {",
        "    return u.Name",
        "}",
    ]),
    "html_inline_script": ("html", [
        "<!DOCTYPE html>",
        "<html>",
        "<head>",
        "  <style>",
        "    .card { margin: 0; }",
        "  </style>",
        "</head>",
        "<body>",
        "  <script>",
        "    const x = { a: 1 };",
        "  </script>",
        "</body>",
        "</html>",
    ]),
    "json_nested": ("json", [
        "{",
        '  "name": "report",',
        '  "tags": [',
        '    "a",',
        '    "b"',
        "  ],",
        '  "meta": {',
        '    "count": 2,',
        '    "ok": true',
        "  }",
        "}",
    ]),
    "sql_multiline": ("sql", [
        "SELECT u.name, COUNT(o.id) AS orders",
        "FROM users u",
        "JOIN orders o ON o.user_id = u.id",
        "WHERE u.active = 1",
        "GROUP BY u.name",
        "HAVING COUNT(o.id) > 5",
        "ORDER BY orders DESC;",
    ]),
    "xml_block": ("xml", [
        "<project>",
        "  <dependencies>",
        '    <dependency group="a">',
        "      <version>1</version>",
        "    </dependency>",
        "  </dependencies>",
        "</project>",
    ]),
    "bash_heredoc_python": (None, [
        "cat <<'EOF' > app.py",
        "import sys",
        "def main():",
        "    return 0",
        "EOF",
        "python3 app.py",
    ]),
}


def _build(lines):
    doc = docx.Document()
    doc.add_heading("Chapter", 1)
    for text in PROSE:
        doc.add_paragraph(text)
    for line in lines:
        run = doc.add_paragraph().add_run(line)
        run.font.name = "Consolas"
        run.font.size = docx.shared.Pt(9)
    doc.add_paragraph(PROSE[1])
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as z:
        return {name: z.read(name) for name in z.namelist()}


@pytest.mark.parametrize("case", sorted(CASES), ids=sorted(CASES))
def test_listing_is_one_contiguous_block(case):
    _language, lines = CASES[case]
    data = _build(lines)
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    texts = [engine.paragraph_text(child) for child in body]
    found = engine.detect_code_blocks(data)
    truth = {texts.index(line) for line in lines}
    missed = sorted(truth - found)
    assert not missed, [texts[i] for i in missed]
    # one contiguous block, no prose caught between
    span = range(min(truth), max(truth) + 1)
    assert all(i in found for i in span), sorted(set(span) - found)


@pytest.mark.parametrize("case", sorted(CASES), ids=sorted(CASES))
def test_listing_guesses_its_own_language(case):
    language, lines = CASES[case]
    if language is None:
        pytest.skip("mixed-language listing: contiguity only")
    guessed = engine.guess_language("\n".join(lines))
    assert guessed == language or (language == "c" and guessed == "cpp"), guessed
