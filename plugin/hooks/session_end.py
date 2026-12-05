"""SessionEnd hook: writes the session's episode through the door (0007).

Claude Code runs this when a session ends (hooks/hooks.json), with the
session's transcript_path. The door's end-session action writes
episodes/<YYYY-MM-DD>-<session>.md: the person's own typed words, raw and in
order (none of a machine's or a worker session's, 0023), and the session's
memory writes; it commits the file and indexes it, so later searches find the
person's words as kind 'episode', and rebuilds a missing or broken index
(0035). The hook prints nothing when it worked; a failure is shown to the person
as one 'second-nature: ' systemMessage. It always exits 0: memory never
blocks a session.
"""
import json
import sys

import door_call


def end_session(event):
    """Asks the door to write this session's episode."""
    door_call.call_door('end-session', *door_call.session_args(event))


def main():
    """Runs the hook; always returns 0."""
    try:
        end_session(door_call.read_event())
    except Exception as failure:  # pylint: disable=broad-exception-caught
        # Any failure is said in one line, never silence.
        error = ' '.join(str(failure).split())
        print(json.dumps({'systemMessage': f'{door_call.FAILED}the '
                          f'session-end hook failed: {error}'},
                         ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
