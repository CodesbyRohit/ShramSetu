# M2 review: employer confirmation

30 December 2026. Synthetic data only. Not deployed.

## Works
- The worker shares one profile line or one wage record. The code lasts 2 days and can be withdrawn.
- The first employer to open a code is the only one who can use it, and can answer once: confirm, dispute or decline.
- The answer is a separate record holding the employer, time, decision and a copy of exactly what was shown.
- If the record changes, old codes stop working and old answers are marked as about an earlier version.
- A one-record code cannot open the whole profile. No employer action writes to claims or wages.
- Worker screens in Hindi and Marathi; employer screen at `/employer`.

## Limits
- "Employer" means anyone holding a seeded access code. The name on a wage record is free text and is not matched to them.
- A confirmation is one person's answer, not proof or a legal verdict.
- The employer screen is English only. New Hindi and Marathi strings are not reviewed.
- Worker and employer use the same session cookie: use separate browsers, or the worker is signed out.
- Withdrawing a code blocks further access. The worker's history keeps answers already given.
- No free-text reason for a dispute. No automated browser test of dispute, decline or the Marathi screens for this feature (dispute is tested in the API).
- Attestations are never edited by the application, but unlike audit events the database does not enforce it.
- Live speech and extraction, voice wage entry, public deployment and real workers remain NO-GO.

## Local preview
Follow the README to start the database, backend and frontend, running `alembic upgrade head` again. Then in `backend`:

    python -m app.seed      # prints the employer access code

Worker: http://localhost:3000. Employer, in a private window: http://localhost:3000/employer.
Make a profile, open the wage register, add a 700 rupee agreement, a day and a payment, press
"मालिक से पुष्टि माँगिए", and enter that code on the employer page. Back on the worker page, reload.
