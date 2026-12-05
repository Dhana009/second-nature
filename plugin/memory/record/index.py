"""The search index: SQLite FTS5 in <home>/.index/, derived from the files.

The index is never the record (decision 0010): it can be deleted at any time
and rebuilt from the fact and episode files alone. It holds two FTS5 tables:
'facts', one row per fact file (with how many older or waiting values it
hides), and 'episodes', one row per message of the person's in each
episode, written in date order; the plain table 'days' keeps each episode
day's first rowid, so a search of recent episodes reads only rows from that
rowid on (0035).

A search (decision 0035) finds an entry only when it holds at least 'need'
different words of the query, which the FTS5 query itself asks for (an OR
of every group of 'need' words joined by AND, each group holding one word
that is not common), so its cost follows the rows that match, never the
whole store. holders() reads how many rows hold each word from FTS5's own
word lists (fts5vocab, made per connection). bm25 counts a word in the
subject 'weight' times one in the text. With a floor, a fact is kept at
that share of the best fact's score, an episode of the best episode's.
Facts come first, then episodes; within each, the better match first (more
different words, then the higher score), then newer.

It never answers while empty or half built (decision 0035): a rebuild writes
a new database beside the old one and swaps it in only when it is complete,
marked by its 'built' table, so a rebuild that stops or fails leaves the
previous index as it was (or none). It is rebuilt in five places only:
the door's reindex, session end, the watchdog, erase (which drops the old
index when its rebuild fails, so erased text is never left searchable), and
a new home's empty index; never in a search or the message hook. A missing
or broken index makes search answer MISSING_ERROR, and the message hook and
health say OFF_LINE.
"""
import contextlib
import itertools
import re
import sqlite3

from files import replace_with_retry
import layout
from record import episodes
from record import facts

INDEX_FOLDER = layout.INDEX
# Named for its tables: a home indexed with other tables is rebuilt.
_DB_NAME = 'entries-v5.db'
FACTS_TABLE = 'facts'
EPISODES_TABLE = 'episodes'
_TABLES = (FACTS_TABLE, EPISODES_TABLE)
# fts5vocab tables made for one connection only (temp): how many rows hold
# each word.
_TERMS = '{table}_terms'
_MAKE_TERMS = ('CREATE VIRTUAL TABLE IF NOT EXISTS temp.{terms} '
               "USING fts5vocab(main, {table}, 'row')")
# built keys holding each table's row count.
_ROWS = 'rows {table}'
_COLUMNS = ('subject', 'text', 'scope', 'project', 'created', 'source',
            'session', 'status', 'path', 'kind', 'hidden')
_SEARCHED = ('subject', 'text')
# Words as FTS5's unicode61 tokenizer splits them (letters and digits).
_TOKEN = re.compile(r'[^\W_]+')
_SHOWN = tuple(c for c in _COLUMNS if c != 'path')
# Shown entries of scope everywhere, or of scope project for this project;
# a one-off only to the session that made it (decision 0008).
_STATUSES = ', '.join(f"'{status}'" for status in facts.SHOWN)
_SELECT = 'SELECT ' + ', '.join(_SHOWN) + """, rowid FROM {table}
    WHERE {table} MATCH ?
    AND status IN (""" + _STATUSES + """)
    AND (scope = 'everywhere' OR (scope = 'project' AND project = ?))
    AND (kind != 'one-off' OR session = ?) {recent}
    ORDER BY bm25({table}, ?, 1.0) LIMIT ?"""
# Episodes of 'since' on: the rowid bound lets FTS5 skip older rows.
_RECENT = 'AND rowid >= ? AND substr(created, 1, 10) >= ?'
_INSERT = ('INSERT INTO {table} VALUES ('
           + ', '.join('?' * len(_COLUMNS)) + ')')
_KEEP_DAY = """INSERT INTO days VALUES (?, ?)
    ON CONFLICT(day) DO UPDATE SET first = min(first, excluded.first)"""
# One row's bm25 score against the content words, each word once: the
# query of word groups counts a word once per group it completes, so it
# would weigh a row holding more words far above its share.
_SCORE = ('SELECT bm25({table}, ?, 1.0) FROM {table} '
          'WHERE {table} MATCH ? AND rowid = ?')
# Scores this close to the floor count as reaching it (float rounding).
_ROUNDING = 1e-9
# How many best-ranked rows of each table are weighed for the final order,
# per result asked for.
CANDIDATES_PER_RESULT = 4
# A rebuild is written here first, then swapped in when complete.
_BUILDING = _DB_NAME + '.building'
# The rollback journal SQLite keeps beside a database while it writes.
_JOURNAL = '-journal'
OK = 'ok'
MISSING = 'missing'
BROKEN = 'broken'
MISSING_ERROR = 'the search index is missing: run reindex'
OFF_LINE = ('second-nature: memory search is off until the index is rebuilt '
            f'({MISSING_ERROR})')


