"""Stop hook: catches the person's correction at the end of each turn (0009,
0030).

Claude Code runs this when a turn ends (hooks/hooks.json), with the
session's transcript_path. It reads the transcript's last 256 KB: the person's
last typed prompt (a "type": "user" text line, never a tool result, nor a line
flagged isMeta or isCompactSummary) and the agent's last text reply before
it. When the prompt is the person's own words (no notPersonPrefixes prefix, and
the session is not a worker's) and a correction by the one rule
(memory/catching/catcher.py: start or strong markers; code only, no
model), it is kept through the door's catch, which groups it and catches
the same prompt once. Its heartbeat is 'catch_on_stop'. It prints
nothing when it worked; a failure is shown to the person as one
'second-nature: ' systemMessage. It always exits 0: memory never blocks a turn.
"""
import json
import sys

import door_call

sys.path.insert(0, str(door_call.MEMORY))
import transcript  # pylint: disable=wrong-import-position
from catching import catcher  # pylint: disable=wrong-import-position
from catching import catches  # pylint: disable=wrong-import-position

JOB = 'catch_on_stop'


def _local(stamp):
    """Returns a transcript timestamp as local ISO time, or None."""
    try:
        return catches.when(stamp).astimezone().isoformat(timespec='seconds')
    except (ValueError, TypeError):
        return None


def catch(event):
    """Keeps the turn's last prompt through the door when it is a correction.

    Raises:
        door_call.DoorFailed: no transcript to read, or the door failed.
    """
    path = event.get('transcript_path')
    if not isinstance(path, str) or not path:
        raise door_call.DoorFailed('the Stop input names no transcript_path')
    try:
        turn = transcript.last_turn(path)
    except OSError as failure:
        raise door_call.DoorFailed(
            f'the transcript cannot be read ({failure})') from failure
    if (turn is None or not catcher.is_persons(turn['text'])
            or not catcher.is_correction(turn['text'])):
        return
    try:
        if catcher.is_worker_session(transcript.typed_texts(path)):
            return
    except OSError as failure:
        raise door_call.DoorFailed(
            f'the transcript cannot be read ({failure})') from failure
    text, reply = turn['text'], turn['reply']
    args = ['catch', f'--text={text}', f'--about={reply}']
    at = _local(turn['at'])
    if at:
        args.append(f'--at={at}')
    for key, option in (('session_id', '--session'), ('cwd', '--cwd')):
        if isinstance(event.get(key), str) and event[key]:
            args.append(f'{option}={event[key]}')
    door_call.call_door(*args)


def main():
    """Runs the hook, then writes its heartbeat; always returns 0."""
    error = None
    try:
        catch(door_call.read_event())
    except Exception as failure:  # pylint: disable=broad-exception-caught
        # Any failure, the door's or this hook's, is said in one line.
        error = ' '.join(str(failure).split())
    lines = [f'{door_call.FAILED}the end-of-turn catch failed: {error}'
             ] if error else []
    unwritten = door_call.beat(JOB, error)
    if unwritten:
        lines.append(unwritten)
    if lines:
        print(json.dumps({'systemMessage': '\n'.join(lines)},
                         ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
