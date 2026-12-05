"""The one owner of every path, name and field of the memory home, layout 1.

docs/design/memory-layout.md, "Naming contract (version 1)" and "The
writing contract (layout version 1)", decisions 0045 and 0046. Every other
part asks this module for a folder, a file name or a note's fields; rules
here are only added, never changed (the contract only grows).

The home is an Obsidian vault: Home.md, Facts.base, Projects/<repo>/ (facts,
Chats/, and a hub note of the folder's name), Everywhere/ (facts, Chats/,
hub), Rules/ (one note per core rule, hub), and the machine files in the
hidden .system/. A note's identity lives in its front matter, never in its
place, so a note renamed or moved in Obsidian is still found (scan()).
"""
import json
import os
import re
from pathlib import Path

VERSION = 1
SYSTEM = '.system'
LAYOUT_FILE = f'{SYSTEM}/layout.json'
OBSIDIAN = '.obsidian'
PROJECTS = 'Projects'
EVERYWHERE = 'Everywhere'
RULES = 'Rules'
CHATS = 'Chats'
HOME_NOTE = 'Home.md'
FACTS_BASE = 'Facts.base'
TOP_FOLDERS = (PROJECTS, EVERYWHERE, RULES)


def _system(name):
    """A machine path inside .system/, relative to the home."""
    return f'{SYSTEM}/{name}'


# Machine folders and files (relative to the home; Path joins 'a/b').
LOCK = _system('.lock')
INDEX = _system('.index')
HEALTH = _system('health')
SESSIONS = _system('sessions')
WAITING = _system('waiting')
WRITES = _system('writes')
CORRECTIONS = _system('corrections')
APPROVALS = _system('approvals')
CHECKS = _system('checks')
SKILLS = _system('skills')
SWEEP = _system('sweep')
SHARES = _system('shares')
# The core's machine files (proposals, confirmations), once in core/.
CORE_MACHINE = _system('core')
# Today's top-level machine folders, moved into .system/ by the migration.
MACHINE_FOLDERS = ('approvals', 'checks', 'corrections', 'health',
                   'sessions', 'waiting', 'writes', 'sweep', 'shares',
                   'skills', '.index')
# Kept out of git: the index, the lock, heartbeats, the kept prompts.
IGNORED = (f'{INDEX}/', LOCK, f'{HEALTH}/*.json', f'{SESSIONS}/')

# Kinds of note, the 'type' property.
FACT = 'fact'
RULE = 'rule'
CHAT = 'chat'
SHARE = 'share'
HUB = 'hub'
HOME = 'home'
FIELDS = {
    FACT: ('type', 'title', 'aliases', 'hub', 'project_key', 'scope',
           'status', 'kind', 'source', 'asked', 'session', 'created',
           'checked'),
    RULE: ('type', 'title', 'hub', 'source', 'created', 'checked'),
    CHAT: ('type', 'title', 'summary_by', 'hub', 'session', 'began', 'ended'),
    HUB: ('type', 'title', 'project_key'),
    HOME: ('type', 'layout'),
}
FIELDS[SHARE] = FIELDS[FACT] + ('link',)
# The sections of a note's body, in order.
WHY = '## Why'
LINKS = '## Links'
HISTORY = '> [!history]-'
SUMMARY = '## Summary'
SAVED = '## Saved in this chat'
SUMMARY_BY_MODEL = 'model'

# File names: characters Obsidian refuses or links break on, the most
# characters kept (a guess, to keep the tree readable).
REFUSED = '*"\\/<>:|?#^[]'
NAME_MAX = 80
_FENCE = '---'
_NUMBER_LABEL = re.compile(r'[A-Za-z]+-\d+')
_SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')

APP_JSON = {}
APPEARANCE_JSON = {}
GRAPH_JSON = {'colorGroups': [
    {'query': f'path:{PROJECTS}', 'color': {'a': 1, 'rgb': 5431378}},
    {'query': f'path:{EVERYWHERE}', 'color': {'a': 1, 'rgb': 14701138}},
    {'query': f'path:{RULES}', 'color': {'a': 1, 'rgb': 11621088}}]}
