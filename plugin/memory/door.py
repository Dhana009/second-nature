"""The door: the one program every read and write of the memory goes through.

Run as: python3 plugin/memory/door.py <action> [options]
(the command line is fixed in .dispatch/door-contract.md). Every write holds
an exclusive lock on <home>/.lock for the whole write, commit and index
update, so sessions writing at once lose nothing (decision 0021).
Output is one JSON object on stdout; exit 0 done, 1 not found, 2 refused.
"""
import argparse
import datetime
import json
import os
import shutil
import sys
from pathlib import Path

from files import replace_with_retry
import gitcmd
import home
import layout
import lock
import migrate
import project
import settings
import transcript
from catching import before
from catching import catcher
from catching import catches
from checking import asking
from checking import guard
from checking import measure
from checking import rollout
from checking import runner
from checking import store
from health import heartbeat
from health import weekly
from record import core
from record import episodes
from record import facts
from record import git_history
from record import handoffs
from record import ids
from record import index
from record import prompts
from record import query
from record import shown as shown_log
from record import skills
from record import writes
from rules import approvals
from rules import changes
from rules import conflicts
from rules import core_change
from rules import erase
from rules import promotion
from rules import recheck
from rules import skill_trial
from rules import still_true
from rules import waiting

sys.path.insert(1, str(Path(__file__).resolve().parent.parent / 'sweep'))
# pylint: disable=wrong-import-position,wrong-import-order
import memory_map  # noqa: E402

SESSION_ENV = 'CLAUDE_CODE_SESSION_ID'
EXIT_NOT_FOUND = 1
EXIT_REFUSED = 2
# The fewest characters of the person's words a skill "from the person" must
# quote (0031).
QUOTE_CHARS = 20
# The core file a written rule made from a repeated correction is proposed
# for (0009 step 3: kind rule goes through propose-core).
RULES_CORE_FILE = 'rules'


class Refused(Exception):
    """The door will not do this: bad input or a broken rule (exit 2).

    Keyword arguments are added to the JSON answer beside the error.
    """

    def __init__(self, message, **extra):
        super().__init__(message)
        self.extra = extra


class NotFound(Exception):
    """No entry answers the request (exit 1)."""


class _Parser(argparse.ArgumentParser):
    """An argument parser that refuses in JSON instead of printing usage."""

    def error(self, message):
        raise Refused(message)


def _locked(home_dir):
    """Holds the exclusive write lock on <home>/.system/.lock while
    inside."""
    return lock.held(home_dir)


def _ready(home_dir):
    """Makes sure the memory home exists and is set up; returns it.

    By the design's "Setup for a new person": a missing or empty folder
    becomes a new home on layout 1; a home on layout 1 gets only the
    starter files that are absent; any other folder (someone's vault, a
    folder that is not empty, a folder inside a vault) is refused with
    nothing written.
    """
    kind, why = home.kind_of(home_dir)
    if kind == home.REFUSED and (home_dir / layout.LOCK).exists():
        # Another door may be making this home now: wait for its lock.
        with _locked(home_dir):
            kind, why = home.kind_of(home_dir)
    if kind == home.REFUSED:
        raise Refused(why)
    if kind == home.LEGACY:
        # Today's memory home: the migration runs first (the design's
        # setup); a door waiting on the lock finds it moved.
        _migrate(home_dir)
        return home_dir
    if kind == home.LAYOUT and not (home_dir / '.git').exists():
        # A home on layout 1 without its git (a copied folder): used as it
        # is; only what is missing is added, nothing is overwritten.
        with _locked(home_dir):
            if not (home_dir / '.git').exists():
                home.add_missing(home_dir)
                gitcmd.run_git(home_dir, 'add', '-A')
                gitcmd.run_git(home_dir, 'commit', '-q', '-m',
                               'Memory home set up (copied folder)')
                index.rebuild(home_dir)
                _mark_set_up(home_dir)
        return home_dir
    if kind == home.LAYOUT and (home_dir / '.git').exists():
        if not (home_dir / home.SET_UP).exists():
            # Setup of a home already on layout 1 (a reinstall, a clone):
            # only the absent starter files, once; after setup the door
            # never writes in .obsidian/.
            with _locked(home_dir):
                added = layout.add_absent(home_dir)
                _commit(home_dir, added, 'Setup: absent files added')
                _mark_set_up(home_dir)
        return home_dir
    home_dir.mkdir(parents=True, exist_ok=True)
    with _locked(home_dir):
        if not home.is_ready(home_dir):
            created = home.create(home_dir)
            # A new home has no files: its complete index is empty.
            index.rebuild(home_dir)
            _commit(home_dir, [home_dir / p for p in created],
                    'Memory home created')
            _mark_set_up(home_dir)
            home.add_to_obsidian(home_dir)
    return home_dir


def _mark_set_up(home_dir):
    """Keeps that setup ran on this machine (out of git)."""
    marker = home_dir / home.SET_UP
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({'at': _now()}) + '\n', encoding='utf-8')


def _session(args):
    """Returns the session: the env variable, else --session, else unknown."""
    return os.environ.get(SESSION_ENV) or args.session or 'unknown'


def _now():
    """Returns the local time now, to the second, with its offset."""
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def _today():
    """Returns today's date, YYYY-MM-DD."""
    return datetime.date.today().isoformat()


def _relative(home_dir, path):
    """Returns path relative to the memory home, as text."""
    return str(path.relative_to(home_dir))


def _commit(home_dir, changed, message, indexed=()):
    """Commits files in one commit, then puts indexed files in the index.

    The caller holds the write lock.

    Args:
        home_dir: the memory home.
        changed: every file written or deleted (absolute paths in home_dir).
        message: the commit message.
        indexed: the fact and episode files whose index rows change.
    """
    # A missing or broken index is not rebuilt here (0035): index.add
    # leaves it as it is, and health says so until a rebuild. The index
    # is updated first, so the hubs written next list the new note.
    for path in indexed:
        if path.exists():
            index.add(home_dir, path)
    changed = list(changed) + memory_map.write(home_dir)
    home.commit_all(home_dir, [p.relative_to(home_dir) for p in changed],
                    message)


def _write_record(home_dir, session, action, path, header, text, **extra):
    """Keeps one write in its session's list (0007); returns the record path.

    extra must hold the write's "id"; anything else is kept for undo.
    """
    entry = dict(extra, action=action, subject=header['subject'], text=text,
                 path=_relative(home_dir, path), at=_now())
    return writes.new(home_dir, session, entry)


def do_project(args, home_dir):
    """Prints the project key of --cwd."""
    del home_dir  # every action takes it; this one needs no memory
    return {'project': project.project_key(args.cwd)}


def _core_question(home_dir, path, header, text):
    """Marks a fact the core overrules as needs confirmation (0026).

    Returns:
        (the header, the waiting question's path or None). Nothing changes
        when no core file has the subject's name, the fact is not current,
        or a question about it already waits.
    """
    name = conflicts.core_file_for(home_dir, header['subject'])
    relative = _relative(home_dir, path)
    if (name is None or header.get('status') != facts.CURRENT
            or waiting.for_fact(home_dir, relative)):
        return header, None
    ident = ids.new_id()
    subject, source = header['subject'], header['source']
    question = (f'The core file "{name}" overrules the fact "{subject}": '
                f'"{text}" (from {source}). The core wins; keep the fact as '
                f'well? {waiting.how_to_answer(ident)}')
    asked = waiting.add(home_dir, {
        'id': ident, 'kind': waiting.CONFLICT, 'path': relative,
        'subject': header['subject'], 'question': question,
        'created': _now()})
    return dict(header, status=facts.NEEDS_CONFIRMATION), asked


def _ask_promote(home_dir, header, text):
    """Asks the person to promote a subject enough projects hold (0012, 0043).

    Nothing is saved for everywhere: one question waits for the person, unless
    an everywhere entry exists or they were already asked about the subject (the
    question waits, or they said no). The caller holds the write lock.
    """
    subject = header['subject']
    found = promotion.holders(home_dir, subject)
    if len(found) < settings.read_setting('promoteAfterProjects'):
        return
    if (facts.find(home_dir, facts.EVERYWHERE, None, subject) is not None
            or waiting.promote_asked(home_dir, subject)):
        return
    ident = ids.new_id()
    asked = waiting.add(home_dir, {
        'id': ident, 'kind': waiting.PROMOTE, 'subject': subject,
        'projects': [key for key, _ in found], 'text': text,
        'question': promotion.question(subject, found, text,
                                       waiting.how_to_answer(ident)),
        'created': _now()})
    _commit(home_dir, [asked], f'Ask the person: promote {subject}')


def do_promote(args, home_dir):
    """Saves the everywhere entry the person said yes to (0012, 0043).

    The project entries stay; the entry carries the asked text and a source
    naming each project that holds the subject now. Refused until the person's
    own typed yes is recorded.
    """
    with _locked(home_dir):
        item = waiting.load(home_dir, args.id)
        if item is None or item.get('kind') != waiting.PROMOTE:
            raise NotFound('not found')
        if approvals.answer_of(home_dir, args.id) != approvals.YES:
            raise Refused(f'no yes from the person for {args.id}')
        subject, text = item['subject'], item['text']
        if facts.find(home_dir, facts.EVERYWHERE, None, subject) is not None:
            raise Refused(f'"{subject}" already holds everywhere')
        path = facts.free_path(home_dir, facts.EVERYWHERE, None, subject)
        now = _now()
        promoted = {'subject': subject, 'scope': facts.EVERYWHERE,
                    'project': None, 'kind': facts.LASTING,
                    'source': promotion.source_line(
                        promotion.holders(home_dir, subject)),
                    'session': _session(args), 'created': now,
                    'last_checked': now, 'status': facts.CURRENT}
        promoted, asked = _core_question(home_dir, path, promoted, text)
        facts.write(path, promoted, text)
        record = _write_record(home_dir, promoted['session'], writes.PROMOTED,
                               path, promoted, text, id=ids.new_id())
        question = waiting.path_for(home_dir, args.id)
        question.unlink()
        _commit(home_dir, [path, record, question,
                           approvals.path_for(home_dir, args.id)]
                + ([asked] if asked else []), f'Promote: {subject}', [path])
    return {'promoted': subject, 'path': _relative(home_dir, path)}


def _save_new(home_dir, path, header, text):
    """Saves the first value of a subject here. Caller holds the lock."""
    header, asked = _core_question(home_dir, path, header, text)
    facts.write(path, header, text)
    record = _write_record(home_dir, header['session'], writes.SAVED, path,
                           header, text, id=ids.new_id())
    _commit(home_dir, [path, record] + ([asked] if asked else []),
            'Save: ' + header['subject'], [path])
    return {'path': _relative(home_dir, path)}


