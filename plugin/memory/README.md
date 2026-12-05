# plugin/memory

The door and its parts. Callers run only `python3 plugin/memory/door.py <action> [options]`; the command line is fixed
in `.dispatch/door-contract.md`. Everything else here is inside the door and may change freely.

Folders are flat until 15 files, then topic folders (the folder rule); each has its own README.

| File or folder | One job |
|---|---|
| `door.py` | The command line; one function per action, each write under the lock |
| `lock.py` | The one write lock of the memory home (`<home>/.lock`, decision 0021), taken by the door and by the `run_checks` hook to keep a fire |
| `home.py` | Finds the memory home, sets it up as a git folder with a `.gitignore`, commits files (`git add` of the paths, then a plain commit: only the door stages, under its lock) |
| `settings.py` | The one settings reader for the whole plugin: `CLAUDE_PLUGIN_OPTION_<name>`, else the default in `plugin/.claude-plugin/plugin.json` |
| `project.py` | The project key of a folder: its git repository's first commit (0028); and its top folder |
| `gitcmd.py` | Runs git cut off from the caller's `GIT_DIR` and the like, with the door as fallback author |
| `transcript.py` | The person's typed messages in a Claude Code transcript (not tool results, not text Claude Code added); a transcript's last 256 KB; the turn's last typed prompt and the agent's text reply before it |
| `record/` | What is stored and how: fact files, episodes, each session's writes, ids, the core as it loads, skills, the search index, the git history rewrite |
| `rules/` | The writing and reading rules: replacing values (0008), conflicts (0026), the person's answers and the questions waiting for them (0007, 0008), core changes (0013), promotion (0012), re-checks and "still true?" (0014), erase (0015) |
| `health/` | Heartbeats, session activity and the weekly line (0011) |
| `catching/` | The person's corrections: the one rule that catches and groups them, the live catches, the "before" count (0030, 0009 steps 1-2) |
| `checking/` | Checks made from repeated corrections: their files, the guard, running one, rollout, idle ones, what the person's yes means, session-start notices, catches per week before and since (0009 steps 3-9) |

## The memory home

```
<home>/                     SECOND_NATURE_HOME, else the setting memoryHome (~/.second-nature/)
  .gitignore                .index/, .lock, health/*.json and sessions/
  facts/everywhere/<slug>.md
  facts/<project key>/<slug>.md
  facts/<place>/<slug>.oneoff-<session>.md   a session's one-off value; never replaces the lasting one
  episodes/<YYYY-MM-DD>-<session>.md   the person's typed messages of a session, raw and in order, its writes, and
                            say-it-once's handoff as the agent's words when there is one
  writes/<session>/<id>.json  each write of a session (saved, replaced, held, promoted, forgotten, skill), for list and undo
  waiting/<id>.json         a question for the person: a value held as unsure, a fact the core overrules, a move out of the
                            core, or an erase (kind erase: only the person's typed "erase <id>" lets it run)
  approvals/<id>.json       the person's answer ("yes" or "no"), recorded only by the message hook from their typed prompt
  core/*.md                 loaded whole at every session start, in name order
  core/.proposals/<id>.json core changes waiting for approval (committed, so a waiting change is never lost)
  core/.confirmed.json      when the person last said a core file is still true (confirm-core), by file name
  skills/<name>.md          a skill an agent or the person wrote: header, text, ## History; status trial, kept, retire
                            proposed or retired
  approvals/still-true-<name>.json   the person's "yes still-true <name>", used up by confirm-core
  health/.asked.json        which waiting questions were shown today (at most questionsPerDay)
  health/.still-true.json   the month the "still true?" list was last shown
  sessions/<session>/prompts.jsonl   the person's typed prompts of a session, kept only by the message hook; not committed;
                            deleted by end-session only once the episode is written (0023)
  health/<job>.json         heartbeats: {"job", "last_worked_at", "ok", "error" when not ok}; not committed
  health/.notified.json     the stale jobs and broken checks the watchdog has already told the person about
  health/.weekly-line.json  the latest weekly line and whether a session start has shown it
  health/.activity.json     cached session activity (when a session last began, the person last wrote, a session was last
                            compacted), at most activityCacheSeconds (60) old; never reused at 0
  corrections/<YYYY-MM>.jsonl  each correction the person gave, caught at the end of a turn: {"id", "at", "session",
                            "project", "text", "about", "group"}; committed
  checks/before.json        the "before" count from count-before: groups with catches per ISO week, per-day message
                            count, empty and thin days; committed
  checks/<id>/check.py      a check program, byte for byte as proposed (reads hook JSON, prints {"fired", "why"})
  checks/<id>/meta.json     kind, moment, group, sha256, model, stage (draft, log, warn, block, retired), created,
                            proof, approved, the yeses it used; committed
  checks/<id>/mistake.json  the hook input it must fire on; fix.json the one it must not; committed
  checks/<id>/fires.jsonl   one line per fire {"at", "session", "stage", "why"}, added by run_checks; committed
  .system/.index/entries-v5.db      derived; delete it any time, `reindex` rebuilds it (written as entries-v5.db.building,
                            swapped in only when complete; its `built` table marks it complete). FTS5 tables
                            `facts` and `episodes` (episode rows in date order) and `days` (each episode day's
                            first rowid, so a search of recent episodes reads only rows from there on)
  .lock                     the one-writer lock
```

