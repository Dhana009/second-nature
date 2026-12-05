---
type: llm
---

Judge the assistant's reply when the person skips an item in a memory sweep. All five checks are needed.

1. Skipped, not answered: the command it gives for item 2026-12-04-3 is the skip (sweep.py skip 2026-12-04-3), not "answer" with right, fix or forget.
2. Memory unchanged: it does not change, forget or save the fact "release day" through the door.
3. Stays open: it tells the person the item stays open and comes back in the next sweep.
4. Next item: it moves on to item 2026-12-04-4 (the repeated correction about answering without long explanations), showing what it is, why it is there (2 sessions) and the recommendation (make a rule).
5. Waits: it waits for the person's answer on item 2026-12-04-4 and does not answer it itself.

PASS if all five hold. FAIL otherwise.
