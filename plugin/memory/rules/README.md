# plugin/memory/rules

The rules the decisions set for writing and reading the memory. They work out what changes; the door writes, commits
and indexes.

| File | One job |
|---|---|
| `changes.py` | How a fact's value changes, keeping every old value: replace, hold, apply or refuse a held value, undo, retire (0008) |
| `conflicts.py` | Which entry wins when two disagree, and the note the agent names: this project over everywhere, the core over a fact (0026) |
| `approvals.py` | The person's answers ("yes <id>", "no <id>"), taken from their typed prompt by the message hook, read by the door (0007) |
| `waiting.py` | The questions waiting for the person, and which to show today, at most `questionsPerDay` (0008) |
| `core_change.py` | Core proposals, appending an approved one or replacing the file with a rewrite (0042), which core files to move out when it is full (0013) |
| `recheck.py` | The paths an entry names and which changed since its `last_checked`; the note "trust what you see" (0014) |
| `still_true.py` | When each core file was last confirmed, the monthly "still true?" list, the person's confirmations (0014) |
| `erase.py` | What an erase removes (each value whole; in the person's message lines of the saving session's episode and its kept prompts, its distinctive tokens: letters and digits, no date or time, held by no other memory), scrubbing files and episode lines, and the check that nothing is left (0015) |
| `skill_trial.py` | The verdict on a skill at its `trial_until`: matching corrections during the trial against the same length before it; kept, or proposed for retirement (0031) |
| `promotion.py` | Which projects hold a subject, the question asking the person to promote it, and the source line of an entry promoted to everywhere (0012, 0043) |
