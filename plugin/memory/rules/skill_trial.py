"""The verdict on a skill at the end of its trial (decision 0031).

At trial_until, the person's live corrections that match the skill are counted
during the trial (created to trial_until) and over the same length just
before it. A correction matches when at least correctionMatchThreshold of
its content words (the grouping rule's words, catching/catcher.py) are in
the skill's text. Fewer or equal during the trial: the skill is kept. More:
it is proposed for retirement, which needs the person's yes; until they answer
it stays in use.
"""
import datetime

import settings
from catching import catcher
from catching import catches
from record import skills


def _moment(text):
    """Returns a header time or day as an aware datetime, or None."""
    try:
        return catches.when(text)
    except (ValueError, TypeError):
        return None


def trial_window(header):
    """Returns (start, end) of a skill's trial, or None when unreadable."""
    start, end = _moment(header.get('created')), _moment(
        header.get('trial_until'))
    if start is None or end is None or end <= start:
        return None
    return start, end


def is_due(header, now):
    """Tells whether a skill on trial has reached its trial_until."""
    window = trial_window(header)
    return (header.get('status') == skills.TRIAL and window is not None
            and window[1] <= now)


def _matches(grouper, skill_words, text):
    """Tells whether a correction's content words lie in the skill's."""
    words = grouper.words(text)
    if not words:
        return False
    share = len(words & skill_words) / len(words)
    return share >= float(settings.read_setting('correctionMatchThreshold'))


def verdict(home, header, text):
    """Counts matching corrections before and during a skill's trial.

    Returns:
        {"before", "during", "days", "kept"}: the counts over two windows
        of the trial's length, the length in days, and whether it is kept.
    """
    start, end = trial_window(header)
    length = end - start
    grouper = catcher.Grouper()
    skill_words = grouper.words(text)
    before = during = 0
    for item in catches.read_all(home):
        at = _moment(item['at'])
        if at is None or not _matches(grouper, skill_words, item['text']):
            continue
        if start - length <= at < start:
            before += 1
        elif start <= at < end:
            during += 1
    return {'before': before, 'during': during,
            'days': round(length / datetime.timedelta(days=1)),
            'kept': during <= before}


def line(name, judged, ident=None):
    """Returns the session-start line that tells the person a skill's
    verdict."""
    during, days, before = (judged['during'], judged['days'],
                            judged['before'])
    counts = (f'{during} matching correction(s) in its {days}-day trial '
              f'against {before} in the {days} days before')
    if judged['kept']:
        return (f'second-nature: skill "{name}" is kept after its trial: '
                f'{counts}.')
    return (f'second-nature: skill "{name}" is proposed for retirement after '
            f'its trial: {counts}. Retire it? say: yes {ident} or no {ident}')
