"""Batch CLI: --batch applies one insertion to every .docx matching a glob."""
import sys

import pytest

from meikadocs.engine import document as engine
from test_engine import make_docx


def _snippet(tmp_path):
    p = tmp_path / "snippet.py"
    p.write_text("def f(x):\n    return x + 1\n", encoding="utf-8")
    return p


def _run(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["meikadocs-cli"] + argv)
    return engine.main()


def test_batch_inserts_into_every_matching_document(tmp_path, monkeypatch, capsys):
    docs = [make_docx(tmp_path / "a.docx"), make_docx(tmp_path / "b.docx")]
    rc = _run(monkeypatch, ["--batch", str(tmp_path / "*.docx"), str(_snippet(tmp_path)),
                            "--after-text", "Hello world"])
    assert rc == 0
    for doc in docs:
        rows = engine.describe_body(doc)
        assert any("def f(x):" in text for _i, text, _im in rows)
    out = capsys.readouterr().out
    assert "Updated 2 of 2 documents" in out


def test_batch_continues_past_a_failure_and_reports_it(tmp_path, monkeypatch, capsys):
    good = make_docx(tmp_path / "a-good.docx")
    engine.insert_text(good, "Lampiran kode", 0, backup=False)
    make_docx(tmp_path / "b-bad.docx")          # does not contain the anchor text
    rc = _run(monkeypatch, ["--batch", str(tmp_path / "*.docx"), str(_snippet(tmp_path)),
                            "--after-text", "Lampiran"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "Updated 1 of 2 documents" in out and "FAIL" in out
    rows = engine.describe_body(good)
    assert any("def f(x):" in text for _i, text, _im in rows)


def test_batch_writes_a_backup_by_default_and_honours_no_backup(tmp_path, monkeypatch):
    make_docx(tmp_path / "a.docx")
    _run(monkeypatch, ["--batch", str(tmp_path / "*.docx"), str(_snippet(tmp_path)),
                       "--after-text", "Hello world"])
    assert (tmp_path / "a.docx.bak").exists()

    other = tmp_path / "no-bak"
    other.mkdir()
    make_docx(other / "b.docx")
    _run(monkeypatch, ["--batch", str(other / "*.docx"), str(_snippet(tmp_path)),
                       "--after-text", "Hello world", "--no-backup"])
    assert not (other / "b.docx.bak").exists()


def test_batch_rejects_list_out_and_empty_glob(tmp_path, monkeypatch):
    make_docx(tmp_path / "a.docx")
    snip = str(_snippet(tmp_path))
    with pytest.raises(SystemExit):
        _run(monkeypatch, ["--batch", "--list", str(tmp_path / "*.docx"), snip])
    with pytest.raises(SystemExit):
        _run(monkeypatch, ["--batch", "--out", str(tmp_path / "o.docx"),
                           str(tmp_path / "*.docx"), snip, "--after-text", "Hello world"])
    with pytest.raises(SystemExit):
        _run(monkeypatch, ["--batch", str(tmp_path / "*.nope"), snip, "--after-text", "Hello world"])


def test_single_file_cli_still_works(tmp_path, monkeypatch):
    doc = make_docx(tmp_path / "one.docx")
    rc = _run(monkeypatch, [str(doc), str(_snippet(tmp_path)), "--after-index", "0", "--no-backup"])
    assert rc in (0, None)
    rows = engine.describe_body(doc)
    assert any("def f(x):" in text for _i, text, _im in rows)
