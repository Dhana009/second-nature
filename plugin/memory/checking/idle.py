"""Idle checks: no fire in retireAfterMonths (0009 step 8).

A running check that has not fired since retireAfterMonths calendar months
ago (counted from its newest fire, or from its approval when it never
fired) is proposed to the person for retirement: a check that catches nothing
only costs time, and gains shrink as models get stronger.
"""
from checking import store
from rules import still_true


def last_active(home, meta):
    """Returns the newest of the check's fires and its approval, or None."""
    times = [store.when(fire.get('at'))
             for fire in store.fires(home, meta['id'])]
    times.append(store.when(meta.get('approved')))
    times = [moment for moment in times if moment is not None]
    return max(times) if times else None


def is_idle(home, meta, now, months):
    """Tells whether a running check has not fired for months."""
    if meta.get('stage') not in store.LIVE:
        return False
    active = last_active(home, meta)
    return (active is not None
            and active < still_true.months_before(now, months))
