"""What the /unpack talk reads and writes in the shares home.

python3 talk.py list           items still open, counts by kind, how many came
                               since the last talk, and each purpose's home
python3 talk.py show <id>      one item: what it is, the person's reason, the
                               prep, earlier talks, and the memory entry to
                               write (its subject, and save or change)
python3 talk.py hold <id> --note "..." [--next "..."]
                               the talk stops with the item left open
python3 talk.py done <id> --purposes "Learn|Remember" --note "..."
                               [--next "..."]
                               closes the item (talked.json, written once)
python3 talk.py end            records that the talk ended now
Each prints one JSON object. Every talk is also appended to the item's
talk-log.jsonl. Memory is written by the skill through the door, never here.
"""
import argparse
import collections
import datetime
import json
import sys

import config
import items

LAST_TALK = '.last-talk'
TALK_LOG = 'talk-log.jsonl'
HOME_SETTINGS = {'Learn': 'learnHome', 'Look into': 'lookIntoHome'}
MEMORY_HOMES = {'Remember': 'memory (the item\'s entry)',
                'Try': 'memory, subject "to try: <name>"',
                'Liked': 'memory, subject "liked: <name>"'}


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def _title(item):
    if item.get('links'):
        return item['links'][0]
    text = (item.get('text') or '').strip().replace('\n', ' ')
    return text[:80] or item.get('kind', 'item')


def _log(folder):
    try:
        lines = (folder / TALK_LOG).read_text(encoding='utf-8').splitlines()
    except OSError:
        return []
    return [json.loads(line) for line in lines if line.strip()]


def _append(folder, record):
    with (folder / TALK_LOG).open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + '\n')


def homes():
    """Where each purpose is saved."""
    found = dict(MEMORY_HOMES)
    for purpose, setting in HOME_SETTINGS.items():
        found[purpose] = config.get(setting)
    return {purpose: found.get(purpose, 'memory')
            for purpose in config.get('sharePurposes').split('|')}


def waiting(home):
    """The items still open (a link's voice note goes with its link)."""
    return [(folder, item) for folder, item in items.all_items(home)
            if not item.get('reason_of')
            and not (folder / items.TALKED).exists()]


def list_items(home):
    """The talk's opening: what waits, by kind, and what is new."""
    last = (home / LAST_TALK).read_text(encoding='utf-8').strip() \
        if (home / LAST_TALK).exists() else None
    rows = waiting(home)
    new = [item for _, item in rows if last is None or item['date'] > last]
    return {
        'ok': True, 'last_talk': last,
        'new_since_last_talk': dict(collections.Counter(
            item.get('kind') for item in new)),
        'waiting_by_kind': dict(collections.Counter(
            item.get('kind') for _, item in rows)),
        'homes': homes(),
        'waiting': [{'id': folder.name, 'date': item['date'],
                     'kind': item.get('kind'), 'title': _title(item),
                     'prepared': (folder / items.PREP).exists(),
                     'has_reason': bool(items.reason_text(home, folder)),
                     'left_open_before': bool(_log(folder))}
                    for folder, item in rows],
    }


def show(home, item_id):
    """One item whole: item.json, its text, the reason, prep, earlier talks."""
    folder = items.find(home, item_id)
    if folder is None:
        return {'ok': False, 'error': f'no item {item_id}'}
    said = folder / items.SAID
    prep = folder / items.PREP
    earlier = _log(folder)
    return {
        'ok': True, 'id': folder.name, 'folder': str(folder),
        'item': items.read_json(folder / items.ITEM),
        'said': said.read_text(encoding='utf-8').strip()
        if said.exists() else None,
        'reason': items.reason_text(home, folder) or None,
        'prep': prep.read_text(encoding='utf-8') if prep.exists() else None,
        'earlier_talks': earlier,
        'closed': items.read_json(folder / items.TALKED),
        'memory_subject': f'share {folder.name}',
        'memory_action': 'change' if earlier else 'save',
    }


def hold(home, item_id, note, next_step):
    """Leaves the item open, with what was said and what comes next."""
    folder = items.find(home, item_id)
    if folder is None:
        return {'ok': False, 'error': f'no item {item_id}'}
    if (folder / items.TALKED).exists():
        return {'ok': False, 'error': f'{item_id} is closed already'}
    record = {'at': _now(), 'status': 'open', 'note': note}
    if next_step:
        record['next'] = next_step
    _append(folder, record)
    return {'ok': True, 'id': folder.name, 'talk': record}


def done(home, item_id, purposes, note, next_step):
    """Closes one item, with its purposes and a short talk note."""
    folder = items.find(home, item_id)
    if folder is None:
        return {'ok': False, 'error': f'no item {item_id}'}
    allowed = config.get('sharePurposes').split('|')
    chosen = [part.strip() for part in purposes.split('|') if part.strip()]
    wrong = [part for part in chosen if part not in allowed]
    if not chosen or wrong:
        return {'ok': False,
                'error': f'purposes must be some of {allowed}; got {chosen}'}
    record = {'at': _now(), 'status': 'closed', 'purposes': chosen,
              'note': note}
    if next_step:
        record['next'] = next_step
    if not items.write_json_new(folder / items.TALKED, record):
        return {'ok': False, 'error': f'{item_id} is closed already',
                'closed': items.read_json(folder / items.TALKED)}
    _append(folder, record)
    return {'ok': True, 'id': folder.name, 'talk': record}


def end(home):
    """Records the end of a talk: later items count as new."""
    stamp = _now()
    (home / LAST_TALK).write_text(stamp + '\n', encoding='utf-8')
    return {'ok': True, 'last_talk': stamp}


def _parser():
    parser = argparse.ArgumentParser(
        description=__doc__.split('\n', maxsplit=1)[0])
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('list')
    sub.add_parser('end')
    sub.add_parser('show').add_argument('id')
    hold_parser = sub.add_parser('hold')
    hold_parser.add_argument('id')
    hold_parser.add_argument('--note', required=True)
    hold_parser.add_argument('--next', default='')
    done_parser = sub.add_parser('done')
    done_parser.add_argument('id')
    done_parser.add_argument('--purposes', required=True)
    done_parser.add_argument('--note', required=True)
    done_parser.add_argument('--next', default='')
    return parser


def main(argv=None):
    """Runs one talk command and prints its JSON."""
    args = _parser().parse_args(argv)
    home = config.shares_home()
    if args.action == 'list':
        result = list_items(home)
    elif args.action == 'show':
        result = show(home, args.id)
    elif args.action == 'hold':
        result = hold(home, args.id, args.note, args.next)
    elif args.action == 'done':
        result = done(home, args.id, args.purposes, args.note, args.next)
    else:
        result = end(home)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