FACTS_BASE_TEXT = '\n'.join([
    'filters:', '  and:', "    - 'type == \"fact\"'", 'views:',
    '  - type: table', '    name: Facts', '    groupBy:',
    '      property: hub', '      direction: ASC', '    order:',
    '      - file.name', '      - status', '      - scope', '      - kind',
    '      - source', '      - created', '      - checked', ''])


# Names -----------------------------------------------------------------

def file_stem(title):
    """The file name (without .md) a title gives: refused characters
    removed, spaces folded, at most NAME_MAX characters, never hidden."""
    stem = ''.join(c for c in str(title) if c not in REFUSED)
    stem = re.sub(r'\s+', ' ', stem).strip().lstrip('.').strip()
    stem = stem[:NAME_MAX].rstrip(' .')
    return stem or 'Untitled'


def free_path(folder, title, own=None):
    """The first file in folder free for title: '<stem>.md', then
    '<stem> (2).md', ...; a name is taken when a file of that name exists
    in folder, compared without regard to case. own, a path already this
    note's, counts as free."""
    stem = file_stem(title)
    taken = set()
    if folder.is_dir():
        taken = {p.name.lower() for p in folder.iterdir()
                 if own is None or p != own}
    number = 1
    while True:
        name = f'{stem}.md' if number == 1 else f'{stem} ({number}).md'
        if name.lower() not in taken:
            return folder / name
        number += 1


def is_number_label(subject):
    """Tells whether a subject is only a number label (rule-9)."""
    return bool(_NUMBER_LABEL.fullmatch(str(subject)))


def sentence_title(subject, keep=()):
    """The title the naming contract gives a subject.

    A slug (lowercase words joined by hyphens) becomes plain words in
    sentence case, except that a run of words equal to a name in keep (a
    project folder name) keeps its hyphens; a number label and any other
    subject are kept as written.
    """
    subject = str(subject)
    if is_number_label(subject) or not _SLUG.fullmatch(subject):
        return subject
    words = subject.split('-')
    names = sorted((k.split('-') for k in keep if _SLUG.fullmatch(k)),
                   key=len, reverse=True)
    parts, at = [], 0
    while at < len(words):
        for name in names:
            if len(name) > 1 and words[at:at + len(name)] == name:
                parts.append('-'.join(name))
                at += len(name)
                break
        else:
            parts.append(words[at])
            at += 1
    title = ' '.join(parts)
    return title[:1].upper() + title[1:]


def fact_title(subject):
    """A fact's title by the naming contract: a capital first letter, the
    rest as written ('aws' -> 'Aws')."""
    subject = str(subject)
    return subject[:1].upper() + subject[1:]


def chat_title(day, title):
    """A chat's title: the date YYYY-MM-DD, a space, the title in
    sentence case (capital first letter, the rest as written)."""
    title = re.sub(r'\s+', ' ', str(title or '')).strip() or 'Chat'
    return f'{day} {title[:1].upper()}{title[1:]}'


def project_folder_name(name, key, taken):
    """A project's folder name: its repository folder's name, or
    '<name> (<first 6 of key>)' when another project holds that name."""
    name = file_stem(name or str(key)[:6])
    if name.lower() in {t.lower() for t in taken}:
        name = f'{name} ({str(key)[:6]})'
    return name


# Front matter -------------------------------------------------------------

def render_front(kind, header):
    """The front matter of a note of kind: its fixed fields in order, each
    value written as JSON (valid YAML, so a colon or quote cannot break
    it)."""
    lines = [_FENCE]
    lines += [f'{field}: {json.dumps(header.get(field), ensure_ascii=False)}'
              for field in FIELDS[kind]]
    lines.append(_FENCE)
    return '\n'.join(lines) + '\n'


def _value(text):
    """One front-matter value: JSON, else the text as written."""
    try:
        return json.loads(text)
    except ValueError:
        return text.strip().strip('"')


