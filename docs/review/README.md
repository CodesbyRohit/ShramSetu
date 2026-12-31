# Language review and clips (Dwijesh)

Status: **not started.** Every line is *review-ready*, not approved. Nothing here has been checked by a native speaker.

**1. Words on the worker screens.** Open `copy.csv` and fill the last three columns. Start with the rows marked `1 consent and sharing`. X and Y stand for amounts or names. Judge it as a worker would hear it read aloud: simple, spoken, polite. Two lines changed on 31 Dec 2026 and need particular care: the consent point about what is stored, and `wages.note`.

**2. Employer screens.** `employer.csv`. These screens are in English only; say if an employer would not understand a line. Trade names and dates on them appear in Hindi.

**3. Test clips.** Open `clips.csv`. There are 14 invented scripts, 7 in each language.
- Correct any script or expected value that is wrong or unnatural.
- Have at least 3 different people read them. They must agree to the recording being sent to the speech company. Use acted voices only, no real worker's story.
- Speak naturally. Record a few near traffic or a fan.
- Save as `hi-01.webm`, `mr-03.m4a` and so on. Under 29 seconds, and kept **outside** the git repository.

**4. Hand back** the sheets (saved as CSV UTF-8) and the clips folder. Rohit copies corrections into `frontend/lib/i18n.ts` (bumping the consent version if consent wording changes) and `backend/eval/make_clips.py`, sets `reviewed_by`, and runs the evaluation in `docs/M4_REVIEW.md`.

Regenerate with `node scripts/make-review-pack.ts`. It keeps filled cells and stops rather than discard a judgement on text that has since changed.
