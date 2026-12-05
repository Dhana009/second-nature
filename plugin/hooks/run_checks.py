"""PreToolUse and Stop hook: runs the person's approved checks (decision 0009
steps 6 and 7).

Claude Code runs this before each tool call (PreToolUse, moment pre-tool)
and at the end of each turn (Stop, moment stop). Every check at stage log,
warn or block whose moment this is runs on the hook's input, but only as it
was proven: a check whose check.py is changed or missing (its sha256 no
longer matches meta.json) is broken, never run, and never skipped silently
(the person is told here, and at session start, in health and by the watchdog).
A fire is kept in checks/<id>/fires.jsonl, under the home's lock, and
committed. Then, by the stage of the checks that fired:
- log: nothing more; nobody is told.
- warn: the agent is told (PreToolUse additionalContext; at Stop, Claude
  Code takes no context, so only the person) and the person (systemMessage).
- block: PreToolUse denies the tool call with the checks' reasons; Stop
  blocks the turn's end with them (unless Claude Code says a Stop hook is
  already making the agent go on, so a block can never loop).
A review check (a second model's judgement) at block only warns: it never
denies or blocks. A draft, a retired check and a written rule never run.
Its heartbeat is 'run_checks'. It always exits 0: a failure is one
'second-nature: ' line shown to the person, and the action goes ahead.
It runs before every tool call, so when no approved check of this moment
exists it writes its heartbeat and returns at once, printing nothing: the
modules that run, guard and keep checks are imported only when there is a
check to run, and no git is touched (0035).
"""
import datetime
import json
import sys

import door_call

sys.path.insert(0, str(door_call.MEMORY))
import home  # pylint: disable=wrong-import-position
from checking import store  # pylint: disable=wrong-import-position

JOB = 'run_checks'
PRE_TOOL_USE = 'PreToolUse'
STOP = 'Stop'


def _keep_fire(memory, meta, event, why):
    """Keeps one fire in the check's fires.jsonl and commits it."""
    ident = meta['id']
    at = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    fire = {'at': at, 'session': str(event.get('session_id') or 'unknown'),
            'stage': meta['stage'], 'why': why}
    import lock  # pylint: disable=import-outside-toplevel
    with lock.held(memory):
        path = store.add_fire(memory, ident, fire)
        home.commit_all(memory, [path.relative_to(memory)],
                        f'Check {ident} fired')


def due(event):
    """Returns (the memory home, the approved checks of this moment).

    An approved check is one at stage log, warn or block; a written rule
    never runs.
    """
    name = event.get('hook_event_name')
    moment = store.PRE_TOOL if name == PRE_TOOL_USE else store.STOP
    memory = home.find_home()
    return memory, [meta for meta in store.all_meta(memory)
                    if meta.get('stage') in store.LIVE
                    and meta.get('moment') == moment
                    and meta.get('kind') != store.RULE]


def run(memory, checks, event):
    """Runs the approved checks of this moment.

    Returns:
        (warnings, blocks, problems): the lines of warn checks that fired,
        of block checks that fired, and of checks that are broken or failed.
    """
    # Loaded only when there is a check to run (module doc, 0035).
    # pylint: disable=import-outside-toplevel
    from checking import guard
    from checking import runner
    warnings, blocks, problems = [], [], []
    for meta in checks:
        ident = meta['id']
        why = guard.problem(memory, meta)
        if why:
            problems.append(guard.line({'id': ident, 'why': why}))
            continue
        program = store.folder(memory, ident) / store.PROGRAM
        fired, said, error = runner.run(program, event)
        if error:
            problems.append(f'{door_call.FAILED}check {ident} did not '
                            f'run: {error}')
            continue
        if not fired:
            continue
        _keep_fire(memory, meta, event, said)
        text = f'second-nature check {ident}: ' + (said or 'fired')
        if meta['stage'] == store.BLOCK and meta.get('kind') != store.REVIEW:
            blocks.append(text)
        elif meta['stage'] in (store.WARN, store.BLOCK):
            warnings.append(text)
    return warnings, blocks, problems


def output(event, warnings, blocks, problems):
    """Returns the hook's answer to Claude Code as a dict, or None."""
    name = event.get('hook_event_name')
    if name == STOP and blocks and event.get('stop_hook_active'):
        warnings, blocks = warnings + blocks, []
    answer = {}
    told = warnings + blocks + problems
    if told:
        answer['systemMessage'] = '\n'.join(told)
    if name == PRE_TOOL_USE:
        specific = {}
        if blocks:
            specific.update(permissionDecision='deny',
                            permissionDecisionReason='\n'.join(blocks))
        if warnings:
            specific['additionalContext'] = '\n'.join(warnings)
        if specific:
            answer['hookSpecificOutput'] = dict(hookEventName=PRE_TOOL_USE,
                                                **specific)
    elif blocks:
        answer.update(decision='block', reason='\n'.join(blocks))
    return answer or None


def main():
    """Runs the hook, then writes its heartbeat; always returns 0."""
    error, event = None, {}
    warnings, blocks, problems = [], [], []
    try:
        event = door_call.read_event()
        memory, checks = due(event)
        if checks:
            warnings, blocks, problems = run(memory, checks, event)
    except Exception as failure:  # pylint: disable=broad-exception-caught
        # Any failure is said in one line; the action goes ahead.
        error = ' '.join(str(failure).split())
        problems.append(f'{door_call.FAILED}the checks did not run: {error}')
    unwritten = door_call.beat(JOB, error)
    if unwritten:
        problems.append(unwritten)
    answer = output(event, warnings, blocks, problems)
    if answer:
        print(json.dumps(answer, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
