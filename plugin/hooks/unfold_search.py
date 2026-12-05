"""Asks Unfold's own search for its ranked ideas (decisions 0019, 0037).

When Unfold's session note says it is on and searching each message, the
message hook asks Unfold's own code, found through the note's hooks folder,
for its ranked ideas for this prompt: as a program, never an import (both
plugins have a search_on_prompt module), `python3 <hooks>/search_on_prompt.py
--ranked` with the same hook JSON on stdin and only the settings the note
carries (Claude Code gives each plugin's hooks only that plugin's
CLAUDE_PLUGIN_OPTION_*). Unfold keeps its banks, settings, floors and order;
second-nature never reads them itself. The ask runs beside the memory
search and is given up on after a time limit, so a hung Unfold never stalls
a prompt (.dispatch/door-contract.md, piece 6c).
"""
import concurrent.futures
import json
import os
import subprocess
import sys
from pathlib import Path

import door_call
import session_notes

# The contract's limit for Unfold's answer (a coordinator's guess, piece 6c);
# well under the 10 seconds the message hook has in hooks.json.
_SECONDS = 3
_OPTION_PREFIX = 'CLAUDE_PLUGIN_OPTION_'
_REASON_CHARS = 200


class UnfoldFailed(Exception):
    """Unfold's search gave no usable answer; the message says why."""


def _reason(text):
    """Returns text on one line, short enough for the failure line."""
    flat = ' '.join(str(text).split())
    return flat if len(flat) <= _REASON_CHARS else (
        flat[:_REASON_CHARS - 1] + '…')


def _environment(note, hooks):
    """Returns the environment for Unfold's program: no second-nature
    setting, Unfold's plugin root, and ideasPerMessage from its note."""
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(_OPTION_PREFIX)}
    env['CLAUDE_PLUGIN_ROOT'] = str(hooks.parent)
    ideas = note.get('ideasPerMessage')
    if ideas is not None:
        env[_OPTION_PREFIX + 'IDEASPERMESSAGE'] = str(ideas)
    return env


def _parsed(stdout):
    """Returns (lines, hint) from Unfold's --ranked answer.

    Raises:
        UnfoldFailed: the answer is not {"lines": [text...], "hint": text}.
    """
    try:
        answer = json.loads(stdout.strip())
    except ValueError as bad:
        raise UnfoldFailed(f'its answer is not JSON ({_reason(bad)})') from bad
    lines = answer.get('lines') if isinstance(answer, dict) else None
    hint = answer.get('hint', '') if isinstance(answer, dict) else None
    if (not isinstance(lines, list) or not isinstance(hint, str)
            or not all(isinstance(line, str) for line in lines)):
        raise UnfoldFailed('its answer is not {"lines": [...], "hint": ...}')
    return [line for line in lines if line.strip()], hint


def _run(note, event):
    """Runs Unfold's --ranked once; returns (lines, hint), best first.

    Raises:
        UnfoldFailed: no hooks folder, no run, a time-out, a non-zero exit
            or an answer that cannot be read.
    """
    hooks = note.get('hooks')
    if not isinstance(hooks, str) or not hooks:
        raise UnfoldFailed('its session note names no hooks folder')
    hooks = Path(hooks)
    try:
        done = subprocess.run(
            [sys.executable, str(hooks / 'search_on_prompt.py'), '--ranked'],
            input=json.dumps(event), capture_output=True, text=True,
            timeout=_SECONDS, check=False, env=_environment(note, hooks))
    except subprocess.TimeoutExpired as late:
        raise UnfoldFailed(f'no answer within {_SECONDS} s') from late
    except OSError as failure:
        raise UnfoldFailed(f'it did not run ({_reason(failure)})') from failure
    if done.returncode != 0:
        tail = _reason((done.stdout + done.stderr).strip()[-_REASON_CHARS:])
        raise UnfoldFailed(f'exit {done.returncode}: {tail}' if tail
                           else f'exit {done.returncode}')
    return _parsed(done.stdout)


def start(event):
    """Starts asking Unfold when its note for this session says so.

    Returns:
        None when Unfold has no note for this session or its note says
        searchEachMessage false (memory is then exactly as alone); else a
        future whose result() is (lines, hint) or raises UnfoldFailed.
    """
    pending = concurrent.futures.Future()
    try:
        note = session_notes.read(door_call.session_of(event),
                                  session_notes.UNFOLD)
    except (OSError, ValueError) as bad:
        pending.set_exception(UnfoldFailed(
            f'its session note cannot be read ({_reason(bad)})'))
        return pending
    if note is None or note.get('searchEachMessage') is False:
        return None
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    pending = pool.submit(_run, note, event)
    pool.shutdown(wait=False)
    return pending


def result(pending):
    """Returns (lines, hint) from a started ask.

    Raises:
        UnfoldFailed: Unfold's search gave no usable answer.
    """
    try:
        return pending.result()
    except UnfoldFailed:
        raise
    except Exception as failure:  # pylint: disable=broad-exception-caught
        raise UnfoldFailed(_reason(f'{type(failure).__name__}: {failure}')
                           ) from failure