def _save_held(home_dir, path, old, header, text):
    """Holds a value the person must confirm; the current value stays (0008)."""
    ident = ids.new_id()
    facts.write(path, *changes.held(old, header, text, ident))
    subject, source = header['subject'], header['source']
    old_source = old[0]['source']
    question = (f'Change "{subject}" from "{old[1]}" (from {old_source}) '
                f'to "{text}" (from {source})? '
                f'{waiting.how_to_answer(ident)}')
    asked = waiting.add(home_dir, {
        'id': ident, 'kind': waiting.HELD,
        'path': _relative(home_dir, path), 'subject': header['subject'],
        'question': question, 'created': header['created']})
    record = _write_record(home_dir, header['session'], writes.HELD, path,
                           header, text, id=ident)
    _commit(home_dir, [path, asked, record],
            'Hold for the person: ' + subject, [path])
    return {'path': _relative(home_dir, path), 'held': ident,
            'question': question}


def _save_replacing(home_dir, path, old, header, text):
    """Replaces the value of a subject; the old one goes to history."""
    ident = ids.new_id()
    new_header, new_text, history = changes.replaced(old, header, text,
                                                     _today(), ident)
    new_header, asked = _core_question(home_dir, path, new_header, new_text)
    facts.write(path, new_header, new_text, history)
    shown = old[0].get('status') in facts.SHOWN
    action = writes.REPLACED if shown else writes.SAVED
    record = _write_record(home_dir, header['session'], action, path,
                           new_header, text, id=ident, old=old[1])
    _commit(home_dir, [path, record] + ([asked] if asked else []),
            'Replace: ' + header['subject'], [path])
    answer = {'path': _relative(home_dir, path)}
    return dict(answer, replaced=old[1]) if shown else answer


def _kept_from(old, header):
    """The header of a save to an existing note: its title and aliases
    stay (it may have been found by an alias), and so do its why and links
    when the save names none."""
    kept = dict(header, subject=old.get('subject'),
                aliases=old.get('aliases') or [])
    for field in ('why', 'links', 'asked', 'link'):
        if not header.get(field) and old.get(field):
            kept[field] = old[field]
    return kept


def _save_lasting(home_dir, header, text, unsure, name=None):
    """Saves a lasting value: new, replacing, or held. Caller holds lock.

    The note is found by its front matter (layout 1); a new one goes in the
    project's folder, made when new and named name."""
    scope, key = header['scope'], header['project']
    path = facts.find(home_dir, scope, key, header['subject'])
    if path is None:
        return _save_new(home_dir, facts.free_path(
            home_dir, scope, key, header['subject'], name), header, text)
    old = facts.read_full(path)
    header = _kept_from(old[0], header)
    shown = old[0].get('status') in facts.SHOWN
    if shown and old[1] == text:
        if old[0].get('status') == facts.NEEDS_RECHECK:
            # Saving the same text again is the re-check: it is current.
            facts.write(path, dict(old[0], status=facts.CURRENT,
                                   last_checked=header['last_checked']),
                        *old[1:])
            _commit(home_dir, [path], 'Re-checked: ' + header['subject'],
                    [path])
        return {'path': _relative(home_dir, path), 'unchanged': True}
    if shown and changes.must_hold(old[0], header['source'], unsure):
        return _save_held(home_dir, path, old, header, text)
    return _save_replacing(home_dir, path, old, header, text)


def _save_one_off(home_dir, header, text, name=None):
    """Keeps a one-off value in its session's own file (0008).

    It never replaces the lasting value; search and get give it only to
    the session that made it. The caller holds the lock.
    """
    path = facts.one_off_path(home_dir, header['scope'], header['project'],
                              header['subject'], header['session'], name)
    old = facts.read_full(path) if path.exists() else None
    if old and old[0].get('subject') != header['subject']:
        raise Refused(f'another subject\'s one-off is kept in {path.name}')
    ident = ids.new_id()
    new = (changes.replaced(old, header, text, _today(), ident) if old
           else (header, text, []))
    facts.write(path, *new)
    record = _write_record(home_dir, header['session'], writes.SAVED, path,
                           header, text, id=ident)
    _commit(home_dir, [path, record], 'Save one-off: ' + header['subject'],
            [path])
    return {'path': _relative(home_dir, path), 'kept_as': facts.ONE_OFF}


def _related_links(home_dir, subjects, key):
    """Links to the facts named as related, each to the real note found by
    its title (this project's first); a subject not found gets none."""
    found = []
    for subject in subjects:
        path = _fact_path(home_dir, subject, key, shown_only=False)
        if path is not None:
            found.append(layout.link(home_dir, path))
    return list(dict.fromkeys(found))


def do_save(args, home_dir):
    """Saves one fact by the rules of decisions 0008, 0012 and 0026.

    Lasting replaces lasting (the old value kept in history); a one-off is
    kept for its session only; an unsure value, or one replacing the person's
    own word from another source, is held with a question for the person. A
    project entry whose subject enough projects now hold asks the person whether
    it holds everywhere (0043).
    """
    if not (args.source or '').strip():
        raise Refused('an entry needs --source: who said it')
    key = project.project_key(args.cwd)
    if args.scope == facts.PROJECT and key is None:
        raise Refused('--scope project needs a folder inside a git '
                      'repository with at least one commit')
    name = project.repo_name(args.cwd) if key else None
    now = _now()
    header = {'subject': layout.fact_title(args.subject),
              'scope': args.scope,
              'project': key if args.scope == facts.PROJECT else None,
              'kind': args.kind, 'source': args.source,
              'session': _session(args), 'created': now,
              'last_checked': now, 'status': facts.CURRENT,
              'asked': args.asked, 'why': args.why, 'link': args.link}
    with _locked(home_dir):
        header['links'] = _related_links(home_dir, args.related or [], key)
        if args.kind == facts.ONE_OFF:
            return _save_one_off(home_dir, header, args.text, name)
        answer = _save_lasting(home_dir, header, args.text, args.unsure,
                               name)
        if args.scope == facts.PROJECT and 'held' not in answer:
            _ask_promote(home_dir, header, args.text)
    return answer


def do_get(args, home_dir):
    """Returns the subject's shown value: this session's one-off first, then
    this project's entry, then the everywhere one; with what was hidden and
    any conflict (0008, 0026)."""
    key = project.project_key(args.cwd)
    session = _session(args)
    scopes = ([facts.PROJECT] if key else []) + [facts.EVERYWHERE]
    for scope in scopes:
        for path in (facts.one_off_path(home_dir, scope, key, args.subject,
                                        session),
                     facts.find(home_dir, scope, key, args.subject)):
            if path is None or not path.exists():
                continue
            entry = conflicts.shown_entry(path)
            if entry is None or entry['subject'] not in (
                    args.subject, layout.fact_title(args.subject)) and (
                    args.subject not in (facts.read(path)[0].get('aliases')
                                        or [])):
                continue
            entry = conflicts.settle(home_dir, entry, key)
            entry = _rechecked(home_dir, [entry], args.cwd, key, session)[0]
            answer = {'subject': args.subject, 'text': entry['text'],
                      'header': facts.read(path)[0],
                      'hidden': entry['hidden']}
            for note in ('conflict', 'recheck'):
                if entry.get(note):
                    answer[note] = entry[note]
            return answer
    raise NotFound('not found')


def _fact_file(home_dir, entry, key, session):
    """Returns the fact file a search or get result came from, or None."""
    if entry.get('kind') not in (facts.LASTING, facts.ONE_OFF):
        return None
    owner = entry.get('project') or key
    if entry['kind'] == facts.ONE_OFF:
        path = facts.one_off_path(home_dir, entry['scope'], owner,
                                  entry['subject'], session)
    else:
        path = facts.find(home_dir, entry['scope'], owner, entry['subject'])
    return path if path is not None and path.exists() else None


def _recheck_one(home_dir, entry, root, key, session):
    """Re-checks one result; returns (path, text, header change) or None."""
    path = _fact_file(home_dir, entry, key, session)
    if path is None:
        return None
    header, text = facts.read(path)
    named = recheck.paths_in(text, root)
    if not named:
        return None
    changed = recheck.changed(named, header.get('last_checked'))
    if changed:
        entry['recheck'] = recheck.note(changed)
        if header.get('status') == facts.CURRENT:
            entry['status'] = facts.NEEDS_RECHECK
            return path, text, {'status': facts.NEEDS_RECHECK}
        return None
    if str(header.get('last_checked'))[:10] != _today():
        return path, text, {'last_checked': _now()}
    return None


def _rechecked(home_dir, entries, cwd, key, session):
    """Re-checks each result against the paths it names (decision 0014).

    A result naming a path that is missing, or modified after its
    last_checked, carries the note "<path> changed since this was saved;
    trust what you see" and is marked needs re-check. When every path it
    names is unchanged, its last_checked becomes now (once a day at most,
    so searching does not commit on every message). Returns the entries.
    """
    root = project.root(cwd)
    marks = [mark for mark in (_recheck_one(home_dir, entry, root, key,
                                            session) for entry in entries)
             if mark]
    if not marks:
        return entries
    with _locked(home_dir):
        written = []
        for path, text, change in marks:
            header, now_text, older = facts.read_full(path)
            if now_text == text:
                facts.write(path, dict(header, **change), now_text, older)
                written.append(path)
        if written:
            _commit(home_dir, written, f'Re-check: {len(written)} file(s)',
                    written)
    return entries


def do_search(args, home_dir):
    """Word search over shown entries: everywhere plus this project.

    Facts come before episodes, and episodes of the last
    episodeSearchMonths only unless --all-time (0035); --episodes gives the
    person's past words only (the command an episode line cut short names). The
    agent's own search keeps every word, any one of them enough (as before
    0035). --strict is the message hook's search of the person's prompt: its
    content words only, words common in this memory left out, at most
    maxQueryWords of the rarest, an entry holding minMatchWords of them, and
    its bm25 score at least relativeScore of the best of its kind
    (record/query.py). Each result says how many older or waiting values it
    hides, and any conflict it won or lost (0008, 0026).
    """
    limit = (settings.read_setting('linesPerMessage') if args.limit is None
             else args.limit)
    if limit < 1:
        raise Refused('--limit must be 1 or more')
    # Never rebuilt here: a rebuild inside each message's search would
    # stall it (0035).
    if index.state(home_dir) != index.OK:
        raise NotFound(index.MISSING_ERROR)
    key = project.project_key(args.cwd)
    session = _session(args)
    since = (None if args.all_time
             else query.episodes_since(datetime.date.today()))
    floor = rare = None
    if args.strict:
        words = query.content_words(args.query)
        held, rows = index.holders(home_dir, words)
        words, rare, need = query.chosen(
            words, held, rows, limit * index.CANDIDATES_PER_RESULT)
        floor = settings.read_setting('relativeScore')
    else:
        words = query.plain_words(args.query)
        need = min(len(words), 1)
    found = index.search(home_dir, words, need, key, session, limit * 2,
                         since, floor, episodes_only=args.episodes,
                         rare=rare,
                         weight=settings.read_setting('subjectWeight'))
    results = conflicts.settle_all(home_dir, found, key, limit)
    results = _rechecked(home_dir, results, args.cwd, key, session)
    if args.strict and results:
        _keep_shown(home_dir, session, args.query, results)
    return {'results': results}


