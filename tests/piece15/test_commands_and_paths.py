"""Piece 15: no python3 by name, folder lists, notifications
(cross-platform 1.4, 3.5)."""
import json
import os
import subprocess
import sys

from p15help import PLUGIN

import system


def test_session_start_names_the_python_that_runs_it(tmp_path):
    """Guards: on Windows (no python3) the agent is told to run
    python3 ".../door.py" and every memory save fails."""
    env = dict(os.environ, SECOND_NATURE_HOME=str(tmp_path / 'mem'))
    done = subprocess.run([sys.executable, str(PLUGIN / 'hooks' / 'session_start.py')],
                          input=json.dumps({'session_id': 't', 'source': 'startup',
                                            'cwd': str(tmp_path)}),
                          capture_output=True, text=True, env=env, timeout=60, check=False)
    context = json.loads(done.stdout)['hookSpecificOutput']['additionalContext']
    assert 'python3 "' not in context
    assert f'{system.python_command()} "' in context


def test_the_first_session_on_a_new_machine_makes_the_home(tmp_path):
    """Guards: a new person's very first session start refuses their memory
    home as "not empty" (a heartbeat wrote .system/ first) and memory never
    starts."""
    env = dict(os.environ, SECOND_NATURE_HOME=str(tmp_path / 'fresh'))
    done = subprocess.run([sys.executable, str(PLUGIN / 'hooks' / 'session_start.py')],
                          input=json.dumps({'session_id': 't', 'source': 'startup',
                                            'cwd': str(tmp_path)}),
                          capture_output=True, text=True, env=env, timeout=60, check=False)
    context = json.loads(done.stdout)['hookSpecificOutput']['additionalContext']
    assert 'not empty' not in context and 'second-nature core:' in context
    assert (tmp_path / 'fresh' / '.git').is_dir()


def test_folder_lists_split_on_the_systems_separator(monkeypatch):
    """Guards: on Windows a transcript folder C:\\Users\\... is cut in two at
    its drive letter, so no session is ever found."""
    from health import activity  # pylint: disable=import-outside-toplevel
    first, second = os.path.abspath('one'), os.path.abspath('two')
    monkeypatch.setenv('SECOND_NATURE_TRANSCRIPT_DIRS', os.pathsep.join([first, second]))
    assert activity.transcript_dirs() == [first, second]


def test_the_mac_notification_is_not_run_elsewhere(monkeypatch, as_system, capsys):
    """Guards: on Linux or Windows the watchdog runs osascript, fails every
    time and never tells the person anything."""
    import watchdog  # pylint: disable=import-outside-toplevel
    monkeypatch.delenv('SECOND_NATURE_NOTIFY_CMD', raising=False)
    as_system('windows')
    assert watchdog.notify_command() == []
    watchdog._notify('memory job stopped')  # pylint: disable=protected-access
    assert 'memory job stopped' in capsys.readouterr().out
    as_system('mac')
    assert watchdog.notify_command()[0] == 'osascript'
