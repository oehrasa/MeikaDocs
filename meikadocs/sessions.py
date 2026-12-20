"""Crash-recovery sessions for working copies.

Each open document's working copy lives in a session folder under the user
cache directory, guarded by an exclusive lock on `lock`. On startup a new
instance scans for sessions whose lock is free (the owning process is gone
- crashed or killed) and whose working copy differs from the last saved
hash: those hold unsaved work and are offered for recovery. A normally
closed document discards its session, so nothing lingers.
"""
import hashlib
import json
import os
import platform
import shutil
import pathlib
import tempfile
import time
import uuid

SESSION_PREFIX = "meikadocs-session-"
MANIFEST = "session.json"
LOCK = "lock"


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sessions_root():
    """Per-user cache folder for working-copy sessions."""
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    elif system == "Darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Caches")
    else:
        base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "meikadocs", "sessions")


def _try_lock(fd):
    """Exclusive non-blocking lock on an open fd; False if another process holds it."""
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _write_manifest(folder, data):
    path = os.path.join(folder, MANIFEST)
    fd, tmp = tempfile.mkstemp(prefix=".manifest-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


class Session:
    """One document's working-copy session (lock held while alive)."""

    def __init__(self, folder, lock_fd, manifest):
        self.folder = pathlib.Path(folder)
        self._lock_fd = lock_fd
        self.manifest = manifest

    @property
    def work_path(self):
        return self.folder / self.manifest["work"]

    def update_saved_hash(self, saved_hash):
        self.manifest["saved_hash"] = saved_hash
        _write_manifest(str(self.folder), self.manifest)

    def release(self):
        """Drop the lock without deleting anything (crash simulation/tests)."""
        if self._lock_fd is not None:
            try:
                os.close(self._lock_fd)
            except OSError:
                pass
            self._lock_fd = None

    def discard(self):
        self.release()
        shutil.rmtree(str(self.folder), ignore_errors=True)


class SessionStore:
    def __init__(self, base=None):
        self.base = base or sessions_root()

    def create(self, original, kind="docx"):
        """Copy `original` into a new locked session and return it."""
        original = os.path.abspath(original)
        os.makedirs(self.base, exist_ok=True)
        folder = os.path.join(self.base, SESSION_PREFIX + uuid.uuid4().hex)
        os.makedirs(folder)
        lock_fd = os.open(os.path.join(folder, LOCK), os.O_RDWR | os.O_CREAT, 0o600)
        if not _try_lock(lock_fd):
            os.close(lock_fd)
            shutil.rmtree(folder, ignore_errors=True)
            raise OSError("Could not lock the new session folder")
        work_name = os.path.basename(original) or "document"
        work = os.path.join(folder, work_name)
        shutil.copyfile(original, work)
        manifest = {"original": original, "kind": kind, "work": work_name,
                    "saved_hash": file_hash(original), "created_at": time.time()}
        _write_manifest(folder, manifest)
        return Session(folder, lock_fd, manifest)

    def scan_stale(self):
        """Sessions left behind by dead processes that hold unsaved changes.

        Returned sessions keep their lock (so two instances cannot both
        offer the same recovery); the caller must discard() or adopt them."""
        if not os.path.isdir(self.base):
            return []
        result = []
        for name in sorted(os.listdir(self.base)):
            folder = pathlib.Path(self.base) / name
            if not name.startswith(SESSION_PREFIX) or not os.path.isdir(folder):
                continue
            lock_path = str(folder / LOCK)
            try:
                lock_fd = os.open(lock_path, os.O_RDWR)
            except OSError:
                continue
            if not _try_lock(lock_fd):
                os.close(lock_fd)  # a live process owns it
                continue
            try:
                with open(folder / MANIFEST, encoding="utf-8") as fh:
                    manifest = json.load(fh)
                work = folder / manifest["work"]
                stale = (file_hash(work) != manifest.get("saved_hash"))
            except Exception:
                stale = False
            session = Session(folder, lock_fd, manifest if stale else {})
            if not stale:
                session.discard()
                continue
            result.append(session)
        return result