def _keep_shown(home_dir, session, message, results):
    """Keeps what the message search showed, for the daily sweep (piece 9);
    a record that cannot be written never stops the search."""
    try:
        shown_log.add(home_dir, _now(), session, message, results)
    except OSError:
        pass


def do_core(args, home_dir):
    """Returns the whole core, never cut, with its size, limit and warning."""
    del args  # core has no options
    text = core.read_core(home_dir)
    limit = settings.read_setting('coreLimit')
    return {'text': text, 'chars': len(text), 'limit': limit,
            'warning': core.warning(len(text), limit)}


def _health(home_dir):
    """Returns every job's heartbeat judged, the stale lines, the search
    index's state (0035) and the core size."""
    jobs = heartbeat.judge(home_dir)
    stale = [beat for beat in jobs if beat['stale']]
    broken = guard.broken(home_dir)
    searchable = index.state(home_dir, count_files=True)
    chars = len(core.read_core(home_dir))
    limit = settings.read_setting('coreLimit')
    return {'jobs': jobs, 'stale': [beat['job'] for beat in stale],
            'broken_checks': broken, 'index': searchable,
            'lines': [heartbeat.stale_line(beat) for beat in stale]
                     + [guard.line(item) for item in broken]
                     + ([] if searchable == index.OK else [index.OFF_LINE]),
            'core': {'chars': chars, 'limit': limit,
                     'percent': core.percent(chars, limit)},
            'layout': layout.layout_version(home_dir),
            'orphans': len(layout.orphans(home_dir))}


def do_health(args, home_dir):
    """Reports stale jobs, broken checks and the core size; --weekly adds
    the weekly line and, per approved check, its group's catches per week
    before (checks/before.json) and since its approval (0009 step 9).

    The weekly line is kept for the next session start. The weekly job's
    heartbeat is written by the watchdog once the line has been sent
    (decision 0011).
    """
    report = _health(home_dir)
    if not args.weekly:
        return report
    size = report['core']
    checks = measure.per_check(home_dir)
    line = '; '.join([weekly.line(home_dir, size['chars'], size['limit'],
                                  size['percent'])]
                     + [measure.line(entry) for entry in checks])
    weekly.keep(home_dir, line)
    return dict(report, line=line, checks=checks)


def do_propose_core(args, home_dir):
    """Keeps a proposed core change waiting; the core does not change.

    --replace proposes the file's whole new text (0042); else the text is
    added to the end.
    """
    name = core.file_name(args.file)
    if not (args.source or '').strip():
        raise Refused('a core change needs --source: who said it')
    if not args.text.strip():
        raise Refused('a core change needs --text')
    with _locked(home_dir):
        mode = core_change.REPLACE if args.replace else core_change.ADD
        ident, path = core_change.propose(home_dir, name, args.text,
                                          args.source, _session(args), _now(),
                                          mode)
        home.commit(home_dir, path.relative_to(home_dir),
                    f'Propose core change: {name}')
    return {'id': ident}


def _overruled_facts(home_dir, name):
    """Marks every current fact named like core file name (0026).

    Returns:
        (fact files changed, question files added).
    """
    changed, asked = [], []
    for subject, relative in index.facts_named(home_dir):
        if conflicts.core_file_for(home_dir, subject) != name:
            continue
        path = home_dir / relative
        header, text, history = facts.read_full(path)
        marked, question = _core_question(home_dir, path, header, text)
        if question:
            facts.write(path, marked, text, history)
            changed.append(path)
            asked.append(question)
    return changed, asked


def do_approve_core(args, home_dir):
    """Applies a proposal to the core after the person's yes, or refuses it.

    Decision 0007: only the person's own typed yes, recorded by the message
    hook, lets a core change through. Decision 0013: nothing is cut; at the
    limit the proposal waits and the oldest core files are proposed for moving
    out. Facts the new core file overrules are marked (0026). A rewrite
    replaces the file's whole text, and the limit counts the new text
    (0042).
    """
    with _locked(home_dir):
        proposal = core_change.load(home_dir, args.id)
        if proposal is None:
            if (waiting.load(home_dir, args.id) or {}).get(
                    'kind') == waiting.PROMOTE:
                raise Refused(f'{args.id} is a promotion: run promote '
                              f'--id {args.id}')
            raise NotFound('not found')
        if approvals.answer_of(home_dir, args.id) != approvals.YES:
            raise Refused(f'no yes from the person for {args.id}')
        name = proposal['file']
        texts = core.contents(home_dir)
        here = core.path_for(home_dir, name)
        if (core_change.is_rewrite(proposal) and 'base' in proposal
                and proposal['base'] != core.text_of(here)):
            raise Refused(f'core file {name} changed since {args.id} was '
                          f'proposed: propose the rewrite again')
        texts[name] = core_change.changed(texts.get(name, ''), proposal)
        texts = dict(sorted(texts.items(),
                            key=lambda item: f'{item[0]}.md'))
        chars = len(core.joined(texts))
        limit = settings.read_setting('coreLimit')
        if chars > limit:
            raise Refused('core full', proposed_move=core_change.to_move(
                home_dir, texts, name, limit))
        # The facts this change overrules are found in the index, which
        # is never rebuilt here (0035); nothing is written without it.
        if index.state(home_dir) != index.OK:
            raise Refused(index.MISSING_ERROR)
        target = core.write_rule(home_dir, name, texts[name],
                                 proposal.get('source'))
        proposal_file = core_change.proposal_path(home_dir, args.id)
        proposal_file.unlink()
        marked, asked = _overruled_facts(home_dir, name)
        _commit(home_dir, [target, proposal_file,
                           approvals.path_for(home_dir, args.id),
                           *marked, *asked],
                f'Core change approved by the person: {name}'
                + (' (rewritten)' if core_change.is_rewrite(proposal) else ''),
                marked)
    return {'chars': chars, 'limit': limit,
            'warning': core.warning(chars, limit)}


def _ask_move_out(home_dir, name):
    """Keeps a move-out waiting for the person's yes (0007, 0013); the core
    stays."""
    with _locked(home_dir):
        if not core.path_for(home_dir, name).exists():
            raise NotFound('not found')
        ident = ids.new_id()
        question = (f'Move core file {name} out of the core into searched '
                    f'facts? {waiting.how_to_answer(ident)}')
        asked = waiting.add(home_dir, {
            'id': ident, 'kind': waiting.MOVE_OUT, 'file': name,
            'question': question, 'created': _now()})
        _commit(home_dir, [asked],
                f'Ask the person: move {name} out of the core')
    return {'held': ident, 'question': question}


def do_move_out(args, home_dir):
    """Moves a whole core file out to an everywhere fact, after the person's
    yes.

    --file NAME only asks: it keeps a waiting item with an id and a question.
    --id ID moves the file once the person's own typed yes is recorded (0007,
    0013). The subject is the file name, the text its content, the source
    'core'. A fact of that name already there is replaced (its value kept in
    history) and no longer waits as overruled by the core. It stays
    searchable.
    """
    if args.file:
        return _ask_move_out(home_dir, core.file_name(args.file))
    with _locked(home_dir):
        item = waiting.load(home_dir, args.id)
        if item is None or item.get('kind') != waiting.MOVE_OUT:
            raise NotFound('not found')
        if approvals.answer_of(home_dir, args.id) != approvals.YES:
            raise Refused(f'no yes from the person for {args.id}')
        name = item['file']
        source = core.path_for(home_dir, name)
        if not source.exists():
            raise NotFound('not found')
        asked = waiting.path_for(home_dir, args.id)
        asked.unlink()
        settled = [asked, approvals.path_for(home_dir, args.id)]
        now = _now()
        header = {'subject': name, 'scope': facts.EVERYWHERE, 'project': None,
                  'kind': facts.LASTING, 'source': 'core',
                  'session': _session(args), 'created': now,
                  'last_checked': now, 'status': facts.CURRENT}
        text = core.text_of(source).strip()
        path = facts.find(home_dir, facts.EVERYWHERE, None, name)
        if path is None:
            path = facts.free_path(home_dir, facts.EVERYWHERE, None, name)
            facts.write(path, header, text)
        else:
            new = changes.replaced(facts.read_full(path), header, text,
                                   _today(), None)
            facts.write(path, dict(new[0], status=facts.CURRENT), *new[1:])
            for item in waiting.for_fact(home_dir, _relative(home_dir, path)):
                if item['kind'] == waiting.CONFLICT:
                    settled.append(waiting.path_for(home_dir, item['id']))
                    settled[-1].unlink()
        source.unlink()
        _commit(home_dir, [path, source, *settled],
                f'Move out of the core, the person said yes: {name}', [path])
    return {'moved': name, 'subject': name}


def do_obsidian_list(args, home_dir):
    """Adds the memory home to Obsidian's vault list when Obsidian is
    closed (home.add_to_obsidian); else says the one manual step, and the
    next session start tries again."""
    del args
    done, why = home.add_to_obsidian(home_dir)
    told = home_dir / home.MANUAL_STEP_SHOWN
    line = None
    if not done and not told.exists():
        line = home.MANUAL_STEP.format(home=home_dir)
        told.parent.mkdir(parents=True, exist_ok=True)
        told.write_text(json.dumps({'at': _now()}) + '\n', encoding='utf-8')
    return {'listed': done, 'why': why, 'line': line}


def do_migrate(args, home_dir):
    """Moves today's memory home onto layout 1 (migrate.py), in one commit
    under the write lock; --dry-run prints every move and writes nothing.
    A project key with no name stops it before anything is written."""
    kind, _ = home.kind_of(home_dir)
    if kind != home.LEGACY:
        raise Refused(f'{home_dir} is not a memory home on the layout before '
                      'layout 1: nothing to move')
    planned = migrate.plan(home_dir)
    kinds = {}
    for _, _, what, _ in planned['moves']:
        kinds[what] = kinds.get(what, 0) + 1
    summary = {'projects': planned['projects'], 'moves': kinds,
               'machine': planned['machine'],
               'untracked': planned['untracked'],
               'number_labels': planned['number_labels'],
               'map_deleted': planned['map_deleted'],
               'no_name': planned['no_name'], 'kept': planned['kept'],
               'undo': planned['undo']}
    if args.dry_run:
        return dict(summary, dry_run=True, gitignore=planned['ignore'],
                    every_move=[m[:2] for m in planned['moves']])
    ran = _migrate(home_dir)
    if ran is not None:
        summary = dict(summary, kept=[new for _, new in ran['kept']],
                       moves={k: sum(1 for m in ran['moves'] if m[2] == k)
                              for k in kinds})
    return summary


