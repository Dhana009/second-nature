"""Moves today's memory home onto layout 1, in one commit, dry run first.

docs/design/memory-layout.md, "Moving today's memory": facts/<key>/ goes to
Projects/<name>/ (the name from map/.names.json, by the naming contract:
'<name> (<first 6 of key>)' on a clash; a key with no name stops the
migration), facts/everywhere/ to Everywhere/, core/ to Rules/, episodes/ to
the Chats/ of the project the chat ran in (Everywhere/Chats/ with none),
titled '<date> <chat title>'; machine folders to .system/; map/ deleted.
Headers are rewritten to the contract; text and history are kept word for
word. A slug subject becomes a sentence-case title (a word run equal to a
project folder name keeps its hyphens) and the old subject goes into
aliases; a number-label title (rule-9) is kept and listed. .gitignore
entries for machine folders are rewritten to .system/. The door holds the
write lock for the whole move.

The move is made on a copy beside the home (<home>.migrating) and swapped
in only when it is whole and committed; the home as it was stays beside it as
<home>.before-layout-1, so a failure at any step leaves the home untouched,
and undo is: install the plugin release before layout 1, then put that folder
back. A file in facts/, core/ or episodes/ that is no note is never deleted:
it is kept under .system/kept/ at its old path, and listed.
"""
import datetime
import json
import re
import shutil
from pathlib import Path

import gitcmd
import layout
import transcript
from health import activity
from record import core
from record import episodes
from record import facts

NAMES = Path('map') / '.names.json'
OLD_FACTS = 'facts'
OLD_CORE = 'core'
OLD_EPISODES = 'episodes'
OLD_MAP = 'map'
OLD_EVERYWHERE = 'everywhere'
OLD_LOCK = '.lock'
ONE_OFF_MARK = '.oneoff-'
# .gitignore lines of the old layout and what they become (None: dropped,
# its folder is deleted).
IGNORE_MOVES = {'.index/': f'{layout.INDEX}/', '.lock': layout.LOCK,
                'health/*.json': f'{layout.HEALTH}/*.json',
                'sessions/': f'{layout.SESSIONS}/', 'map/': None}
STAGING = '.migrating'
BACKUP = '.before-layout-1'
KEPT = f'{layout.SYSTEM}/kept'
UNDO = ('To undo, in this order: 1. install the plugin release before '
        'layout 1; 2. move this home aside and rename the folder beside it '
        'ending in .before-layout-1 back to its name: it is the whole home '
        'as it was before the move, untracked folders and index included.')


class Stop(Exception):
    """The migration cannot run (the plan says why)."""


