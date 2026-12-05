"""The block session start adds after a compaction (decision 0016).

A compaction's summary drops the person's own words, so after one (SessionStart
with source "compact") the context gets, after the core, what the person said in
this session: its caught corrections in their words, newest first; then its
memory writes; then their recorded answers. The block holds at most compactChars
characters from its title to its last line: an entry that does not fit is
left out whole, never cut, and a last line says how many were left out.
Imported by session_start.py after door_call has put plugin/memory on the
path.
"""
from catching import catches
from record import writes
from rules import approvals

TITLE = ('second-nature: what the person said in this session before it was '
         'compacted:')


def _entries(home, session):
    """Returns the block's entries in order, one text each."""
    caught = sorted((item for item in catches.read_all(home)
                     if item.get('session') == session),
                    key=lambda item: catches.when(item['at']), reverse=True)
    entries = ['- the person corrected: ' + item['text'] for item in caught]
    for write in writes.for_session(home, session):
        action, subject = write['action'], write['subject']
        entries.append(f'- memory {action} "{subject}": ' + write['text'])
    for kept in approvals.for_session(home, session):
        answer, ident = kept.get('answer'), kept.get('id')
        entries.append(f'- the person answered {answer} {ident}: '
                       + str(kept.get('said') or ''))
    return entries


def _left_out_line(count, limit):
    """Returns the last line, saying how many entries were left out."""
    return f'({count} more left out to stay within {limit} characters)'


def lines(home, session, limit):
    """Returns the block's lines, [] when the session has nothing to show.

    Args:
        home: the memory home.
        session: this session's id (it stays the same across compaction).
        limit: compactChars, the most characters of the block.
    """
    entries = _entries(home, session)
    if not entries:
        return []
    # Room kept for the last line, as long as it can get.
    reserve = 1 + len(_left_out_line(len(entries), limit))
    shown, used = [TITLE], len(TITLE)
    for entry in entries:
        if used + 1 + len(entry) + reserve <= limit:
            shown.append(entry)
            used += 1 + len(entry)
    left = len(entries) - (len(shown) - 1)
    return shown + ([_left_out_line(left, limit)] if left else [])
