"""The live catches: <home>/corrections/<YYYY-MM>.jsonl (0009 steps 1-2).

One JSON line per caught correction: {"id", "at", "session", "project",
"text", "about", "group"}, in the month file of its "at". Only the door
writes them, under its lock, through the catch action. This module reads
them back, lists their groups and picks a sample for a hand check (0017).
count-before never touches these files (0030).
"""
import datetime
import json
import random

import layout

FOLDER = layout.CORRECTIONS
# The contract fixes the sample texts shown per group at 3.
SAMPLES = 3
_NEEDED = frozenset(('id', 'at', 'session', 'group', 'text'))


def path_for(home, at):
    """Returns the month file a catch made at time at belongs in."""
    return home / FOLDER / f'{str(at)[:7]}.jsonl'


def read_all(home):
    """Returns every live catch, oldest month first, in written order."""
    caught = []
    for path in sorted((home / FOLDER).glob('*.jsonl')):
        for raw in path.read_text(encoding='utf-8').splitlines():
            try:
                item = json.loads(raw)
            except ValueError:
                continue
            if isinstance(item, dict) and _NEEDED <= item.keys():
                caught.append(item)
    return caught


def append(path, item):
    """Adds one catch as a line at the end of its month file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as out:
        out.write(json.dumps(item, ensure_ascii=False) + '\n')


def when(at):
    """Returns an ISO time as an aware datetime (local when it has no offset).

    Raises:
        ValueError: at is not an ISO time.
    """
    moment = datetime.datetime.fromisoformat(str(at).replace('Z', '+00:00'))
    return moment if moment.tzinfo else moment.astimezone()


def _summary(group, items):
    """Returns one group's listing: sessions, count, first, last, samples."""
    ordered = sorted(items, key=lambda item: when(item['at']))
    samples = []
    for item in items:
        if item['text'] not in samples and len(samples) < SAMPLES:
            samples.append(item['text'])
    return {'group': group,
            'count': len(items),
            'sessions': sorted({str(item['session']) for item in items}),
            'first': ordered[0]['at'],
            'last': ordered[-1]['at'],
            'samples': samples}


def by_group(caught):
    """Returns {group: its catches}, groups in the order they first came."""
    members = {}
    for item in caught:
        members.setdefault(item['group'], []).append(item)
    return members


def groups(caught, min_sessions=1):
    """Lists the groups seen in at least min_sessions different sessions."""
    listed = [_summary(group, items)
              for group, items in by_group(caught).items()]
    return [group for group in listed
            if len(group['sessions']) >= min_sessions]


def sample(caught, count, seed=None):
    """Returns count catches picked at random (all when fewer), oldest first.

    Each keeps its group, so a person can check the matching by hand.
    """
    chosen = random.Random(seed).sample(range(len(caught)),
                                        min(count, len(caught)))
    return [caught[number] for number in sorted(chosen)]
