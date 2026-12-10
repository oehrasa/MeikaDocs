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


def test_icon_prefix_does_not_hide_shell_lines():
    assert engine.guess_language("\uec03pip install flask") == "bash"
    assert engine.guess_language("\uec03python app.py") == "bash"