def _migrate(home_dir):
    """Moves a home on the old layout onto layout 1 (migrate.py), whole or
    not at all; returns the plan that ran, or None when another door had
    already moved it.

    Holds the write lock and an older release's lock for the whole move.
    The move is made and committed on a copy beside the home and swapped in
    only when whole; the home as it was stays beside it as
    <home>.before-layout-1, so a failure leaves the home untouched.
    A project key with no name stops it before anything is written.
    """
    with _locked(home_dir), lock.held(home_dir, lock.OLD_LOCK_NAME):
        if home.kind_of(home_dir)[0] != home.LEGACY:
            return None
        planned = migrate.plan(home_dir)
        if planned['no_name']:
            raise Refused('a project key has no name in map/.names.json: '
                          'find its repository first; nothing was moved',
                          no_name=planned['no_name'])
        staging = home_dir.with_name(home_dir.name + migrate.STAGING)
        backup = home_dir.with_name(home_dir.name + migrate.BACKUP)
        if backup.exists():
            raise Refused(f'{backup} exists from an earlier move: move it '
                          'away first; nothing was moved')
        if staging.exists():
            shutil.rmtree(staging)  # a move stopped before its swap
        shutil.copytree(home_dir, staging, symlinks=True)
        try:
            planned = migrate.plan(staging)
            if planned['no_name']:
                raise Refused('a project key has no name: nothing was moved',
                              no_name=planned['no_name'])
            migrate.run(staging, planned)
            index.rebuild(staging)
            memory_map.write(staging)
            gitcmd.run_git(staging, 'add', '-A')
            gitcmd.run_git(staging, 'commit', '-q', '-m',
                           f"Memory layout 1: {len(planned['moves'])} notes "
                           'moved (facts, rules, chats), machine files to '
                           '.system/')
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        os.rename(home_dir, backup)
        os.rename(staging, home_dir)
        _mark_set_up(home_dir)
        return planned


def do_reindex(args, home_dir):
    """Rebuilds the index from the files alone and swaps it in (0035).

    A file that cannot be read fails the whole rebuild, which is reported;
    the previous index stays as it was.
    """
    del args  # reindex has no options
    with _locked(home_dir):
        try:
            return {'entries': index.rebuild(home_dir)}
        except OSError as unread:
            raise Refused(f'reindex failed, the previous index is kept: '
                          f'{unread}') from unread


def _listed(write):
    """Returns one write as list gives it; a skill also gets its line.

    A skill's line names its source and its task or the person's quote (0031):
    skill "<name>" (from <source>; after: <task> | the person said: "<quote>").
    """
    listed = {field: write.get(field)
              for field in ('id', 'action', 'subject', 'text')}
    if write['action'] == writes.SKILL:
        quote, task = write.get('quote'), write.get('task')
        name, source = write['subject'], write.get('source')
        basis = f'the person said: "{quote}"' if quote else f'after: {task}'
        listed['line'] = f'skill "{name}" (from {source}; {basis})'
    return listed


def do_list(args, home_dir):
    """Lists a session's writes, with ids to undo, and what waits for the
    person.

    --previous lists the session of this project's latest episode (the
    session before this one) instead of --session.
    """
    session = args.session
    if args.previous:
        last = episodes.latest(home_dir, project.project_key(args.cwd),
                               os.environ.get(SESSION_ENV))
        session = last.get('session') if last else None
    if not session:
        if not args.previous:
            raise Refused('list needs --session or --previous')
        found = []
    else:
        found = [w for w in writes.for_session(home_dir, session)
                 if w['action'] != writes.HELD
                 or waiting.load(home_dir, w['id']) is not None]
    return {'session': session,
            'writes': [_listed(w) for w in found],
            'waiting': waiting.unanswered(home_dir)}


def _undone(home_dir, record, old):
    """Returns (the fact as it is after undo, files to delete) for a write.

    Raises:
        Refused: the fact changed after this write.
    """
    action = record['action']
    if action == writes.SKILL:
        if (old[1] != record['text']
                or old[0].get('status') not in skills.CURRENT):
            raise Refused('skill "' + record['subject'] + '" changed after '
                          'this write; undo the later write first')
        return skills.undone(old, record['id'], _today()), []
    if action == writes.FORGOTTEN:
        if old[1] != record['text'] or old[0].get('status') != facts.RETIRED:
            raise Refused('"' + record['subject'] + '" changed after it was '
                          'forgotten')
        return changes.retire(old, record.get('status') or facts.CURRENT), []
    if action == writes.HELD:
        asked = waiting.path_for(home_dir, record['id'])
        if not asked.exists():
            raise Refused('The person has already answered ' + record['id'])
        return (changes.drop_held(old, record['id'], changes.WITHDRAWN,
                                  _today()), [asked])
    if old[1] != record['text'] or old[0].get('status') not in facts.SHOWN:
        raise Refused('"' + record['subject'] + '" changed after this '
                      'write; undo the later write first')
    if action == writes.REPLACED:
        return changes.undo_replace(old, record['id'], _today()), []
    questions = waiting.for_fact(home_dir, record['path'])
    return changes.retire(old), [waiting.path_for(home_dir, q['id'])
                                 for q in questions]


def do_undo(args, home_dir):
    """Takes back one write from a session's list (0007).

    A saved or promoted fact is retired (kept, hidden from search); a
    replace is reversed (the old value is current again); a held value is
    withdrawn; a forgotten fact is shown again; a skill is retired, or its
    earlier text is current again (0031). Undo needs no yes: it only takes
    back an agent's write.
    """
    with _locked(home_dir):
        record, record_path = writes.load(home_dir, args.id)
        if record is None:
            raise NotFound('not found')
        if record.get('undone'):
            raise Refused(f'{args.id} is already undone')
        path = home_dir / record['path']
        new, gone = _undone(home_dir, record, facts.read_full(path))
        is_skill = record['action'] == writes.SKILL
        if is_skill:
            skills.write(path, *new)
        else:
            facts.write(path, *new)
        for question in gone:
            question.unlink()
        writes.save(record_path, dict(record, undone=_now()))
        _commit(home_dir, [path, record_path, *gone],
                'Undo ' + record['action'] + ': ' + record['subject'],
                [] if is_skill else [path])
    return {'undone': args.id}


def _answered(home_dir, item, answer, session):
    """Returns (the fact after the person's answer, write record path or
    None)."""
    path = home_dir / item['path']
    old = facts.read_full(path)
    yes = answer == approvals.YES
    if item['kind'] == waiting.CONFLICT:
        status = facts.CURRENT if yes else facts.RETIRED
        return changes.retire(old, status), None
    if not yes:
        return changes.drop_held(old, item['id'], changes.REFUSED,
                                 _today()), None
    ident = ids.new_id()
    new = changes.apply_held(old, item['id'], _today(), ident, _now())
    record = _write_record(home_dir, session, writes.REPLACED, path, new[0],
                           new[1], id=ident, old=old[1])
    return new, record


def _retire_skill_answered(home_dir, item, answer):
    """Applies the person's answer to a skill proposed for retirement (0031):
    yes retires it, no keeps it. The caller holds the lock."""
    path = home_dir / item['path']
    header, text, history = skills.read_full(path)
    status = skills.RETIRED if answer == approvals.YES else skills.KEPT
    skills.write(path, dict(header, status=status), text, history)
    asked = waiting.path_for(home_dir, item['id'])
    asked.unlink()
    _commit(home_dir, [path, asked, approvals.path_for(home_dir, item['id'])],
            f'The person said {answer}: retire skill ' + item['subject'])
    return {'confirmed': item['id'], 'answer': answer}


def do_confirm(args, home_dir):
    """Applies the person's answer to a waiting fact question (0008, 0026).

    A held value: yes replaces the current value with it, no keeps it in
    history as refused. A fact the core overrules: yes keeps it current, no
    retires it. A skill proposed for retirement after its trial: yes
    retires it, no keeps it (0031). Refused until the person has answered in
    their own typed message.
    """
    with _locked(home_dir):
        item = waiting.load(home_dir, args.id)
        if item is None:
            raise NotFound('not found')
        if item.get('kind') == waiting.MOVE_OUT:
            raise Refused(f'{args.id} is a move out of the core: run '
                          f'move-out --id {args.id}')
        if item.get('kind') == waiting.ERASE:
            raise Refused(f'{args.id} is an erase: run erase --id {args.id}')
        if item.get('kind') == waiting.PROMOTE:
            raise Refused(f'{args.id} is a promotion: run promote --id '
                          f'{args.id}')
        answer = approvals.answer_of(home_dir, args.id)
        if answer is None:
            raise Refused(f'no answer from the person for {args.id}')
        if item.get('kind') == waiting.RETIRE_SKILL:
            return _retire_skill_answered(home_dir, item, answer)
        new, record = _answered(home_dir, item, answer, _session(args))
        path = home_dir / item['path']
        facts.write(path, *new)
        asked = waiting.path_for(home_dir, args.id)
        asked.unlink()
        changed = [path, asked, approvals.path_for(home_dir, args.id)]
        _commit(home_dir, changed + ([record] if record else []),
                f'The person said {answer}: ' + item['subject'], [path])
    return {'confirmed': args.id, 'answer': answer}


def _fact_path(home_dir, subject, key, shown_only=True):
    """Returns the lasting file of subject get would give, or None.

    This project's entry first, then the everywhere one; with shown_only
    False a retired (forgotten) entry counts too.
    """
    scopes = ([facts.PROJECT] if key else []) + [facts.EVERYWHERE]
    for scope in scopes:
        path = facts.find(home_dir, scope, key, subject)
        if path is None:
            continue
        if not shown_only or conflicts.shown_entry(path) is not None:
            return path
    return None


