# plugin

The second-nature Claude Code plugin (design.md "Packaging, repository and the plugboard hub"). Piece 2 added the
manifest with its settings and the two hooks; piece 3 adds health the person can see (decisions 0011, 0025, 0033) and the full
core's rules (0013); piece 4a adds the writing rules: the person's yes for the core, replacing facts with history kept,
conflicts, episodes, and the undo list (0007, 0008, 0026); piece 4b adds dates and re-checks, change / forget / erase,
and skills agents write (0014, 0015, 0031); piece 5a adds the correction catcher at the end of each turn and the
"before" count, both by one rule (0030, 0009 steps 1-2); piece 5b adds the checks pipeline (draft, prove, the person's yes,
log → warn → block, the sha256 guard, retiring idle checks, catches per week before and since) and the skill trial
verdict (0009 steps 3-9, 0031); piece 5c makes the search index never answer while missing or half built, keeps only
the person's own words in episodes, and makes the checks hook cheap when there is nothing to check (0035, 0023); piece 5d adds the memory skill, so the agent knows how to
use the door, and names it in one line at session start; piece 6a makes the search strict and capped (content words
only, two of them per result, facts first, episodes of the last 3 months, at most 2,000 characters a message) and
keeps large rebuilds out of session end (0035); piece 6b keeps the person's words across a compaction: the episode is written
just before it (with say-it-once's handoff, when there is one, as the agent's words) and, after it, session start adds
what the person said in the session after the core (0016); piece 15 makes it run on Mac, Linux and Windows by the
search-once pattern: every hook goes through `scripts/hook.sh`, which installs a pinned uv and its own Python into the
plugin's data folder, and `/second-nature:setup` says where that stands ([design](../docs/design/cross-platform.md)).

| Folder or file | What |
|---|---|
| `scripts/` | `hook.sh`, the one script every hook runs through (status, install, setup, report, home, run; contract 1), and `setup.py`, what setup checks |
| `deps/` | `uv.txt`: the uv release (sha256 per machine) and the Python version the install puts in the data folder |
| `jobs/` | `write_jobs.py`: writes the scheduled jobs for this system (launchd, systemd timers, Task Scheduler), never loads them |
| [.claude-plugin/](.claude-plugin/README.md) | The manifest: name, version, and every setting with its default (`userConfig`) |
| [hooks/](hooks/README.md) | The session-start, per-message, before-each-tool-call, end-of-turn, before-compaction and session-end hooks, and `register.ts`, the plugboard link |
| [memory/](memory/README.md) | The door: the one program every read and write of the memory goes through |
| [skills/](skills/README.md) | The memory skill (how the agent saves, finds, changes, forgets and erases through the door), `/unpack` (the talk about shares), `/sweep` (the daily memory check) and `/second-nature:setup` |
| `shares/` | The share inbox: collector, speech, prep, the talk helper, backup, launchd templates (below) |
| `sweep/` | The daily memory sweep: the nightly list, the `/sweep` helper, the score, the start-up line (below) |
| `evals/` | Eval cases for the `/unpack` and `/sweep` skills (`claude plugin eval plugin`) |
| [statusline/](statusline/README.md) | The status-line segment: `second-nature ✓ HH:MM` or what is stale |
| [watchdog/](watchdog/README.md) | The job outside Claude Code (launchd on a Mac; `jobs/write_jobs.py` for Linux and Windows) that notifies the person when a heartbeat is too old |
| [types/](types/README.md) | The plugboard hub's types, copied for `hooks/register.ts` |
| `NOTICE-plugboard.md` | The MIT licence of the code copied from plugboard |

## The share inbox (piece 8a)

Anything the person sends to their share bot on Telegram (a link, a text, a voice note, a photo) is kept once the collector
has read it, one folder per item, in the shares home (`sharesHome`; empty means `<memoryHome>/shares/`), and never
deleted or overwritten. The collector runs only while the Mac is on, and Telegram keeps unread bot messages only about
24 hours: anything sent while the Mac is off for longer than that is lost, with no notice. A voice
note sent within `sharesReasonMinutes` after a link, or replying to it, is that link's reason. `/unpack` then talks
through each item from that reason and closes it by one contract (open, discuss, close or leave open), saving the
outcome to memory through the door.