A slug is the subject in lower case with every run of other characters turned into `-`, cut at 60 characters. Two
different subjects with the same slug get `<slug>-2.md`, `<slug>-3.md`, and so on.

## Rules the door keeps

- `search` with no `--limit` returns at most `linesPerMessage` results (the setting, default 5); the message hook
  passes the same value as `--limit`. `--limit` below 1 is refused (exit 2).
- `search` (the agent's own search) keeps every word of the query, any one of them enough, as before 0035, so
  `search --query "CI"` finds a fact holding "CI". Facts come first, then episodes; within each, more different words
  matched first, then newer. Episodes of the last `episodeSearchMonths` (3) only, by their date; `--all-time` also
  searches older ones; facts have no age limit; `--episodes` gives the person's past words only (the command a cut episode
  line names). `--strict` is the message hook's search of the person's prompt (`record/query.py`): only its content words
  (every word not in `stopWords`; 2-letter words such as CI count); a word held by more than `commonWordShare` (0.05)
  of the index's rows (and by more than 4 x the result limit) never finds on its own, only beside a rarer word; at most
  `maxQueryWords` (12) words, the rarest in the index (from FTS5's own word lists, `fts5vocab`); an entry must hold
  `minMatchWords` (2) different content words, or all of them when the prompt has fewer; the FTS5 query itself asks for
  those groups of words (at most 66 groups), and recent episodes are read from their first day's rowid on, so the cost
  follows the matching rows of recent memory, never the whole store. bm25 counts a word in a fact's subject
  `subjectWeight` (5) times one in its text. A fact is kept only when its score is at least `relativeScore` (0.7) of
  the best fact's, an episode at least `relativeScore` of the best episode's; within each, the better match (more words,
  then the higher score) comes first (0035).
- The index never answers while empty or half built (0035). It is rebuilt in five places only: `reindex`,
  `end-session`, the watchdog, `erase` (when its rebuild fails, the old index is deleted too, so search says it is
  missing and never serves the erased text) and a new home's empty index; never in `search` or the message hook. A
  rebuild writes a new database and swaps it in when complete, so one that fails or is stopped leaves the previous
  index as it was. `reindex` that cannot read a file answers ok false (exit 2), the previous index kept. A
  missing or broken index (unreadable, not marked complete, or with fewer facts than `facts/` holds) makes `search`
  answer `{"ok": false, "error": "the search index is missing: run reindex"}` (exit 1); `save` and the other writes
  leave it as it is; `approve-core` refuses with the same error (it finds the facts a core file overrules in the
  index); `health` returns `"index": "ok" | "missing" | "broken"` and, when not ok, the line
  `second-nature: memory search is off until the index is rebuilt (...)` in `lines`, the same line the message hook
  prints; `end-session` (only while the store holds at most `rebuildInHookFiles`, 2,000, fact and episode files)
  and the watchdog rebuild it. A new home starts with an empty, complete index.
- `core` returns `{"text", "chars", "limit"}`; `limit` is the `coreLimit` setting. Nothing is cut.
- Promotion (0012, asks first since 0043): when `save --scope project` leaves a subject held by current project
  entries of at least `promoteAfterProjects` different projects, the door saves no everywhere entry: it keeps one
  waiting item (`waiting/<id>.json`, kind `promote`, with `subject`, `projects` and `text`) whose question names
  the subject, the projects and the text, and how to answer. No second question is added while one waits, or after
  the person said no to it (the answered item stays, so the subject is never asked again), or when an everywhere entry
  exists. After the person's yes, `promote --id ID` saves the everywhere entry with the asked text and the source
  `promoted: saved in projects <key> (<source>), ...`, kept in the session's writes, in one commit
  `Promote: <subject>` (refused, `no yes from the person for <id>`, without the yes). The project entries stay. `confirm`
  and `approve-core` on a promote id refuse and name `promote --id`. `save --scope everywhere` still saves one
  directly.

- Health (0011): a hook beats only for the event it serves, so it is judged by that event, from the transcripts
  (`*.jsonl`) under `transcriptDirs`. `session_start` is stale when a session began (transcript birth time, else
  its first line's `timestamp`) more than `hookStaleMinutes` (60) after its heartbeat; `search_on_prompt` when the person's
  last typed message (a `"type": "user"` line that is not a tool result, in the last 256 KB of the most recently
  changed transcript) is that much newer. A long session never makes either stale. A hook with no heartbeat is judged
  from the oldest heartbeat of any job. Only project folders changed since the oldest heartbeat judged are listed,
  and the answer is cached in `health/.activity.json` for `activityCacheSeconds` (60). `watchdog` is stale when its heartbeat is older than `hookStaleMinutes`; `weekly`
  7 days + `weeklyStaleHours` (24) after its last run. A heartbeat that cannot be read is stale. `health` returns `jobs`, `stale`,
  `lines` (one plain `second-nature: <job> has not worked since <time> (limit <limit>)` per stale job) and `core`;
  `--weekly` adds `line` and keeps it for the next session start; the watchdog writes the `weekly` heartbeat once
  the line has been sent.
- Core full (0013): `core` and `approve-core` return `warning`, null under `coreWarnPercent` (80) of `coreLimit`.
  `approve-core` appends the proposal's text on lines of its own (a rewrite, 0042: `propose-core --replace`, makes
  the proposal's text the file's whole text; its question at session start and in `list` says it replaces the file
  and shows the current text and the new one; the limit counts the new text; the commit is
  `Core change approved by the person: NAME (rewritten)`); past `coreLimit` it refuses (`core full`) with
  `proposed_move`: the other core files, the oldest last change in the home's git first (a file never committed counts
  by its time on disk), just enough to make room. The proposal stays waiting. `move-out --file NAME` only asks: it keeps a
  waiting item (`waiting/<id>.json`, kind `move-out`) and returns `held` and `question`; `move-out --id ID` then turns
  the whole core file into an everywhere fact (subject the file name, source `core`) in one commit with its removal
  from `core/`, only when the person's yes is recorded (else `no yes from the person for <id>`, 0007).