def split_front(content):
    """(header dict, body) of a note; ({}, content) without front matter.
    The body starts after the closing fence and one blank line."""
    if not content.startswith(_FENCE + '\n'):
        return {}, content
    end = content.find(f'\n{_FENCE}\n', len(_FENCE))
    if end < 0:
        return {}, content
    header = {}
    for line in content[len(_FENCE) + 1:end].split('\n'):
        field, mark, value = line.partition(':')
        if mark and field.strip():
            header[field.strip()] = _value(value.strip())
    body = content[end + len(_FENCE) + 2:]
    return header, body[1:] if body.startswith('\n') else body


def read_front(path):
    """The front matter of a note, read only as far as its closing fence;
    {} when the file has none or is gone.

    Raises:
        OSError: the file cannot be read (a rebuild or the core fails
            loudly rather than skip a note).
    """
    try:
        with path.open(encoding='utf-8') as handle:
            first = handle.readline()
            if first.rstrip('\n') != _FENCE:
                return {}
            lines = [first]
            for line in handle:
                lines.append(line)
                if line.rstrip('\n') == _FENCE:
                    return split_front(''.join(lines) + '\n')[0]
    except (FileNotFoundError, UnicodeDecodeError):
        pass
    return {}


# Places --------------------------------------------------------------------

def link(home, path):
    """A link to a note, written with its folder path from the vault root."""
    target = Path(path).relative_to(home).with_suffix('').as_posix()
    return f'[[{target}]]'


def link_target(home, text):
    """The note path a link names, or None."""
    found = re.fullmatch(r'\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]', str(text or ''))
    return home / f'{found.group(1)}.md' if found else None


def is_home(folder):
    """Tells whether folder is a memory home on layout 1."""
    return (folder / LAYOUT_FILE).is_file()


def home_of(path):
    """The memory home holding path: the nearest folder above it with a
    .system/ folder, else None."""
    for folder in Path(path).parents:
        if (folder / SYSTEM).is_dir():
            return folder
    return None


def _walk(folder, prefix, found):
    """Adds (relative path, stat) of every note under folder, skipping
    dot-names; relative paths are text joined by '/'."""
    try:
        entries = list(os.scandir(folder))
    except FileNotFoundError:
        return
    for entry in entries:
        if entry.name.startswith('.'):
            continue
        if entry.is_dir(follow_symlinks=False):
            _walk(entry.path, f'{prefix}{entry.name}/', found)
        elif entry.name.endswith('.md') and entry.is_file():
            found.append((prefix + entry.name, entry.stat()))


def notes(home):
    """Every note (*.md) in the vault outside .system/, .obsidian/ and any
    other dot-folder, sorted."""
    found = []
    _walk(home, '', found)
    return [Path(home) / relative for relative, _ in sorted(found)]


def scan(home, kinds=None):
    """(path, front matter) of every note, of the kinds asked (all when
    None): the one scan that finds a renamed or moved note."""
    found = []
    _walk(home, '', found)
    home = Path(home)
    listed = []
    for relative, _ in sorted(found):
        header = read_front(home / relative)
        if kinds is None or header.get('type') in kinds:
            listed.append((home / relative, header))
    return listed


def projects(home):
    """{project key: folder} from the project hubs' project_key. A hub is
    the note of type hub in a folder of Projects/ (its own name first)."""
    found = {}
    root = home / PROJECTS
    if not root.is_dir():
        return found
    for folder in sorted(p for p in root.iterdir() if p.is_dir()
                         and not p.name.startswith('.')):
        hubs = [folder / f'{folder.name}.md'] + sorted(folder.glob('*.md'))
        for hub in hubs:
            header = read_front(hub) if hub.is_file() else {}
            if header.get('type') == HUB and header.get('project_key'):
                found.setdefault(header['project_key'], folder)
                break
    return found


def hub_path(home, folder):
    """The hub note of a folder of home: Projects/<p>/<p>.md,
    Everywhere/Everywhere.md or Rules/Rules.md."""
    del home  # every hub is named by its own folder
    return folder / f'{folder.name}.md'


def hub_link(home, folder):
    """The hub property's value for notes in folder."""
    return link(home, hub_path(home, folder))


def everywhere_folder(home):
    """The folder of facts that hold in every project."""
    return home / EVERYWHERE


def rules_folder(home):
    """The folder of the core rules."""
    return home / RULES


