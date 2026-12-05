"""What the person's yes to a check's id means now (0009 steps 5, 6 and 8).

A check waits for the person in three cases, and their typed "yes <id>"
(recorded by the message hook) lets one door action go ahead: a draft waits for
approve-check; a code check at warn waits for promote-check to block; a
running check idle for retireAfterMonths waits for retire-check (this one
first: an idle check is never made to block). Any other check waits for
nothing, so a yes to it is not recorded. The yes is kept with the action
it was asked for, and the door takes it for that action only.
"""
import settings
from checking import idle
from checking import store
from record import ids

APPROVE = 'approve-check'
PROMOTE = 'promote-check'
RETIRE = 'retire-check'
# What each question asks the person, in plain words.
ASKED = {APPROVE: 'approve', PROMOTE: 'block', RETIRE: 'retire'}


def action_for(home, ident, now):
    """Returns the door action the person's yes to ident lets run, or None."""
    try:
        ids.check(ident)
    except ValueError:
        return None
    meta = store.read_meta(home, ident)
    if meta is None or meta.get('kind') == store.RULE:
        return None
    meta = dict(meta, id=ident)
    if idle.is_idle(home, meta, now,
                    settings.read_setting('retireAfterMonths')):
        return RETIRE
    if meta.get('stage') == store.DRAFT:
        return APPROVE
    if meta.get('stage') == store.WARN and meta.get('kind') != store.REVIEW:
        return PROMOTE
    return None
