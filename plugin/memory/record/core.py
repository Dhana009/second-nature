"""The core as it loads: the rule notes read whole at session start (0006).

Each core rule is one note of type rule (layout 1, docs/design/
memory-layout.md): its front matter, then the rule's text as it loads, never
changed. A rule is found by its type and title in the one scan of every
note, so a renamed or moved rule still loads; the hub Rules.md is skipped.
A rule's name, as the door's commands give it ('keys-and-secrets'), is its
title in lowercase words joined by hyphens; a new rule's title is its name
in sentence case ('Keys and secrets').

Also its size against coreLimit, and the warning once it passes
coreWarnPercent of that limit (decision 0013). Nothing here ever cuts.
"""
import datetime
import re

import layout
import settings

_SEPARATOR = '\n'
_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._-]*$')


def file_name(name):
    """Returns a core rule's name without '.md', checked to be one plain name.

    Raises:
        ValueError: the name is empty or holds a folder or odd characters.
    """
    stem = name[:-3] if name.endswith('.md') else name
    if not _NAME.match(stem):
        raise ValueError(f'"{name}" is not a core file name: use letters, '
                         'digits, spaces, ".", "_" and "-"')
    return stem


def title_for(name):
    """The title a rule of this name has (the naming contract)."""
    return layout.sentence_title(name)


def _rules(home):
    """(path, front matter) of every rule note, in load order (file name)."""
    return sorted(layout.scan(home, (layout.RULE,)),
                  key=lambda pair: (pair[0].name, str(pair[0])))


def name_of(title):
    """A rule's name for the door's commands: its title in lowercase words
    joined by hyphens ('Keys and secrets' -> 'keys-and-secrets')."""
    return re.sub(r'[^a-z0-9._]+', '-', str(title).lower()).strip('-')


def _is(header, name):
    """Tells whether a rule note (type rule) is the rule of this name: its
    exact title is the name, or the name's title by the naming contract."""
    return header.get('title') in (name, title_for(name))


def path_for(home, name):
    """Returns the note of rule name: the one found, else a free file in
    Rules/ for its title."""
    for path, header in _rules(home):
        if _is(header, name):
            return path
    return layout.free_path(layout.rules_folder(home), title_for(name))


def text_of(path):
    """The rule text of a rule note, '' when it is missing; a file with no
    front matter is all rule text."""
    try:
        content = path.read_text(encoding='utf-8')
    except OSError:
        return ''
    header, body = layout.split_front(content)
    return body if header.get('type') == layout.RULE else content


def write_rule(home, name, text, source=None):
    """Writes rule name's text, keeping its front matter (checked now);
    a new rule gets a note in Rules/. Returns the path."""
    path = path_for(home, name)
    now = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    header = layout.read_front(path) if path.exists() else {}
    if header.get('type') != layout.RULE:
        header = {'type': layout.RULE, 'title': title_for(name),
                  'source': source, 'created': now}
    header = dict(header, hub=layout.hub_link(home, layout.rules_folder(home)),
                  checked=now)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(layout.render_front(layout.RULE, header) + '\n' + text,
                    encoding='utf-8')
    return path


def names(home):
    """Returns every core rule's name (name_of its title), in load order."""
    return [name_of(header.get('title') or path.stem)
            for path, header in _rules(home)]


def contents(home):
    """Returns every core rule's text by name (name_of its title), in load
    order."""
    return {name_of(header.get('title') or path.stem): text_of(path)
            for path, header in _rules(home)}


def joined(texts):
    """Returns the core text the files make, in the order given, never cut."""
    return _SEPARATOR.join(texts.values())


def read_core(home):
    """Returns every rule's text in load order, joined, never cut.

    Args:
        home: the memory home.

    Returns:
        The core text; '' when there is no core yet.
    """
    return joined(contents(home))


def percent(chars, limit):
    """Returns the core's size as a whole percent of its limit, rounded down."""
    return chars * 100 // limit


def warning(chars, limit):
    """Returns the plain warning line once the core passes coreWarnPercent.

    Returns:
        None under coreWarnPercent of limit, else one line starting
        'second-nature: '.
    """
    if chars * 100 < settings.read_setting('coreWarnPercent') * limit:
        return None
    return (f'second-nature: the core is at {percent(chars, limit)}% of its '
            f'limit ({chars} of {limit} characters); nothing is cut: with '
            "the person's yes, move a core file out to the searched facts to "
            'make room')
