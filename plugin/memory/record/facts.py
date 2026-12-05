"""The fact file format: one fact per note, by the writing contract (layout 1).

A fact note (docs/design/memory-layout.md, "The writing contract") is its
front matter in the contract's fixed order, then the fact, then '## Why'
(one line), then '## Links' (one link per related fact), then the history
as a folded callout ('> [!history]-'), one '> - ' line per earlier, waiting
or refused value, each a JSON object (decision 0008). Each front-matter
value is JSON (valid YAML), so colons, quotes and line breaks in a title
or a source cannot break the header.

Inside the door a header keeps its own names (subject, project,
last_checked); this module turns them into the contract's (title,
project_key, checked) when it writes and back when it reads, so every
rule of the door works unchanged. layout.py owns the folders and names.

A note's identity is in its front matter: scope, project_key and title (or
a name in aliases). find() looks first at the file named from the title and
uses it only when its header matches; else it scans every note outside
.system/; it never returns a file whose header does not match.

A one-off value lives in its session's own file beside the lasting one:
<file name>.oneoff-<session>.md, so it can never replace the lasting value.

Skills (record/skills.py) keep the earlier file shape: render, parse_full
and write with their own fields write '## History' and JSON lines.
"""
import json
import re

import layout

HEADER_FIELDS = ('subject', 'scope', 'project', 'kind', 'source', 'session',
                 'created', 'last_checked', 'status')
EVERYWHERE = 'everywhere'
PROJECT = 'project'
LASTING = 'lasting'
ONE_OFF = 'one-off'
CURRENT = 'current'
NEEDS_CONFIRMATION = 'needs confirmation'
# A path the entry names changed after it was last checked (0014).
NEEDS_RECHECK = 'needs re-check'
RETIRED = 'retired'
# The statuses search and get return; the rest are kept but hidden.
SHOWN = (CURRENT, NEEDS_CONFIRMATION, NEEDS_RECHECK)
# The door's names for the contract's fields.
_TO_FILE = {'subject': 'title', 'project': 'project_key',
            'last_checked': 'checked'}
_FROM_FILE = {v: k for k, v in _TO_FILE.items()}
_FENCE = '---'
_HISTORY = '\n\n## History\n'
_ENTRY = '- '
_WHY = f'\n\n{layout.WHY}\n'
_LINKS = f'\n\n{layout.LINKS}\n'
_CALLOUT = f'\n\n{layout.HISTORY}\n'
_CALLOUT_ENTRY = '> - '
_ONE_OFF_MARK = '.oneoff-'


def folder_for(home, scope, project, name=None, create=False):
    """Returns the folder a fact of this scope and project lives in, or
    None for a project with no folder yet (create makes it, named name)."""
    return layout.fact_folder(home, scope, project, name, create)


def _matches(header, scope, project, subject):
    """Tells whether a note's front matter is this lasting fact's."""
    if header.get('type') not in (layout.FACT, layout.SHARE):
        return False
    if header.get('kind') == ONE_OFF or header.get('scope') != scope:
        return False
    key = project if scope == PROJECT else None
    if header.get('project_key') != key:
        return False
    return (header.get('title') in (subject, layout.fact_title(subject))
            or subject in (header.get('aliases') or []))


def find(home, scope, project, subject):
    """Returns the lasting fact note of this scope, project and subject
    (its title, the subject with a capital first letter, or one of its
    aliases), or None.

    First the file named from the title, used only when its header
    matches; then the notes the search index holds for that title or
    alias (decision 0010), each checked by its header; the index says a
    fact is new only when every note it lists is still where it says.
    Otherwise (no index, or a note renamed or moved outside the door) the
    one scan of every note.
    """
    folder = folder_for(home, scope, project)
    if folder is not None:
        first = folder / f'{layout.file_stem(layout.fact_title(subject))}.md'
        if first.is_file() and _matches(layout.read_front(first), scope,
                                        project, subject):
            return first
    from record import index  # pylint: disable=import-outside-toplevel
    known = index.fact_paths(home, (subject, layout.fact_title(subject)))
    if known is not None:
        listed, everything = known
        for relative in listed:
            path = home / relative
            if path.is_file() and _matches(layout.read_front(path), scope,
                                           project, subject):
                return path
        if all((home / relative).is_file() for relative in everything):
            return None
    for path, header in layout.scan(home, (layout.FACT, layout.SHARE)):
        if _matches(header, scope, project, subject):
            return path
    return None


def free_path(home, scope, project, subject, name=None):
    """Returns the file a new fact of this subject is written to: its
    folder (made when new, named name) and the first free file name."""
    folder = folder_for(home, scope, project, name, create=True)
    return layout.free_path(folder, subject)


def one_off_path(home, scope, project, subject, session, name=None):
    """Returns the file a session's one-off value of subject lives in."""
    lasting = find(home, scope, project, subject)
    if lasting is None:
        folder = folder_for(home, scope, project)
        if folder is None:
            folder = folder_for(home, scope, project, name, create=True)
        lasting = folder / f'{layout.file_stem(layout.fact_title(subject))}.md'
    mark = re.sub(r'[^A-Za-z0-9_-]+', '-', session).strip('-') or 'unknown'
    return lasting.with_name(f'{lasting.stem}{_ONE_OFF_MARK}{mark}.md')


