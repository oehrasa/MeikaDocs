"""Run-code: command construction and bwrap sandbox behaviour."""
import shutil
import subprocess
import sys

import pytest

from meikadocs.editor import _run_command


def test_command_without_sandbox():
    assert _run_command("/tmp/x", "print(1)", False) == [sys.executable, "-c", "print(1)"]


def test_command_with_sandbox_binds_workdir():
    cmd = _run_command("/tmp/x", "print(1)", True)
    assert cmd[0] == "bwrap"
    assert "--unshare-all" in cmd
    assert "/tmp/x" in cmd
    assert cmd[-3:] == [sys.executable, "-c", "print(1)"]


@pytest.mark.skipif(shutil.which("bwrap") is None, reason="bwrap not installed")
def test_sandbox_blocks_home_writes_and_network(tmp_path):
    outside = str(tmp_path.parent / "should-not-be-written")
    code = (
        "import socket\n"
        f"try:\n    open({outside!r}, 'w')\n    print('WROTE')\n"
        "except OSError:\n    print('BLOCKED')\n"
        "try:\n    socket.create_connection(('1.1.1.1', 80), 1)\n    print('NET')\n"
        "except OSError:\n    print('NONET')\n"
    )
    r = subprocess.run(_run_command(str(tmp_path), code, True),
                       capture_output=True, text=True, timeout=60)
    assert "BLOCKED" in r.stdout and "NONET" in r.stdout, (r.stdout, r.stderr)


@pytest.mark.skipif(shutil.which("bwrap") is None, reason="bwrap not installed")
def test_sandbox_workdir_is_writable(tmp_path):
    r = subprocess.run(_run_command(str(tmp_path), "open('ok','w').write('1'); print('W')", True),
                       capture_output=True, text=True, timeout=60)
    assert "W" in r.stdout, (r.stdout, r.stderr)
    assert (tmp_path / "ok").exists()
