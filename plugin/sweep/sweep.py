"""What /sweep reads and answers in the newest sweep list.

    python3 sweep.py open
        the counts and health, the score (this week, last week), how many
        items wait by kind, and every open item with what it is and why it
        is there, read now from where it lives (the list holds pointers)
    python3 sweep.py answer <id> --answer <one of the item's answers>
        [--text T] [--source S] [--cwd DIR]
        does what the answer means through the door, then closes the item;
        when the door refuses the item stays open and the error is given
    python3 sweep.py skip <id>
        the item stays open for the next sweep

What each answer does (the door is plugin/memory/door.py):
  rate  useful | noise           recorded for the score, no write
  fact  right                    recorded for the score, no write
        fix --text --source      door change of that fact
        forget                   door forget of that fact
  rule  make-rule --text         door propose-check --kind rule (a core
                                 change the person approves as usual)
        no-rule                  recorded; not asked again
fix and forget act only on the item's own fact file: when the door would
reach another file for its subject (say the fact was forgotten and an
everywhere fact has the same subject), nothing is done and the item stays
open. Nothing the person typed is copied into the list. Each prints one
JSON object with "ok".
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import gather
import projects
import score
import sweeplist
# sweeplist puts plugin/memory on the path for these
# pylint: disable=wrong-import-order
import door as door_module  # noqa: E402
import project  # noqa: E402
from catching import catches  # noqa: E402
from record import facts  # noqa: E402
from record import shown  # noqa: E402

DOOR = sweeplist.MEMORY / 'door.py'
OUTSIDE = '/'  # a folder in no project: the door sees everywhere facts only
NO_WRITE = ('useful', 'noise', 'right', 'no-rule')


class Failed(Exception):
    """An answer could not be done; the item stays open."""


def door(*args):
    """Runs one door action; returns its JSON answer or raises Failed."""
    done = subprocess.run([sys.executable, str(DOOR), *args],
                          capture_output=True, text=True, check=False,
                          timeout=120)
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        answer = {'error': (done.stdout + done.stderr).strip()[-300:]}
    if done.returncode != 0:
        raise Failed(f"door {args[0]}: {answer.get('error', answer)}")
    return answer


def _fact(memory, data):
    """(header, text) of the item's fact file, or (None, None)."""
    try:
        return facts.read(memory / data['path'])
    except (OSError, ValueError, KeyError):
        return None, None


def _target(memory, data, given):
    """(subject, cwd) the door reaches exactly the item's fact with."""
    header, _ = _fact(memory, data)
    if header is None:
        raise Failed('the fact this item points to is gone; nothing done')
    cwd = OUTSIDE
    if header.get('scope') == facts.PROJECT:
        cwd = given or projects.folder_for(header.get('project'),
                                           header.get('session'))
        if not cwd:
            raise Failed('no folder of this fact\'s project was found: give '
                         '--cwd <a folder of that project>; nothing done')
    key = project.project_key(cwd)
    # the door's own resolver: the file a subject-based action reaches
    reached = door_module._fact_path(  # pylint: disable=protected-access
        memory, header['subject'], key)
    own = (memory / data['path']).resolve()
    if reached is None or reached.resolve() != own:
        where = reached.relative_to(memory) if reached else 'no fact'
        raise Failed(f"the door would reach {where}, not this item's fact "
                     f"{data['path']}; nothing done")
    return header['subject'], cwd


def _rule(item, args):
    if not (args.text or '').strip():
        raise Failed('make-rule needs --text: the rule')
    with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False,
                                     encoding='utf-8') as out:
        out.write(args.text)
    try:
        return door('propose-check', '--group', item['data']['group'],
                    '--kind', 'rule', '--file', out.name)
    finally:
        os.unlink(out.name)


def act(memory, item, args):
    """Does the answer through the door; returns the door action's name."""
    answer = args.answer
    if answer in NO_WRITE:
        return None
    if item['kind'] == 'rule' and answer == 'make-rule':
        proposed = _rule(item, args)
        return {'action': 'propose-check', 'id': proposed.get('id')}
    if item['kind'] != 'fact':
        raise Failed(f"no action for {answer} on a {item['kind']} item")
    if answer == 'fix':
        for value, flag in ((args.text, '--text'), (args.source, '--source')):
            if not (value or '').strip():
                raise Failed(f'fix needs {flag}; nothing done')
    subject, cwd = _target(memory, item['data'], args.cwd)
    if answer == 'forget':
        door('forget', '--subject', subject, '--cwd', cwd)
        return {'action': 'forget'}
    changed = door('change', '--subject', subject, '--text', args.text,
                   '--source', args.source, '--cwd', cwd)
    return {'action': 'change', 'held': bool(changed.get('held'))}


