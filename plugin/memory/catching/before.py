"""The "before" count: the one catcher run over saved messages (0030).

Reads every *.jsonl in a folder of saved messages (the clerk's: one JSON
line per message the person typed, with at, session_id, text and
about.agent_said), runs the same rule as the live catcher (catcher.py: only the
person's own words, never a worker session's; one session's identical text
caught once, as the live catch does) and gives, for
<home>/checks/before.json: each group of the same correction with its
catches per ISO week, the message count of every day in the range, the
days with no message (empty_days) and the days with one (thin_days), so a
gap in the saved messages is named beside the count. The live corrections/
are never read or written here.
"""
import datetime
import json

import layout
from catching import catcher
from catching import catches

FILE = f'{layout.CHECKS}/before.json'
_DAY = datetime.timedelta(days=1)


def read_messages(folder):
    """Returns the saved messages of folder, oldest first.

    Returns:
        (messages, skipped): messages are dicts with at, day, session, text
        and agent_said; skipped counts lines with no readable time or text.
    """
    messages, skipped = [], 0
    for path in sorted(folder.glob('*.jsonl')):
        for raw in path.read_text(encoding='utf-8',
                                  errors='replace').splitlines():
            if not raw.strip():
                continue
            try:
                line = json.loads(raw)
                moment = catches.when(line['at'])
                text = line['text']
            except (ValueError, KeyError, TypeError):
                skipped += 1
                continue
            if not isinstance(text, str):
                skipped += 1
                continue
            about = line.get('about')
            said = about.get('agent_said') if isinstance(about, dict) else ''
            messages.append({'at': str(line['at']), 'moment': moment,
                             'day': str(line['at'])[:10],
                             'session': str(line.get('session_id')),
                             'text': text, 'agent_said': said or ''})
    messages.sort(key=lambda message: message['moment'])
    return messages, skipped


def iso_week(day):
    """Returns the ISO week of a YYYY-MM-DD day, such as 2026-W45."""
    year, week, _ = datetime.date.fromisoformat(day).isocalendar()
    return f'{year}-W{week:02d}'


def _days(start, end):
    """Returns every day from start to end, both included, as YYYY-MM-DD."""
    day, found = start, []
    while day <= end:
        found.append(day.isoformat())
        day += _DAY
    return found


def _worker_sessions(messages):
    """Returns the sessions whose first prompt makes them a worker's."""
    prompts = {}
    for message in messages:
        prompts.setdefault(message['session'], []).append(message['text'])
    return {session for session, texts in prompts.items()
            if catcher.is_worker_session(texts)}


def count(messages, start, end):
    """Runs the catcher over the messages from day start to day end.

    Args:
        messages: from read_messages.
        start: the first day (datetime.date), or None for the first message's.
        end: the last day, or None for the last message's.

    Returns:
        The content of before.json (module doc), without where it came from.
    """
    days = [m['day'] for m in messages]
    start = start or (datetime.date.fromisoformat(min(days)) if days else None)
    end = end or (datetime.date.fromisoformat(max(days)) if days else None)
    every_day = _days(start, end) if start and end else []
    inside = [m for m in messages if m['day'] in set(every_day)]
    per_day = dict.fromkeys(every_day, 0)
    workers = _worker_sessions(messages)
    grouper, caught, seen = catcher.Grouper(), [], set()
    for number, message in enumerate(inside, 1):
        per_day[message['day']] += 1
        key = (message['session'], message['text'])
        if (message['session'] in workers or key in seen
                or not catcher.is_persons(message['text'])
                or not catcher.is_correction(message['text'])):
            continue
        seen.add(key)
        ident = f'before-{number}'
        caught.append({'id': ident, 'at': message['at'],
                       'session': message['session'],
                       'text': message['text'],
                       'about': message['agent_said'],
                       'group': grouper.place(ident, message['text'])})
    groups = []
    for summary in catches.groups(caught):
        weeks = {}
        for item in caught:
            if item['group'] == summary['group']:
                week = iso_week(item['at'][:10])
                weeks[week] = weeks.get(week, 0) + 1
        groups.append(dict(summary, weeks=weeks))
    return {'from': every_day[0] if every_day else None,
            'to': every_day[-1] if every_day else None,
            'messages': len(inside), 'catches': len(caught),
            'groups': groups, 'per_day': per_day,
            'empty_days': [d for d, n in per_day.items() if n == 0],
            'thin_days': [d for d, n in per_day.items() if n == 1]}
