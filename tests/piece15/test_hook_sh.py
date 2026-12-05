"""Piece 15: scripts/hook.sh, the one script every hook runs through
(cross-platform 1.1-1.3, 2, 5.1)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from p15help import HOOK, PLUGIN, WINDOWS, fake_program

pytestmark = pytest.mark.skipif(WINDOWS, reason='fake programs are sh scripts; the Windows CI proves hook.sh end to end')
SYSTEM_PATH = '/usr/bin:/bin:/usr/sbin:/sbin'


def hook(args, data=None, path=None, **env):
    """Runs hook.sh with a clean environment; returns (exit code, output)."""
    environ = {'HOME': os.environ['HOME'], 'PATH': path or os.environ['PATH'],
               'CLAUDE_PLUGIN_ROOT': str(PLUGIN)}
    if data is not None:
        environ['CLAUDE_PLUGIN_DATA'] = str(data)
    environ.update(env)
    done = subprocess.run(['sh', str(HOOK), *args], capture_output=True,
                          text=True, env=environ, timeout=60, check=False)
    return done.returncode, done.stdout + done.stderr


def ready_data(tmp_path):
    """A data folder that counts as installed: the venv's Python (this test
    run's own, linked) and the installed copy of deps/uv.txt."""
    data = tmp_path / 'data'
    (data / 'venv' / 'bin').mkdir(parents=True)
    (data / 'venv' / 'bin' / 'python').symlink_to(sys.executable)
    shutil.copy(PLUGIN / 'deps' / 'uv.txt', data / 'uv.txt')
    return data


def test_run_uses_the_plugins_own_python_once_ready(tmp_path):
    """Guards: after the install a hook still runs the machine's python3,
    which may be missing or another version."""
    data = ready_data(tmp_path)
    probe = tmp_path / 'probe.py'
    probe.write_text('import sys; print(sys.executable)', encoding='utf-8')
    rel = os.path.relpath(probe, PLUGIN)
    code, out = hook(['run', rel], data, path=SYSTEM_PATH)
    assert out.strip().endswith('data/venv/bin/python'), out


def test_before_the_install_a_real_machine_python_runs_the_hooks(tmp_path):
    """Guards: the first session after an update (install not finished)
    loses the person's core because no hook ran."""
    bin_dir = tmp_path / 'bin'
    fake_program(bin_dir, 'python3', '[ "$1" = -c ] && exit 0; echo machine-python')
    code, out = hook(['run', 'hooks/session_start.py'], tmp_path / 'empty',
                     path=f'{bin_dir}:{SYSTEM_PATH}')
    assert (code, out.strip()) == (0, 'machine-python')


def test_a_windows_store_stand_in_is_never_run(tmp_path):
    """Guards: on Windows, python3 opens the Microsoft Store (a stand-in)
    on every hook instead of running anything."""
    store = tmp_path / 'AppData' / 'Local' / 'Microsoft' / 'WindowsApps'
    fake_program(store, 'python3', 'echo store-opened')
    fake_program(store, 'python', 'echo store-opened')
    code, out = hook(['run', 'hooks/session_start.py'], tmp_path / 'empty',
                     path=f'{store}:/bin', SECOND_NATURE_SYSTEM='windows')
    assert code == 0 and 'store-opened' not in out
    assert 'no working Python found yet' in out


@pytest.mark.skipif(not Path('/usr/bin/python3').exists(), reason='no /usr/bin/python3')
def test_the_mac_command_line_tools_stand_in_is_never_run(tmp_path):
    """Guards: on a clean Mac, /usr/bin/python3 pops up the Command Line
    Tools dialog on every hook until the install is done."""
    bin_dir = tmp_path / 'bin'
    fake_program(bin_dir, 'xcode-select', 'exit 2')
    code, out = hook(['run', 'hooks/session_start.py'], tmp_path / 'empty',
                     path=f'{bin_dir}:/usr/bin:/bin', SECOND_NATURE_SYSTEM='mac')
    assert code == 0 and 'no working Python found yet' in out


def test_report_says_each_of_the_four_states(tmp_path):
    """Guards: the person asks /second-nature:setup where the install
    stands and gets no answer, or a wrong one."""
    data = tmp_path / 'data'
    data.mkdir()
    assert hook(['report'], data)[1].startswith('not installed yet:')
    (data / 'installing').mkdir()
    (data / 'install.state').write_text('step 2 1700000000 Python 3.12\n')
    assert hook(['report'], data)[1].startswith('installing: step 2 of 2, Python 3.12')
    (data / 'installing').rmdir()
    (data / 'install.state').write_text('failed uv, the installer\n')
    (data / 'install.log').write_text('install x\ncurl: (6) could not resolve host\nfailed\n')
    out = hook(['report'], data)[1]
    assert out.startswith('failed: uv, the installer') and 'could not resolve host' in out
    code, out = hook(['report'], ready_data(tmp_path / 'r'))
    assert out.startswith('ready:') and 'ok: Python' in out


def test_status_is_silent_once_ready(tmp_path):
    """Guards: every session start shows "installing" after the install is
    done (a stale nag line)."""
    assert hook(['status'], ready_data(tmp_path)) == (0, '')
    assert 'installs in the background' in hook(['status'], tmp_path / 'none')[1]


def test_home_makes_the_memory_home_or_refuses_a_foreign_folder(tmp_path):
    """Guards: setup writes its memory into a folder that is someone else's
    (a non-empty folder), or cannot make a new person's home."""
    data = ready_data(tmp_path)
    code, out = hook(['home'], data, SECOND_NATURE_HOME=str(tmp_path / 'mem'))
    assert code == 0 and out.strip() == f'memory home: {(tmp_path / "mem").as_posix()}'
    foreign = tmp_path / 'notes'
    foreign.mkdir()
    (foreign / 'diary.txt').write_text('mine', encoding='utf-8')
    code, out = hook(['home'], data, SECOND_NATURE_HOME=str(foreign))
    assert code == 6 and out.startswith('refused:')
    assert sorted(p.name for p in foreign.iterdir()) == ['diary.txt']