def do_change(args, home_dir):
    """Changes a fact by the replacing rules of 0008, then checks it (0015).

    The output shows the old and the new value. After the write the door
    asks get for the subject: a value other than the new one is reported
    as a failure, never as done. A value held for the person (0008) is reported
    as held, with its question.
    """
    if not (args.source or '').strip():
        raise Refused('a change needs --source: who said it')
    key = project.project_key(args.cwd)
    with _locked(home_dir):
        path = _fact_path(home_dir, args.subject, key)
        if path is None:
            raise NotFound('not found')
        old_header, old_text = facts.read(path)
        now = _now()
        header = {'subject': args.subject, 'scope': old_header['scope'],
                  'project': old_header['project'], 'kind': facts.LASTING,
                  'source': args.source, 'session': _session(args),
                  'created': now, 'last_checked': now,
                  'status': facts.CURRENT}
        answer = _save_lasting(home_dir, header, args.text, False)
    if 'held' in answer:
        return dict(answer, old=old_text)
    try:
        given = do_get(args, home_dir)['text']
    except NotFound:
        given = None
    if given != args.text:
        raise Refused(f'change did not take: get gives {given!r}')
    return {'old': old_text, 'new': args.text}


def do_forget(args, home_dir):
    """Retires a fact: kept in its file, hidden from search and get (0015).

    It is one of the session's writes, so undo shows it again. Afterwards
    the door searches for the old text: a fact still giving it is reported
    as a failure.
    """
    key = project.project_key(args.cwd)
    session = _session(args)
    with _locked(home_dir):
        path = _fact_path(home_dir, args.subject, key)
        if path is None:
            raise NotFound('not found')
        old = facts.read_full(path)
        ident = ids.new_id()
        facts.write(path, *changes.retire(old))
        record = _write_record(home_dir, session, writes.FORGOTTEN, path,
                               old[0], old[1], id=ident,
                               status=old[0].get('status'))
        _commit(home_dir, [path, record], 'Forget: ' + args.subject, [path])
    shown = (_still_shown(home_dir, old[1], key, session)
             if index.state(home_dir) == index.OK else [])
    still = [r for r in shown
             if r.get('kind') != episodes.KIND and old[1] in r['text']]
    if still:
        where = ', '.join('"' + r['subject'] + '" (' + r['scope'] + ')'
                          for r in still)
        raise Refused(f'forget did not take: still found in {where}')
    return {'forgotten': args.subject, 'id': ident}


def _still_shown(home_dir, text, key, session):
    """Returns the shown entries matching a forgotten fact's old text.

    The query is the message search's word choice (query.rarest): at most
    maxQueryWords of the text's content words, the rarest first, so a long
    fact is checked fast (0035); plain words when it has no content word.
    """
    words = query.content_words(text) or query.plain_words(text)
    picked = query.rarest(words, index.holders(home_dir, words)[0])
    return index.search(home_dir, picked, query.needed(words), key, session,
                        50)


def _ask_erase(args, home_dir):
    """Keeps an erase waiting for the person's typed "erase <id>"; nothing
    goes."""
    key = project.project_key(args.cwd)
    with _locked(home_dir):
        path = _fact_path(home_dir, args.subject, key, shown_only=False)
        if path is None:
            raise NotFound('not found')
        _, text, older = facts.read_full(path)
        erase.pieces([text] + [e['value'] for e in older if 'value' in e])
        ident = ids.new_id()
        question = (f'Erase "{args.subject}" completely: its text and every '
                    'older value, every episode line holding it, the search '
                    'index and the whole git history? This cannot be undone.'
                    '\n' + waiting.how_to_erase(ident))
        asked = waiting.add(home_dir, {
            'id': ident, 'kind': waiting.ERASE,
            'path': _relative(home_dir, path), 'subject': args.subject,
            'question': question, 'created': _now()})
        _commit(home_dir, [asked], 'Ask the person to erase: ' + args.subject)
    return {'held': ident, 'question': question}


def _other_texts(home_dir, path):
    """Returns the texts of every current memory but the fact at path."""
    texts = list(core.contents(home_dir).values())
    texts += [text for _, text in skills.current(home_dir)]
    for each in facts.all_files(home_dir):
        if each != path:
            header, text = facts.read(each)
            if header.get('status') in facts.SHOWN:
                texts.append(text)
    return texts


def _saving_episodes(home_dir, session):
    """Returns the episode files of session, relative to the home."""
    return {_relative(home_dir, each) for each in episodes.all_files(home_dir)
            if episodes.read(each)[0].get('session') == session}


def _scrub_files(home_dir, path, found, saving):
    """Removes the fact and scrubs every file of the home; returns them all.

    The fact file, its write records, its questions and their answers are
    deleted; an episode line holding a value becomes '[erased]'; in any
    other file the value itself does. In the saving session's episodes
    (saving: (its session, their paths)) the person's message lines also lose
    the distinctive tokens, and so do that session's kept prompts (not in git).
    """
    relative = _relative(home_dir, path)
    gone = [path, *writes.for_path(home_dir, relative)]
    for item in waiting.for_fact(home_dir, relative):
        gone += [waiting.path_for(home_dir, item['id']),
                 approvals.path_for(home_dir, item['id'])]
    for each in gone:
        each.unlink(missing_ok=True)
    exact, toks = found
    session, saved_in = saving
    prompts.rewrite(home_dir, session,
                    lambda said: erase.scrub_prompt(said, exact, toks))
    shown_log.rewrite(home_dir,
                      lambda said: erase.scrub_prompt(said, exact, toks))
    changed = []
    for each in erase.files(home_dir):
        data = each.read_bytes()
        if _relative(home_dir, each) in saved_in:
            content = data.decode('utf-8')
            new = erase.saving_episode(content, exact, toks, True)
            if new != content:
                episodes.write_whole(each, new)
                changed.append(each)
            continue
        if episodes.is_chat(each):
            # A chat's title (its front matter) is made from the person's first
            # words, so the tokens go from every chat's front matter too.
            content = data.decode('utf-8')
            new = erase.scrub_front(erase.erase_lines(content, exact), toks)
            if new != content:
                episodes.write_whole(each, new)
                changed.append(each)
            continue
        if not erase.holds(data, exact):
            continue
        else:
            each.write_bytes(erase.scrub(data, exact))
        changed.append(each)
    for old, new in _renames(home_dir, exact + toks):
        new.parent.mkdir(parents=True, exist_ok=True)
        replace_with_retry(old, new)
        gone.append(old)
        changed = [new if p == old else p for p in changed] + [new]
    return gone + changed


def _renames(home_dir, found):
    """(old, new) for every file whose path holds an erased piece (a chat's
    title is made from the person's first words), renamed as the history rewrite
    renames it, so the files and the rewritten commits stay in step.

    Raises:
        Refused: a new path is taken; checked before anything changes.
    """
    pairs = []
    for each in erase.files(home_dir):
        relative = _relative(home_dir, each)
        new = erase.scrub_name(relative, found)
        if new != relative:
            pairs.append((each, home_dir / new))
    taken = [str(new) for _, new in pairs if new.exists()]
    if taken:
        raise Refused('erase would rename a file onto another: '
                      + ', '.join(taken))
    return pairs


def _scrubbed_version(data, at, exact, toks):
    """One file version or commit message in the history rewrite: the
    values go everywhere; the tokens too from commit messages, hubs and
    Home.md (they list chat titles) and a chat's front matter (its title
    is made from the person's first words)."""
    if not at or any(map(_is_index_note, at)):
        return erase.scrub(data, exact + toks)
    data = erase.scrub(data, exact)
    if any(f'/{layout.CHATS}/' in f'/{p}' for p in at):
        data = erase.scrub_front(data.decode('utf-8', 'replace'),
                                 toks).encode('utf-8')
    return data


def _is_index_note(relative):
    """Tells whether a path is Home.md or a hub (named like its folder),
    which list chat titles in their links."""
    path = Path(relative)
    return relative == layout.HOME_NOTE or path.stem == path.parent.name


def _erase_left(home_dir, exact, toks, saving):
    """Returns where any piece is still found: files, the index, git.

    Only contents are read: file contents, index rows, blob contents and
    commit messages, never file names or diff headers. The exact values are
    looked for everywhere; the tokens in the person's message lines of the
    saving session's episodes (now and every version git keeps) and its prompts.
    """
    session, saved_in = saving
    where = erase.left_in_files(home_dir, exact)
    for each in sorted(saved_in):
        versions = [*([(home_dir / each).read_bytes()]
                      if (home_dir / each).exists() else []),
                    *git_history.versions(home_dir, each)]
        if any(erase.tokens_in_messages(v.decode('utf-8', 'replace'), toks)
               for v in versions):
            where.append(each)
    if any(t in said for said in prompts.texts(home_dir, session)
           for t in toks):
        where.append(_relative(home_dir, prompts.path_for(home_dir,
                                                          session)))
    where += [_relative(home_dir, each)
              for each in shown_log.all_files(home_dir)
              if erase.holds(each.read_bytes(), exact)]
    if any(index.holding(home_dir, piece) for piece in exact):
        where.append('the index')
    if any(erase.holds(data, exact)
           for data in git_history.contents(home_dir)):
        where.append('the git history')
    return where


def _erase_reindex(home_dir):
    """Rebuilds the index after an erase; when that fails, drops the old
    index too, so the erased text is never left searchable (0015, 0035).

    The caller holds the write lock.
    """
    try:
        index.rebuild(home_dir)
    except Exception:
        index.drop(home_dir)
        raise


def do_erase(args, home_dir):
    """Erases a fact completely, only on the person's typed "erase <id>" (0015).

    --subject only asks: it keeps a waiting erase with its id. --id, once
    the person has typed "erase <id>", removes the text and every older value
    from the files, the episodes, the index and the home's whole git history,
    then checks that no file, index row or git object still holds it.
    A remote the home pushes to (its backup, 0044) keeps its own history:
    the answer says so, since the erased text stays in commits pushed
    before; with no remote there is no backup to name.
    """
    if args.subject is not None:
        return _ask_erase(args, home_dir)
    with _locked(home_dir):
        item = waiting.load(home_dir, args.id)
        if item is None or item.get('kind') != waiting.ERASE:
            raise NotFound('not found')
        if approvals.answer_of(home_dir, args.id) != approvals.ERASE:
            raise Refused(f'no "erase {args.id}" typed by the person')
        path = home_dir / item['path']
        header, text, older = facts.read_full(path)
        values = [text] + [e['value'] for e in older if 'value' in e]
        exact = erase.pieces(values)
        toks = erase.tokens(values, _other_texts(home_dir, path))
        saving = (header.get('session') or 'unknown',
                  _saving_episodes(home_dir, header.get('session')))
        _renames(home_dir, exact + toks)  # refuses before any change
        changed = _scrub_files(home_dir, path, (exact, toks), saving)
        # A chat renamed above is the saving chat too, under its new name.
        saving = (saving[0], saving[1] | _saving_episodes(home_dir,
                                                          saving[0]))
        changed += memory_map.write(home_dir, scan=True)
        ignored = set(gitcmd.run_git(home_dir, 'ls-files', '--others',
                                     '--ignored', '--exclude-standard')
                      .splitlines())
        home.commit_all(home_dir, [
            p.relative_to(home_dir) for p in changed
            if _relative(home_dir, p) not in ignored],
                        'Erase: ' + item['subject'])
        _erase_reindex(home_dir)
        # The files must be clean before the history is rewritten: a
        # rewrite cannot be undone.
        early = [p for p in erase.left_in_files(home_dir, exact)
                 if not p.startswith('.git/')]
        early += [_relative(home_dir, p) for p, _ in
                  _renames(home_dir, exact + toks)]
        if early:
            raise Refused('erase incomplete, history not rewritten: found '
                          'in ' + ', '.join(early))
        git_history.rewrite(home_dir, lambda data, at: (
            erase.saving_episode(data.decode('utf-8'), exact, toks,
                                 False).encode('utf-8')
            if at & saving[1] else _scrubbed_version(data, at, exact, toks)),
            lambda relative: erase.scrub_name(relative, exact + toks))
        _erase_reindex(home_dir)
        left = _erase_left(home_dir, exact, toks, saving)
    if left:
        raise Refused('erase incomplete: found in ' + ', '.join(left))
    return {'erased': args.id, 'subject': item['subject'],
            'backup': _backup_note(home_dir)}


