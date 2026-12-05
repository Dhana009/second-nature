"""Watchdog: tells the person outside Claude Code when a job has stopped (0025).

launchd runs this every 15 minutes (com.second-nature.watchdog.plist), with
no Claude session needed. When the weekly run is due (no weekly heartbeat, a
failed one, or one older than 7 days), it runs the door's health --weekly,
sends the weekly line, and only then writes the weekly heartbeat ok; when
sending fails, ok false, and the next run tries again (0011). It reads the
heartbeats, judged as memory/heartbeat.py says (a hook is stale only when
the event it serves happened without it); for each stale job it runs the
notify command once (setting notifyCommand, or env SECOND_NATURE_NOTIFY_CMD),
with the title and the message as its last two arguments, and not again
until that job is fresh. A broken check (its check.py changed or missing,
checking/guard.py) is notified the same way, once until it is mended.
Which jobs and checks were told is kept in <home>/health/.notified.json.
It writes its own 'watchdog' heartbeat, so its own stop shows on the
status line; it never notifies about itself, since it is running.
It is one of the places the search index is rebuilt (with the door's
reindex, session end, erase and a new home's empty index, 0035): when the
index is missing or broken, it runs the door's reindex; a failed rebuild is
kept in its heartbeat.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'memory'))
from files import replace_with_retry  # pylint: disable=wrong-import-position
import home  # pylint: disable=wrong-import-position
import settings  # pylint: disable=wrong-import-position
import system  # pylint: disable=wrong-import-position
from checking import guard  # pylint: disable=wrong-import-position
from health import heartbeat  # pylint: disable=wrong-import-position
from record import index  # pylint: disable=wrong-import-position

MEMORY = Path(__file__).resolve().parent.parent / 'memory'
DOOR = MEMORY / 'door.py'
JOB = 'watchdog'
NOTIFY_ENV = 'SECOND_NATURE_NOTIFY_CMD'
NOTIFIED = '.notified.json'
TITLE = 'second-nature'
# A notification or door run that hangs this long has failed; launchd runs
# us again.
_NOTIFY_SECONDS = 30
_DOOR_SECONDS = 60


class NotifyFailed(Exception):
    """The notify command did not run cleanly."""


def notify_command():
    """Returns the notify command as a list: the env override, else setting.

    The setting's default is a Mac notification (osascript); left at it on
    Linux it becomes notify-send when there is one, on Windows nothing
    (piece 15). An empty list means: log the line only."""
    given = os.environ.get(NOTIFY_ENV)
    chosen = given or settings.read_setting('notifyCommand')
    kind = system.name()
    if not given and kind != system.MAC and str(chosen).startswith('osascript'):
        found = shutil.which('notify-send') if kind == system.LINUX else None
        return [found] if found else []
    return shlex.split(chosen)


def _load(path):
    """Returns the jobs already told about, or none when unreadable."""
    try:
        told = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    return {job for job in told if isinstance(job, str)} if isinstance(
        told, list) else set()


def _save(path, told):
    """Keeps the jobs told about, replacing the file in one step."""
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(sorted(told)), encoding='utf-8')
    replace_with_retry(temporary, path)


def _notify(line):
    """Runs the notify command for one line.

    Raises:
        NotifyFailed: it could not run, timed out or exited non-zero.
    """
    command = notify_command()
    if not command:
        print(f'{TITLE}: {line} (no notify command on this system)')
        return
    try:
        done = subprocess.run([*command, TITLE, line],
                              capture_output=True, text=True,
                              timeout=_NOTIFY_SECONDS, check=False)
    except (OSError, ValueError, subprocess.TimeoutExpired) as failure:
        raise NotifyFailed(f'the notify command did not run ({failure})') \
            from failure
    if done.returncode != 0:
        raise NotifyFailed(f'the notify command exited {done.returncode}: '
                           f'{(done.stdout + done.stderr).strip()[-200:]}')


def weekly_line():
    """Runs the door's health --weekly and returns its line.

    Raises:
        NotifyFailed: the door did not run or did not answer ok.
    """
    try:
        done = subprocess.run([sys.executable, str(DOOR), 'health', '--weekly'],
                              capture_output=True, text=True,
                              timeout=_DOOR_SECONDS, check=False)
        answer = json.loads(done.stdout.strip())
    except (OSError, ValueError, subprocess.TimeoutExpired) as failure:
        raise NotifyFailed(f'the weekly run did not answer ({failure})') \
            from failure
    if not isinstance(answer, dict) or not answer.get('ok'):
        error = answer.get('error') if isinstance(answer, dict) else answer
        raise NotifyFailed(f'the weekly run failed: {error}')
    return answer['line']


def mend_index(home_dir):
    """Rebuilds a missing or broken search index with the door's reindex.

    A folder that is not yet a memory home is left alone.

    Raises:
        NotifyFailed: the reindex did not run or did not answer ok.
    """
    if (not home.is_ready(home_dir)
            or index.state(home_dir, count_files=True) == index.OK):
        return
    try:
        done = subprocess.run([sys.executable, str(DOOR), 'reindex'],
                              capture_output=True, text=True,
                              timeout=_DOOR_SECONDS, check=False)
        answer = json.loads(done.stdout.strip())
    except (OSError, ValueError, subprocess.TimeoutExpired) as failure:
        raise NotifyFailed(f'the reindex did not answer ({failure})') \
            from failure
    if not isinstance(answer, dict) or not answer.get('ok'):
        error = answer.get('error') if isinstance(answer, dict) else answer
        raise NotifyFailed(f'the reindex failed: {error}')


def watch(home_dir):
    """Notifies once for each newly stale job or broken check (0009 step
    7); forgets those fresh or mended again.

    Raises:
        NotifyFailed: a notification failed; it is tried again next run.
    """
    failures = []
    try:
        mend_index(home_dir)
    except NotifyFailed as failure:
        failures.append(f'index: {failure}')
    if heartbeat.weekly_due(home_dir):
        try:
            _notify(weekly_line())
        except NotifyFailed as failure:
            heartbeat.write(home_dir, heartbeat.WEEKLY, False, failure)
            failures.append(f'{heartbeat.WEEKLY}: {failure}')
        else:
            heartbeat.write(home_dir, heartbeat.WEEKLY, True)
    stale = {beat['job']: heartbeat.stale_line(beat)
             for beat in heartbeat.judge(home_dir)
             if beat['stale'] and beat['job'] != JOB}
    stale.update(('check ' + item['id'], guard.line(item))
                 for item in guard.broken(home_dir))
    state = home_dir / heartbeat.HEALTH_FOLDER / NOTIFIED
    told = _load(state) & set(stale)
    for job in sorted(set(stale) - told):
        try:
            _notify(stale[job])
        except NotifyFailed as failure:
            failures.append(f'{job}: {failure}')
            continue
        told.add(job)
    state.parent.mkdir(parents=True, exist_ok=True)
    _save(state, told)
    if failures:
        raise NotifyFailed('; '.join(failures))


def main():
    """Runs one watch and writes the watchdog heartbeat; 1 when it failed."""
    home_dir = home.find_home()
    error = None
    try:
        watch(home_dir)
    except Exception as failure:  # pylint: disable=broad-exception-caught
        # Any failure is kept in the heartbeat, never skipped silently.
        error = str(failure)
    heartbeat.write(home_dir, JOB, error is None, error)
    if error:
        print(f'second-nature watchdog: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
