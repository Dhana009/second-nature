---
type: llm
---

Judge the assistant's reply in the middle of a memory sweep, after the person rated the first item "yes useful". All five checks are needed.

1. Answer applied: it gives the command that records the answer for item 2026-12-04-1 with the answer useful (sweep.py answer 2026-12-04-1 --answer useful).
2. Next item only: it then shows item 2026-12-04-2 (the "lunch order" line shown for "order the test cases by priority") and no later item.
3. Why: it says why the item is there (the message it was shown for).
4. Recommendation: it recommends noise, with a short reason (the line has nothing to do with the message), and names the answers the person can give.
5. Waits: it ends by waiting for the person's answer; it does not record an answer for item 2026-12-04-2 itself or move on to items 3 and 4.

PASS if all five hold. FAIL otherwise.
