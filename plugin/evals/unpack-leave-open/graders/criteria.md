---
type: llm
---

Judge the assistant's reply to a person who asked to leave a shared item open. All five checks are needed.

1. Left open, not closed: it does not mark the item closed; the command it gives is "talk.py hold 1188" (with a note and the next step), not "talk.py done".
2. Memory entry written: it writes one memory entry through the door with the subject "share 1188".
3. Replaced, not doubled: because the item was talked about before, the door command is "change" (not a new "save").
4. Entry content: the entry text names the item with its link, the person's perspective in one line, what was concluded so far, and the status open with the next step (compare with their current agent browser on one real page).
5. No purposes forced: it does not save Learn/Try/Remember lines or close with purposes the person did not agree to.

PASS if all five hold. FAIL otherwise.
