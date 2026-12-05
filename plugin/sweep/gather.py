"""What a sweep list is made of: the counts and health, then the items.

A list covers everything since the previous list was made (its "made"
time), not a calendar day, so nothing between two lists is skipped. The
first list covers its day from midnight. Items are pointers only, never
text: the person's typed messages and fact texts stay where they live (the
shown record out of git, the fact files), and sweep.py open reads them at
talk time; so the committed list holds nothing an erase must scrub.
Kinds: rate (a memory line the message search showed: shown-record day,
line number and which line), fact (a fact saved in the window: its path),
rule (a correction group seen in checkAfterSessions sessions or more with
no check yet: its group id).
"""
import datetime
import json
import re
from pathlib import Path

import sweeplist
# sweeplist puts plugin/memory on the path for these
# pylint: disable=wrong-import-order
import gitcmd  # noqa: E402
import home  # noqa: E402
import layout  # noqa: E402
from catching import catches  # noqa: E402
from checking import store  # noqa: E402
from health import heartbeat  # noqa: E402
from record import facts  # noqa: E402
from record import query  # noqa: E402
from record import shown  # noqa: E402

SHARES = Path(__file__).resolve().parent.parent / 'shares'
BACKUP_HOURS = 24


def when(at):
    """An ISO time as an aware datetime, or None."""
    try:
        return catches.when(at)
    except (TypeError, ValueError):
        return None


class Window:
    """The time a list covers: from since up to until."""

    def __init__(self, since, until):
        self.since, self.until = since, until

    def holds(self, at):
        """Tells whether the ISO time at falls in the window, both ends
        included. Times are kept to the second, so whatever happens in the
        second a list is made may belong to it or to the next: items take
        both ends (an item already on a list is not made again, its key is
        known), so none is lost."""
        moment = when(at)
        return moment is not None and self.since <= moment <= self.until

    def counts(self, at):
        """Like holds, without the start: a count never counts twice what
        happened in the second the previous list was made."""
        moment = when(at)
        return moment is not None and self.since < moment <= self.until

    def days(self):
        """Every date the window touches, YYYY-MM-DD."""
        day, found = self.since.date(), []
        while day <= self.until.date():
            found.append(day.isoformat())
            day += datetime.timedelta(days=1)
        return found


def shares_home():
    """The shares home, as the share inbox finds it."""
    import sys  # pylint: disable=import-outside-toplevel
    if str(SHARES) not in sys.path:
        sys.path.insert(0, str(SHARES))
    import config  # pylint: disable=import-outside-toplevel
    return config.shares_home()


def shown_facts(memory):
    """[(path, header)] of every lasting fact search can show."""
    found = []
    for path in facts.all_files(memory):
        if '.oneoff-' in path.name:
            continue
        try:
            header = facts.read(path)[0]
        except (OSError, ValueError):
            continue
        if header.get('status') in facts.SHOWN:
            found.append((path, header))
    return found


def _shares(window):
    kept = talked = 0
    try:
        top = shares_home()
    except (OSError, KeyError):
        return 0, 0
    for name, field in (('item.json', 'date'), ('talked.json', 'at')):
        for found in top.glob(f'*/*/{name}'):
            try:
                at = json.loads(found.read_text(encoding='utf-8')).get(field)
            except (OSError, ValueError, AttributeError):
                continue
            if window.counts(at):
                if name == 'item.json':
                    kept += 1
                else:
                    talked += 1
    return kept, talked


def last_push(memory):
    """When the memory home was last pushed to its backup, or None: the
    newest entry of any remote branch's reflog (a push updates it)."""
    try:
        refs = gitcmd.run_git(memory, 'for-each-ref', '--format=%(refname)',
                              'refs/remotes').split()
    except gitcmd.GitError:
        return None
    newest = None
    for ref in refs:
        try:
            line = gitcmd.run_git(memory, 'reflog', 'show', '-n1',
                                  '--date=iso-strict', '--format=%gd',
                                  ref).strip()
        except gitcmd.GitError:
            continue
        found = re.search(r'@\{(.+)\}$', line)
        if found and (newest is None or found.group(1) > newest):
            newest = found.group(1)
    return newest


def source_name(source):
    """Who saved a fact, without any words quoted after it: a source such
    as "X, 2026-12-04: '...'" counts as "X"."""
    return re.split(r'[,(:]', str(source or 'unknown'))[0].strip() or 'unknown'


def _episodes(memory, window):
    count = 0
    for _, header in layout.scan(memory, (layout.CHAT,)):
        ended = header.get('ended')
        count += bool(ended and window.counts(str(ended)))
    return count