def project_folder(home, key, name=None, create=False):
    """The folder of a project's facts, found by its hub's project_key.

    With create, a project not seen before gets Projects/<name> (the
    repository folder's name, '<name> (<6 of key>)' on a clash) and a hub
    holding its key; else None.
    """
    found = projects(home).get(key)
    if found is not None or not create:
        return found
    root = home / PROJECTS
    taken = [p.name for p in root.iterdir()] if root.is_dir() else []
    folder = root / project_folder_name(name, key, taken)
    folder.mkdir(parents=True, exist_ok=True)
    write_hub(home, folder, folder.name, key, '')
    return folder


def fact_folder(home, scope, key, name=None, create=False):
    """The folder a fact of this scope and project is written in."""
    if scope == 'everywhere' or key is None:
        return everywhere_folder(home)
    return project_folder(home, key, name, create)


def chats_folder(home, key, name=None, create=False):
    """The Chats/ folder of a project, or Everywhere/Chats/ without one."""
    if key is None:
        return everywhere_folder(home) / CHATS
    folder = project_folder(home, key, name, create)
    return None if folder is None else folder / CHATS


def project_key_of(home, path, known=None):
    """The project key of the project folder holding path, or None."""
    known = projects(home) if known is None else known
    by_folder = {folder: key for key, folder in known.items()}
    for folder in Path(path).parents:
        if folder in by_folder:
            return by_folder[folder]
    return None


def write_hub(home, folder, title, key, body):
    """Writes a hub note when its text changed; returns its path or None.
    A file at the hub's place that is not a hub is never overwritten."""
    target = hub_path(home, folder)
    if target.exists() and read_front(target).get('type') != HUB:
        return None
    header = {'type': HUB, 'title': title}
    if key is not None:
        header['project_key'] = key
    fields = FIELDS[HUB] if key is not None else ('type', 'title')
    content = (_FENCE + '\n' + ''.join(
        f'{f}: {json.dumps(header.get(f), ensure_ascii=False)}\n'
        for f in fields) + _FENCE + '\n\n' + body)
    return write_if_changed(hub_path(home, folder), content)


def write_if_changed(path, content):
    """Writes content when the file differs; returns path, or None."""
    try:
        if path.read_text(encoding='utf-8') == content:
            return None
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')
    return path


def write_layout(home):
    """Writes .system/layout.json; returns its path."""
    path = home / LAYOUT_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'layout': VERSION}) + '\n', encoding='utf-8')
    return path


def layout_version(home):
    """The layout version .system/layout.json records, or None."""
    try:
        return json.loads((home / LAYOUT_FILE).read_text(
            encoding='utf-8')).get('layout')
    except (OSError, ValueError, AttributeError):
        return None


def starter_files(home):
    """{path: content} of the files a vault starts with: Facts.base and
    .obsidian/'s three files (the hubs are written by add_absent)."""
    obsidian = home / OBSIDIAN
    return {
        home / FACTS_BASE: FACTS_BASE_TEXT,
        obsidian / 'app.json': json.dumps(APP_JSON, indent=2) + '\n',
        obsidian / 'appearance.json':
            json.dumps(APPEARANCE_JSON, indent=2) + '\n',
        obsidian / 'graph.json': json.dumps(GRAPH_JSON, indent=2) + '\n',
    }


def add_absent(home):
    """Writes each starter file that is absent, never touching one that
    exists (after setup the door never writes in .obsidian/); returns the
    paths written."""
    written = []
    for path, content in starter_files(home).items():
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        written.append(path)
    for folder, title in ((everywhere_folder(home), EVERYWHERE),
                          (rules_folder(home), RULES)):
        if not hub_path(home, folder).exists():
            written.append(write_hub(home, folder, title, None, ''))
    return [p for p in written if p is not None]


def orphans(home):
    """The fact, rule, chat and share notes whose hub property links to no
    hub note (hubs and Home.md are the roots, not counted)."""
    lost = []
    for path, header in scan(home, (FACT, RULE, CHAT, SHARE)):
        target = link_target(home, header.get('hub'))
        if target is None or read_front(target).get('type') != HUB:
            lost.append(path)
    return lost
