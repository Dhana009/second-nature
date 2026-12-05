"""Status line: one segment that says whether second-nature works (0025).

Claude Code runs this as its status line command (added to its settings at
the switch, never by the build). It reads the heartbeats directly, with no
door and no hooks, so it still speaks when the plugin's hooks never ran:
'second-nature ✓ HH:MM' (newest heartbeat) when nothing is stale,
'second-nature ⚠ <job> stale' when something is, and
'second-nature ⚠ no heartbeat' when there is none at all.
Claude Code's status-line JSON on stdin is read and ignored.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'memory'))
import home  # pylint: disable=wrong-import-position
from health import heartbeat  # pylint: disable=wrong-import-position

NAME = 'second-nature'


def segment(beats):
    """Returns the status segment for judged heartbeats."""
    if not beats:
        return f'{NAME} ⚠ no heartbeat'
    stale = [beat['job'] for beat in beats if beat['stale']]
    if stale:
        names = ', '.join(stale)
        return f'{NAME} ⚠ {names} stale'
    newest = max(heartbeat.parse_time(beat['last_worked_at'])
                 for beat in beats)
    return f'{NAME} ✓ {newest.astimezone():%H:%M}'


def main():
    """Prints the one segment; always returns 0."""
    if not sys.stdin.isatty():
        sys.stdin.read()  # Claude Code's status-line JSON; not needed
    try:
        shown = segment(heartbeat.judge(home.find_home()))
    except Exception:  # pylint: disable=broad-exception-caught
        # A status line must always print; a broken read is itself shown.
        shown = f'{NAME} ⚠ health unreadable'
    sys.stdout.buffer.write((shown + '\n').encode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
