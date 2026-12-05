"""Measuring a check: its group's catches per week, before and since (0009
step 9).

Before: the "before" count over the clerk's saved messages
(checks/before.json, count-before), from the group there that the same
grouping rule matches with the check's group (its first correction). Since:
the live catches of the check's group made at or after its approval. Each
as {ISO week: catches}. This is the result nobody else measures: whether a
check made the person's repeats fall (0017 B).
"""
import datetime
import json

from catching import before
from catching import catcher
from catching import catches
from checking import store

_WEEK = datetime.timedelta(days=7)


def _first_text(items):
    """Returns the text of a group's first correction."""
    first = next((item for item in items if item['id'] == item['group']),
                 None)
    return (first or items[0])['text']


def _before_groups(home):
    """Returns the groups of checks/before.json, or [] when there is none."""
    try:
        kept = json.loads((home / before.FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    groups = kept.get('groups') if isinstance(kept, dict) else None
    return [g for g in groups or [] if isinstance(g, dict) and g.get('samples')]


def _before_weeks(groups, first_text):
    """Returns the weeks of the before group the first text matches."""
    grouper = catcher.Grouper()
    for group in groups:
        grouper.seed(group['group'], group['samples'][0])
    placed = grouper.place('', first_text)
    for group in groups:
        if group['group'] == placed:
            return dict(sorted((group.get('weeks') or {}).items()))
    return {}


def _weeks(items):
    """Returns {ISO week: count} of catches, weeks in order."""
    counted = {}
    for item in items:
        week = before.iso_week(str(item['at'])[:10])
        counted[week] = counted.get(week, 0) + 1
    return dict(sorted(counted.items()))


def per_check(home):
    """Returns, for every approved check, its catches per week.

    Returns:
        A list of {"id", "group", "stage", "approved", "before", "since"}.
    """
    members = catches.by_group(catches.read_all(home))
    groups = _before_groups(home)
    found = []
    for meta in store.all_meta(home):
        approved = store.when(meta.get('approved'))
        if approved is None:
            continue
        items = members.get(meta.get('group'), [])
        since = [item for item in items
                 if (store.when(item['at']) or approved) >= approved]
        found.append({'id': meta['id'], 'group': meta.get('group'),
                      'stage': meta.get('stage'),
                      'approved': meta.get('approved'),
                      'before': (_before_weeks(groups, _first_text(items))
                                 if items else {}),
                      'since': _weeks(since)})
    return found


def _listed(weeks):
    """Returns {week: count} in words, or 'none'."""
    return ', '.join(f'{week}: {n}' for week, n in weeks.items()) or 'none'


def line(entry):
    """Returns one check's catches per week in plain words."""
    ident, before_weeks, since = (entry['id'], _listed(entry['before']),
                                  _listed(entry['since']))
    return (f'check {ident} catches per week before: {before_weeks}; '
            f'since approval: {since}')


def this_week(home, now):
    """Returns (checks that fired, repeats) in the 7 days before now.

    A repeat is a correction caught in a group that has an approved check.
    """
    start = now - _WEEK
    metas = store.all_meta(home)
    fired = sum(1 for meta in metas
                if any((store.when(fire.get('at')) or start) > start
                       for fire in store.fires(home, meta['id'])))
    checked = {meta.get('group') for meta in metas if meta.get('approved')}
    repeats = sum(1 for item in catches.read_all(home)
                  if item['group'] in checked
                  and (catches.when(item['at']) > start))
    return fired, repeats