def _backup_note(home_dir):
    """What erase says about the backup: 'none' with no remote, else that
    each remote keeps the history it was pushed."""
    remotes = gitcmd.run_git(home_dir, 'remote').split()
    if not remotes:
        return 'none'
    return (f"the remote {', '.join(remotes)} keeps its own history: the "
            'erased text stays in the commits pushed there before; erased '
            'here only until that history is rewritten or deleted there')


def do_confirm_core(args, home_dir):
    """Marks a core file still true, after the person's "yes still-true <name>".

    Decision 0014: a core file not confirmed for stillTrueMonths is asked
    about monthly; the person's typed yes, recorded by the message hook, lets
    this keep the confirmation (committed); the answer is then used up.
    """
    name = core.file_name(args.file)
    with _locked(home_dir):
        if not core.path_for(home_dir, name).exists():
            raise NotFound('not found')
        if not approvals.still_true_of(home_dir, name):
            raise Refused(f'no "yes still-true {name}" from the person')
        kept = still_true.confirm(home_dir, name, _now())
        said = approvals.still_true_path(home_dir, name)
        said.unlink()
        _commit(home_dir, [kept, said],
                f'The person said still true: core file {name}')
    return {'confirmed': name}


def _check_quote(home_dir, session, quote):
    """Refuses a --from-person quote that is short or not the person's typed
    words.

    The message hook keeps the person's prompts of this session
    (record/prompts); the quote must be part of one of them.
    """
    if len(' '.join(quote.split())) < QUOTE_CHARS:
        raise Refused(f'--from-person needs the person\'s own words, at least '
                      f'{QUOTE_CHARS} characters of what they typed')
    if not prompts.holds(home_dir, session, quote):
        raise Refused('The person did not type these words in this session: '
                      f'"{quote}"')


def do_save_skill(args, home_dir):
    """Saves a skill an agent or the person wrote, on trial (decision 0031).

    Written only after a task that succeeded (--after-task) or from the person's
    words (--from-person "<quote>": at least QUOTE_CHARS characters found in
    one of the person's typed prompts of this session, kept in the skill's
    header), never before a task. It is one of the session's writes, so the
    person sees it, with its source and its task or the person's quote, and undo
    takes it back.
    """
    if not (args.source or '').strip():
        raise Refused('a skill needs --source: who wrote it')
    if not (args.after_task or '').strip() and args.from_person is None:
        raise Refused('a skill is saved only after a task that succeeded '
                      '(--after-task "<the task>") or from the person\'s '
                      'words (--from-person "<what the person typed>"), '
                      'never before a task')
    if not args.text.strip():
        raise Refused('a skill needs --text')
    if args.from_person is not None:
        _check_quote(home_dir, _session(args), args.from_person)
    path = skills.path_for(home_dir, args.name)
    now, today = _now(), datetime.date.today()
    trial_until = (today + datetime.timedelta(
        days=settings.read_setting('skillTrialDays'))).isoformat()
    header = {'name': args.name, 'source': args.source,
              'task': args.after_task, 'from_person': args.from_person,
              'session': _session(args), 'created': now,
              'status': skills.TRIAL, 'trial_until': trial_until}
    with _locked(home_dir):
        ident = ids.new_id()
        new = (header, args.text, [])
        if path.exists():
            old = skills.read_full(path)
            if old[0].get('status') in skills.CURRENT and old[1] == args.text:
                return {'path': _relative(home_dir, path), 'unchanged': True}
            new = skills.replaced(old, header, args.text, today.isoformat(),
                                  ident)
        skills.write(path, *new)
        record = _write_record(home_dir, header['session'], writes.SKILL,
                               path, {'subject': args.name}, args.text,
                               id=ident, source=args.source,
                               task=args.after_task, quote=args.from_person)
        _commit(home_dir, [path, record], 'Save skill: ' + args.name)
    return {'path': _relative(home_dir, path), 'id': ident,
            'trial_until': trial_until}


def do_get_skill(args, home_dir):
    """Returns one current skill in full, with its header."""
    path = skills.path_for(home_dir, args.name)
    if not path.exists():
        raise NotFound('not found')
    header, text, _ = skills.read_full(path)
    if header.get('status') not in skills.CURRENT:
        raise NotFound('not found')
    return {'name': args.name, 'text': text, 'header': header}


def _began(messages, now):
    """Returns when the session began: its first message's time, else now."""
    stamp = messages[0].get('at') if messages else None
    try:
        when = datetime.datetime.fromisoformat(str(stamp).replace('Z',
                                                                  '+00:00'))
    except ValueError:
        return now
    return when.astimezone().isoformat(timespec='seconds')


def _persons_words(typed):
    """Returns the typed messages that are the person's own words, by the
    catcher's one rule (0023, 0035): none of a worker session's, and none
    starting with a notPersonPrefixes prefix."""
    if catcher.is_worker_session([message['text'] for message in typed]):
        return []
    return [message for message in typed if catcher.is_persons(message['text'])]


def _mend_index(home_dir):
    """Rebuilds the index when it is missing or broken (0035), only while
    the store holds at most rebuildInHookFiles files; a larger store is
    left to the watchdog and reindex, so session end never stalls on it
    (health says the index is off meanwhile).

    Session end is one of the places a rebuild happens (with reindex, the
    watchdog, erase and a new home's empty index). The caller holds the
    write lock.
    """
    if index.state(home_dir, count_files=True) == index.OK:
        return
    stored = len(facts.all_files(home_dir)) + len(
        episodes.all_files(home_dir))
    if stored <= settings.read_setting('rebuildInHookFiles'):
        index.rebuild(home_dir)


def do_end_session(args, home_dir):
    """Writes the session's episode (_write_episode) and ends the session:
    its kept prompts are deleted, only once the episode is written (0023).
    When the write fails they stay, so a later end-session or save-episode
    writes the episode from them."""
    written = _write_episode(args, home_dir)
    # The person's prompts kept for --from-person end with the session (0031),
    # but only once an episode holding their words is on disk, or when the kept
    # prompts hold none of their words either (0023).
    session = _session(args)
    if written['messages'] or not _persons_words(_kept_messages(home_dir,
                                                            session)):
        prompts.drop(home_dir, session)
    return written


def do_save_episode(args, home_dir):
    """Writes the session's episode so far, before a compaction (0016),
    without ending the session: its kept prompts stay. A later save or the
    session's end rewrites the same episode file."""
    return _write_episode(args, home_dir)


def _write_episode(args, home_dir):
    """Writes the session's episode: the person's own typed words raw and in
    order (0023: no machine or worker messages), the session's memory writes,
    and say-it-once's handoff for the session when there is one, as the
    agent's words (0016); commits it and indexes it (0007), rebuilding a
    missing or broken index when the store is small enough (0035).

    When the transcript is missing or gives none of the person's words, their
    words come from the prompts the message hook kept for the session (0023: the
    memory's own copy, also left by a failed end-session)."""
    session = _session(args)
    source = Path(args.transcript).expanduser() if args.transcript else None
    typed = (transcript.typed_messages(source)
             if source and source.is_file() else [])
    messages = _persons_words(typed)
    if not messages:
        typed = _kept_messages(home_dir, session)
        messages = _persons_words(typed)
    found = writes.for_session(home_dir, session)
    handoff = handoffs.read(session)
    if not messages and not found and not handoff:
        with _locked(home_dir):
            _mend_index(home_dir)
        return {'path': None, 'messages': 0}
    now = _now()
    began = _began(typed, now)
    key = project.project_key(args.cwd)
    title = ((transcript.chat_title(source) if source and source.is_file()
              else None) or transcript.first_words(
                  messages[0]['text'] if messages else session))
    with _locked(home_dir):
        path = episodes.path_for(home_dir, session, began[:10], key, title,
                                 project.repo_name(args.cwd) if key else None)
        header = _chat_header(home_dir, path, key, began[:10], title)
        header.update(session=session, began=header.get('began') or began,
                      ended=now)
        episodes.remove_temporary(home_dir)
        episodes.write_whole(path, episodes.render(header, messages, found,
                                                   handoff, home_dir))
        # The commit names the session, never the chat's title (made from
        # The person's first words, which an erase may have to remove).
        _commit(home_dir, [path], f'Episode: {session}', [path])
        _mend_index(home_dir)
    return {'path': _relative(home_dir, path), 'messages': len(messages)}


def do_summary(args, home_dir):
    """Writes a chat's three-line summary under '## Summary' with
    summary_by: model (the nightly sweep's chat summaries) and commits it;
    the messages below stay word for word."""
    text = args.text.strip()
    lines = text.split('\n')
    if not text or any(line.lstrip().startswith('#') for line in lines):
        raise Refused('a summary is plain lines, with no heading')
    with _locked(home_dir):
        path = episodes.find(home_dir, args.session)
        if path is None:
            raise NotFound(f'no chat of session {args.session}')
        content = path.read_text(encoding='utf-8')
        episodes.write_whole(path, episodes.with_summary(content, text))
        # The commit names the session, never the chat's title (0023).
        _commit(home_dir, [path], f'Chat summary: {args.session}')
    return {'path': _relative(home_dir, path)}


def _chat_header(home_dir, path, key, day, title):
    """The front matter of a chat note: an existing note keeps its title,
    began and summary; its hub is its project's (Everywhere with none)."""
    old = {}
    if path.exists():
        content = path.read_text(encoding='utf-8')
        old, _ = layout.split_front(content)
        old['summary'] = episodes.summary_of(content)
    folder = (layout.project_folder(home_dir, key) if key else None)
    folder = folder or layout.everywhere_folder(home_dir)
    return {'type': layout.CHAT,
            'title': old.get('title') or layout.chat_title(day, title),
            'summary_by': old.get('summary_by') if old.get('summary') else None,
            'summary': old.get('summary'), 'began': old.get('began'),
            'hub': layout.hub_link(home_dir, folder)}


