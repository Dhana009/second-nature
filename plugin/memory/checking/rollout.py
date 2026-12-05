"""Rolling a check out: log, then warn, then block (0009 step 6).

A check the person approved starts at log (its fires are only recorded). After
logDays it may warn (the agent and the person are told). It blocks only after
the person's own yes for that step, and a review check (a second model's
judgement) never blocks: such judges are wrong too often to stop the person's
work.
"""
import datetime

from checking import store


def next_stage(meta, now, log_days, said_yes):
    """Returns (the stage promote-check moves the check to, None), or
    (None, why it is refused).

    Args:
        meta: the check's meta.
        now: the time now, aware.
        log_days: the logDays setting.
        said_yes: whether the person's yes to this check is recorded.
    """
    ident, stage = meta['id'], meta.get('stage')
    if stage == store.LOG:
        approved = store.when(meta.get('approved'))
        until = (approved + datetime.timedelta(days=log_days)
                 if approved else now)
        if now < until:
            return None, (f'check {ident} only logs until '
                          f'{until:%Y-%m-%d %H:%M} (logDays {log_days})')
        return store.WARN, None
    if stage == store.WARN:
        if meta.get('kind') == store.REVIEW:
            return None, (f'check {ident} is a review (a second model\'s '
                          'judgement): it warns and never blocks')
        if not said_yes:
            return None, f'no yes from the person to block {ident}'
        return store.BLOCK, None
    if stage == store.BLOCK:
        return None, f'check {ident} already blocks'
    if stage == store.DRAFT:
        return None, (f'check {ident} is a draft: prove it and approve it '
                      'first (prove-check, then approve-check)')
    return None, f'check {ident} is {stage}: it cannot be promoted'
