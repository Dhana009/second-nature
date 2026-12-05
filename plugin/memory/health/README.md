# plugin/memory/health

Whether the memory's jobs still run, and the weekly line (decision 0011). Read by the door, the hooks, the status line
and the watchdog.

| File | One job |
|---|---|
| `heartbeat.py` | Heartbeats: writes a job's "last worked at", reads them all, judges each stale (hooks by the events they serve: `session_start` by sessions begun; `search_on_prompt` by the person's messages; `catch_on_stop` and `run_checks`, which beat during or at a turn's end, each only when the person's newest message is older than `hookStaleMinutes` and its heartbeat older than that message; with no heartbeat it is a job never seen, not stale; `pre_compact` only when a compaction happened, stale when the newest compaction summary is more than `hookStaleMinutes` newer than its heartbeat), words the stale line; the one place every reader judges staleness |
| `activity.py` | Session activity from Claude Code's transcripts: when a session last began, when the person last sent a message, when a session was last compacted (its newest `isCompactSummary` line); cached for `activityCacheSeconds` (0: never reused) |
| `weekly.py` | The weekly health line: core size against its limit, fact questions waiting for the person, checks fired and repeats in the last 7 days (`checking/measure.py`); keeps the latest line until one session start has shown it |
