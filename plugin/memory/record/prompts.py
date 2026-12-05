"""The person's typed prompts of each session, kept by the message hook (0031).

<home>/sessions/<session>/prompts.jsonl, one JSON line per prompt the person
typed: {"at", "prompt"}. Written only by the message hook, the one part that
sees what the person typed; the door only reads it, so save-skill --from-person
can check that the quote it is given is the person's real words from this
session. Not committed (the home's .gitignore), and deleted at session end,
since the episode keeps the person's messages. An erase scrubs it like the
episode.
"""
import json
import re

import layout

SESSIONS = layout.SESSIONS
_FILE = 'prompts.jsonl'


def path_for(home, session):
    """Returns the file keeping one session's prompts."""
    name = re.sub(r'[^A-Za-z0-9_-]+', '-', session).strip('-') or 'unknown'
    return home / SESSIONS / name / _FILE


def add(home, session, prompt, at):
    """Keeps one prompt the person typed in session."""
    path = path_for(home, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps({'at': at, 'prompt': prompt}, ensure_ascii=False)
    with path.open('a', encoding='utf-8') as out:
        out.write(line + '\n')


def rewrite(home, session, change):
    """Applies change to each prompt kept for session; True if any changed."""
    path = path_for(home, session)
    if not path.exists():
        return False
    lines, changed = [], False
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            kept = json.loads(line)
            prompt = kept['prompt']
        except (ValueError, KeyError, TypeError):
            lines.append(line)
            continue
        new = change(prompt)
        changed = changed or new != prompt
        lines.append(json.dumps(dict(kept, prompt=new), ensure_ascii=False))
    path.write_text(''.join(f'{line}\n' for line in lines), encoding='utf-8')
    return changed


def entries(home, session):
    """Returns the prompts kept for session, in order: {"at", "prompt"}
    each; a line that cannot be read is skipped."""
    path = path_for(home, session)
    if not path.exists():
        return []
    found = []
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            kept = json.loads(line)
            if isinstance(kept['prompt'], str):
                found.append(kept)
        except (ValueError, KeyError, TypeError):
            continue
    return found


def texts(home, session):
    """Returns the prompts kept for session, in order."""
    return [kept['prompt'] for kept in entries(home, session)]


def drop(home, session):
    """Deletes the prompts kept for session (at session end)."""
    path_for(home, session).unlink(missing_ok=True)


def _plain(text):
    """Returns text with every run of spaces and line breaks as one space."""
    return ' '.join(str(text).split())


def holds(home, session, quote):
    """Tells whether the person typed quote in one of this session's prompts."""
    path = path_for(home, session)
    if not path.exists():
        return False
    wanted = _plain(quote)
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            prompt = json.loads(line).get('prompt')
        except (ValueError, AttributeError):
            continue
        if wanted and wanted in _plain(prompt):
            return True
    return False