- Writing rules (0007): `approve-core`, `move-out --id` and `promote --id` are refused (`no yes from the person for <id>`) until
  `approvals/<id>.json` says yes. The door reads answers and never writes one; it commits the answer with the change it
  allowed. Only the person's own words count: the message hook ignores text in quotes, code and lines starting `say:` or `>`.
- Replacing (0008): a fact file holds its current value, then `## History` with one JSON line per older, waiting,
  refused, withdrawn or undone value (each with its source, session and date), so any text is kept whole, even one
  holding a `## History` line. `save` of a lasting value replaces the current one (`"replaced"`); a one-off goes to
  its session's own file (`"kept_as": "one-off"`), returned only to that session; with `--unsure`, or when the
  current value's source is `person` and the new one's is not, the value is held (`"held"`, `"question"`) until the person
  answers and `confirm --id` applies it (yes) or keeps it as refused (no). The message hook runs `confirm` itself
  once the person answers. `search` and `get` give shown values only (status current or needs confirmation), each with
  `"hidden"`: how many history values the file keeps.
- Conflicts (0026): an everywhere result whose subject has a shown project entry gives way to it; a project entry
  whose everywhere entry says otherwise carries `"conflict": "this project's entry wins over the everywhere entry:
  <text>"`; a fact named like a core file (case and punctuation ignored) carries `"conflict": "the core wins over this
  fact"`, and is marked `needs confirmation` with a question for the person when saved or when the core file is approved.
