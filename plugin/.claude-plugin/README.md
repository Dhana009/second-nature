# plugin/.claude-plugin

The plugin manifest Claude Code reads.

| File | Holds |
|---|---|
| `plugin.json` | Name, version, description, and `userConfig`: every setting with its default (design.md "Default settings", decision 0034) |

The settings and their defaults:

| Setting | Default | Decided in |
|---|---|---|
| `memoryHome` | `~/.second-nature/` | 0010 |
| `coreLimit` | 10000 characters | 0006 |
| `linesPerMessage` | 5 | 0006 |
| `minMatchWords` | 2: a memory reaches a message only when it holds this many different content words of it (all, when it has fewer) | 0035 |
| `relativeScore` | 0.7: the message hook keeps a fact only when its bm25 score is at least this share of the best fact's, an episode only when at least this share of the best episode's | 0035 |
| `subjectWeight` | 5: bm25 counts a word in a memory's subject (its short name) this many times one in its text | 0035 |
| `maxQueryWords` | 12: the message hook searches with at most this many content words, the rarest in the memory | 0035 |
| `commonWordShare` | 0.05: a word held by more than this share of the index's rows never finds a memory on its own in the message hook | 0035 |
| `episodeSearchMonths` | 3: each message searches the episodes of the last this many months; `search --all-time` searches older ones | 0035 |
| `lineChars` | 300: an episode line shows at most this many characters of the person's message, then `…` and the door command that shows it whole; a fact is never cut | 0035 |
| `promptChars` | 2000: the most characters of memory one message gets, header included; a fact that does not fit is left out whole and the last line says how many were left out | 0035 |
| `rebuildInHookFiles` | 2000: session end rebuilds a missing or broken index only while the store holds at most this many files | 0035 |
| `promoteAfterProjects` | 2 | 0012 |
| `hookStaleMinutes` | 60 minutes: a hook is stale when the event it serves (a session beginning, a message sent) happened this long after its heartbeat; the watchdog when its heartbeat is this old | 0011, 0025 |
| `transcriptDirs` | `~/.claude/projects`: folders of session transcripts (`*.jsonl`), joined by `:` | 0011 |
| `activityCacheSeconds` | 60: how long the session-activity answer is reused before the transcripts are read again; 0 never reuses it | 0011 |
| `weeklyStaleHours` | 24 hours after the weekly run is due (7 days after its last run) | 0011 |
| `coreWarnPercent` | 80: the core warning shows from this percent of `coreLimit` | 0013 |
| `questionsPerDay` | 3: the most waiting questions shown to the person a day, at session start | 0008 |
| `stillTrueMonths` | 3: a core file not confirmed for this many months is on the monthly "still true?" list | 0014 |
| `skillTrialDays` | 14: a new skill is on trial this long (`trial_until` in its header) | 0031 |
| `notPersonPrefixes` | `You are working inside Orca\|[SCHEDULED TASK\|...\|Supervise`: a prompt starting with one of these is not the person's words and is never caught | 0030, 0009 |
| `notDjPrefixes` | the same as `notPersonPrefixes`: its old name, read only when it is set and `notPersonPrefixes` is not (piece 14) | 0030 |
| `personName` | empty: the plugin then says "the person"; when set, a new chat's messages heading and a memory line's "(<name>'s words, ...)" use it (piece 14) | piece 14 |
| `workerSessionPrefix` | `You are working inside Orca`: a session whose first prompt starts with this is a worker's; none of its prompts is caught | 0030, 0009 |
| `correctionStartMarkers` | `no\|no,\|nope\|don't\|do not\|never\|stop\|wrong\|wait\|not that`: a correction when one opens the prompt or a clause in its first 60 characters | 0030, 0009 |
| `correctionStrongMarkers` | `i told you\|i already told\|i said\|not like that\|why did you\|...\|i asked you`: a correction wherever one stands | 0030, 0009 |
| `stopWords` | common English function words, fillers (okay, yeah, like, really, ...) and the common 1- and 2-letter words (a, i, an, as, ..., ok, hi, oh, um), joined by `\|`: left out when two corrections are compared and when a message searches the memory | 0030, 0009, 0035 |
| `correctionMatchThreshold` | 0.35: two corrections are the same when their content words overlap this much (Jaccard), against a group's first | 0030, 0009 |
| `checkAfterSessions` | 2: a correction caught in this many different sessions is listed as repeated | 0009 |
| `logDays` | 7: an approved check only logs its fires this many days before `promote-check` may make it warn; 0 allowed (`"min": 0`) | 0009 |
| `retireAfterMonths` | 3: a running check with no fire for this many months is proposed to the person for retirement | 0009 |
| `notifyCommand` | macOS `osascript ... display notification`; gets the title and message as its last two arguments | 0025 |
| `compactChars` | 3000 **(guess, settled at piece 7)**: after a compaction, session start adds at most this many characters of what the person said in the session; an entry that does not fit is left out whole and a last line says how many | 0016 |
| `sayItOnceHandoffs` | `~/.claude/say-it-once`: say-it-once's handoff folder; a `<session id>.md` there is kept in that session's episode as the agent's words | 0016 |

Claude Code passes a value set in `/config` (or on the plugboard hub) as the env variable
`CLAUDE_PLUGIN_OPTION_<name>`; `plugin/memory/settings.py` is the one reader. A value that cannot be read counts as
unset, so the default applies; a number must be above 0, or at least the entry's `min` when it names one. `SECOND_NATURE_HOME` overrides `memoryHome` (tests use it), and
`SECOND_NATURE_NOTIFY_CMD` overrides `notifyCommand` and `SECOND_NATURE_TRANSCRIPT_DIRS` overrides `transcriptDirs`
(tests use both, so no real notification is sent and no real transcript is read). `transcriptDirs`, `notPersonPrefixes`, the two marker lists and `stopWords` are strings (parts joined by `:` or `|`), not
lists, because Claude Code's manifest allows only string, number, boolean, directory and file settings. The status line
and the watchdog run outside the plugin's hooks, so Claude Code passes them no `CLAUDE_PLUGIN_OPTION_<name>`: they use
the defaults unless those variables are set in their own environment.
