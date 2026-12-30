# Language review and clips (Dwijesh)

Status: **not started.** Nothing in this folder has been reviewed by a native speaker.

**1. Words on the screen.** Open `copy.csv` in Excel or Google Sheets and fill the last three columns. X and Y stand for amounts or names. Judge it as a worker would hear it read aloud: simple, spoken, polite.

**2. Test clips.** Open `clips.csv`. There are 14 invented scripts, 7 in each language.
- Correct any script or expected value that is wrong or unnatural.
- Have at least 3 different people read them. They must agree to the recording being sent to the speech company. Use acted voices only, no real worker's story.
- Speak naturally rather than reading stiffly. Record a few near traffic or a fan.
- Save as `hi-01.webm`, `mr-03.m4a` and so on. Keep them under 29 seconds, and **outside** the git repository.

**3. Hand back** both sheets and the folder of clips. Rohit copies corrections into `frontend/lib/i18n.ts` and `backend/eval/make_clips.py`, sets `reviewed_by`, and runs the evaluation in `docs/M1.1_REPORT.md`.
