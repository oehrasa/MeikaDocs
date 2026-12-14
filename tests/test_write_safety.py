"""Write-path safety: permission preservation and editor lock detection."""
import os
import stat

import pytest

from meikadocs.engine import document as engine
from test_engine import make_docx

posix_only = pytest.mark.skipif(os.name == "nt", reason="POSIX modes only")


def _mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


@posix_only
def test_engine_write_preserves_file_mode(tmp_path):
    doc = make_docx(tmp_path / "mode.docx")
    os.chmod(doc, 0o640)
    engine.insert_code(doc, "x = 1\n", 0, backup=False, language="python")
    assert _mode(doc) == 0o640


@posix_only
def test_copy_document_preserves_existing_mode_and_defaults_new(tmp_path):
    doc = make_docx(tmp_path / "src.docx")
    dest = tmp_path / "dest.docx"
    dest.write_bytes(b"old")
    os.chmod(dest, 0o604)
    engine.copy_document(doc, dest)
    assert _mode(dest) == 0o604

    fresh = tmp_path / "fresh.docx"
    engine.copy_document(doc, fresh)
    assert _mode(fresh) == 0o644


def test_locks_present_detects_libreoffice_and_word(tmp_path):
    doc = make_docx(tmp_path / "locked.docx")
    assert engine.locks_present(doc) == []
    lo_lock = tmp_path / ".~lock.locked.docx#"
    lo_lock.write_text("")
    assert engine.locks_present(doc) == [str(lo_lock)]
    lo_lock.unlink()
    word_lock = tmp_path / "~$locked.docx"
    word_lock.write_text("")
    assert engine.locks_present(doc) == [str(word_lock)]


def test_engine_write_refuses_locked_target(tmp_path):
    doc = make_docx(tmp_path / "locked.docx")
    (tmp_path / ".~lock.locked.docx#").write_text("")
    with pytest.raises(PermissionError):
        engine.insert_code(doc, "x = 1\n", 0, backup=False, language="python")


def test_copy_document_refuses_locked_dest(tmp_path):
    doc = make_docx(tmp_path / "src.docx")
    dest = tmp_path / "dest.docx"
    dest.write_bytes(b"old")
    (tmp_path / "~$dest.docx").write_text("")
    with pytest.raises(PermissionError):
        engine.copy_document(doc, dest)


def test_copy_document_ignore_locks_override(tmp_path):
    doc = make_docx(tmp_path / "src.docx")
    dest = tmp_path / "dest.docx"
    dest.write_bytes(b"old")
    (tmp_path / "~$dest.docx").write_text("")
    engine.copy_document(doc, dest, ignore_locks=True)
    assert dest.read_bytes() != b"old"
