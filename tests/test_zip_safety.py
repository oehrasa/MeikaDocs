"""Untrusted .docx packages must not escape the target dir or exhaust memory."""
import zipfile

import pytest

from meikadocs.engine import package


def _docx(tmp_path, entries, name="t.docx"):
    p = tmp_path / name
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        for entry, data in entries.items():
            z.writestr(entry, data)
    return p


def test_rejects_traversal_entry(tmp_path):
    p = _docx(tmp_path, {"word/document.xml": b"<w:document/>", "../evil.txt": b"x"})
    with pytest.raises(ValueError, match="Unsafe entry name"):
        package.load(p)


def test_rejects_absolute_entry(tmp_path):
    p = _docx(tmp_path, {"word/document.xml": b"<w:document/>", "/etc/evil": b"x"})
    with pytest.raises(ValueError, match="Unsafe entry name"):
        package.load(p)


def test_rejects_backslash_traversal(tmp_path):
    p = _docx(tmp_path, {"word/document.xml": b"<w:document/>", "..\\evil.txt": b"x"})
    with pytest.raises(ValueError, match="Unsafe entry name"):
        package.load(p)


def test_rejects_oversized_total(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "MAX_TOTAL_BYTES", 1024)
    p = _docx(tmp_path, {"word/document.xml": b"<w:document/>", "big.bin": b"0" * 4096})
    with pytest.raises(ValueError, match="too large"):
        package.load(p)


def test_rejects_oversized_entry(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "MAX_ENTRY_BYTES", 512)
    p = _docx(tmp_path, {"word/document.xml": b"<w:document/>", "big.bin": b"0" * 4096})
    with pytest.raises(ValueError, match="entry too large"):
        package.load(p)


def test_normal_docx_still_loads(tmp_path):
    p = _docx(tmp_path, {"word/document.xml": b"<w:document/>", "word/styles.xml": b"<x/>"})
    infos, data = package.load(p)
    assert "word/document.xml" in data
    assert len(infos) == 2


def test_save_refuses_unsafe_name(tmp_path):
    info = zipfile.ZipInfo("../evil.txt")
    with pytest.raises(ValueError, match="unsafe entry name"):
        package.save(tmp_path / "out.docx", [info], {"../evil.txt": b"x"})
