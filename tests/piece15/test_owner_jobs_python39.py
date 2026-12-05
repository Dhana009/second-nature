"""Piece 15: the owner's launchd jobs keep working (cross-platform 5.2, 5.3).

His four jobs run /usr/bin/python3 (3.9.6 on his Mac) on the files of his
dev checkout; every merge puts new code there at once.
"""
import subprocess
from pathlib import Path

import pytest

from p15help import PLUGIN

MAC_PYTHON = Path('/usr/bin/python3')
JOB_FILES = ('shares/collect.py', 'shares/prep.py', 'sweep/prepare.py', 'watchdog/watchdog.py')


def _real_mac_python():
    if not MAC_PYTHON.exists():
        return False
    done = subprocess.run(['xcode-select', '-p'], capture_output=True, check=False) \
        if Path('/usr/bin/xcode-select').exists() else None
    return done is None or done.returncode == 0


@pytest.mark.skipif(not _real_mac_python(), reason='no real /usr/bin/python3 here')
def test_the_owners_jobs_still_run_under_usr_bin_python3():
    """Guards: a merge brings code newer than the Mac's /usr/bin/python3
    (3.9) and the owner's four nightly jobs fail every night in silence."""
    compile_all = ('import pathlib, sys\n'
                   'bad = []\n'
                   'for p in pathlib.Path(sys.argv[1]).rglob("*.py"):\n'
                   '    try: compile(p.read_text(encoding="utf-8"), str(p), "exec")\n'
                   '    except SyntaxError as e: bad.append(f"{p}:{e.lineno}")\n'
                   'print("\\n".join(bad)); sys.exit(1 if bad else 0)')
    done = subprocess.run([str(MAC_PYTHON), '-c', compile_all, str(PLUGIN)],
                          capture_output=True, text=True, check=False, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    for job in JOB_FILES:
        folder, name = (PLUGIN / job).parent, Path(job).stem
        done = subprocess.run([str(MAC_PYTHON), '-c', f'import {name}'], cwd=folder,
                              capture_output=True, text=True, check=False, timeout=60)
        assert done.returncode == 0, f'{job}: {done.stderr[-400:]}'
