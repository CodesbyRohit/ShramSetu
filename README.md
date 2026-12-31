# ShramSetu

**Voice-first work records, wage transparency and local job discovery for daily-wage workers.** A Hindi/Marathi prototype by Team RippleEffect, shortlisted for Round 2 of Bharat AI Launchpad — SIIF 2027.

## Prototype at a glance

- **Worker-controlled work profile:** record or type a description, review extracted facts, confirm the record and recover or delete the profile.
- **Wage register:** track daily rates, days worked and payments; calculate the outstanding amount with exact arithmetic.
- **Employer attestation:** share an individual record, request a confirmation or dispute, and retain version-specific history.
- **Job discovery:** browse fictional local listings, understand rule-based match reasons, and express or withdraw interest. This is not automated hiring or worker ranking.

## Milestone tracker

| Milestone | Status | Delivered |
|---|---|---|
| M0 — Foundation | Complete | Scope, architecture, data model and implementation plan. |
| M1 — Voice profile | Complete (offline demo) | Hindi/Marathi record-to-reviewed-profile flow, consent and role separation. Live speech is not validated. |
| M1.1 — Grounding and recovery | Complete (offline demo) | Parser fixes, evidence checks, recovery, typed wage register and evaluation fixtures. |
| M2 — Wage verification | Complete (offline demo) | Scoped share codes, employer confirmation/dispute and worker-visible history. |
| M3 — Job discovery | Complete (offline demo) | 14 synthetic jobs, transparent matching, opt-in interest and withdrawal, demo employer listing management. |
| M4 — Evaluation and hardening | Partial | Hardening and review materials done. Live Hindi/Marathi validation (one Hindi ASR smoke test so far), native-speaker review and real-phone testing are pending. See [M4 review](docs/M4_REVIEW.md). |
| M5 — Submission packaging | Pending | Jury-accessible demo, technical note, demo video and final submission. |

