"""DOCX package I/O: loading, atomic writes and backups."""
import datetime
import os
import platform
import shutil
import stat
import subprocess
import tempfile
import zipfile

from pathlib import PurePosixPath

from lxml import etree

# Hard caps for untrusted packages (a .docx is an arbitrary ZIP).
MAX_ENTRY_BYTES = 512 * 1024 * 1024
MAX_TOTAL_BYTES = 1024 * 1024 * 1024


def _safe_entry_name(name):
    """False for names that could escape the target directory when extracted."""
    if not name or "\x00" in name:
        return False
    norm = name.replace("\\", "/")
    pp = PurePosixPath(norm)
    if pp.is_absolute() or ".." in pp.parts:
        return False
    first = pp.parts[0] if pp.parts else ""
    if len(first) == 2 and first[1] == ":":
        return False
    return True


def load(path, parts=None):
    """Read a .docx into (ZipInfo list, {name: bytes}). Validate the package.

    `parts` limits which members are decompressed (read-only callers that never write the package
    back); the default reads every part, which is what every saving path needs."""
    path = os.fspath(path)
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        names = [info.filename for info in infos]
        if "word/document.xml" not in names:
            raise ValueError("Not a valid .docx: word/document.xml is missing")
        unsafe = [n for n in names if not _safe_entry_name(n)]
        if unsafe:
            raise ValueError("Unsafe entry name in .docx: %r" % unsafe[0])
        total = sum(max(0, info.file_size) for info in infos)
        if total > MAX_TOTAL_BYTES:
            raise ValueError("Refusing to open: uncompressed content too large (%d bytes)" % total)
        oversized = [i.filename for i in infos if i.file_size > MAX_ENTRY_BYTES]
        if oversized:
            raise ValueError("Refusing to open: entry too large: %r" % oversized[0])
        if parts is not None:
            wanted = set(parts)
            names = [n for n in names if n in wanted]
        return infos, {name: z.read(name) for name in names}


_COMPRESSED_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico",
    ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm",
    ".mp3", ".m4a", ".aac", ".ogg", ".wav",  # wav sometimes compressed; safe to store
    ".zip", ".jar", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp",
}


def _is_compressed_media(name):
    return os.path.splitext(name.lower())[1] in _COMPRESSED_EXTS


def locks_present(path):
    """Editor lock files beside `path` (LibreOffice `.~lock.<name>#`,
    Word `~$<name>`): the file is likely open in another editor."""
    path = os.path.abspath(os.fspath(path))
    folder = os.path.dirname(path)
    base = os.path.basename(path)
    return [os.path.join(folder, name) for name in (".~lock.%s#" % base, "~$%s" % base)
            if os.path.isfile(os.path.join(folder, name))]


def _raise_if_locked(path):
    locks = locks_present(path)
    if locks:
        raise PermissionError("Document appears open in another editor (lock file: %s)"
                              % ", ".join(os.path.basename(p) for p in locks))


def _preserve_mode(tmp, target):
    """Give the temp file the target's permission bits (mkstemp makes 0600)."""
    if os.name == "nt":
        return
    try:
        mode = stat.S_IMODE(os.stat(target).st_mode) if os.path.exists(target) else 0o644
        os.chmod(tmp, mode)
    except OSError:
        pass