def _old_render(header, text, history, fields):
    """The earlier shape, kept for skills: JSON header lines, '## History'."""
    lines = [_FENCE]
    lines += [f'{field}: {json.dumps(header.get(field), ensure_ascii=False)}'
              for field in fields]
    lines.append(_FENCE)
    entries = ''.join(f'{_ENTRY}{json.dumps(entry, ensure_ascii=False)}\n'
                      for entry in history)
    return '\n'.join(lines) + '\n\n' + text + _HISTORY + entries


def to_file(header):
    """The contract's front matter for a door header."""
    out = {_TO_FILE.get(k, k): v for k, v in header.items()}
    out['type'] = layout.SHARE if header.get('link') else layout.FACT
    out['aliases'] = list(header.get('aliases') or [])
    if out.get('scope') != PROJECT:
        out['project_key'] = None
    out.setdefault('asked', None)
    return out


def from_file(front):
    """The door's header for a note's front matter."""
    return {_FROM_FILE.get(k, k): v for k, v in front.items()}


def render(header, text, history=(), fields=None):
    """Returns the note content for a header, the current value, history.

    fields: given only for a skill file, which keeps its own shape.
    """
    if fields is not None:
        return _old_render(header, text, history, fields)
    front = to_file(header)
    links = ''.join(f'- {item}\n' for item in header.get('links') or [])
    entries = ''.join(
        f'{_CALLOUT_ENTRY}{json.dumps(entry, ensure_ascii=False)}\n'
        for entry in history)
    return (layout.render_front(front['type'], front) + '\n' + text + _WHY
            + str(header.get('why') or '').replace('\n', ' ')
            + _LINKS + links.rstrip('\n') + _CALLOUT + entries)


def _parse_old(content):
    """Reads the earlier fact shape: (header, current value, history)."""
    first, rest = content.split('\n', 1)
    if first != _FENCE or f'\n{_FENCE}\n' not in '\n' + rest:
        raise ValueError('a fact file must start with a --- header')
    head, body = ('\n' + rest).split(f'\n{_FENCE}\n', 1)
    header = {}
    for line in head.strip('\n').splitlines():
        field, value = line.split(': ', 1)
        header[field] = json.loads(value)
    body = body[1:] if body.startswith('\n') else body
    text, mark, entries = body.rpartition(_HISTORY)
    if not mark:
        return header, body, []
    history = [json.loads(line[len(_ENTRY):])
               for line in entries.splitlines() if line.startswith(_ENTRY)]
    return header, text, history


def parse_full(content):
    """Splits note content into (header dict, current value, history list).

    Reads a note on the contract, and the earlier shape (skills, and fact
    files before the migration).

    Raises:
        ValueError: the content does not start with a header.
    """
    front, body = layout.split_front(content)
    if front.get('type') not in (layout.FACT, layout.SHARE):
        return _parse_old(content)
    header = from_file(front)
    rest, mark, entries = body.rpartition(_CALLOUT)
    if not mark:
        rest, entries = body, ''
    history = [json.loads(line[len(_CALLOUT_ENTRY):])
               for line in entries.splitlines()
               if line.startswith(_CALLOUT_ENTRY)]
    rest, mark, links = rest.rpartition(_LINKS)
    if not mark:
        links = ''
    text, mark, why = rest.rpartition(_WHY)
    if not mark:
        text, why = rest, ''
    header['why'] = why.strip() or None
    header['links'] = [line[2:].strip() for line in links.splitlines()
                       if line.startswith('- ')]
    return header, text, history


def read_full(path):
    """Reads one fact file: (header dict, current value, history list)."""
    return parse_full(path.read_text(encoding='utf-8'))


def read(path):
    """Reads one fact file and returns (header dict, current value)."""
    header, text, _ = read_full(path)
    return header, text


def write(path, header, text, history=(), fields=None):
    """Writes one fact note (making its folder), its hub property linking
    the hub of the folder it is in. fields: a skill file's own shape."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        header = dict(header, hub=_hub_of(path, header))
    path.write_text(render(header, text, history, fields), encoding='utf-8')


def _hub_of(path, header):
    """The hub a fact links to: its project's hub (found by the project's
    key), Everywhere's for an everywhere fact; never the folder it was
    moved into."""
    home = layout.home_of(path)
    if home is None:
        return None
    folder = None
    if header.get('scope') == PROJECT and header.get('project'):
        folder = layout.project_folder(home, header['project'])
    if folder is None:
        folder = layout.everywhere_folder(home)
    return layout.hub_link(home, folder)


def as_result(header, text, history):
    """Returns a fact as search and get give it: shown fields, hidden count."""
    shown = {field: header.get(field) for field in (
        'subject', 'scope', 'project', 'created', 'source', 'session',
        'kind', 'status')}
    return dict(shown, text=text, hidden=len(history))


def all_files(home):
    """Returns every fact and share note of the memory home, sorted."""
    return [path for path, _ in layout.scan(home, (layout.FACT,
                                                    layout.SHARE))]
