"""The guard: a check is run only as it was proven (0009 step 7).

Before each run, check.py's sha256 must match meta.json. A check whose
program changed or is gone is broken: it is never run and never skipped
silently. Session start, health ("broken_checks") and the watchdog name it.
"""
from checking import store

PREFIX = 'second-nature: '


def problem(home, meta):
    """Returns why a check cannot run as proven, or None when it can."""
    program = store.folder(home, meta['id']) / store.PROGRAM
    found = store.sha256_of(program)
    if found is None:
        return 'its check.py is missing'
    if found != meta.get('sha256'):
        return 'its check.py changed since it was proposed (sha256 differs)'
    return None


def broken(home):
    """Returns [{"id", "stage", "why"}] for every broken check.

    A written rule has no program, and a retired check no longer runs, so
    neither can be broken.
    """
    found = []
    for meta in store.all_meta(home):
        if meta.get('kind') == store.RULE or meta.get('stage') in (
                store.RETIRED, store.CORE_PROPOSAL):
            continue
        why = problem(home, meta)
        if why:
            found.append({'id': meta['id'], 'stage': meta.get('stage'),
                          'why': why})
    return found


def line(item):
    """Returns the plain line that tells the person a check is broken."""
    ident, why = item['id'], item['why']
    return (f'{PREFIX}check {ident} is broken: {why}; it is '
            'not run. Propose and prove it again, or retire it.')
