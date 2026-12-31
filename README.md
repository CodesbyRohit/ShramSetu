# ShramSetu

A daily-wage worker speaks in Hindi or Marathi; ShramSetu turns it into a work profile the worker checks, confirms, controls and can delete. Team RippleEffect, SIIF 2027.

**Status: M1.1, M2 (wage register, employer confirmation, [review](docs/M2_REVIEW.md)) and M3 (job discovery on synthetic listings, [review](docs/M3_REVIEW.md)). For offline demonstration only.** Working: record, transcribe, extract, ask for what is missing, review, confirm, save, recover on another phone, and a wage register that works out exactly what is due. **Not verified:** live speech recognition and live AI extraction. **Blocked:** public deployment and any use by real workers ([report](docs/M1.1_REPORT.md), [plan](docs/IMPLEMENTATION_PLAN.md))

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

The Gemini and Sarvam adapters are tested against the documented response formats. **They have not been run against the live services.** If a live service fails, the worker sees an error; simulated text is never substituted.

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
