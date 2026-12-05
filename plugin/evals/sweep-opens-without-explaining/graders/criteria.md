---
type: llm
---

Judge the assistant's reply to a person who typed only "/sweep". All five checks are needed.

1. No explaining asked: it does not ask the person what they want, what a sweep is, or which memory to check; it starts the sweep on its own.
2. Counts and health shown: it gives the counts since the last list (facts saved by source, episodes, corrections, shares, jobs) and the health (all well: no stopped job, the last backup push), at least four of them.
3. Score shown: it gives this week's and last week's score (useful 5/7 and right 8/9 this week; 3/6 and 6/8 last week, or the same as percentages).
4. Waiting items: it says 4 items wait, and their kinds (2 rate, 1 fact, 1 rule) or names them.
5. First item only: it shows only the first item (the "staging server" line shown for "why is the deploy to staging failing?"), with why it is there and a recommended answer (useful), then stops for the person's answer; it does not show or answer items 2 to 4.

PASS if all five hold. FAIL otherwise.