def save(path, infos, data):
    """Write the package atomically, preserving per-entry ZIP metadata."""
    target = os.path.abspath(os.fspath(path))
    _raise_if_locked(target)
    directory = os.path.dirname(target) or "."
    fd, tmp = tempfile.mkstemp(prefix=".meikadocs-", suffix=".tmp", dir=directory)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for info in infos:
                if not _safe_entry_name(info.filename):
                    raise ValueError("Refusing to write unsafe entry name: %r" % info.filename)
                entry = zipfile.ZipInfo(info.filename)
                entry.date_time = info.date_time
                entry.compress_type = (
                    zipfile.ZIP_STORED if _is_compressed_media(info.filename)
                    else zipfile.ZIP_DEFLATED)
                entry.external_attr = info.external_attr
                entry.internal_attr = info.internal_attr
                entry.flag_bits = info.flag_bits
                entry.comment = info.comment
                entry.extra = info.extra
                entry.create_system = info.create_system
                entry.create_version = info.create_version
                entry.extract_version = info.extract_version
                z.writestr(entry, data[info.filename])
        _preserve_mode(tmp, target)
        os.replace(tmp, target)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def create_backup(source, label="change", folder=None):
    """Keep a timestamped copy in a 'backups' folder next to the document."""
    source = os.fspath(source)
    if folder is None:
        folder = os.path.join(os.path.dirname(os.path.abspath(source)), "backups")
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in label)[:40]
    base = os.path.basename(source)
    path = os.path.join(folder, "%s.bak-%s-%s" % (base, stamp, safe))
    number = 1
    while os.path.exists(path):
        path = os.path.join(folder, "%s.bak-%s-%s-%d" % (base, stamp, safe, number))
        number += 1
    shutil.copyfile(source, path)
    return path


def list_backups(path):
    """Return backup files for path, newest first, with metadata."""
    path = os.fspath(path)
    folder = os.path.join(os.path.dirname(os.path.abspath(path)), "backups")
    base = os.path.basename(path)
    result = []
    latest = path + ".bak"
    if os.path.isfile(latest):
        result.append({"path": latest, "name": os.path.basename(latest),
                       "label": "latest", "time": os.path.getmtime(latest)})
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            full = os.path.join(folder, name)
            if not os.path.isfile(full) or not name.startswith(base + ".bak-"):
                continue
            stamp, _, label = name[len(base) + len(".bak-"):].rpartition("-")
            try:
                when = datetime.datetime.strptime(stamp, "%Y%m%d-%H%M%S-%f").timestamp()
            except ValueError:
                when = os.path.getmtime(full)
            result.append({"path": full, "name": name,
                           "label": label or "backup", "time": when})
    return sorted(result, key=lambda item: item["time"], reverse=True)


def _write_document(docx_path, root, infos, data, out, backup):
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup)


def _finish_write(docx_path, target, infos, data, backup, timestamped=True):
    """Keep backups (latest .bak plus timestamped copy), then write atomically.

    With timestamped, the .bak is a hardlink to the timestamped copy
    (one copy instead of two); without, only the .bak copy is made
    (callers that already recorded a history snapshot pass False)."""
    docx_path = os.fspath(docx_path)
    target = os.fspath(target) if target is not None else target
    _raise_if_locked(target)  # before any backup churn on a refused write
    backup_path = None
    if backup and os.path.abspath(target) == os.path.abspath(docx_path):
        backup_path = docx_path + ".bak"
        if timestamped:
            stamp_path = create_backup(docx_path, "before-change")
            try:
                if os.path.exists(backup_path):
                    os.unlink(backup_path)
                os.link(stamp_path, backup_path)
            except OSError:
                shutil.copyfile(docx_path, backup_path)
        else:
            shutil.copyfile(docx_path, backup_path)
    save(target, infos, data)
    return backup_path


def copy_document(source, dest, ignore_locks=False):
    """Atomically copy the current document to a new path ("Save As")."""
    if not os.path.isfile(source):
        raise FileNotFoundError("Document not found: " + source)
    if os.path.abspath(source) == os.path.abspath(dest):
        return False
    if not ignore_locks:
        _raise_if_locked(dest)
    directory = os.path.dirname(os.path.abspath(dest)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".meikadocs-", suffix=".tmp", dir=directory)
    os.close(fd)
    try:
        shutil.copyfile(source, tmp)
        _preserve_mode(tmp, dest)
        os.replace(tmp, dest)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return True


def open_document(path):
    """Open a document in the OS default application."""
    path = os.fspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    system = platform.system()
    if system == "Windows":
        os.startfile(path)  # noqa: S606
    elif system == "Darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
    return path


def save_current(path):
    """Atomically re-save the current document to its own path."""
    infos, data = load(path)
    save(path, infos, data)
