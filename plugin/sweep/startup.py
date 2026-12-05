"""The session-start line: a sweep list waits (piece 9).

One line, "🧹 memory sweep ready: N items · type /sweep", when the sweep
setting is on, the newest list has open items, and it was not shown yet
today (the day is kept in <home>/health/.sweep-line.json, out of git).
Never after a compaction: that is mid-chat.
"""
import datetime
import json

import sweeplist

STATE = (sweeplist.layout.HEALTH, '.sweep-line.json')
LINE = '🧹 memory sweep ready: {count} items · type /sweep'


def lines(memory, source=None, today=None):
    """[the line] or []; marks it shown today when given."""
    if source == 'compact' or not sweeplist.is_on('sweep'):
        return []
    today = today or datetime.date.today().isoformat()
    state = memory.joinpath(*STATE)
    try:
        if json.loads(state.read_text(encoding='utf-8'))['day'] == today:
            return []
    except (OSError, ValueError, KeyError, TypeError):
        pass
    waiting = sweeplist.open_items(sweeplist.newest(memory)[1])
    if not waiting:
        return []
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps({'day': today}) + '\n', encoding='utf-8')
    return [LINE.format(count=len(waiting))]
