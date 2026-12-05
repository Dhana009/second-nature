# plugin/watchdog

The job outside Claude Code that tells the person when a part of second-nature has stopped, even with no session open
(decision 0025). It writes its own `watchdog` heartbeat, so its own stop shows on the status line.

| File | One job |
|---|---|
| `watchdog.py` | When the weekly run is due (no `weekly` heartbeat, a failed one, or one older than 7 days), runs the door's `health --weekly`, sends its line, and only then writes the `weekly` heartbeat (`ok: false` and tried again next run when sending fails); reads the heartbeats, judged by `memory/heartbeat.py` (a hook is stale only when the event it serves happened without it); for each stale job runs the notify command once (`SECOND_NATURE_NOTIFY_CMD`, else the `notifyCommand` setting) with the title and the stale line as its last two arguments; not again until that job is fresh (`<home>/health/.notified.json`); a broken check (its `check.py` changed or missing, `memory/checking/guard.py`) the same way, once until it is mended; never about itself; when the search index is missing or broken, runs the door's `reindex` (one of the places it is rebuilt, with `reindex`, session end, erase and a new home's empty index; 0035); writes the `watchdog` heartbeat, `ok: false` and exit 1 when a notification or the reindex failed |
| `com.second-nature.watchdog.plist` | The launchd template: runs `watchdog.py` every 15 minutes and at load, logging to `~/Library/Logs/second-nature-watchdog.log` |

## Installing it (piece 7, the switch; not done by the build)

```sh
PLUGIN=/path/to/second-nature/plugin
PYTHON=/usr/bin/python3   # or the plugin's own: <its data folder>/venv/bin/python
sed -e "s#__PLUGIN_ROOT__#$PLUGIN#g" -e "s#__HOME__#$HOME#g" -e "s#__PYTHON__#$PYTHON#g" \
  "$PLUGIN/watchdog/com.second-nature.watchdog.plist" > ~/Library/LaunchAgents/com.second-nature.watchdog.plist
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.second-nature.watchdog.plist
```

Remove it with `launchctl bootout "gui/$(id -u)/com.second-nature.watchdog"` and delete the file. launchd passes no
plugin settings: the watchdog uses the defaults (memory home `~/.second-nature/`, transcripts `~/.claude/projects`)
unless `SECOND_NATURE_HOME`, `SECOND_NATURE_TRANSCRIPT_DIRS` or
`CLAUDE_PLUGIN_OPTION_<name>` is set under `EnvironmentVariables` in the installed plist.
