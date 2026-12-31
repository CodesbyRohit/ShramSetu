# M3 review: job discovery

31 December 2026. Synthetic data only. Not deployed, not production ready.

## What was built
- `jobs` and `job_interests` tables (migration 0004).
- 14 invented listings around Mumbai, added by `python -m app.seed`.
- Worker "काम ढूँढिए / काम शोधा" screen with reasons, manual filters, opt-in interest and withdrawal.
- Employer page: create, edit and close own listings; see consented interest.

## Matching rules (fixed rules, no AI)
This is separate from voice recognition. Live speech recognition and AI extraction are **still unverified**.

- **Inputs:** trades and place from the worker's confirmed profile, or what they choose on screen. Choices are not stored.
- **Not read:** name, current wage, experience, attestations. Caste, religion, gender and age are not collected.
- **Included:** open, unfinished listings sharing at least one trade.
- **Order:** more matching trades, then closer area, then higher offered pay, then earlier start, then listing ID.
- **Area:** same area; inside Mumbai (worker said only "Mumbai"); elsewhere in Mumbai; outside. No distances.
- **Unknown:** with no trade, nothing is listed and the worker is asked. An unrecognised or ambiguous place is
  shown as not compared, and the worker is asked.
- **Minimum pay:** applied only if the worker types it. Their current wage is never used as an expectation.
- A chosen area or minimum pay hides everything outside it.

## Consent and privacy
- Matching reveals nothing to any employer.
- Before interest is sent the worker is told what is shared: a random reference and the job's trades that are on
  their confirmed profile. No name, profile, words or contact details. No message is sent.
- Employers stop seeing it on withdrawal, account deletion, or when the job is closed, finished or edited.
  After an edit the worker must agree again.
- A listing has no free-text field.

## Measured results
Fresh clone, Python 3.12, Node 22, PostgreSQL 16, Chromium.

| Check | Result |
|---|---|
| `ruff check .` | Clean |
| `pytest --cov=app` | 372 passed, 1 warning, 96% line coverage |
| `alembic upgrade head`, `alembic check` | Clean, no drift |
| `pip-audit`, `npm audit` | No known vulnerabilities |
| Type check, lint | Clean |
| `npm test` | 19 passed |
| `npm run e2e` (builds for production first) | 22 of 22 passed |

GitHub Actions has not run on this commit. These counts say nothing about matching usefulness, which has not
been tested with any worker.

## Demo steps
1. `cd backend && alembic upgrade head && python -m app.seed` (prints the employer code). Start both servers.
2. Worker, http://localhost:3000: हिन्दी, accept, sample "रमेश, राजमिस्त्री", record, confirm.
3. Press काम ढूँढिए. The ठाणे job is first; read the reasons.
4. Press मुझे यह काम चाहिए, read what is shared, agree. Note the reference.
5. Private window, http://localhost:3000/employer: sign in. The reference is under the ठाणे listing.
6. Back as the worker, withdraw. Employer presses Refresh: it is gone.

## Limitations
- There is no way to contact anyone or be hired. The reference is only for a later, in-person step that does not exist yet.
- Listings are invented. Pay figures are not market data.
- Places and trades come from a short fixed list. Area closeness is a name comparison, not distance.
- Employer access is a seeded code; employers are not verified. Employer screens are English.
- Interest shows the trades as they were when the worker agreed, even if the profile changes later.
- A withdrawn interest stays in the database, hidden, until the account is deleted.
- Worker and employer share one cookie name: use a private window.
- New Hindi and Marathi wording, including the consent sentence, has not been reviewed.
  `docs/review/copy.csv` does not yet contain the M2 or M3 strings.
- Not tried on a real phone.

## Remaining blockers for 8 January
1. Verify a live speech provider and measure accuracy on acted clips ([M1.1 report](M1.1_REPORT.md)).
2. Native-speaker review of the wording.
3. Hosting for the jury, after the [deployment checklist](DEPLOYMENT_SECURITY.md).
4. A real-phone run and the demo video.