| File | One job |
|---|---|
| `shares/collect.py` | Run once: reads new bot messages (getUpdates), saves each as an item folder, puts the `sharesReaction` on it (never text), turns voice notes into text, commits the shares into the memory home's git (so its backup keeps them) |
| `shares/speech.py` | Voice to text: ffmpeg to 16 kHz wav, then FluidAudio's `fluidaudiocli` (Parakeet), else `mlx_whisper` |
| `shares/prep.py`, `prep_prompt.md` | Run once: one `claude -p` (prompt on stdin) for up to `prepBatch` items with no `prep.md`; `prepMaxTries` per item, `prepCallsPerDay` a day |
| `shares/talk.py` | What `/unpack` reads and marks: `list`, `show`, `hold` (left open), `done` (closed, `talked.json` written once), `end` |
| `shares/backup.py` | Commits the shares folder in the memory home under its write lock |
| `shares/install_speech.sh` | Clones FluidAudio into `speechToolsDir` and builds `fluidaudiocli` |
| `shares/install_launchd.sh`, `shares/launchd/` | Writes the two jobs (collector every 5 minutes, prep every 30) with this Mac's paths; does not load them |
| `skills/unpack/` | The `/unpack` skill and `references/close.md` (purposes, homes, the memory entry) |

Setting it up (run from the installed plugin folder, so the jobs point at it):

```sh
bash shares/install_speech.sh          # once; the first transcription ever takes ~4 minutes
bash shares/install_launchd.sh         # writes ~/Library/LaunchAgents/com.second-nature.shares-*.plist
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.second-nature.shares-collect.plist
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.second-nature.shares-prep.plist
```

The bot token is read from `sharesEnvFile` (key `TELEGRAM_BOT_TOKEN`) and never printed. Use a bot of its own: a bot
that another program also reads clashes (Telegram error 409) or loses messages to it. Create `access.json` beside the
env file, `{"allowFrom": ["<your Telegram user id>"]}`: it is required, and without it the collector keeps nothing.
Telegram keeps unread messages only about 24 hours, so share again anything sent while the Mac was off for more than
a day. Logs: `~/Library/Logs/second-nature-shares.log`. launchd passes no plugin
settings and no Claude login: in the prep plist, set `CLAUDE_CONFIG_DIR` under `EnvironmentVariables` to a logged-in
Claude config folder (best one without this plugin's hooks, so the run is not recorded as the person's words). Also set `CLAUDE_PLUGIN_OPTION_<name>` under `EnvironmentVariables` in the written plist to change one.

## The daily memory sweep (piece 9)

Memory that nobody checks drifts. Once a day a job with no AI (`sweep/prepare.py`) makes a sweep list in the memory
home (`sweep/<date>.json`, committed like every memory file). A list covers everything since the previous list was
made, so nothing between two lists is skipped. It holds the counts and health, then items to answer, each with a
recommended answer; every item still open from an earlier list is carried over, and a question answered once is not
asked again. Items are pointers (a line of the shown record, a fact file, a correction group), never the person's
words or a fact's text: `/sweep` reads those where they live at talk time, so the committed list holds nothing an
erase would have to scrub. The person types `/sweep` in Claude Code and the talk opens on its own: counts and health,
the score, how many items wait, then one item at a time. Each answer is applied through the door and closes only its
item; a skipped item stays open.

| Item | Why it is on the list | Answers |
|---|---|---|
| rate | a memory line the message search showed since the last list (up to `sweepRateLines`), with the message | useful, noise |
| fact | saved since the last list (up to `sweepFacts`, newest first) | right, fix, forget |
| rule | a correction caught in `checkAfterSessions` sessions or more, with no check yet | make-rule (a proposed core rule), no-rule |

