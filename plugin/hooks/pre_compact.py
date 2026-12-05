"""PreCompact hook: keeps the session's episode so far before compaction.

Claude Code runs this before every compaction, manual (/compact) or
automatic (hooks/hooks.json). A compaction's summary drops the person's own
words (decision 0016), so the door's save-episode first writes the session's
episode as end-session does (the person's typed words raw and in order by the
catcher's rule, the session's memory writes, and say-it-once's handoff as
the agent's words when there is one), without ending the session; a later
save or the session's end rewrites the same file. It then writes its
heartbeat, pre_compact, judged only when a compaction happened (0011). It
prints nothing when it worked; a failure is shown to the person as one
'second-nature: ' systemMessage. It always exits 0: memory never blocks a
compaction.
"""
import json
import sys

import door_call

JOB = 'pre_compact'


def save_episode(event):
    """Asks the door to write this session's episode so far."""
    door_call.call_door('save-episode', *door_call.session_args(event))


def main():
    """Runs the hook and writes its heartbeat; always returns 0."""
    error = None
    try:
        save_episode(door_call.read_event())
    except Exception as failure:  # pylint: disable=broad-exception-caught
        # Any failure is said in one line, never silence.
        error = ' '.join(str(failure).split())
    lines = [f'{door_call.FAILED}the pre-compact hook failed: {error}'
             ] if error else []
    unwritten = door_call.beat(JOB, error)
    lines += [unwritten] if unwritten else []
    if lines:
        print(json.dumps({'systemMessage': '\n'.join(lines)},
                         ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