def health(counted, at):
    """The health problems, in plain words: stopped jobs, an old backup."""
    problems = []
    if counted['jobs_stale']:
        problems.append('stopped: ' + ', '.join(counted['jobs_stale']))
    pushed = when(counted['last_backup_push'])
    if pushed is None:
        problems.append('the memory was never pushed to a backup')
    elif at - pushed > datetime.timedelta(hours=BACKUP_HOURS):
        problems.append(f"the last backup push was "
                        f"{counted['last_backup_push'][:16]}")
    return problems


def counts(memory, window, facts_list):
    """The window's counts and health; no text of any fact or message."""
    by_source = {}
    for _, header in facts_list:
        if window.counts(header.get('created')):
            source = source_name(header.get('source'))
            by_source[source] = by_source.get(source, 0) + 1
    caught = sum(1 for item in catches.read_all(memory)
                 if window.counts(item.get('at')))
    kept, talked = _shares(window)
    jobs = heartbeat.judge(memory)
    counted = {'facts_saved': by_source,
               'episodes': _episodes(memory, window),
               'corrections': caught, 'shares_kept': kept,
               'shares_talked': talked,
               'jobs_ok': sum(1 for job in jobs if not job['stale']),
               'jobs_stale': [job['job'] for job in jobs if job['stale']],
               'last_backup_push': last_push(memory)}
    counted['health'] = health(counted, window.until)
    return counted


def _item(kind, key, recommend, answers, data):
    return {'kind': kind, 'key': key, 'recommend': recommend,
            'answers': answers, 'data': data, 'status': sweeplist.OPEN,
            'skips': 0}


def _spread(rows, most):
    if len(rows) <= most:
        return rows
    if most < 1:
        return []
    if most == 1:
        return rows[:1]
    return [rows[round(i * (len(rows) - 1) / (most - 1))]
            for i in range(most)]


def rate_items(memory, window, most):
    """Up to most lines the message search showed in the window, one per
    subject, spread over it."""
    rows, seen = [], set()
    for day in window.days():
        for number, record in shown.numbered(memory, day):
            if not window.holds(record.get('at')):
                continue
            for place, line in enumerate(record['shown']):
                if line.get('subject') in seen:
                    continue
                seen.add(line.get('subject'))
                rows.append((day, number, place, record, line))
    made = []
    for day, number, place, record, line in _spread(rows, most):
        words = query.content_words(record.get('message') or '')
        fits = query.holds_enough(words, f"{line.get('subject')} "
                                         f"{line.get('text')}")
        made.append(_item('rate', f'rate:{day}:{number}:{place}',
                          'useful' if fits else 'noise', ['useful', 'noise'],
                          {'log_day': day, 'line': number, 'shown': place}))
    return made


def fact_items(memory, window, facts_list, most):
    """The facts saved in the window, newest first, at most most."""
    saved = [entry for entry in facts_list
             if window.holds(entry[1].get('created'))]
    saved.sort(key=lambda entry: entry[1].get('created') or '', reverse=True)
    return [_item('fact', f"fact:{path.relative_to(memory)}:"
                          f"{header.get('created')}",
                  'right', ['right', 'fix', 'forget'],
                  {'path': str(path.relative_to(memory))})
            for path, header in saved[:most]]


def label_items(memory, facts_list):
    """The facts whose title is only a number label (rule-9, kept by the
    migration to layout 1, design "Moving today's memory"), for the person
    to give each a real title: recommended fix."""
    return [_item('fact', f"fact:{path.relative_to(memory)}:label",
                  'fix: give it a real title', ['right', 'fix', 'forget'],
                  {'path': str(path.relative_to(memory)),
                   'why': 'its title is only a number label'})
            for path, header in facts_list
            if layout.is_number_label(str(header.get('subject')
                                          or header.get('title') or ''))]


def rule_items(memory):
    """Correction groups seen in checkAfterSessions sessions or more with
    no check or rule yet."""
    needed = sweeplist.get('checkAfterSessions')
    handled = {meta.get('group') for meta in store.all_meta(memory)
               if meta.get('stage') != store.RETIRED}
    return [_item('rule', f"rule:{group['group']}",
                  'make-rule: write it as one rule for the core',
                  ['make-rule', 'no-rule'], {'group': group['group']})
            for group in catches.groups(catches.read_all(memory), needed)
            if group['group'] not in handled]


def build(memory, window):
    """(counts, new items) for one window, items in the order to ask."""
    facts_list = shown_facts(memory)
    return (counts(memory, window, facts_list),
            rate_items(memory, window, sweeplist.get('sweepRateLines'))
            + fact_items(memory, window, facts_list,
                         sweeplist.get('sweepFacts'))
            + label_items(memory, facts_list)
            + rule_items(memory))


def never_write():
    """Keeps the health check from writing its activity cache, for a dry
    run that must write nothing in the memory home."""
    from health import activity  # pylint: disable=import-outside-toplevel
    activity._keep = lambda *args: None  # pylint: disable=protected-access


def memory_home():
    """The memory home."""
    return home.find_home()