def _kept_messages(home_dir, session):
    """Returns the prompts the message hook kept for session, in the
    transcript's form: {"text", "at"} each, in order."""
    return [{'text': kept['prompt'], 'at': kept.get('at')}
            for kept in prompts.entries(home_dir, session)]


def _moment(text, what):
    """Returns an ISO time as an aware datetime; refuses one that is not."""
    try:
        return catches.when(text)
    except ValueError as bad:
        raise Refused(f'{what} is not an ISO time: {text}') from bad


def do_catch(args, home_dir):
    """Keeps one correction the person gave, with its group (0009 step 1, 0030).

    Appended to corrections/<YYYY-MM>.jsonl and committed. The same session
    and text are caught once: a second call returns the first catch.
    """
    if not args.text.strip():
        raise Refused('a catch needs --text: the person\'s words')
    at = (_moment(args.at, '--at').isoformat(timespec='seconds')
          if args.at else _now())
    session = _session(args)
    with _locked(home_dir):
        caught = catches.read_all(home_dir)
        for item in caught:
            if item.get('session') == session and item['text'] == args.text:
                return {'id': item['id'], 'group': item['group'],
                        'already': True}
        grouper = catcher.Grouper()
        for item in caught:
            if item['id'] == item['group']:
                grouper.seed(item['group'], item['text'])
        ident = ids.new_id()
        item = {'id': ident, 'at': at, 'session': session,
                'project': project.project_key(args.cwd), 'text': args.text,
                'about': args.about or '',
                'group': grouper.place(ident, args.text)}
        path = catches.path_for(home_dir, at)
        catches.append(path, item)
        _commit(home_dir, [path], f'Catch correction: {ident}')
    return {'id': ident, 'group': item['group'],
            'path': _relative(home_dir, path)}


def do_corrections(args, home_dir):
    """Lists the groups of caught corrections; --repeated only those seen
    in checkAfterSessions different sessions (0009 step 2). A repeated
    group with no check yet (none, or only retired ones) is marked
    needs_check."""
    needed = settings.read_setting('checkAfterSessions')
    least = needed if args.repeated else 1
    handled = {meta.get('group') for meta in store.all_meta(home_dir)
               if meta.get('stage') != store.RETIRED}
    return {'groups': [
        dict(group, needs_check=(len(group['sessions']) >= needed
                                 and group['group'] not in handled))
        for group in catches.groups(catches.read_all(home_dir), least)]}


def do_catch_sample(args, home_dir):
    """Returns N catches at random with their groups, for a hand check of
    the matching (0017 Assumptions)."""
    if args.n < 1:
        raise Refused('--n must be 1 or more')
    return {'catches': catches.sample(catches.read_all(home_dir), args.n,
                                      args.seed)}


def _day(text, what):
    """Returns a YYYY-MM-DD option as a date; refuses anything else."""
    try:
        return datetime.date.fromisoformat(text) if text else None
    except ValueError as bad:
        raise Refused(f'{what} is not a day (YYYY-MM-DD): {text}') from bad


def do_count_before(args, home_dir):
    """Re-counts "before" with the live rule over saved messages (0030).

    Writes and commits checks/before.json; never touches corrections/.
    """
    source = Path(args.source).expanduser().resolve()
    if not source.is_dir():
        raise Refused(f'--source is not a folder: {source}')
    start, end = _day(args.start, '--from'), _day(args.end, '--to')
    if start and end and start > end:
        raise Refused('--from is after --to')
    messages, skipped = before.read_messages(source)
    counted = before.count(messages, start, end)
    report = dict({'made': _now(), 'source': str(source),
                   'skipped': skipped}, **counted)
    path = home_dir / before.FILE
    with _locked(home_dir):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2)
                        + '\n', encoding='utf-8')
        groups, caught = len(counted['groups']), counted['catches']
        _commit(home_dir, [path],
                f'Count before: {groups} groups, {caught} catches')
    return {'groups': groups, 'catches': caught,
            'days': len(counted['per_day']),
            'empty_days': counted['empty_days'],
            'thin_days': counted['thin_days'], 'path': before.FILE}


def _check_meta(home_dir, ident):
    """Returns check ident's meta with its id; NotFound when there is none."""
    try:
        meta = store.read_meta(home_dir, ident)
    except ValueError as bad:
        raise Refused(str(bad)) from bad
    if meta is None:
        raise NotFound('not found')
    return dict(meta, id=ident)


def _hook_input(path, what):
    """Returns an example hook input file as a dict; refuses anything else."""
    try:
        found = json.loads(Path(path).expanduser().read_text(encoding='utf-8'))
    except (OSError, ValueError) as bad:
        raise Refused(f'{what} is not a readable JSON file: {path}') from bad
    if not isinstance(found, dict):
        raise Refused(f'{what} must hold one hook JSON object: {path}')
    return found


def _propose_rule(args, home_dir, ident, now):
    """Turns a written rule into a proposed core change (0009 step 3)."""
    try:
        text = Path(args.file).expanduser().read_text(encoding='utf-8')
    except OSError as bad:
        raise Refused(f'--file cannot be read: {args.file}') from bad
    if not text.strip():
        raise Refused('a written rule needs its text in --file')
    with _locked(home_dir):
        proposal, path = core_change.propose(
            home_dir, RULES_CORE_FILE, text.strip(),
            f'check for the repeated correction {args.group}',
            _session(args), now)
        meta = store.write_meta(home_dir, ident, {
            'id': ident, 'kind': store.RULE, 'moment': None,
            'group': args.group, 'stage': store.CORE_PROPOSAL,
            'core_proposal': proposal, 'created': now})
        _commit(home_dir, [path, meta],
                f'Propose a rule for correction {args.group}')
    return {'id': ident, 'core_proposal': proposal}


def do_propose_check(args, home_dir):
    """Keeps a drafted check for a repeated correction (0009 step 3).

    The program is copied to checks/<id>/check.py with meta.json (stage
    draft, the program's sha256) and the two example hook inputs; a draft
    never runs. A written rule (--kind rule) becomes a proposed core change
    instead, with no program.
    """
    if not any(item['group'] == args.group
               for item in catches.read_all(home_dir)):
        raise Refused(f'no caught correction is in group {args.group}')
    ident, now = ids.new_id(), _now()
    if args.kind == store.RULE:
        return _propose_rule(args, home_dir, ident, now)
    for option, flag in (('moment', '--moment'),
                         ('mistake_file', '--mistake-file'),
                         ('fix_file', '--fix-file')):
        if not getattr(args, option):
            raise Refused(f'a {args.kind} check needs {flag}')
    try:
        program = Path(args.file).expanduser().read_bytes()
    except OSError as bad:
        raise Refused(f'--file cannot be read: {args.file}') from bad
    mistake = _hook_input(args.mistake_file, '--mistake-file')
    fix = _hook_input(args.fix_file, '--fix-file')
    folder = store.folder(home_dir, ident)
    with _locked(home_dir):
        folder.mkdir(parents=True)
        (folder / store.PROGRAM).write_bytes(program)
        for name, example in ((store.MISTAKE, mistake), (store.FIX, fix)):
            (folder / name).write_text(json.dumps(example, indent=2) + '\n',
                                       encoding='utf-8')
        meta = store.write_meta(home_dir, ident, {
            'id': ident, 'kind': args.kind, 'moment': args.moment,
            'group': args.group, 'sha256': store.sha256_of(
                folder / store.PROGRAM),
            'model': args.model, 'stage': store.DRAFT, 'created': now,
            'proof': None, 'approved': None, 'answers': []})
        _commit(home_dir, [folder / store.PROGRAM, folder / store.MISTAKE,
                           folder / store.FIX, meta],
                f'Draft check {ident} for correction {args.group}')
    return {'id': ident, 'path': _relative(home_dir, folder),
            'stage': store.DRAFT}


def do_prove_check(args, home_dir):
    """Proves a check: it must fire on the mistake and not on the fix
    (0009 step 4). The result is kept in meta.json; a check that fails
    stops here (proven false). --model is kept only when the proof passes,
    so a re-prove ask stays until a re-proof passes."""
    meta = _check_meta(home_dir, args.id)
    if meta.get('kind') == store.RULE:
        raise Refused(f'{args.id} is a written rule: it has no program')
    folder = store.folder(home_dir, args.id)
    why = guard.problem(home_dir, meta)
    results = {}
    if why is None:
        for label, name in (('mistake', store.MISTAKE), ('fix', store.FIX)):
            example = json.loads((folder / name).read_text(encoding='utf-8'))
            fired, said, error = runner.run(folder / store.PROGRAM, example)
            results[label] = {'fired': fired, 'why': said, 'error': error}
        why = next(('it failed on the ' + label + ' input: ' + r['error']
                    for label, r in results.items() if r['error']), None)
        if why is None and not results['mistake']['fired']:
            why = 'it did not fire on the mistake'
        if why is None and results['fix']['fired']:
            why = 'it fired on the fix too'
    proof = dict(results, proven=why is None, why=why, at=_now(),
                 sha256=meta.get('sha256'))
    with _locked(home_dir):
        meta = _check_meta(home_dir, args.id)
        model = (args.model or meta.get('model') if why is None
                 else meta.get('model'))
        path = store.write_meta(home_dir, args.id, dict(
            meta, proof=proof, model=model))
        _commit(home_dir, [path], f'Prove check {args.id}: '
                + ('proven' if why is None else 'not proven'))
    return dict(results, id=args.id, proven=why is None, why=why)


def _used_yes(home_dir, ident, stage):
    """Returns (the person's yes as kept in meta, its approval file) and uses it
    up.

    A yes lets one step go ahead; the next step needs a new one.
    """
    said = approvals.said_of(home_dir, ident) or {}
    path = approvals.path_for(home_dir, ident)
    path.unlink(missing_ok=True)
    return {'stage': stage, 'said': said.get('said'),
            'at': said.get('at')}, path


