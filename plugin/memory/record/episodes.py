"""Chats: what happened in a session, in the person's own words (0005, 0007).

The door's end-session keeps only the person's own words, by the catcher's rule
(0023, 0035), so every message row given to the index is truly theirs.

A chat is one note of type chat (layout 1, docs/design/memory-layout.md),
in the Chats/ folder of the project the session ran in (Everywhere/Chats/
with no project), named '<YYYY-MM-DD> <chat title>': its front matter
(type, title, summary_by, hub, session, began, ended), then '## Summary'
(three lines the nightly sweep writes; absent until then), then '## Saved in
this chat' (a link to each fact the session wrote), then the person's typed
messages raw and in order, each under '### Message N (L lines)' so a message
holding such a heading cannot be misread, then, when say-it-once wrote one, its
handoff under '## Handoff (say-it-once)', each line quoted ('> ') and marked
as the agent's words, never the person's (0016, 0023). A chat is found by its
session in the one scan of every note, so a renamed or moved chat still
gets its next messages. Searched as kind 'episode' with scope its project
(or everywhere with none), one index row per message.
"""
import json
import os
import re

from files import replace_with_retry
import layout
import person

KIND = 'episode'
# A chat is read by its '### Message N' headings, never by the heading above
# them, so a chat written before piece 14 under its old heading reads the same.
HANDOFF_HEADING = '## Handoff (say-it-once)'
HANDOFF_NOTE = ("Written by the agent (say-it-once's handoff), not the "
                "person's own words:")
_MESSAGE = re.compile(r'^### Message \d+ \((\d+) lines?\)$')
# The temporary file write_whole writes first: .<chat name>.<pid>.tmp.
_TEMPORARY = re.compile(r'\..+\.md\.\d+\.tmp')


def find(home, session):
    """Returns the chat note of session, or None."""
    for path, header in layout.scan(home, (layout.CHAT,)):
        if header.get('session') == session:
            return path
    return None


def path_for(home, session, day, project, title, name=None):
    """Returns the chat note of session: the one found by its session, else
    a new file '<day> <title>' in its project's Chats/ (the project's folder
    made when new, named name)."""
    found = find(home, session)
    if found is not None:
        return found
    folder = layout.chats_folder(home, project, name, create=True)
    return layout.free_path(folder, layout.chat_title(day, title))