def _names(home):
    try:
        return json.loads((home / NAMES).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _chat_key(path):
    return episodes.read(path)[0].get('project')


def _transcript_title(session):
    """Claude Code's title for a session, from its transcript, or None."""
    for folder in activity.transcript_dirs():
        for found in Path(folder).glob(f'*/{session}.jsonl'):
            title = transcript.chat_title(found)
            if title:
                return title
    return None


def _git_dates(home, relative):
    """(first, last) commit time of a file, ISO 8601, or (None, None)."""
    try:
        out = gitcmd.run_git(home, 'log', '--format=%cI', '--', relative)
    except gitcmd.GitError:
        return None, None
    stamps = out.split()
    return (stamps[-1], stamps[0]) if stamps else (None, None)


def plan(home):
    """Every move the migration makes, without writing anything.

    Returns:
        A dict: projects ({key: folder name}), no_name (keys without a
        name), moves ([old, new] relative paths of facts, rules, chats),
        machine ([old, new] folders), untracked (machine folders git does
        not track), number_labels, map_deleted, ignore (new .gitignore).
    """
    names = _names(home)
    keys = sorted(p.name for p in (home / OLD_FACTS).iterdir()
                  if p.is_dir() and p.name != OLD_EVERYWHERE)
    chats = sorted((home / OLD_EPISODES).glob('*.md'))
    chat_keys = {path: _chat_key(path) for path in chats}
    keys += sorted({k for k in chat_keys.values() if k and k not in keys})
    no_name = [k for k in keys if not names.get(k)]
    projects, taken = {}, []
    for key in keys:
        if key in no_name:
            continue
        folder = layout.project_folder_name(names[key], key, taken)
        projects[key] = folder
        taken.append(folder)
    keep = list(projects.values())
    moves, labels, used = [], [], {}

    def place(folder, stem):
        """A free file name in folder for stem, among the planned ones."""
        names_here = used.setdefault(folder, {layout.file_stem(
            Path(folder).name).lower() + '.md'} if folder != layout.RULES
            else {'rules.md'})
        base = layout.file_stem(stem)
        number = 1
        while True:
            name = f'{base}.md' if number == 1 else f'{base} ({number}).md'
            if name.lower() not in names_here:
                names_here.add(name.lower())
                return f'{folder}/{name}'
            number += 1

    for old_folder in sorted((home / OLD_FACTS).iterdir()):
        if not old_folder.is_dir():
            continue
        if old_folder.name == OLD_EVERYWHERE:
            folder = layout.EVERYWHERE
        elif old_folder.name in projects:
            folder = f'{layout.PROJECTS}/{projects[old_folder.name]}'
        else:
            continue
        lasting = {}
        files = sorted(old_folder.glob('*.md'))
        for path in [p for p in files if ONE_OFF_MARK not in p.name]:
            subject = facts.read(path)[0].get('subject')
            title = _title(subject, keep)
            if layout.is_number_label(title):
                labels.append(title)
            new = place(folder, title)
            lasting[path.stem] = new
            moves.append([str(path.relative_to(home)), new, 'fact', title])
        for path in [p for p in files if ONE_OFF_MARK in p.name]:
            stem, mark, session = path.stem.partition(ONE_OFF_MARK)
            subject = facts.read(path)[0].get('subject')
            title = _title(subject, keep)
            base = lasting.get(stem) or place(folder, title)
            new = f'{base[:-3]}{mark}{session}.md'
            moves.append([str(path.relative_to(home)), new, 'fact', title])
    for path in sorted((home / OLD_CORE).glob('*.md')):
        title = core.title_for(path.stem)
        moves.append([str(path.relative_to(home)), place(layout.RULES, title),
                      'rule', title])
    for path in chats:
        header, messages = episodes.read(path)
        key = chat_keys[path]
        if key and key not in projects:
            continue
        folder = (f'{layout.PROJECTS}/{projects[key]}/{layout.CHATS}' if key
                  else f'{layout.EVERYWHERE}/{layout.CHATS}')
        session = str(header.get('session'))
        named = _transcript_title(session) or transcript.first_words(
            messages[0] if messages else session)
        title = layout.chat_title(str(header.get('began') or path.name)[:10],
                                  named)
        moves.append([str(path.relative_to(home)), place(folder, title),
                      'chat', title])
    machine = [[name, f'{layout.SYSTEM}/{name}'] for name in
               layout.MACHINE_FOLDERS if (home / name).exists()]
    if (home / OLD_CORE / '.proposals').exists():
        machine.append([f'{OLD_CORE}/.proposals',
                        f'{layout.CORE_MACHINE}/.proposals'])
    if (home / OLD_CORE / '.confirmed.json').exists():
        machine.append([f'{OLD_CORE}/.confirmed.json',
                        f'{layout.CORE_MACHINE}/.confirmed.json'])
    tracked = set(gitcmd.run_git(home, '-c', 'core.quotepath=off',
                                 'ls-files').splitlines())
    untracked = [old for old, _ in machine
                 if not any(t == old or t.startswith(old + '/')
                            for t in tracked)]
    return {'projects': projects, 'no_name': no_name, 'moves': moves,
            'machine': machine, 'untracked': untracked,
            'kept': _kept(home, moves, machine),
            'number_labels': sorted(set(labels)),
            'map_deleted': (home / OLD_MAP).exists(),
            'ignore': _ignore_lines(home), 'undo': UNDO}


def _kept(home, moves, machine):
    """[old, new] for every file in facts/, core/ and episodes/ that no move
    takes (no note, or a note of a skipped folder): kept under
    .system/kept/ at its old path, never deleted."""
    listed = {old for old, *_ in moves} | {old for old, _ in machine}
    kept = []
    for top in (OLD_FACTS, OLD_CORE, OLD_EPISODES):
        if not (home / top).is_dir():
            continue
        for path in sorted((home / top).rglob('*')):
            relative = path.relative_to(home).as_posix()
            if not path.is_file() or relative in listed or any(
                    relative.startswith(old + '/') for old in listed):
                continue
            kept.append([relative, f'{KEPT}/{relative}'])
    return kept


def _title(subject, keep):
    """A fact's title by the naming contract: a slug in sentence case (a
    project folder name keeps its hyphens), any title with a capital first
    letter; a number label (rule-9) as it is."""
    title = layout.sentence_title(subject, keep)
    return title if layout.is_number_label(title) else layout.fact_title(title)


def _ignore_lines(home):
    """The .gitignore of the new layout: machine entries moved to .system/."""
    try:
        old = (home / '.gitignore').read_text(encoding='utf-8').splitlines()
    except OSError:
        old = []
    new = []
    for line in old:
        moved = IGNORE_MOVES.get(line.strip(), line)
        if moved is not None and moved not in new:
            new.append(moved)
    for line in layout.IGNORED:
        if line not in new:
            new.append(line)
    return new


def _fact(home, old, new, title):
    """Writes one fact at its new place by the contract; text and history
    are kept word for word."""
    header, text, history = facts.read_full(home / old)
    subject = header.get('subject')
    header = dict(header, subject=title,
                  aliases=[subject] if subject != title else [],
                  asked=None, why=None, links=[])
    if header.get('scope') != facts.PROJECT:
        header['project'] = None
    facts.write(home / new, header, text, history)


def _rule(home, old, new, title):
    """Writes one core file as a rule note; its text unchanged."""
    text = (home / old).read_text(encoding='utf-8')
    created, checked = _git_dates(home, old)
    header = {'type': layout.RULE, 'title': title,
              'hub': layout.hub_link(home, layout.rules_folder(home)),
              'source': None, 'created': created, 'checked': checked}
    path = home / new
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(layout.render_front(layout.RULE, header) + '\n' + text,
                    encoding='utf-8')


def _chat(home, old, new, title, moved):
    """Writes one episode as a chat note: the person's messages word for word, a
    link to each fact the session saved, the handoff block as it was."""
    content = (home / old).read_text(encoding='utf-8')
    header, messages = episodes.read(home / old)
    session = str(header.get('session'))
    key = header.get('project')
    folder = (layout.project_folder(home, key) if key
              else layout.everywhere_folder(home))
    saved = []
    for record in sorted((home / layout.WRITES / _safe(session)).glob(
            '*.json')):
        try:
            path = json.loads(record.read_text(encoding='utf-8')).get('path')
        except (OSError, ValueError):
            continue
        if path in moved:
            saved.append({'path': moved[path]})
    new_header = {'type': layout.CHAT, 'title': title, 'summary_by': None,
                  'hub': layout.hub_link(home, folder), 'session': session,
                  'began': header.get('began'), 'ended': header.get('ended')}
    body = episodes.render(new_header, [{'text': m} for m in messages],
                           saved, None, home)
    _, mark, handoff = content.partition('\n' + episodes.HANDOFF_HEADING)
    if mark:
        body = body.rstrip('\n') + '\n\n' + (mark + handoff).lstrip('\n')
    episodes.write_whole(home / new, body)


def _safe(session):
    return re.sub(r'[^A-Za-z0-9_-]+', '-', session).strip('-') or 'unknown'


def _repoint(home, moved):
    """Rewrites the paths machine records hold (write records, waiting
    questions, sweep lists) from old places to new, so undo, confirm and
    /sweep still reach the moved notes."""
    for folder in (layout.WRITES, layout.WAITING, layout.SWEEP):
        for path in sorted((home / folder).rglob('*.json')):
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            new = _swap(data, moved)
            if new != data:
                path.write_text(json.dumps(new, ensure_ascii=False, indent=2)
                                + '\n', encoding='utf-8')


def _swap(value, moved):
    if isinstance(value, dict):
        return {k: _swap(v, moved) for k, v in value.items()}
    if isinstance(value, list):
        return [_swap(v, moved) for v in value]
    if isinstance(value, str):
        if value in moved:
            return moved[value]
        for old, new in moved.items():
            if value.startswith(f'fact:{old}:'):
                return f'fact:{new}:' + value[len(f'fact:{old}:'):]
    return value


def run(home, planned):
    """Makes the moves of planned (a plan with no key missing a name).
    The caller holds the write lock; it commits and rebuilds the index."""
    for key, name in planned['projects'].items():
        folder = home / layout.PROJECTS / name
        folder.mkdir(parents=True, exist_ok=True)
        layout.write_hub(home, folder, name, key, '')
    layout.write_layout(home)
    layout.add_absent(home)
    moved = {old: new for old, new, _, _ in planned['moves']}
    for old, new, kind, title in planned['moves']:
        if kind == 'fact':
            _fact(home, old, new, title)
        elif kind == 'rule':
            _rule(home, old, new, title)
    for old, new in planned['machine']:
        target = home / new
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(home / old), str(target))
    for old, new, kind, title in planned['moves']:
        if kind == 'chat':
            _chat(home, old, new, title, moved)
    _repoint(home, moved)
    for old, new in planned['kept']:
        target = home / new
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(home / old), str(target))
    for old, *_ in planned['moves']:
        (home / old).unlink(missing_ok=True)
    for folder in (OLD_FACTS, OLD_CORE, OLD_EPISODES, OLD_MAP):
        if (home / folder).exists():
            shutil.rmtree(home / folder)
    (home / OLD_LOCK).unlink(missing_ok=True)
    (home / '.gitignore').write_text('\n'.join(planned['ignore']) + '\n',
                                     encoding='utf-8')
    record = home / layout.SYSTEM / 'migration.json'
    record.write_text(json.dumps({
        'layout': layout.VERSION,
        'at': datetime.datetime.now().astimezone().isoformat(
            timespec='seconds'),
        'moves': len(planned['moves']), 'untracked': planned['untracked'],
        'number_labels': planned['number_labels'],
        'kept': [new for _, new in planned['kept']], 'undo': UNDO},
        ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