def do_approve_check(args, home_dir):
    """Puts a proven draft live at stage log, after the person's yes (0009 step
    5)."""
    with _locked(home_dir):
        meta = _check_meta(home_dir, args.id)
        if meta.get('stage') != store.DRAFT:
            stage = meta.get('stage')
            raise Refused(f'check {args.id} is {stage}, not a draft')
        if not approvals.yes_for(home_dir, args.id, asking.APPROVE):
            raise Refused(f'no yes from the person to approve {args.id}')
        proof = meta.get('proof') or {}
        if not proof.get('proven') or guard.problem(home_dir, meta):
            raise Refused(f'check {args.id} has no proof: run prove-check '
                          f'--id {args.id} (it must fire on the mistake and '
                          'not on the fix)')
        answer, said = _used_yes(home_dir, args.id, store.LOG)
        path = store.write_meta(home_dir, args.id, dict(
            meta, stage=store.LOG, approved=_now(),
            answers=[*(meta.get('answers') or []), answer]))
        _commit(home_dir, [path, said],
                f'Check {args.id} approved by the person: log')
    return {'id': args.id, 'stage': store.LOG}


def do_promote_check(args, home_dir):
    """Moves a check one stage on: log to warn after logDays; warn to block
    only with the person's yes, never for a review check (0009 step 6)."""
    with _locked(home_dir):
        meta = _check_meta(home_dir, args.id)
        said_yes = approvals.yes_for(home_dir, args.id, asking.PROMOTE)
        stage, why = rollout.next_stage(
            meta, datetime.datetime.now().astimezone(),
            settings.read_setting('logDays'), said_yes)
        if stage is None:
            raise Refused(why)
        changed = dict(meta, stage=stage)
        files = []
        if stage == store.BLOCK:
            answer, said = _used_yes(home_dir, args.id, stage)
            changed['answers'] = [*(meta.get('answers') or []), answer]
            files.append(said)
        path = store.write_meta(home_dir, args.id, changed)
        _commit(home_dir, [path, *files], f'Check {args.id}: {stage}')
    return {'id': args.id, 'stage': stage}


def do_retire_check(args, home_dir):
    """Retires a check after the person's yes: it no longer runs (0009 step
    8)."""
    with _locked(home_dir):
        meta = _check_meta(home_dir, args.id)
        if meta.get('stage') == store.RETIRED:
            raise Refused(f'check {args.id} is already retired')
        if not approvals.yes_for(home_dir, args.id, asking.RETIRE):
            raise Refused(f'no yes from the person to retire {args.id}')
        answer, said = _used_yes(home_dir, args.id, store.RETIRED)
        path = store.write_meta(home_dir, args.id, dict(
            meta, stage=store.RETIRED, retired=_now(),
            answers=[*(meta.get('answers') or []), answer]))
        _commit(home_dir, [path, said],
                f'Check {args.id} retired by the person')
    return {'id': args.id, 'stage': store.RETIRED}


def _judge_skill(home_dir, path, now):
    """Gives one skill whose trial ended its verdict; returns (its line,
    files changed) or None. The caller holds the lock."""
    header, text, history = skills.read_full(path)
    if not skill_trial.is_due(header, now):
        return None
    judged = skill_trial.verdict(home_dir, header, text)
    name = header.get('name') or path.stem
    if judged['kept']:
        skills.write(path, dict(header, status=skills.KEPT), text, history)
        return skill_trial.line(name, judged), [path]
    ident = ids.new_id()
    asked = waiting.add(home_dir, {
        'id': ident, 'kind': waiting.RETIRE_SKILL,
        'path': _relative(home_dir, path), 'subject': name,
        'question': skill_trial.line(name, judged, ident).split(': ', 1)[1],
        'created': _now()})
    skills.write(path, dict(header, status=skills.RETIRE_PROPOSED), text,
                 history)
    return skill_trial.line(name, judged, ident), [path, asked]


def do_skill_trials(args, home_dir):
    """Gives each skill whose trial ended its verdict, once (0031).

    Kept: status kept. More matching corrections during the trial than
    before it: status "retire proposed" and a question for the person; their yes
    (confirm) retires it. Returns each verdict's line, for session start.
    """
    del args  # skill-trials has no options
    now = datetime.datetime.now().astimezone()
    lines, changed = [], []
    with _locked(home_dir):
        for path in sorted((home_dir / skills.SKILLS_FOLDER).glob('*.md')):
            judged = _judge_skill(home_dir, path, now)
            if judged:
                lines.append(judged[0])
                changed += judged[1]
        if changed:
            _commit(home_dir, changed, f'Skill trials judged: {len(lines)}')
    return {'lines': lines}


def _parser():
    """Builds the command line of the door."""
    parser = _Parser(prog='door.py', description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest='action', required=True)

    def action(name, run, cwd=True):
        sub = actions.add_parser(name)
        sub.set_defaults(run=run)
        if cwd:
            sub.add_argument('--cwd', default=os.getcwd())
        return sub

    action('project', do_project)
    save = action('save', do_save)
    save.add_argument('--subject', required=True)
    save.add_argument('--text', required=True)
    save.add_argument('--scope', required=True,
                      choices=(facts.EVERYWHERE, facts.PROJECT))
    save.add_argument('--kind', required=True,
                      choices=(facts.LASTING, facts.ONE_OFF))
    save.add_argument('--source')
    save.add_argument('--session')
    save.add_argument('--unsure', action='store_true')
    save.add_argument('--asked', choices=('person', 'agent'))
    save.add_argument('--why')
    save.add_argument('--related', action='append')
    save.add_argument('--link')
    get = action('get', do_get)
    get.add_argument('--subject', required=True)
    get.add_argument('--session')
    search = action('search', do_search)
    search.add_argument('--query', required=True)
    search.add_argument('--limit', type=int)
    search.add_argument('--session')
    search.add_argument('--all-time', action='store_true')
    search.add_argument('--strict', action='store_true')
    search.add_argument('--episodes', action='store_true')
    action('core', do_core, cwd=False)
    action('reindex', do_reindex, cwd=False)
    action('obsidian-list', do_obsidian_list, cwd=False)
    migrating = action('migrate', do_migrate, cwd=False)
    migrating.add_argument('--dry-run', action='store_true')
    migrating.set_defaults(ready=False)
    action('health', do_health, cwd=False).add_argument(
        '--weekly', action='store_true')
    propose = action('propose-core', do_propose_core, cwd=False)
    propose.add_argument('--file', required=True)
    propose.add_argument('--text', required=True)
    propose.add_argument('--source')
    propose.add_argument('--session')
    propose.add_argument('--replace', action='store_true')
    action('approve-core', do_approve_core, cwd=False).add_argument(
        '--id', required=True)
    move_out = action('move-out', do_move_out, cwd=False)
    which = move_out.add_mutually_exclusive_group(required=True)
    which.add_argument('--file')
    which.add_argument('--id')
    move_out.add_argument('--session')
    promote = action('promote', do_promote, cwd=False)
    promote.add_argument('--id', required=True)
    promote.add_argument('--session')
    listing = action('list', do_list)
    listing.add_argument('--session')
    listing.add_argument('--previous', action='store_true')
    action('undo', do_undo, cwd=False).add_argument('--id', required=True)
    confirm = action('confirm', do_confirm, cwd=False)
    confirm.add_argument('--id', required=True)
    confirm.add_argument('--session')
    change = action('change', do_change)
    change.add_argument('--subject', required=True)
    change.add_argument('--text', required=True)
    change.add_argument('--source')
    change.add_argument('--session')
    forget = action('forget', do_forget)
    forget.add_argument('--subject', required=True)
    forget.add_argument('--session')
    erasing = action('erase', do_erase).add_mutually_exclusive_group(
        required=True)
    erasing.add_argument('--subject')
    erasing.add_argument('--id')
    action('confirm-core', do_confirm_core, cwd=False).add_argument(
        '--file', required=True)
    skill = action('save-skill', do_save_skill, cwd=False)
    skill.add_argument('--name', required=True)
    skill.add_argument('--text', required=True)
    skill.add_argument('--source')
    skill.add_argument('--session')
    basis = skill.add_mutually_exclusive_group()
    basis.add_argument('--after-task')
    # --from-dj: the old name, kept as an alias (piece 14).
    basis.add_argument('--from-person', '--from-dj', dest='from_person')
    action('get-skill', do_get_skill, cwd=False).add_argument(
        '--name', required=True)
    end = action('end-session', do_end_session)
    end.add_argument('--transcript')
    end.add_argument('--session')
    summary = action('summary', do_summary, cwd=False)
    summary.add_argument('--session', required=True)
    summary.add_argument('--text', required=True)
    so_far = action('save-episode', do_save_episode)
    so_far.add_argument('--transcript')
    so_far.add_argument('--session')
    catching = action('catch', do_catch)
    catching.add_argument('--text', required=True)
    catching.add_argument('--about', default='')
    catching.add_argument('--session')
    catching.add_argument('--at')
    action('corrections', do_corrections, cwd=False).add_argument(
        '--repeated', action='store_true')
    sample = action('catch-sample', do_catch_sample, cwd=False)
    sample.add_argument('--n', type=int, required=True)
    sample.add_argument('--seed', type=int)
    counting = action('count-before', do_count_before, cwd=False)
    counting.add_argument('--source', required=True)
    counting.add_argument('--from', dest='start')
    counting.add_argument('--to', dest='end')
    proposing = action('propose-check', do_propose_check, cwd=False)
    proposing.add_argument('--group', required=True)
    proposing.add_argument('--kind', required=True, choices=store.KINDS)
    proposing.add_argument('--moment', choices=store.MOMENTS)
    proposing.add_argument('--file', required=True)
    proposing.add_argument('--mistake-file')
    proposing.add_argument('--fix-file')
    proposing.add_argument('--model')
    proposing.add_argument('--session')
    proving = action('prove-check', do_prove_check, cwd=False)
    proving.add_argument('--id', required=True)
    proving.add_argument('--model')
    for name, run in (('approve-check', do_approve_check),
                      ('promote-check', do_promote_check),
                      ('retire-check', do_retire_check)):
        action(name, run, cwd=False).add_argument('--id', required=True)
    action('skill-trials', do_skill_trials, cwd=False)
    return parser


def main(argv=None):
    """Runs one door action, prints its JSON answer, returns the exit code."""
    try:
        args = _parser().parse_args(argv)
        if hasattr(args, 'cwd'):
            args.cwd = Path(args.cwd).expanduser().resolve()
        found = home.find_home()
        ready = _ready(found) if getattr(args, 'ready', True) else found
        answer, code = args.run(args, ready), 0
        answer = {'ok': True, **answer}
    except NotFound as missing:
        answer, code = {'ok': False, 'error': str(missing)}, EXIT_NOT_FOUND
    except Exception as failure:  # pylint: disable=broad-exception-caught
        # Refused, and any failure inside (git, disk): always a JSON answer.
        answer = {'ok': False, 'error': str(failure),
                  **getattr(failure, 'extra', {})}
        code = EXIT_REFUSED
    print(json.dumps(answer, ensure_ascii=False))
    return code


if __name__ == '__main__':
    sys.exit(main())
