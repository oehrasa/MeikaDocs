"""Crash-recovery session store for working copies (headless)."""
import hashlib
import json

from meikadocs import sessions


def _hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        digest.update(fh.read())
    return digest.hexdigest()


def test_create_lays_out_session_with_manifest(tmp_path):
    original = tmp_path / "report.docx"
    original.write_bytes(b"original-bytes")
    store = sessions.SessionStore(base=tmp_path / "sessions")
    session = store.create(str(original), kind="docx")
    try:
        folder = session.folder
        assert (folder / "session.json").is_file()
        assert (folder / "lock").is_file()
        assert (folder / original.name).read_bytes() == b"original-bytes"
        manifest = json.loads((folder / "session.json").read_text())
        assert manifest["original"] == str(original)
        assert manifest["kind"] == "docx"
        assert manifest["saved_hash"] == _hash(original)
    finally:
        session.discard()
    assert not folder.exists()


def test_scan_finds_stale_unsaved_session(tmp_path):
    original = tmp_path / "doc.md"
    original.write_text("hello\n", encoding="utf-8")
    store = sessions.SessionStore(base=tmp_path / "sessions")
    session = store.create(str(original), kind="md")
    folder = session.folder
    # "crash": the process dies, so the lock is released without cleanup
    session.release()
    (folder / original.name).write_text("hello changed\n", encoding="utf-8")

    store2 = sessions.SessionStore(base=tmp_path / "sessions")
    stale = store2.scan_stale()
    assert len(stale) == 1
    assert stale[0].manifest["original"] == str(original)
    assert stale[0].work_path.read_text(encoding="utf-8") == "hello changed\n"
    stale[0].discard()
    assert not folder.exists()


def test_scan_ignores_live_and_saved_sessions(tmp_path):
    original = tmp_path / "live.docx"
    original.write_bytes(b"x")
    store = sessions.SessionStore(base=tmp_path / "sessions")
    live = store.create(str(original), kind="docx")  # lock still held in-process
    try:
        assert sessions.SessionStore(base=tmp_path / "sessions").scan_stale() == []
        # an edited-then-saved session has nothing to recover
        live.work_path.write_bytes(b"edited")
        live.update_saved_hash(_hash(live.work_path))
    finally:
        live.discard()
    assert sessions.SessionStore(base=tmp_path / "sessions").scan_stale() == []


def test_scan_discards_corrupt_manifests(tmp_path):
    base = tmp_path / "sessions"
    folder = base / "meikadocs-session-broken"
    folder.mkdir(parents=True)
    (folder / "lock").write_text("")
    (folder / "session.json").write_text("{not json")
    store = sessions.SessionStore(base=base)
    assert store.scan_stale() == []
    assert not folder.exists()
