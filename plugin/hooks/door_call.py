"""Calls the door as a program for a hook and prints the hook's answer.

Shared by the two hooks. Memory must never block a session, so a hook always
exits 0, and a door that fails becomes one 'second-nature: ' line in the
context, never silence (.dispatch/door-contract.md, piece 2). After each run
the hook writes its heartbeat, ok false when it failed (decision 0011).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

MEMORY = Path(__file__).resolve().parent.parent / 'memory'
DOOR = MEMORY / 'door.py'
sys.path.insert(0, str(MEMORY))
import home  # pylint: disable=wrong-import-position
import system  # pylint: disable=wrong-import-position
from health import heartbeat  # pylint: disable=wrong-import-position

# The door as a command line the agent can run, with the Python that runs
# this hook (piece 15: no python3 by name; Windows has none).
DOOR_COMMAND = system.program_command(DOOR)
FAILED = 'second-nature: '
# Stays under the hook timeouts in hooks.json, so a hung door still
# becomes a line instead of being killed in silence.
_DOOR_SECONDS = 8


class DoorFailed(Exception):
    """The door did not answer ok; the message says what failed.

    error is the door's own error when it answered, else None.
    """

    def __init__(self, message, error=None):
        super().__init__(message)
        self.error = error


def read_event():
    """Returns Claude Code's hook JSON from stdin as a dict.

    Raises:
        DoorFailed: stdin is not a JSON object.
    """
    try:
        event = json.loads(sys.stdin.read())
    except ValueError as bad:
        raise DoorFailed(f'the hook input is not JSON ({bad})') from bad
    if not isinstance(event, dict):
        raise DoorFailed('the hook input is not a JSON object')
    return event


def session_of(event):
    """Returns the session id: the hook input's session_id, else the env
    CLAUDE_CODE_SESSION_ID, else ''. The one rule every hook's session
    notes (0037) and compaction block (0016) use."""
    session = event.get('session_id')
    if isinstance(session, str) and session:
        return session
    return os.environ.get('CLAUDE_CODE_SESSION_ID', '')


def session_args(event):
    """Returns the door options naming the hook's session, folder and
    transcript (--session, --cwd, --transcript), from the hook input."""
    args = []
    for key, option in (('session_id', '--session'), ('cwd', '--cwd'),
                        ('transcript_path', '--transcript')):
        if isinstance(event.get(key), str) and event[key]:
            args += [option, event[key]]
    return args


def call_door(*args):
    """Runs one door action and returns its JSON answer.

    Raises:
        DoorFailed: the door could not run, timed out or did not answer ok.
    """
    try:
        done = subprocess.run([sys.executable, str(DOOR), *args],
                              capture_output=True, text=True,
                              timeout=_DOOR_SECONDS, check=False)
    except (OSError, subprocess.TimeoutExpired) as failure:
        raise DoorFailed(f'the door did not run ({failure})') from failure
    try:
        answer = json.loads(done.stdout.strip())
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        tail = (done.stdout + done.stderr).strip()[-300:]
        raise DoorFailed(f'the door gave no answer (exit {done.returncode}):'
                         f' {tail}')
    if not answer.get('ok'):
        error = answer.get('error')
        raise DoorFailed(f'the door refused {args[0]}: {error}', error)
    return answer


def print_output(event_name, context, message=''):
    """Prints the hook output Claude Code reads; nothing when context is ''.

    Args:
        event_name: SessionStart or UserPromptSubmit.
        context: the text for the agent.
        message: the text shown to the person themselves (systemMessage), if
        any.
    """
    if not context:
        return
    output = {'hookSpecificOutput': {'hookEventName': event_name,
                                     'additionalContext': context}}
    if message:
        output['systemMessage'] = message
    print(json.dumps(output, ensure_ascii=False))


def beat(job, error=None):
    """Writes the job's heartbeat; returns a line when even that fails."""
    try:
        heartbeat.write(home.find_home(), job, error is None, error)
    except Exception as failure:  # pylint: disable=broad-exception-caught
        return ' '.join(f'{FAILED}the {job} heartbeat was not written: '
                        f'{failure}'.split())
    return ''


def run_hook(job, event_name, build_output):
    """Runs one hook, then writes its heartbeat; always returns 0.

    Args:
        job: the hook's job name for its heartbeat, such as 'session_start'.
        event_name: SessionStart or UserPromptSubmit.
        build_output: takes the hook's input dict, returns (context for the
            agent, message for the person).
    """
    error = None
    message = ''
    try:
        context, message = build_output(read_event())
    except Exception as failure:  # pylint: disable=broad-exception-caught
        # Any failure, the door's or this hook's, is said in one line.
        error = ' '.join(str(failure).split())
        context = f'{FAILED}{event_name} memory hook failed: {error}'
    unwritten = beat(job, error)
    if unwritten:
        context = f'{context}\n{unwritten}' if context else unwritten
    print_output(event_name, context, message)
    return 0
