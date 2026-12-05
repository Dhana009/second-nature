# plugin/statusline

The person's always-on sign that the memory works (decision 0025). It reads the heartbeats in `<home>/health/` directly, with
no door and no hooks, so it still speaks when the plugin's hooks never ran. Staleness is judged by
`memory/heartbeat.py`, as everywhere: a hook is stale only when the event it serves happened without it, so neither a break nor a long session is a stop.

| File | One job |
|---|---|
| `status.py` | Prints one segment: `second-nature ✓ HH:MM` (the newest heartbeat) when nothing is stale, `second-nature ⚠ <job> stale` when something is, `second-nature ⚠ no heartbeat` when there is none; reads Claude Code's status-line JSON on stdin and ignores it; always exits 0 |

Adding it to Claude Code's `statusLine` setting is done at the switch (piece 7), never by the build:
`"statusLine": {"type": "command", "command": "sh \"<plugin>/scripts/hook.sh\" run statusline/status.py"}` (the
plugin's own Python on Mac, Linux and Windows; `python3 <plugin>/statusline/status.py` still works where `python3` is a
real Python). It finds the memory home as
the door does: `SECOND_NATURE_HOME`, else `memoryHome` (default `~/.second-nature/`).