**Verified M3 CI:** [GitHub Actions test job](https://github.com/CodesbyRohit/ShramSetu/actions/runs/52912323339/job/163812507556) succeeded at commit `23fb96c` in 3m 19s (one non-blocking actions-runtime warning). The recorded fresh-clone test report lists 372 backend tests, 19 frontend unit tests and 22 passing browser journeys.

**Verified M4 partial CI:** [GitHub Actions test job](https://github.com/CodesbyRohit/ShramSetu/actions/runs/52916436064/job/163825962094) succeeded at commit `311e1e2`, including backend, frontend and browser journeys. The fresh-clone [M4 report](docs/M4_REVIEW.md) records 381 backend tests (96% coverage), 19 frontend unit tests and 25 browser journeys passed. Live Hindi/Marathi speech, native-speaker review and real-phone testing remain blocked.

**Verified M4.1 CI:** [GitHub Actions test job](https://github.com/CodesbyRohit/ShramSetu/actions/runs/52922514118/job/163845784688) succeeded at commit `5135c1e`, including backend, frontend and browser journeys. The Sarvam upload and Gemini response-schema fixes are published; full live extraction returned HTTP 503 after a successful isolated Gemini diagnostic. M4 remains partial.

**Important:** Speech recognition is simulated by default; one acted Hindi ASR test passed, but production/live validation is incomplete. Job listings and employers are fictional. Public deployment and use by real workers remain blocked. There are no real-world accuracy or onboarding-time measurements yet.

**Technical evidence:** [Implementation plan](docs/IMPLEMENTATION_PLAN.md) · [M1.1 report](docs/M1.1_REPORT.md) · [M2 review](docs/M2_REVIEW.md) · [M3 review](docs/M3_REVIEW.md) · [M4 review](docs/M4_REVIEW.md) · [Deployment security](docs/DEPLOYMENT_SECURITY.md)

## What is real and what is simulated

| Part | Default mode (offline, free) | With your keys |
|---|---|---|
| Recording in the browser | Real | Real |
| Speech to text | **Simulated.** The recording is checked and discarded, and a synthetic sample sentence is used. Every screen says so, and the data is marked `simulated`. | Gemini or Sarvam |
| Extracting facts | Real, but a small word list, not AI. It also reads whatever you type. | Gemini |
| Checks on every extracted fact | Real | Real |
| Profile, consent, roles, audit, recovery, deletion | Real, in PostgreSQL | Real |
| Wage register and difference | Real, whole-number arithmetic, typed entry | Same |
| Job matching | Real, fixed rules, not AI. **The listings and employers are invented.** | Same |

The Gemini and Sarvam adapters are tested against the documented response formats. **Live Hindi ASR succeeds through the fixed Sarvam adapter. Gemini returned HTTP 200 with a simplified schema in an isolated text-only diagnostic; integrated extraction returned HTTP 503 on retry. All 28 isolated adapter tests passed. Marathi, full live evaluation, native-speaker review and real-phone testing remain pending.** If a live service fails, the worker sees an error; simulated text is never substituted.

## Run it

You need Python 3.11+, Node 22+, and either Docker or PostgreSQL 16.

**1. Database**

```bash
docker compose up -d
```

Without Docker, run this in `psql` as an administrator:

```sql
create role shramsetu login password 'shramsetu';
create database shramsetu owner shramsetu;
create database shramsetu_test owner shramsetu;
```

**2. Backend** (first terminal)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
alembic upgrade head
uvicorn app.main:app --port 8000
```

**3. Frontend** (second terminal)

```bash
cd frontend
npm ci
npm run dev
```

Open **http://localhost:3000**. API reference: http://127.0.0.1:8000/docs. Health: http://localhost:3000/api/v1/health/ready.

Browsers only allow the microphone on `localhost` or `https`. A phone opening `http://192.168…` can type but not record.

### Three-minute demo

1. Choose हिन्दी and accept the consent.
2. Pick the sample "सुनीता, घरेलू काम", press the yellow button, say anything, stop, send.
3. She never said how long she has worked, so the app asks. Her age, 35, is not mistaken for experience. Record again and send.
4. Check each line against the quoted words, change one, confirm.
5. Open मज़दूरी का हिसाब. Add an employer and rate, two days, and a part payment: the amount due appears with its working.
6. Press काम ढूँढिए (after `python -m app.seed`). Read why each job is shown, express interest, then withdraw it.
7. Reload: it is all still there. Then delete everything.

To try your own words offline, choose लिखकर बताइए and type a sentence.

## Use real speech recognition

Edit `backend/.env`, check the model, then try one acted recording:

```bash
ASR_PROVIDER=gemini            # or sarvam
EXTRACTION_PROVIDER=gemini
GEMINI_API_KEY=...
```
```bash
python -m app.check_live models
python -m app.check_live clip acted.webm hi --yes
```

**Read before using real workers' voices.** On Gemini's free tier, Google may use submitted content to improve its products. The consent screen names the companies involved and says this. Changing provider makes earlier consent insufficient, so workers are asked again. Check current [Gemini](https://ai.google.dev/gemini-api/docs/pricing) and Sarvam pricing first, because either can cost money outside a free allowance.

## Tests

```bash
cd backend  && ruff check . && pytest --cov=app
cd frontend && npm run typecheck && npm run lint && npm test
cd frontend && npx playwright install chromium && npm run e2e   # with the backend virtualenv active
```

Tests wipe the database in `TEST_DATABASE_URL` and refuse to run if its name lacks `test`.

## Deploying

Read [docs/DEPLOYMENT_SECURITY.md](docs/DEPLOYMENT_SECURITY.md) first. `APP_ENV=production` refuses to start with insecure settings.

## Known limits

- Without a recovery code, a profile opens only in the browser that made it, and cannot be restored if lost.
- Employers answer one shared record at `/employer`. Whole-profile sharing is still API only. `python -m app.seed` creates a demo employer and 14 synthetic job listings.
- Marathi copy and the number and trade word lists still need review by native speakers.
- Reading aloud uses the phone's own voices, so quality varies and some phones have none.
- No accuracy, onboarding-time or field-trial figures exist yet. The targets are goals, not results.
- Records are the worker's own statements. They are not legally verified and are not employment contracts.
