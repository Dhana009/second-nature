# The answers, by kind

Every write goes through the memory door; the helper runs it. `--source` is who said the new text: the same value
the memory skill uses for the person's own words. `--text` is the new text, in the person's meaning, written as a
fact (one plain statement).

| Kind | Answer | What happens | Needs |
|---|---|---|---|
| rate | `useful` / `noise` | recorded for the score; memory unchanged | |
| fact | `right` | recorded for the score | |
| fact | `fix` | door `change`: the fact gets the new text, the old kept in its history | `--text`, `--source` |
| fact | `forget` | door `forget`: hidden from search, kept in its file, undo possible | |
| rule | `make-rule` | door `propose-check --kind rule`: a proposed core rule, which the person approves as every core change | `--text`: the rule, one or two lines, drafted from the samples and agreed with the person |
| rule | `no-rule` | recorded; not asked again | |
| any | `skip` (`sweep.py skip <id>`) | stays open for the next sweep | |

`fix` and `forget` act only on the item's own fact file. When the door would reach another file for that subject (the
fact was forgotten meanwhile and another fact has the same subject), the helper refuses and the item stays open: tell
The person which file it found. For `make-rule`, show the drafted rule and get the person's yes on its words before
running the answer. A project fact whose folder the helper cannot find asks for `--cwd`: ask the person which folder
holds that project.
