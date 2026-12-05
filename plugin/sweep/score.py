"""The sweep's score: per day, the share of "useful" among the memory lines
rated and of "right" among the facts checked (piece 9).

    python3 score.py           one line per day with answers
    python3 score.py --weeks   this week's and last week's line

A day is the day the answer was given. "right" counts the facts saved and
confirmed (right); fix and forget count as not right.
"""
import argparse
import datetime
import sys

import gather
import sweeplist

USEFUL = ('useful',)
RATED = ('useful', 'noise')
RIGHT = ('right',)
CHECKED = {'fact': ('right', 'fix', 'forget')}


def answers(memory):
    """[(day answered, kind, answer)] of every closed item, once each."""
    seen, found = set(), []
    for day in sweeplist.days(memory):
        for item in (sweeplist.load(memory, day) or {}).get('items', []):
            if item.get('status') != sweeplist.CLOSED or item['id'] in seen:
                continue
            seen.add(item['id'])
            found.append((str(item.get('closed_at') or day)[:10],
                          item['kind'], item.get('answer')))
    return found


def tally(rows):
    """(useful, rated, right, checked) of rows."""
    useful = sum(1 for _, kind, a in rows if kind == 'rate' and a in USEFUL)
    rated = sum(1 for _, kind, a in rows if kind == 'rate' and a in RATED)
    right = sum(1 for _, kind, a in rows if a in RIGHT
                and a in CHECKED.get(kind, ()))
    checked = sum(1 for _, kind, a in rows if a in CHECKED.get(kind, ()))
    return useful, rated, right, checked


def _share(part, whole):
    return f'{part}/{whole} ({round(100 * part / whole)}%)' if whole else '-'


def line(label, rows):
    """"<label>: useful 2/3 (67%) · right 4/5 (80%)", or None with no
    answers."""
    useful, rated, right, checked = tally(rows)
    if not rated and not checked:
        return None
    return (f'{label}: useful {_share(useful, rated)} · '
            f'right {_share(right, checked)}')


def per_day(memory):
    """One line per day with answers, oldest first."""
    rows = answers(memory)
    return [text for text in (line(day, [r for r in rows if r[0] == day])
                              for day in sorted({r[0] for r in rows}))
            if text]


def weeks(memory, today=None):
    """This week's (the last 7 days) and last week's line; [] with none."""
    today = today or datetime.date.today()
    rows = answers(memory)

    def within(start, end):
        return [r for r in rows if start.isoformat() < r[0] <= end.isoformat()]
    week = datetime.timedelta(days=7)
    found = [line('this week', within(today - week, today)),
             line('last week', within(today - 2 * week, today - week))]
    return [text for text in found if text]


def main(argv=None):
    """Prints the score lines; returns 0."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--weeks', action='store_true')
    args = parser.parse_args(argv)
    memory = gather.memory_home()
    found = weeks(memory) if args.weeks else per_day(memory)
    print('\n'.join(found) if found else 'no answers yet')
    return 0


if __name__ == '__main__':
    sys.exit(main())