def _database(home):
    """Returns the path of the index database."""
    return home / INDEX_FOLDER / _DB_NAME


def _read_only(home):
    """Opens the index database for reading; never creates it."""
    return sqlite3.connect(_database(home).as_uri() + '?mode=ro', uri=True,
                           timeout=30)


def state(home, count_files=False):
    """Tells whether the index can answer: OK, MISSING or BROKEN.

    Args:
        home: the memory home.
        count_files: also count the fact files; an index holding fewer
            facts than there are fact files (a rebuild cut short by an
            older version) is BROKEN. Costs a walk of facts/, so only health,
            session end and the watchdog ask for it, never a search.
    """
    if not _database(home).exists():
        return MISSING
    try:
        with contextlib.closing(_read_only(home)) as conn:
            if conn.execute("SELECT 1 FROM built WHERE key = 'files'"
                            ).fetchone() is None:
                return BROKEN
            if count_files and conn.execute(
                    f'SELECT count(DISTINCT path) FROM {FACTS_TABLE}'
                    ).fetchone()[0] < len(facts.all_files(home)):
                return BROKEN
    except sqlite3.Error:
        return BROKEN
    return OK


def _create(conn):
    """Makes the index's tables in a new database."""
    columns = ', '.join(c if c in _SEARCHED else f'{c} UNINDEXED'
                        for c in _COLUMNS)
    conn.execute('CREATE TABLE built (key TEXT PRIMARY KEY, value)')
    for table in _TABLES:
        conn.execute(f'CREATE VIRTUAL TABLE {table} USING fts5({columns})')
        conn.execute('INSERT INTO built VALUES (?, 0)',
                     (_ROWS.format(table=table),))
    conn.execute('CREATE TABLE days (day TEXT PRIMARY KEY, first INTEGER)')
    # A fact's earlier titles (its aliases), so the door finds a fact by
    # an old subject without reading every note.
    conn.execute('CREATE TABLE aliases (alias TEXT, path TEXT)')


def _count(conn, table, change):
    """Adds change to the table's row count in 'built'."""
    conn.execute('UPDATE built SET value = value + ? WHERE key = ?',
                 (change, _ROWS.format(table=table)))


def _table(home, path):
    """Returns the table that holds a fact or episode file's rows (a chat's
    by its front matter, wherever in home it is)."""
    del home
    is_episode = episodes.is_chat(path)
    return EPISODES_TABLE if is_episode else FACTS_TABLE


def _insert(conn, table, rows):
    """Inserts one file's rows; an episode's also mark their day's first
    rowid in 'days'."""
    _count(conn, table, len(rows))
    if table == FACTS_TABLE:
        conn.executemany(_INSERT.format(table=table), rows)
        return
    created = _COLUMNS.index('created')
    for row in rows:
        rowid = conn.execute(_INSERT.format(table=table), row).lastrowid
        conn.execute(_KEEP_DAY, (str(row[created] or '')[:10], rowid))


def _rows(home, path):
    """Returns (the index rows of one fact or episode file, as tuples, and
    its aliases as (alias, path) pairs)."""
    relative = path.relative_to(home)
    aliases = []
    if episodes.is_chat(path):
        found = episodes.rows(home, path)
    else:
        header, text, history = facts.read_full(path)
        found = [dict(header, text=text, path=str(relative),
                      hidden=len(history))]
        aliases = [(str(alias), str(relative))
                   for alias in header.get('aliases') or []]
    return [tuple(row.get(c) for c in _COLUMNS) for row in found], aliases


def add(home, path):
    """Puts one fact or episode file into the index, replacing its rows.

    A missing or broken index is left as it is (never made anew with one
    file in it): the next rebuild reads every file. The caller holds the
    write lock.
    """
    if state(home) != OK:
        return
    rows, aliases = _rows(home, path)
    table = _table(home, path)
    relative = str(path.relative_to(home))
    with contextlib.closing(sqlite3.connect(_database(home),
                                            timeout=30)) as conn:
        with conn:
            gone = conn.execute(f'DELETE FROM {table} WHERE path = ?',
                                (relative,)).rowcount
            _count(conn, table, -gone)
            _insert(conn, table, rows)
            conn.execute('DELETE FROM aliases WHERE path = ?', (relative,))
            conn.executemany('INSERT INTO aliases VALUES (?, ?)', aliases)


