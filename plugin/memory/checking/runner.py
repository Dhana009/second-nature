"""Runs one check program on one hook input (0009 steps 4 and 6).

The program gets Claude Code's hook JSON on stdin and prints one JSON
object {"fired": true|false, "why": "..."}; its last line that is a JSON
object counts. A program that fails, hangs or prints no such object did
not answer: that is said, never read as "not fired".
"""
import json
import subprocess
import sys
from pathlib import Path

# A check runs inside a hook with its own timeout (hooks.json); one that
# takes longer than this has failed.
_SECONDS = 5


def _answer(stdout):
    """Returns the last JSON object line the program printed, or None."""
    for raw in reversed(stdout.strip().splitlines()):
        try:
            found = json.loads(raw)
        except ValueError:
            continue
        if isinstance(found, dict):
            return found
    return None


def run(program, hook_input):
    """Runs a check program on one hook input.

    Args:
        program: the path of check.py.
        hook_input: the hook JSON, as a dict.

    Returns:
        (fired, why, error): fired is True only when the program said so;
        error is None, or what went wrong in plain words.
    """
    cwd = hook_input.get('cwd') if isinstance(hook_input, dict) else None
    if not (isinstance(cwd, str) and Path(cwd).is_dir()):
        cwd = str(Path(program).parent)
    try:
        done = subprocess.run([sys.executable, str(program)],
                              input=json.dumps(hook_input), cwd=cwd,
                              capture_output=True, text=True,
                              timeout=_SECONDS, check=False)
    except (OSError, subprocess.TimeoutExpired) as failure:
        return False, '', f'it did not run ({failure})'
    answer = _answer(done.stdout)
    if done.returncode != 0 or answer is None:
        tail = ' '.join((done.stdout + done.stderr).split())[-200:]
        return False, '', (f'it gave no answer (exit {done.returncode}): '
                           f'{tail}')
    why = ' '.join(str(answer.get('why') or '').split())
    return answer.get('fired') is True, why, None
