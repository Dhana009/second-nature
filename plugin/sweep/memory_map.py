"""The hub writer: project hubs, Everywhere, Rules and Home.md (layout 1).

docs/design/memory-layout.md, "The writing contract": every fact, rule,
chat and share note links to its hub through its hub property; each hub
lists links to its notes (facts by status, chats newest first) and Home.md
links every hub with counts, the 10 newest chats and the facts waiting for a
re-check. They hold links and counts, never a fact's text, so they are an
index, not a second copy. A link uses the note's real folder path and file
name as the scan found it, so a renamed note is not a broken link.

Called by the door after each write (inside its lock and commit) and by the
sweep's prepare step (write_and_commit). Anything typed into a hub or
Home.md is overwritten.

    python3 memory_map.py  ->  rewrites the hubs and Home.md, commits them
"""
import json
import sys
from pathlib import Path

MEMORY = Path(__file__).resolve().parent.parent / 'memory'
if str(MEMORY) not in sys.path:
    sys.path.insert(0, str(MEMORY))
# pylint: disable=wrong-import-position
import home  # noqa: E402
import layout  # noqa: E402
import lock  # noqa: E402
from record import index  # noqa: E402

NEWEST_CHATS = 10
RETIRED = 'retired'
NEEDS_RECHECK = 'needs re-check'
_STATUS_ORDER = ('current', 'needs confirmation', NEEDS_RECHECK)


def _shown(memory, path, header):
    """A link to a note with its title shown; path is the note or its path
    relative to the home, as text."""
    relative = path if isinstance(path, str) else (
        path.relative_to(memory).as_posix())
    target = relative[:-3] if relative.endswith('.md') else relative
    stem = target.rsplit('/', 1)[-1]
    title = str(header.get('title') or stem).replace('|', ' ')
    return f'[[{target}|{title}]]'


def _name(path):
    """A note's file name, from a path or relative text."""
    return path.rsplit('/', 1)[-1] if isinstance(path, str) else path.name


def _owner(memory, header, path, known):
    """The folder of the hub a note belongs to: the one its hub property
    names, else its project's (by the folder it is in), else None."""
    target = layout.link_target(memory, header.get('hub'))
    if target is not None and target.parent.is_dir():
        return target.parent
    key = layout.project_key_of(memory, path, known)
    return known.get(key)


def _from_index(memory, known, rows):
    """The facts and chats grouped by hub folder, from the index's rows.

    The same rule as the scan path (_owner): a fact belongs to its
    project's hub by the project key the index holds (the key its hub
    property is written from, facts._hub_of), else to Everywhere's, never
    to the folder it was moved into; a chat by its own hub property. Only
    the chats' front matter is read."""
    facts, chats = {}, {}
    found, talks = rows
    everywhere = layout.everywhere_folder(memory)
    for relative, subject, status, kind, key in found:
        if (status == RETIRED or kind == 'one-off'
                or not (memory / relative).is_file()):
            continue  # a note deleted outside the door is not listed
        folder = known.get(key) or everywhere
        facts.setdefault(folder, []).append(
            (relative, {'title': subject, 'status': status}))
    for relative, began in talks:
        if not (memory / relative).is_file():
            continue
        header = layout.read_front(memory / relative)
        folder = _owner(memory, header, memory / relative, known)
        if folder is not None:
            # The chat's own title, as the scan path shows it.
            chats.setdefault(folder, []).append(
                (relative, {'title': header.get('title'), 'began': began}))
    return facts, chats


def _gather(memory, scan=False):
    """({hub folder: [(path, header)] facts}, {...: chats}, rules).

    From the index when it can answer (rules from Rules/ only); else from
    the one scan of every note."""
    known = layout.projects(memory)
    rows = None if scan else index.hub_rows(memory)
    if rows is not None and not all(
            (memory / row[0]).is_file() for group in rows for row in group):
        rows = None  # a note renamed, moved or deleted outside the door
    if rows is not None:
        facts, chats = _from_index(memory, known, rows)
        rules = [(p, layout.read_front(p))
                 for p in sorted(layout.rules_folder(memory).glob('*.md'))]
        rules = [(p, h) for p, h in rules if h.get('type') == layout.RULE]
        return known, facts, chats, rules
    facts, chats, rules = {}, {}, []
    for path, header in layout.scan(memory):
        kind = header.get('type')
        if kind == layout.RULE:
            rules.append((path, header))
        elif kind in (layout.FACT, layout.SHARE, layout.CHAT):
            if kind != layout.CHAT and (header.get('status') == RETIRED
                                        or header.get('kind') == 'one-off'):
                continue
            folder = _owner(memory, header, path, known)
            if folder is not None:
                group = chats if kind == layout.CHAT else facts
                group.setdefault(folder, []).append((path, header))
    return known, facts, chats, rules


def _newest_first(chats):
    return sorted(chats, key=lambda pair: (str(pair[1].get('began') or ''),
                                           _name(pair[0])), reverse=True)


def _hub_body(memory, title, facts, chats):
    """A hub's text: counts, its facts by status, its chats newest first."""
    lines = [f'# {title}', '',
             f'{len(facts)} facts, {len(chats)} chats. Back to [[Home]].', '']
    groups = {}
    for path, header in facts:
        groups.setdefault(header.get('status') or 'current', []).append(
            (path, header))
    order = sorted(groups, key=lambda s: (
        _STATUS_ORDER.index(s) if s in _STATUS_ORDER else 9, s))
    for status in order:
        lines += [f'## Facts: {status}', '']
        lines += [f'- {_shown(memory, p, h)}' for p, h in
                  sorted(groups[status], key=lambda pair: _name(pair[0]))]
        lines.append('')
    if chats:
        lines += ['## Chats', '']
        lines += [f'- {_shown(memory, p, h)}' for p, h in _newest_first(chats)]
        lines.append('')
    return '\n'.join(lines)