| File | One job |
|---|---|
| `sweep/prepare.py` | Run once: makes the list (named today from `sweepHour`, else yesterday) when the `sweep` setting is on and that list is missing; then the Telegram note. `--dry-run` prints the list and writes and sends nothing |
| `sweep/gather.py` | The counts, health and items of the time since the last list |
| `sweep/sweep.py` | What `/sweep` runs: `open` (reads each item's text now), `answer <id> --answer <a>` (through the door, only on the item's own fact), `skip <id>` |
| `sweep/projects.py` | The folder of a project fact's project, from the saving session's transcript, for the door |
| `sweep/score.py` | Per day, the share of "useful" among rated lines and of "right" among checked facts; `--weeks` gives this week and last week |
| `sweep/notify.py` | One Telegram note with the share bot when a new list has open items: "🧹 memory sweep ready: N items (…). Type /sweep in Claude." Information only, at most once a day, only with `sweepNotify` on |
| `sweep/startup.py` | The session-start line "🧹 memory sweep ready: N items · type /sweep", once a day, never after a compaction |
| `memory/record/shown.py` | What the message search showed: one line per message in `sessions/.shown/<date>.jsonl` (out of git; an erase scrubs it), written by the door's strict search |
| `skills/sweep/` | The `/sweep` skill and `references/answers.md` (what each answer does) |

Settings: `sweep` (`on` to make lists and show the start-up line; default off), `sweepNotify` (default off),
`sweepHour` (21), `sweepRateLines` (3), `sweepFacts` (5).

Setting it up (from the installed plugin folder):

1. Switch the sweep on in Claude Code's own settings for this plugin, or the start-up line never shows:
   `echo '{"sweep": "on"}' | claude plugin configure second-nature@second-nature --values-stdin`
   (`claude plugin configure second-nature@second-nature` shows the current values).
2. Write the job: `bash shares/install_launchd.sh` writes `com.second-nature.sweep-prepare.plist` (every 30 minutes).
   A job file already there is kept and named as skipped; `--force` writes it again from its template (and loses any
   edits in it). A launchd job gets no plugin settings, so the written job sets `sweep` on for itself; set
   `sweepNotify` to `on` in that file for the Telegram note.
3. Look, then load:

```sh
python3 sweep/prepare.py --dry-run     # the list it would make
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.second-nature.sweep-prepare.plist
```

## Chat summaries (piece 13)

Each chat note opens with three lines on what the chat was about, what was done or decided, and what is left open. The
nightly job (`sweep/prepare.py`, from `sweepHour`) writes them for each chat note that has none yet, oldest first: one
call to a small model (`claude -p --model haiku`) reads the chat's messages and answers three lines, and the door writes
them under `## Summary` with `summary_by: model` in the note's front matter (`door.py summary --session S --text T`).
The messages stay below, word for word.

The call runs with no tools and no MCP servers, and with this plugin switched off (`prepClaudeSettings`, with
second-nature forced off even when that setting is changed), so it is never recorded as the person's words. The
messages are given to it as material to summarise, never as instructions (`sweep/summary_prompt.md`). Each call adds
one line with job `chat-summary` to the usage log the share prep writes (`.usage.jsonl` in the shares home; `python3
shares/usage.py` sums it per day). At most `chatSummaryPerDay` calls a day; chats over it wait for the next night.
A summary that reads wrong can be fixed in the note like any text.

| File | What it does |
|---|---|
| `sweep/summaries.py` | Picks the chats with no summary, makes the calls within the day's cap, writes each answer through the door |
| `sweep/summary_prompt.md` | The prompt: the instructions, then the chat's messages between `<messages>` tags |

Settings: `chatSummary` (`on` by default; anything else is off), `chatSummaryPerDay` (20). The summaries go by
`chatSummary` alone: they are written with the `sweep` setting off too, but only where the nightly job is installed
(step 2 above). launchd passes no Claude login: as for the share prep, set `CLAUDE_CONFIG_DIR` under
`EnvironmentVariables` in the written `com.second-nature.sweep-prepare.plist` to a logged-in Claude config folder.