def rebuild(home):
    """Builds the index again from the files alone, then swaps it in.

    The new database is written beside the old one and replaces it only
    when every file is in it, so a rebuild that fails (a file that cannot
    be read) or is stopped leaves the previous index as it was. The caller
    holds the write lock.

    Returns:
        How many fact and episode files the new index holds.

    Raises:
        OSError: a file could not be read; the previous index is kept.
    """
    folder = home / INDEX_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    building = folder / _BUILDING
    files = facts.all_files(home) + episodes.all_files(home)
    try:
        for leftover in (building, folder / (_BUILDING + _JOURNAL)):
            leftover.unlink(missing_ok=True)
        with contextlib.closing(sqlite3.connect(building)) as conn:
            with conn:
                _create(conn)
                # Episode files are named by date, so their rows go in
                # date order: a day's first rowid bounds a recent search.
                for path in files:
                    rows, aliases = _rows(home, path)
                    _insert(conn, _table(home, path), rows)
                    conn.executemany('INSERT INTO aliases VALUES (?, ?)',
                                     aliases)
                conn.execute("INSERT INTO built VALUES ('files', ?)",
                             (len(files),))
        # A journal left by a write that crashed must not be applied to the
        # new database; no one else writes while the lock is held.
        (folder / (_DB_NAME + _JOURNAL)).unlink(missing_ok=True)
        replace_with_retry(building, _database(home))
    finally:
        building.unlink(missing_ok=True)
    return len(files)


def drop(home):
    """Deletes the index database and its journal; search then says the
    index is missing until a rebuild. The caller holds the write lock."""
    for path in (_database(home), home / INDEX_FOLDER / (_DB_NAME + _JOURNAL)):
        path.unlink(missing_ok=True)


def _match(words, need, rare):
    """Returns the FTS5 query: any group of need words, all in one entry,
    each group holding at least one word of rare."""
    return ' OR '.join(
        '(' + ' AND '.join(f'\x22{word}\x22' for word in group) + ')'
        for group in itertools.combinations(words, need)
        if set(group) & set(rare))


def _best_first(scored, words):
    """Orders (row, score) pairs: the better match first (more different
    words matched, then the higher bm25 score), newer first between equal
    matches, then the FTS5 rank they came in (Python's sort keeps equal
    rows in order). Returns the rows."""
    wanted = set(words)

    def matched(pair):
        row, score = pair
        words_in = str(row['subject']) + ' ' + str(row['text'])
        return (len(wanted & set(_TOKEN.findall(words_in.lower()))),
                round(score, 9))

    scored.sort(key=lambda pair: str(pair[0]['created'] or ''),
                reverse=True)
    scored.sort(key=matched, reverse=True)
    return [row for row, _ in scored]


def _strong_enough(conn, pools, words, floor, weight):
    """Keeps a fact whose bm25 score is at least floor of the best fact's,
    and an episode whose score is at least floor of the best episode's
    (scores as magnitudes; each index weighs its words by its own rows, so
    like is compared with like; 0035). A saved fact is never dropped
    because the person's chat matched more words.

    Each row is scored on its own against the content words, so the cost
    follows the rows found, never the store.
    """
    any_word = ' OR '.join(f'\x22{word}\x22' for word in words)
    scored = [[(row, abs(conn.execute(_SCORE.format(table=table),
                                      (weight, any_word, row[-1])
                                      ).fetchone()[0]))
               for row in rows] for table, rows in zip(_TABLES, pools)]
    kept = []
    for rows in scored:
        best = max((score for _, score in rows), default=0)
        kept.append([(row, score) for row, score in rows
                     if score >= floor * best * (1 - _ROUNDING)])
    return kept


