"""Builds the day's sweep list and writes the chat summaries; run once and
exit (no AI but the summaries' small-model calls, no network but the one
Telegram note).

    python3 prepare.py [--dry-run] [--day YYYY-MM-DD]

The list is named by its day: today from sweepHour on, else yesterday (a
Mac that was off at sweepHour still gets yesterday's list). Nothing happens
when the sweep setting is off or the day's list exists already. A list
covers everything since the previous list was made (its "made" time; the
first list, its day from midnight), so nothing between two lists is
skipped. It starts with every item still open in the newest earlier list,
then the new items whose key no list holds yet (sweeplist.py); items are
pointers, never text (gather.py). It is written to
<memoryHome>/sweep/<day>.json and committed; then, when it has open items,
the Telegram note (notify.py). --dry-run prints the list it would make and
writes and sends nothing, whatever the settings. Before the list, and
with the sweep off too, the chat summaries of chats with none yet
(summaries.py, chatSummary). Prints one JSON object.
"""
import argparse
import datetime
import json
import sys

import gather
import memory_map
import notify
import summaries
import sweeplist


def target_day(at=None):
    """Today from sweepHour on, else yesterday."""
    at = at or datetime.datetime.now()
    day = at.date()
    if at.hour < sweeplist.get('sweepHour'):
        day -= datetime.timedelta(days=1)
    return day.isoformat()


def window_for(memory, day, until):
    """The window a new list covers: since the previous list was made."""
    earlier = [d for d in sweeplist.days(memory) if d < day]
    made = gather.when((sweeplist.load(memory, earlier[-1]) or {})
                       .get('made')) if earlier else None
    if made is None:
        made = datetime.datetime.combine(
            datetime.date.fromisoformat(day), datetime.time()).astimezone()
    return gather.Window(made, until)


def make(memory, day):
    """The list for day: open items carried, then the new ones."""
    earlier = [d for d in sweeplist.days(memory) if d < day]
    carried = []
    if earlier:
        carried = sweeplist.open_items(sweeplist.load(memory, earlier[-1]))
    made = sweeplist.now()
    window = window_for(memory, day, gather.when(made))
    counted, found = gather.build(memory, window)
    known = sweeplist.known_keys(memory)
    fresh = []
    for item in found:
        if item['key'] in known:
            continue
        known.add(item['key'])
        fresh.append(dict(item, id=f'{day}-{len(fresh) + 1}', day=day))
    return {'day': day, 'made': made, 'since': window.since.isoformat(
        timespec='seconds'), 'counts': counted, 'items': carried + fresh}


def main(argv=None):
    """Runs once; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--day')
    args = parser.parse_args(argv)
    memory = gather.memory_home()
    day = args.day or target_day()
    if args.dry_run:
        gather.never_write()
    else:
        # Chat summaries go by chatSummary alone, so they run with the
        # sweep off too (on by default for everyone).
        summarised = summaries.run(memory)
        if not sweeplist.is_on('sweep'):
            print(json.dumps({'ok': True, 'skipped': 'sweep is off',
                              'summaries': summarised}))
            return 0
        memory_map.write_and_commit(memory)
        existing = sweeplist.load(memory, day)
        if existing is not None:
            told = notify.send(memory, sweeplist.open_items(existing))
            print(json.dumps({'ok': True, 'skipped': f'{day} is made',
                              'notified': told, 'summaries': summarised}))
            return 0
    made = make(memory, day)
    waiting = sweeplist.open_items(made)
    if args.dry_run:
        print(json.dumps({'ok': True, 'dry_run': True, 'list': made,
                          'note': notify.text_for(waiting) if waiting
                          else None}, ensure_ascii=False, indent=2))
        return 0
    sweeplist.save(memory, day, made,
                   f'Sweep list {day}: {len(waiting)} open')
    told = notify.send(memory, waiting)
    print(json.dumps({'ok': True, 'day': day, 'open': len(waiting),
                      'by_kind': sweeplist.by_kind(waiting),
                      'notified': told, 'summaries': summarised},
                     ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