def _retire_old_hubs(memory, folder, key):
    """After a project folder was renamed in Obsidian, its old hub (type
    hub, the same project_key, named after the old folder) is removed and
    every note in the folder that linked it links the new hub. Returns the
    paths changed or removed."""
    new = layout.hub_path(memory, folder)
    changed = []
    for old in sorted(folder.glob('*.md')):
        header = layout.read_front(old)
        if (old == new or header.get('type') != layout.HUB
                or header.get('project_key') != key):
            continue
        old.unlink()
        changed.append(old)
        after = json.dumps(layout.link(memory, new), ensure_ascii=False)
        for note in sorted(folder.rglob('*.md')):
            link = layout.read_front(note).get('hub')
            target = layout.link_target(memory, link)
            if note == new or link is None or target == new or (
                    target is not None and target.is_file()):
                continue  # links a hub that is there
            text = note.read_text(encoding='utf-8')
            line = f'\nhub: {json.dumps(link, ensure_ascii=False)}\n'
            if line in text:
                note.write_text(text.replace(line, f'\nhub: {after}\n', 1),
                                encoding='utf-8')
                changed.append(note)
    return changed


def write(memory, scan=False):
    """Rewrites every hub and Home.md that changed; returns their paths.

    Nothing is written in a home that is not on layout 1. The caller holds
    the write lock and commits the paths. scan reads every note instead
    of the index (after an erase, before the index is rebuilt).
    """
    memory = Path(memory)
    if not layout.is_home(memory):
        return []
    known, facts, chats, rules = _gather(memory, scan)
    changed = []
    counts = []
    for key, folder in sorted(known.items(), key=lambda kv: kv[1].name):
        changed += _retire_old_hubs(memory, folder, key)
        here, talks = facts.get(folder, []), chats.get(folder, [])
        changed.append(layout.write_hub(memory, folder, folder.name, key,
                                        _hub_body(memory, folder.name, here,
                                                  talks)))
        counts.append((folder, len(here), len(talks)))
    everywhere = layout.everywhere_folder(memory)
    here, talks = facts.get(everywhere, []), chats.get(everywhere, [])
    changed.append(layout.write_hub(memory, everywhere, layout.EVERYWHERE,
                                    None, _hub_body(memory, layout.EVERYWHERE,
                                                    here, talks)))
    counts.append((everywhere, len(here), len(talks)))
    rules_folder = layout.rules_folder(memory)
    body = [f'# {layout.RULES}', '', f'{len(rules)} rules, loaded in full at '
            'every session start. Back to [[Home]].', '']
    body += [f'- {_shown(memory, p, h)}'
             for p, h in sorted(rules, key=lambda pair: _name(pair[0]))]
    changed.append(layout.write_hub(memory, rules_folder, layout.RULES, None,
                                    '\n'.join(body) + '\n'))
    changed.append(_write_home(memory, counts, rules, chats, facts))
    return [path for path in changed if path is not None]


def _write_home(memory, counts, rules, chats, facts):
    """Writes Home.md: every hub with counts, newest chats, re-checks."""
    lines = ['# Home', '', '## Projects', '']
    everywhere = layout.everywhere_folder(memory)
    places = {}
    for folder, facts_here, chats_here in counts:
        hub = layout.link(memory, layout.hub_path(memory, folder))[2:-2]
        places[folder] = (f'- [[{hub}|{folder.name}]] ({facts_here} facts, '
                          f'{chats_here} chats)')
    lines += [line for folder, line in places.items()
              if folder != everywhere] or ['- none']
    lines += ['', f'## {layout.EVERYWHERE}', '', places[everywhere]]
    rules_hub = layout.link(memory, layout.hub_path(
        memory, layout.rules_folder(memory)))[2:-2]
    lines += ['', f'## {layout.RULES}', '',
              f'- [[{rules_hub}|{layout.RULES}]] ({len(rules)} rules)']
    every = [pair for group in chats.values() for pair in group]
    lines += ['', '## Newest chats', '']
    lines += [f'- {_shown(memory, p, h)}'
              for p, h in _newest_first(every)[:NEWEST_CHATS]] or ['- none']
    waiting = sorted((pair for group in facts.values() for pair in group
                      if pair[1].get('status') == NEEDS_RECHECK),
                     key=lambda pair: _name(pair[0]))
    lines += ['', '## Facts waiting for a re-check', '']
    lines += [f'- {_shown(memory, p, h)}' for p, h in waiting] or ['- none']
    content = (layout.render_front(layout.HOME, {'type': layout.HOME,
                                                 'layout': layout.VERSION})
               + '\n' + '\n'.join(lines) + '\n')
    return layout.write_if_changed(memory / layout.HOME_NOTE, content)


def write_and_commit(memory):
    """Rewrites the hubs under the write lock and commits what changed."""
    memory = Path(memory)
    if not layout.is_home(memory):
        return []
    with lock.held(memory):
        changed = write(memory)
        home.commit_all(memory, [p.relative_to(memory) for p in changed],
                        'Hubs rewritten')
    return changed


def main():
    """Rewrites the hubs and prints the notes written."""
    memory = home.find_home()
    written = write_and_commit(memory)
    print(json.dumps({'ok': True, 'notes': [
        str(p.relative_to(memory)) for p in written]}))


if __name__ == '__main__':
    main()