def write_whole(path, content):
    """Writes a chat note whole or not at all (0023).

    The content goes to a temporary file in the same folder, named so the
    note glob (*.md) never matches it, and is then renamed over path. A
    write that fails part way (a full disk, a size limit) removes the
    temporary file and leaves the old chat as it was.

    Raises:
        OSError: the file could not be written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    try:
        with temporary.open('w', encoding='utf-8') as out:
            out.write(content)
        replace_with_retry(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _temporaries(home):
    """Every temporary chat file in the vault (outside .system/)."""
    for stray in home.rglob('.*.tmp'):
        parts = stray.relative_to(home).parts
        if (_TEMPORARY.fullmatch(stray.name)
                and not any(p.startswith('.') for p in parts[:-1])):
            yield stray


def remove_temporary(home):
    """Removes the temporary chat files a killed door left (0023).

    Run by the session's episode write (end-session, save-episode), which
    holds the write lock, so no temporary file there is still being
    written. Erase never touches them.
    """
    for stray in list(_temporaries(home)):
        stray.unlink(missing_ok=True)


def is_temporary(home, path):
    """Tells whether path is a temporary chat file (write_whole's), which
    is never a chat: never read, scrubbed or committed (0023)."""
    parts = path.relative_to(home).parts
    return (bool(_TEMPORARY.fullmatch(parts[-1]))
            and not any(p.startswith('.') for p in parts[:-1]))


def is_chat(path):
    """Tells whether a note is a chat (by its front matter)."""
    return layout.read_front(path).get('type') == layout.CHAT


def render(header, messages, writes, handoff=None, home=None):
    """Returns a chat note's content.

    Args:
        header: title, session, began, ended, hub; summary_by and summary
            when the sweep wrote one.
        messages: the person's typed messages in order, each {"text", "at"}.
        writes: the session's memory writes, each with a path; each fact
            still there is linked once under '## Saved in this chat'.
        handoff: say-it-once's handoff text for the session, or None. Its
            lines are quoted, so none can be read as a message heading.
        home: the memory home, to find the facts the writes name.
    """
    lines = [layout.render_front(layout.CHAT, header).rstrip('\n'), '']
    if header.get('summary'):
        lines += [layout.SUMMARY, '', header['summary'].strip(), '']
    lines += [layout.SAVED, '']
    seen = set()
    for write in writes:
        relative = write.get('path')
        if not relative or home is None or relative in seen:
            continue
        seen.add(relative)
        if (home / relative).is_file():
            lines.append(f'- {layout.link(home, home / relative)}')
    lines += ['', person.messages_heading(), '']
    for number, message in enumerate(messages, 1):
        body = message['text'].split('\n')
        plural = '' if len(body) == 1 else 's'
        lines += [f'### Message {number} ({len(body)} line{plural})', *body,
                  '']
    if handoff:
        lines += [HANDOFF_HEADING, '', HANDOFF_NOTE, '']
        lines += [f'> {line}'.rstrip() for line in handoff.strip().split('\n')]
    return '\n'.join(lines).rstrip('\n') + '\n'


def summary_of(content):
    """The three lines under '## Summary' of a chat note, or None."""
    _, body = layout.split_front(content)
    head = f'{layout.SUMMARY}\n'
    if not body.startswith(head):
        return None
    text = body[len(head):].split(f'\n{layout.SAVED}', 1)[0]
    return text.strip() or None


def with_summary(content, summary):
    """A chat note's content with summary under '## Summary' and
    summary_by: model."""
    header, body = layout.split_front(content)
    old = summary_of(content)
    if old is not None:
        body = body.split(f'\n{layout.SAVED}', 1)[1]
        body = layout.SAVED + body
    header = dict(header, summary_by=layout.SUMMARY_BY_MODEL)
    return (layout.render_front(layout.CHAT, header) + '\n'
            + f'{layout.SUMMARY}\n\n{summary.strip()}\n\n' + body)


def read(path):
    """Reads a chat: (header dict, the person's messages as a list of texts).

    The header holds the project key: from a chat written before layout 1
    its own 'project', else the project of the folder it is in.
    """
    content = path.read_text(encoding='utf-8')
    lines = content.split('\n')
    end = lines.index('---', 1)
    header, _ = layout.split_front(content)
    if 'project' not in header:
        home = layout.home_of(path)
        header['project'] = (layout.project_key_of(home, path)
                             if home is not None else None)
    messages = []
    number = end + 1
    while number < len(lines):
        heading = _MESSAGE.match(lines[number])
        if heading:
            count = int(heading.group(1))
            messages.append('\n'.join(lines[number + 1:number + 1 + count]))
            number += count
        number += 1
    return header, messages


def map_messages(content, change):
    """Returns a chat's content with change applied to each line of the person's
    messages; the header, the headings and the links stay as they are."""
    lines = content.split('\n')
    number = 0
    while number < len(lines):
        heading = _MESSAGE.match(lines[number])
        if heading:
            count = int(heading.group(1))
            for at in range(number + 1, min(number + 1 + count, len(lines))):
                lines[at] = change(lines[at])
            number += count
        number += 1
    return '\n'.join(lines)


def rows(home, path):
    """Returns one search row per message of the person's in a chat.

    Each row is a dict with the index's columns.
    """
    header, messages = read(path)
    project = header.get('project')
    day = str(header.get('began') or '')[:10]
    return [{'subject': f'episode {day}', 'text': text,
             'scope': 'project' if project else 'everywhere',
             'project': project, 'created': header.get('began'),
             'source': person.SOURCE, 'session': header.get('session'),
             'status': 'current', 'path': str(path.relative_to(home)),
             'kind': KIND, 'hidden': 0}
            for text in messages if text.strip()]


def all_files(home):
    """Returns every chat note of the memory home, oldest first (by the
    day it began, then name), so index rows go in date order."""
    found = layout.scan(home, (layout.CHAT,))
    found.sort(key=lambda pair: (str(pair[1].get('began') or '')[:10],
                                 pair[0].name))
    return [path for path, _ in found]


def latest(home, project, leave_out):
    """Returns the header of this project's latest chat, or None.

    Args:
        home: the memory home.
        project: the project key (None: sessions with no project).
        leave_out: a session whose chat does not count (the one now).
    """
    known = layout.projects(home)
    best = None
    for path, header in layout.scan(home, (layout.CHAT,)):
        if layout.project_key_of(home, path, known) != project:
            continue
        if header.get('session') == leave_out:
            continue
        if best is None or str(header.get('ended')) > str(best.get('ended')):
            best = dict(header, project=project)
    return best


def dumps(value):
    """JSON for a value, as the notes write it."""
    return json.dumps(value, ensure_ascii=False)
