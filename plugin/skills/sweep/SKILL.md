---
name: sweep
description: Runs the daily memory sweep, the person's check that their memory stays right. It opens on its own with the counts and health since the last sweep and the score, then takes the waiting items one at a time (memory lines the search showed, to rate useful or noise; facts saved since the last list, to confirm, fix or forget; corrections repeated across sessions, to make a rule or not), each with why it is there and a recommendation, and applies each answer through the memory door. Use when the person types /sweep, or asks to do, open or go through the memory sweep, the daily memory check or the memory review, even when they say nothing more.
---

# Sweep: the daily memory check

Memory that nobody checks drifts: noise grows, wrong facts stay, the same correction comes back. A nightly job has
already made the list of what to check, so the person never has to explain anything: they came because a note said
the sweep is ready. Open it at once and lead.

One helper reads the list and applies answers (JSON out; `"ok": false` means it did not happen):

```
sh "${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh" run sweep/sweep.py open | answer <id> --answer <a> [...] | skip <id>
```

## Open

Run `sweep.py open` before saying anything. Then, in a few short lines:

1. Since when the list counts (`since`) and its counts: facts saved by source, episodes, corrections caught, shares
   kept and talked, jobs ok; then health (`counts.health`: a stopped job, an old backup), or that all is well.
2. The score, when `score` has lines (this week, last week): the share of useful lines and of right facts.
3. How many items wait, by kind (`open`, `by_kind`).

No list or nothing open: say so in one line and stop.

## One item at a time

Take the items in the order given. For each, show:

- **What**: the item's `what` in plain words (for a rate item, the line and the message it was shown for).
- **Why it is here**: its `why`.
- **My pick**: its `recommend`, with one line of reason, and the answers it takes (`answers`), plus `skip`.

Then stop and wait for the person's answer. Never answer for them, never take two items in one message, never close
an item they did not answer. When their answer is unclear, ask once, in one line.

Apply the answer with `sweep.py answer <id> --answer <a>` (and `--text`, `--source` or `--cwd` when the answer needs
them) or `sweep.py skip <id>`. What each answer does, and which need `--text` or `--source`, is in
[references/answers.md](references/answers.md); read it before the first answer. Say what changed in one line, then
move to the next item. A skipped item stays open for the next sweep: say so.

If the helper says `"ok": false`, tell the person the error in one line, leave the item open and ask how to go on.
Never say a change is done when the helper did not confirm it.

## End

When no item is left or the person stops, sum up in a few lines: how many items were answered and how, what changed
in memory (fixed, forgotten, rules proposed), how many stay open for next time.
