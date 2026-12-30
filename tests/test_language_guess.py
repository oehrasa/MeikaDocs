"""Detected language for short lines, shell commands and program output."""
import insert_highlighted_code as engine


def test_shell_commands_are_bash():
    assert engine.guess_language("ls -a : file yang tersembunyi") == "bash"
    assert engine.guess_language("cd /nama_direktori : pindah direktori") == "bash"
    assert engine.guess_language("rm [PILIHAN]... [BERKAS]...") == "bash"
    assert engine.guess_language("#!/bin/sh\ncd /tmp\necho hi") == "bash"


def test_plain_python_assignment_is_python():
    assert engine.guess_language("umum = MetodePembayaran(50000)") == "python"


def test_program_output_is_not_an_obscure_language():
    out = "[SISTEM KASIR] Tagihan: Rp250,000\nMetode : Virtual Account BSI"
    assert engine.guess_language(out) == "text"


def test_real_sql_is_still_sql():
    assert engine.guess_language("SELECT name FROM users WHERE age > 18;") in ("sql", "transact-sql")


def test_html_with_class_attributes_is_not_python():
    html = '<!DOCTYPE html>\n<html><body><div class="card">hi</div></body></html>'
    assert engine.guess_language(html) == "html"


def test_css_is_not_python_because_of_align_self():
    css = ("*{box-sizing:border-box}"
           "body{margin:0;color:#203047}"
           ".form-action{align-self:end}\n")
    assert engine.guess_language(css) == "css"


def test_java_import_is_not_python():
    code = "import java.util.List;\npublic class Main {}"
    assert engine.guess_language(code) == "java"


def test_go_with_import_is_not_python():
    code = 'package main\nimport "fmt"\nfunc main() {}'
    assert engine.guess_language(code) == "go"


def test_json_object_is_not_python():
    assert engine.guess_language('{"name": "x", "version": 1}') == "json"
    pretty = '{\n  "name": "x",\n  "tags": ["a", "b"]\n}'
    assert engine.guess_language(pretty) == "json"


def test_javascript_const_is_javascript():
    code = "const app = express();\napp.listen(3000);"
    assert engine.guess_language(code) == "javascript"
    arrow = "const add = (a, b) => a + b;"
    assert engine.guess_language(arrow) == "javascript"


def test_c_include_and_php_open_tag():
    assert engine.guess_language('#include <stdio.h>\nint main(void) { printf("hi"); }') == "c"
    assert engine.guess_language("<?php\n$name = $_GET['name'];") == "php"


def test_bash_function_with_local_and_rsync_is_bash():
    code = 'deploy() {\n  local env=$1\n  rsync -av dist/ "$env:/srv/app"\n}'
    assert engine.guess_language(code) == "bash"


def test_shell_keywords_and_common_commands_are_bash():
    loop = ("for m in 600 640 644 700 755; do\n    chmod $m data.txt\n"
            "    stat -c '%a %A %n' data.txt\ndone")
    assert engine.guess_language(loop) == "bash"
    assert engine.guess_language("umask 027\ntouch baru.txt\nstat -c '%a %n' baru.txt") == "bash"


def test_python_for_loop_is_not_bash():
    assert engine.guess_language("for x in items:\n    print(x)") == "python"
    assert engine.guess_language("if not ready:\n    return None") == "python"


def test_icon_prefixed_python_still_parses():
    code = "\uec03import sqlite3\n\ndef init():\n    return sqlite3.connect('x.db')\n"
    assert engine.python_parses(code) is True
    assert engine.python_parses("def broken(:\n") is False


def test_directory_tree_line_is_not_a_bogus_language():
    tree = "├── repository.py      <-- BARU: Jembatan konversi Objek <-> Database SQLite"
    assert engine.guess_language(tree) == "text"


def test_icon_prefix_does_not_hide_shell_lines():
    assert engine.guess_language("\uec03pip install flask") == "bash"
    assert engine.guess_language("\uec03python app.py") == "bash"
