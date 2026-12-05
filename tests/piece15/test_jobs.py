"""Piece 15: the scheduled jobs on each system, written and never loaded
(cross-platform 3.4)."""
import plistlib
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import write_jobs


def test_an_existing_job_is_never_rewritten(tmp_path, as_system):
    """Guards: setup overwrites the owner's own launchd job (his
    /usr/bin/python3 and dev checkout) with a new one."""
    as_system('mac')
    mine = tmp_path / 'com.second-nature.shares-collect.plist'
    mine.write_text('the owner\'s own', encoding='utf-8')
    written, skipped = write_jobs.write('mac', tmp_path)
    assert skipped == [mine] and mine.read_text(encoding='utf-8') == 'the owner\'s own'
    assert len(written) == 2


def test_new_mac_jobs_run_the_plugins_own_python(tmp_path, as_system):
    """Guards: a new install's jobs run /usr/bin/python3, the stand-in on a
    clean Mac, instead of the plugin's own Python."""
    as_system('mac')
    written, _ = write_jobs.write('mac', tmp_path)
    for path in written:
        job = plistlib.loads(path.read_bytes())
        assert job['ProgramArguments'][0] == Path(sys.executable).as_posix()
        assert '__' not in path.read_text(encoding='utf-8')
    assert not (tmp_path / 'com.second-nature.watchdog.plist').exists()


def test_linux_timers_fire_without_a_first_manual_run(tmp_path, as_system):
    """Guards: on Linux a timer with only OnUnitActiveSec never fires,
    because its service never ran once."""
    as_system('linux')
    written, _ = write_jobs.write('linux', tmp_path)
    timers = [p for p in written if p.suffix == '.timer']
    assert len(timers) == 4
    for timer in timers:
        text = timer.read_text(encoding='utf-8')
        assert 'OnBootSec=2min' in text and 'OnUnitActiveSec=' in text
        assert 'Persistent' not in text
    collect = (tmp_path / 'second-nature-shares-collect.timer').read_text(encoding='utf-8')
    assert 'OnUnitActiveSec=5min' in collect


def test_windows_tasks_are_valid_task_scheduler_files(tmp_path, as_system):
    """Guards: schtasks refuses the job files (not UTF-16, or broken XML),
    so no job ever runs on Windows."""
    as_system('windows')
    written, _ = write_jobs.write('windows', tmp_path)
    assert len(written) == 4
    collect = tmp_path / 'second-nature-shares-collect.xml'
    assert collect.read_bytes()[:2] in (b'\xff\xfe', b'\xfe\xff')
    root = ET.fromstring(collect.read_text(encoding='utf-16').split('?>', 1)[1])
    ns = {'t': 'http://schemas.microsoft.com/windows/2004/02/mit/task'}
    assert root.find('.//t:Interval', ns).text == 'PT5M'
    assert 'collect.py' in root.find('.//t:Arguments', ns).text
    sweep = (tmp_path / 'second-nature-sweep-prepare.xml').read_text(encoding='utf-16')
    assert 'CLAUDE_PLUGIN_OPTION_sweep=on' in sweep


def test_check_says_which_job_files_are_there(tmp_path, as_system, capsys):
    """Guards: setup says the jobs are set up when they are not, or keeps
    offering them after they were written."""
    as_system('linux')
    assert write_jobs.check('linux', tmp_path) is False
    write_jobs.write('linux', tmp_path)
    capsys.readouterr()
    assert write_jobs.check('linux', tmp_path) is True
    assert all(line.startswith('there: ') for line in capsys.readouterr().out.splitlines())