def search(home, words, need, project, session, limit, since=None,
           floor=None, episodes_only=False, rare=None, weight=1.0):
    """Finds shown entries of scope everywhere or this project by words.

    Args:
        home: the memory home.
        words: the prompt's content words (record/query.py).
        need: how many different words an entry must hold to be found.
        project: this project's key, or None for "everywhere" only.
        session: this session; its own one-off values are found too.
        limit: the most results to return.
        since: the first day (YYYY-MM-DD) of episodes searched; None
            searches every episode. Facts have no age limit.
        floor: when given (0 to 1), a fact is kept only when its bm25
            score is at least this share of the best fact's, an episode
            only when at least this share of the best episode's.
        episodes_only: search the person's past words only, no facts.
        rare: the words of which each group must hold one (record/query.py:
            words common in this memory never find alone); None: any.
        weight: how much more a word in the subject counts than one in
            the text, in bm25 (a fact's subject names what it is about).

    Returns:
        Facts first, then episodes, each best match first: a list of dicts
        with subject, text, scope, project, created, source, session,
        status, kind and hidden.
    """
    rare = words if rare is None else rare
    if not rare or need < 1 or need > len(words):
        return []
    match = _match(words, need, rare)
    fetch = limit * CANDIDATES_PER_RESULT
    with contextlib.closing(_read_only(home)) as conn:
        found = [] if episodes_only else conn.execute(
            _SELECT.format(table=FACTS_TABLE, recent=''),
            (match, project, session, weight, fetch)).fetchall()
        recent, bounds = '', ()
        if since is not None:
            first = conn.execute('SELECT min(first) FROM days WHERE day >= ?',
                                 (since,)).fetchone()[0]
            recent, bounds = _RECENT, (first, since)
        said = [] if since is not None and first is None else conn.execute(
            _SELECT.format(table=EPISODES_TABLE, recent=recent),
            (match, project, session, *bounds, weight, fetch)).fetchall()
        if floor is None:
            # No floor: no scores; the better match is the more words.
            pools = [[(row, 0) for row in rows] for rows in (found, said)]
        else:
            pools = _strong_enough(conn, [found, said], words, floor,
                                   weight)
    given = [_best_first([(dict(zip(_SHOWN, row)), score)
                          for row, score in pairs], words)
             for pairs in pools]
    return (given[0] + given[1])[:limit]


def holders(home, words):
    """Returns (how many rows hold each word, how many rows the index holds),
    facts and episodes together; read from the index's word lists, so the
    cost follows the number of words, never the store."""
    held = dict.fromkeys(words, 0)
    if not words:
        return held, 0
    marks = ', '.join('?' * len(words))
    rows = 0
    with contextlib.closing(_read_only(home)) as conn:
        for table in _TABLES:
            conn.execute(_MAKE_TERMS.format(terms=_TERMS.format(table=table),
                                            table=table))
            for term, doc in conn.execute(
                    f'SELECT term, doc FROM {_TERMS.format(table=table)} '
                    f'WHERE term IN ({marks})', list(words)):
                held[term] = held.get(term, 0) + doc
            rows += conn.execute('SELECT value FROM built WHERE key = ?',
                                 (_ROWS.format(table=table),)).fetchone()[0]
    return held, rows


def holding(home, piece):
    """Returns the paths of every index row whose subject or text holds piece.

    Used after an erase: a row still holding the erased text is a failure.
    """
    with contextlib.closing(_read_only(home)) as conn:
        rows = [row for table in _TABLES for row in conn.execute(
            f'SELECT path FROM {table} WHERE instr(text, ?) > 0 '
            'OR instr(subject, ?) > 0', (piece, piece)).fetchall()]
    return [row[0] for row in rows]


def hub_rows(home):
    """The rows the hub writer lists, or None when the index cannot answer:
    (facts: [(path, subject, status, kind, project)], chats: [(path,
    began)]), paths relative to home. Read from the index so a write on a
    large memory never reads every file."""
    if state(home) != OK:
        return None
    with contextlib.closing(_read_only(home)) as conn:
        found = conn.execute(
            f'SELECT DISTINCT path, subject, status, kind, project '
            f'FROM {FACTS_TABLE}').fetchall()
        chats = conn.execute(
            f'SELECT path, min(created) FROM {EPISODES_TABLE} '
            'GROUP BY path').fetchall()
    return found, chats


def fact_paths(home, names):
    """The fact notes the index holds for any of names (as title or
    alias), and every fact path it holds; None when it cannot answer.
    Paths are relative to home."""
    if state(home) != OK:
        return None
    marks = ', '.join('?' * len(names))
    with contextlib.closing(_read_only(home)) as conn:
        listed = [row[0] for row in conn.execute(
            f'SELECT DISTINCT path FROM {FACTS_TABLE} WHERE subject IN '
            f'({marks}) UNION SELECT path FROM aliases WHERE alias IN '
            f'({marks})', [*names, *names])]
        everything = [row[0] for row in conn.execute(
            f'SELECT DISTINCT path FROM {FACTS_TABLE}')]
    return listed, everything


def facts_named(home):
    """Returns (subject, path relative to home) of every current fact."""
    with contextlib.closing(_read_only(home)) as conn:
        return conn.execute(
            f'SELECT subject, path FROM {FACTS_TABLE} '
            "WHERE status = 'current'").fetchall()