def _shown_parts(memory, data):
    record = shown.record_at(memory, data['log_day'], data['line'])
    try:
        line = record['shown'][data['shown']]
    except (TypeError, IndexError, KeyError):
        return '(the record of this line is gone)', ''
    return (f"memory line \"{line.get('subject')}\" ({line.get('kind')}): "
            f"{line.get('text')}",
            f"shown for the message \"{record.get('message')}\" at "
            f"{str(record.get('at'))[11:16]} on {data['log_day']}")


def _fact_parts(memory, data):
    header, text = _fact(memory, data)
    if header is None:
        return f"(the fact {data['path']} is gone)", ''
    status = header.get('status')
    shown_now = '' if status in facts.SHOWN else f' (now {status})'
    return (f"fact \"{header.get('subject')}\" ({header.get('scope')})"
            f"{shown_now}: {text}",
            f"saved {str(header.get('created'))[:16]} (source: "
            f"{header.get('source')}); check it says what was meant")


def _rule_parts(memory, data):
    members = catches.by_group(catches.read_all(memory)).get(data['group'])
    if not members:
        return f"(correction group {data['group']} is gone)", ''
    (group,) = catches.groups(members)
    samples = ' / '.join(f'"{text}"' for text in group['samples'])
    return (f"correction group {data['group']}: {samples}",
            f"the same correction came in {len(group['sessions'])} sessions "
            f"({group['count']} times)")


PARTS = {'rate': _shown_parts, 'fact': _fact_parts, 'rule': _rule_parts}


def shown_item(memory, item):
    """The item with what it is and why, read now from where it lives."""
    what, why = PARTS[item['kind']](memory, item['data'])
    return dict(item, what=what, why=why)


def _find(memory, ident):
    day, data = sweeplist.newest(memory)
    if data is None:
        raise Failed('there is no sweep list yet')
    for item in data['items']:
        if item['id'] == ident:
            if item.get('status') != sweeplist.OPEN:
                raise Failed(f'{ident} is already closed')
            return day, data, item
    raise Failed(f'no item {ident} in the list of {day}')


def do_open(memory, args):
    """The opening: counts and health, score, what waits."""
    del args  # open has no options
    day, data = sweeplist.newest(memory)
    if data is None:
        return {'ok': True, 'day': None, 'open': 0, 'items': []}
    waiting = sweeplist.open_items(data)
    return {'ok': True, 'day': day, 'since': data.get('since'),
            'counts': data.get('counts'), 'score': score.weeks(memory),
            'open': len(waiting), 'by_kind': sweeplist.by_kind(waiting),
            'items': [shown_item(memory, item) for item in waiting]}


def do_answer(memory, args):
    """Acts on the answer, then closes only this item."""
    day, data, item = _find(memory, args.id)
    if args.answer not in item['answers']:
        raise Failed(f"{args.id} takes one of: {', '.join(item['answers'])}")
    did = act(memory, item, args)
    item.update(status=sweeplist.CLOSED, answer=args.answer,
                closed_at=sweeplist.now(), door=did)
    sweeplist.save(memory, day, data, f'Sweep {args.id}: {args.answer}')
    return {'ok': True, 'id': args.id, 'answer': args.answer, 'door': did,
            'open_left': len(sweeplist.open_items(data))}


def do_skip(memory, args):
    """Leaves the item open for the next sweep."""
    day, data, item = _find(memory, args.id)
    item['skips'] = item.get('skips', 0) + 1
    sweeplist.save(memory, day, data, f'Sweep {args.id}: skipped')
    return {'ok': True, 'id': args.id, 'skipped': True,
            'open_left': len(sweeplist.open_items(data))}


def _parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('open').set_defaults(run=do_open)
    answer = sub.add_parser('answer')
    answer.set_defaults(run=do_answer)
    answer.add_argument('id')
    answer.add_argument('--answer', required=True)
    for flag in ('--text', '--source', '--cwd'):
        answer.add_argument(flag)
    skip = sub.add_parser('skip')
    skip.set_defaults(run=do_skip)
    skip.add_argument('id')
    return parser


def main(argv=None):
    """Runs one action; prints its JSON; 0 done, 1 failed."""
    args = _parser().parse_args(argv)
    try:
        result = args.run(gather.memory_home(), args)
    except Failed as failed:
        print(json.dumps({'ok': False, 'error': str(failed)},
                         ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
