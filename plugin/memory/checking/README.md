# plugin/memory/checking

Checks made from the person's repeated corrections (decision 0009, steps 3-9). The door's `propose-check`, `prove-check`,
`approve-check`, `promote-check` and `retire-check` write them; the `run_checks` hook runs them; session start,
`health` and the watchdog report them.

| File | One job |
|---|---|
| `store.py` | A check's files in the memory home (`checks/<id>/`: `check.py`, `meta.json`, `mistake.json`, `fix.json`, `fires.jsonl`), its stages and kinds |
| `guard.py` | Whether a check is intact (check.py's sha256 matches `meta.json`), the broken ones, the line that names one (step 7) |
| `runner.py` | Runs one check program on one hook input; a program that fails or prints no answer is said, never read as "not fired" |
| `rollout.py` | The next stage `promote-check` may move a check to, or why not: log → warn after `logDays`, warn → block with the person's yes, never for a review (step 6) |
| `idle.py` | A running check with no fire for `retireAfterMonths` (step 8) |
| `asking.py` | What the person's yes to a check's id lets run now: `approve-check`, `promote-check` or `retire-check` (steps 5, 6, 8) |
| `notices.py` | Session-start lines: repeated corrections with no check (agent only, with the `propose-check` command), idle checks proposed for retirement, checks to prove again on this session's model |
| `measure.py` | Per approved check, its group's catches per ISO week before (`checks/before.json`) and since approval; checks fired and repeats in the last 7 days (step 9) |

A check program reads Claude Code's hook JSON on stdin and prints `{"fired": true|false, "why": "..."}`. Kinds:
`code` (a mechanical mistake), `review` (a second model's judgement; it warns and never blocks), `rule` (a written
rule: a proposed core change, no program). Moments: `pre-tool` (PreToolUse) and `stop` (Stop).
