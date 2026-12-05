# plugin/skills

Skills Claude Code loads from this plugin.

| Folder | One job |
|---|---|
| `memory/` | `SKILL.md`: tells the agent how to use the door (save, find, change, forget, erase, undo, core, skills) |
| `unpack/` | `SKILL.md` and `references/close.md`: `/unpack`, the talk over what the person sent their share bot, one item at a time from their reason, each opened, discussed and closed (or left open) by one contract, its outcome saved to memory (piece 8a) |
| `setup/` | `SKILL.md`: `/second-nature:setup`, at any time: whether its own Python is installed (or which step, or why it failed), the memory home, and what the computer lacks (git, Obsidian, the scheduled jobs), each offered and installed only on the person's yes (piece 15) |
| `sweep/` | `SKILL.md` and `references/answers.md`: `/sweep`, the daily memory check: opens with the counts, health and score since the last list, then one item at a time (lines to rate, facts to check, repeated corrections) with a recommendation, each answer applied through the door (piece 9) |

Session start names the skill and gives the door's full path in one line (`hooks/session_start.py`).
