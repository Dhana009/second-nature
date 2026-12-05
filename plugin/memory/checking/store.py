"""A check's files in the memory home: <home>/checks/<id>/ (decision 0009).

- check.py: the check program, copied byte for byte when it is proposed. It
  reads Claude Code's hook JSON on stdin and prints
  {"fired": true|false, "why": "..."}.
- meta.json: {"id", "kind" (code, review or rule), "moment" (pre-tool or
  stop), "group" (the correction group it answers), "sha256" (of check.py
  when proposed), "model" (the model it was last proven on), "stage"
  (draft, log, warn, block or retired; "core proposal" for a written
  rule), "created", "proof", "approved", "answers" (the person's yeses it
  used)}.
- mistake.json and fix.json: the two example hook inputs it is proven on.
- fires.jsonl: one line per fire: {"at", "session", "stage", "why"}.
Only the door writes them, except a fire, which the run_checks hook adds
under the home's lock.
"""
import datetime
import hashlib
import json

from files import replace_with_retry
import layout
from record import ids

FOLDER = layout.CHECKS
PROGRAM = 'check.py'
META = 'meta.json'
MISTAKE = 'mistake.json'
FIX = 'fix.json'
FIRES = 'fires.jsonl'
CODE = 'code'
REVIEW = 'review'
RULE = 'rule'
KINDS = (CODE, REVIEW, RULE)
PRE_TOOL = 'pre-tool'
STOP = 'stop'
MOMENTS = (PRE_TOOL, STOP)
DRAFT = 'draft'
LOG = 'log'
WARN = 'warn'
BLOCK = 'block'
RETIRED = 'retired'
CORE_PROPOSAL = 'core proposal'
# The stages in which a check runs at its moment.
LIVE = (LOG, WARN, BLOCK)


def folder(home, ident):
    """Returns the folder of check ident."""
    return home / FOLDER / ids.check(ident)


def sha256_of(path):
    """Returns the sha256 of a file as hex, or None when it is missing."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def read_meta(home, ident):
    """Returns check ident's meta.json as a dict, or None."""
    try:
        path = folder(home, ident) / META
        meta = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def write_meta(home, ident, meta):
    """Writes check ident's meta.json in one step; returns its path."""
    path = folder(home, ident) / META
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(meta, ensure_ascii=False, indent=2)
                         + '\n', encoding='utf-8')
    replace_with_retry(temporary, path)
    return path


def all_meta(home):
    """Returns the meta of every check, oldest id first."""
    found = []
    for path in sorted((home / FOLDER).glob(f'*/{META}')):
        try:
            ids.check(path.parent.name)
        except ValueError:
            continue
        meta = read_meta(home, path.parent.name)
        if meta is not None:
            found.append(dict(meta, id=path.parent.name))
    return found


def fires(home, ident):
    """Returns the fires check ident recorded, oldest first."""
    path = folder(home, ident) / FIRES
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except OSError:
        return []
    found = []
    for raw in lines:
        try:
            fire = json.loads(raw)
        except ValueError:
            continue
        if isinstance(fire, dict):
            found.append(fire)
    return found


def add_fire(home, ident, fire):
    """Adds one fire at the end of check ident's fires.jsonl; its path.

    The caller holds the home's lock.
    """
    path = folder(home, ident) / FIRES
    with path.open('a', encoding='utf-8') as out:
        out.write(json.dumps(fire, ensure_ascii=False) + '\n')
    return path


def when(text):
    """Returns an ISO time or day as an aware datetime, or None."""
    try:
        moment = datetime.datetime.fromisoformat(
            str(text).replace('Z', '+00:00'))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.astimezone()