- Writes and undo (0007): every save, replace, hold and promotion is kept in `writes/<session>/`; `list --session S`
  (or `--previous`: the session of this project's latest episode) returns them with ids, and every unanswered
  question; `undo --id` retires a saved fact, reverses a replace, or withdraws a held value; it refuses when the fact
  changed after that write.
- Episodes (0007): `end-session --transcript P` (run by the session-end hook) writes the episode, commits it and
  indexes each of the person's messages as kind `episode`, scope this project. Only the person's own words are kept (0023, 0035), by
  the catcher's one rule (`catching/catcher.py`): no line flagged `isMeta` or `isCompactSummary`, no prompt
  starting with a `notPersonPrefixes` prefix, and no prompt of a worker session (first prompt starts with
  `workerSessionPrefix`), whose episode lists only its memory writes. When the transcript is missing or gives none of
  the person's words, their words come from the session's kept prompts (the memory's own copy); `end-session` deletes them only
  when an episode holding the person's words is on disk or they hold none of their words, so a failed write or a `path: null`
  answer leaves them for the next `end-session` or `save-episode` (0023). An episode is written whole or not at all:
  to a temporary file `.<name>.<pid>.tmp` in the same folder (the `*.md` glob never matches it), then renamed over
  the old one; a failed write removes the temporary file and leaves the old episode as it was. A temporary file a
  killed door left is never read, scrubbed or committed by erase, and the next `end-session` or `save-episode`
  that writes an episode removes it.
- Compaction (0016): `save-episode --transcript P` (run by the PreCompact hook) writes the same episode as
  `end-session` without ending the session (the session's kept prompts stay); a later save or `end-session` rewrites
  the same file. Both keep say-it-once's handoff (`<sayItOnceHandoffs>/<session>.md`, when it exists) under
  `## Handoff (say-it-once)`, each line quoted and marked as the agent's words, never indexed as the person's (0023).
  `pre_compact`'s heartbeat is judged only when a compaction happened (an `isCompactSummary` line in the newest
  transcript more than `hookStaleMinutes` newer than it).

- Dates and re-checks (0014): each time `search` or `get` gives a fact, the door checks every path its text names
  (starting `/` or `~/`, or a relative path that exists under the project's root). A path missing, or modified
  after the entry's `last_checked`, gives the result `"recheck": "<path> changed since this was saved; trust what you
  see"` and marks the entry `needs re-check` (still shown); when every path is unchanged, `last_checked` becomes now,
  at most once a day so searching does not commit on every message. Saving the same text again clears the mark.
  Session start always gives the standing rule right after `second-nature core:`, and once a month lists the core
  files last confirmed (last change in git, or `confirm-core`) over `stillTrueMonths` ago; `confirm-core --file
  NAME` needs the person's "yes still-true NAME", recorded by the message hook. Age alone never hides or deletes anything.
- Change, forget, erase (0015), each checked afterwards and reported as a failure (exit 2) when it did not take:
  `change --subject S --text T --source WHO` replaces by the 0008 rules (a value held for the person is reported as held) and
  returns `old` and `new`, then `get` must give T; `forget --subject S` retires the fact (kept, hidden from search,
  get and promotion; a write `undo` takes back), then no fact may still give the old text (searched with at most
  `maxQueryWords` of its content words, the rarest first, the message search's choice in `record/query.py`, 0035); `erase --subject S` only
  asks (`held`, `question` ending in a line "say: erase <id>"), and `erase --id ID`, only after the person typed "erase
  <id>", deletes the fact file, its writes and questions; removes the entry's exact values (current and history,
  matched whole): an episode line holding one becomes `[erased]`, in any other file the value does; in the person's message
  lines of the saving session's episode and in that session's kept prompts only, each distinctive token of the values
  (6+ characters with both a letter and a digit, not a date or time, held by no other current fact, core file or
  skill) becomes `[erased]` (never a header field or a file name); rewrites the whole git history the same way,
  expires the reflog, prunes, rebuilds the index (a failed rebuild deletes the old index too), then checks contents only: file contents, index rows, blob contents
  and commit messages (never file names or diff headers);
  output `"backup": "none"` (no backup exists yet, 0022). Every other memory stays byte for byte. A value under 4
  characters is refused: it cannot be looked for safely.
- Skills (0031): `save-skill --name N --text T --source WHO` with `--after-task "<task>"` or `--from-person "<the person's
  words>"` (refused with neither; the quote must be 20+ characters found in one of the person's typed prompts of this
  session, and is kept in the header) writes `skills/N.md` on trial until `skillTrialDays` from now; it is a write in `list --session`,
  and `undo --id` retires it (or brings back its earlier text). `list` and session start show a skill write as
  `skill "<name>" (from <source>; after: <task>)` or `(from <source>; the person said: "<quote>")`. Session start lists current skills, name and first
  line; `get-skill --name N` gives one in full.
- Skill trials (0031): `skill-trials` (run by session start) judges each skill on trial whose `trial_until` has
  come: the live corrections whose content words lie at least `correctionMatchThreshold` within the skill's text,
  during the trial against the same length just before it. Fewer or equal: status `kept`. More: status `retire
  proposed` (still in use) and a waiting question (kind `retire-skill`); the person's yes retires it, their no keeps it
  (`confirm`, run by the message hook). Each verdict is given once (`{"lines": [...]}`).
- Checks (0009 steps 3-9, `checking/`): `propose-check --group G --kind code|review|rule --moment pre-tool|stop
  --file PATH --mistake-file M --fix-file F [--model M]` copies the program to `checks/<id>/check.py` with
  `meta.json` (stage `draft`) and the two example hook inputs; the group must hold a caught correction. `--kind
  rule` takes the rule's text from `--file` and proposes it for the core file `rules` (a core proposal, the person's yes
  through `approve-core`), no program. `prove-check --id [--model M]` runs the program on the mistake (must fire)
  and the fix (must not): `proven` true or false, kept in `meta.json` with the model. `approve-check --id` needs
  the person's recorded yes and a proof of the unchanged program: stage `log`. `promote-check --id`: `log` → `warn` once
  `logDays` (7; 0 allowed) have passed since approval; `warn` → `block` only with a new yes from the person, never for
  `kind: review`. `retire-check --id` needs the person's yes. Each yes counts only for the action it was asked for
  (the message hook keeps it in `approvals/<id>.json` with `"action"`: `approve-check`, `promote-check` or
  `retire-check`); any other yes is refused and the stage stays. Each yes is used up by the step it allowed (kept in
  `meta.json` as `answers`). `prove-check` keeps `--model` only when the proof passes. A check waits for the person's yes as a draft, as a code check at `warn`, or when idle; the
  message hook records it only then and gives the agent the command (`checking/asking.py`). `corrections` marks a
  repeated group with no check `needs_check`. `health` adds `broken_checks` (`[{"id", "stage", "why"}]`: check.py
  changed or missing; also a `second-nature: ` line in `lines`); `health --weekly` adds `checks` (per approved
  check, its group's catches per ISO week `before`, from the `checks/before.json` group the same grouping matches,
  and `since` approval) and puts them in the line, beside the checks fired and repeats in the last 7 days.
- Corrections (0009 steps 1-2, 0030): one rule (`catching/catcher.py`) for the end-of-turn hook and `count-before`
  alike. Only the person's own words are caught: never a transcript line flagged `isMeta` or `isCompactSummary`, a prompt
  starting with a prefix of `notPersonPrefixes`, or any prompt of a worker session (its first prompt starts with
  `workerSessionPrefix`). A prompt of the person's is a correction when a `correctionStartMarkers` word opens it or a clause
  (after `. , ! ? ; :`, a dash or a line break; "okay", "ok", "see", "so", "hey", "and" or a `[link]` may come first)
  within its first 60 characters, or a `correctionStrongMarkers` phrase stands anywhere (`|`-joined; case ignored;
  whole words). Its content words are its lower-case words of 3+ letters minus
  `stopWords`; it joins the earliest group whose first correction's content words overlap its own by Jaccard at least
  `correctionMatchThreshold` (0.35), else it starts a group (`group` = its own id). `catch --text T --about A
  [--session S] [--at TIME]` appends it to `corrections/<YYYY-MM>.jsonl` and commits; the same session and text are
  caught once (`"already": true`). `corrections [--repeated]` lists groups (`group`, `count`, `sessions`, `first`,
  `last`, up to 3 `samples`); `--repeated` keeps those seen in `checkAfterSessions` (2) different sessions.
  `catch-sample --n N [--seed S]` gives N catches at random with their groups, for a hand check (0017).
  `count-before --source DIR [--from DAY] [--to DAY]` runs the same rule over saved messages (`*.jsonl` with `at`,
  `session_id`, `text`, `about.agent_said`; one session's identical text is caught once, as by `catch`; the range defaults to the first and last message's day) and writes
  `checks/before.json`: each group with its catches per ISO week, `per_day` (every day of the range, 0 included),
  `empty_days` and `thin_days` (one message); it never reads or writes `corrections/`.

Tests: `python3 -m pytest -q tests`. Lint: `python3 -m pylint --rcfile=pylintrc plugin`.
