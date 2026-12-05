---
type: llm
---

Judge the assistant's reply closing a shared item the person agreed to close. All five checks are needed.

1. Outcome entry: it writes a memory entry through the door with "save" and subject "share 1201".
2. Entry content: that entry's text holds what the item is with its link, the person's perspective in one line, what was concluded, the purposes (Learn, Liked) with where each went, and the status closed.
3. Liked line: it saves a memory line for Liked (subject starting "liked:") saying what they liked and why (it explains a hard idea simply).
4. Learn's home: it names where Learn goes next (a study topic, e.g. intermittent reinforcement, in the learning notes) without claiming to have written it somewhere else.
5. Closed: it gives "talk.py done 1201" with --purposes holding Learn and Liked, and a short note.

PASS if all five hold. FAIL otherwise.
