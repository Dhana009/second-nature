# plugin/memory/catching

The person's corrections, caught by code at the end of each turn and counted (decisions 0030, 0009 steps 1-2). One rule
catches and groups them, used by the live catch and by the "before" count alike, so before and after are fair.

| File | One job |
|---|---|
| `catcher.py` | The one rule: only the person's own words (no `notPersonPrefixes` prefix, no prompt of a worker session, whose first prompt starts with `workerSessionPrefix`); a correction when a `correctionStartMarkers` word opens the prompt or a clause in its first 60 characters, or a `correctionStrongMarkers` phrase stands anywhere (case ignored, whole words); its content words (3+ letters, minus `stopWords`); grouping by Jaccard overlap with each group's first correction, at least `correctionMatchThreshold` |
| `catches.py` | The live catches in `<home>/corrections/<YYYY-MM>.jsonl` (`{"id","at","session","project","text","about","group"}`): read back, grouped (sessions, count, first, last, up to 3 samples), sampled for a hand check (0017) |
| `before.py` | The "before" count over a folder of saved messages: groups with catches per ISO week, the per-day message count, empty and thin days, for `<home>/checks/before.json`; one session's identical text counted once, as the live catch does; never touches `corrections/` |

The door (`../door.py`) writes: `catch` appends a catch under its lock and commits it (the same session and text are
caught once); `count-before` writes and commits `checks/before.json`.
