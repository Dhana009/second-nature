# plugin/memory/record

What the memory home stores and how it is read back. Only the door (`../door.py`) writes these files, under its lock.

| File | One job |
|---|---|
| `facts.py` | The fact file format: header, current value, `## History` with one JSON line per older or waiting value; slugs, file names, one-off files |
| `episodes.py` | The episode file format: a session's header, the person's typed messages raw and in order, its writes, and say-it-once's handoff when there is one (`## Handoff (say-it-once)`, each line quoted, marked as the agent's words; never indexed as the person's, 0016, 0023); writing an episode whole or not at all (a temporary file in the same folder, then a rename), telling such a temporary file apart and removing those a killed door left (0023); the latest episode of a project |
| `handoffs.py` | Reads say-it-once's handoff for a session (`<sayItOnceHandoffs>/<session>.md`), when that plugin wrote one (0016) |
| `writes.py` | Each session's writes (`writes/<session>/<id>.json`), for `list` and `undo` |
| `ids.py` | Ids the person types (`yes <id>`, `undo <id>`): made, checked and found in a message |
| `core.py` | The core as it loads: every `core/*.md` in name order, whole, never cut (0006); its size and warning (0013) |
| `prompts.py` | The person's typed prompts of each session (`sessions/<session>/prompts.jsonl`), kept by the message hook, read by `save-skill --from-person` and by `end-session` / `save-episode` without a transcript, scrubbed by erase, deleted at session end once the episode is written (0031, 0023) |
| `skills.py` | The skill file format (`skills/<name>.md`: header with source, task or the person's word, status `trial`, then `kept` or `retire proposed`, `retired`; `trial_until`), replacing and undoing a skill, the current skills (0031) |
| `git_history.py` | Rewrites the home's whole git history through a function (fast-export, fast-import; each file version is scrubbed knowing its path), then expires the reflog and prunes; reads back blob contents and commit messages for the check after erase (0015) |
| `index.py` | The SQLite FTS5 search index in `.index/` (tables `facts` and `episodes`, and `days` for each episode day's first row), derived from the fact and episode files and rebuilt from them (0010); a rebuild is swapped in only when complete, and a missing or broken index is reported, never answered from; a search asks FTS5 for entries holding enough of the words, facts first, recent episodes only (0035) |
| `query.py` | What the message hook's search uses (0035): a prompt's content words (every word not in `stopWords`), the words it searches with (at most `maxQueryWords`, the rarest, chosen in `rarest`, which `forget`'s after-check uses too; a word held by more than `commonWordShare` of the rows only beside a rarer one), how many an entry must hold (`minMatchWords`; `holds_enough` applies the same rule to Unfold's ideas, 0038), and the first day of the episodes searched (`episodeSearchMonths`); the door's own search keeps every word (`plain_words`) |
