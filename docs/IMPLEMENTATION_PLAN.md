# Implementation plan (M0)

Written 30 December 2026, updated after M1.1. Submission: 8 January 2027, 11:59 PM IST.

## What was found

- The GitHub repository was empty: no commits, no branches. There was no existing work to preserve.
- Development used Python 3.13, Node 22, PostgreSQL 16 and Chromium. No Gemini or Sarvam keys were available, and that environment could not reach either service.
- Models, from the vendors' pages on 30 December 2026: `gemini-3.8-flash` accepts audio, has a free tier, and has no announced shutdown date. Sarvam `saaras:v4` supports `hi-IN` and `mr-IN`, with at most 30 seconds per request. Model names are settings, not code.

## Scope lock

| In the submission | Out |
|---|---|
| Voice to confirmed profile, Hindi and Marathi (M1, done) | WhatsApp and SMS |
| Wage agreement, days, payments, exact discrepancy (M2) | Payments, loans, any money movement |
| Employer confirms individual claims (M2) | Aadhaar, phone number, photo, voice identification |
| Sample job matching with reasons (M3) | Trust scores or ranking of workers |
| Worker and employer screens (M3) | Native apps, more languages |

New ideas go to a "later" list until M4 is finished.

## Architecture

```mermaid
flowchart LR
  subgraph Phone["Worker's browser"]
    Mic[Record and level check] --> UI[Next.js screens]
    Voice[Phone's own voice reads aloud] --- UI
  end
  UI -- "same-origin /api" --> API[FastAPI]
  API --> ASR{{Speech to text}}
  ASR -.-> F1[Fixture, simulated]
  ASR -.-> G1[Gemini]
  ASR -.-> S1[Sarvam]
  API --> EX{{Fact extraction}}
  EX -.-> R1[Offline word rules]
  EX -.-> G2[Gemini, JSON schema]
  EX --> GR[Deterministic grounding checks]
  GR --> DR[(Draft)]
  DR -- "worker confirms this exact version" --> PC[(Profile claims: self-reported)]
  AT[(Employer attestations, M2)] -.-> PC
  API --> AU[(Append-only audit)]
```

### Decisions that matter

1. **Providers propose, code decides.** Each fact must carry the exact words it came from. If those words are not in the transcript, the fact is dropped. Every number is re-read from the words by a deterministic parser; a mismatch, range or contradiction becomes "uncertain", and the worker must settle it before saving. This reduces invented information but cannot catch a mis-heard word, so the worker's review remains essential.
2. **The worker confirms a version.** If the draft changed after it was read out, saving is refused.
3. **Claims are superseded, not edited.** M2 attestations will be a separate table pointing at a claim, so an employer has no route to a worker's words.
4. **Audio is never stored.** It goes to the configured provider and is discarded. Transcripts are erased on confirmation; only the quoted evidence remains.
5. **Consent names companies.** It is stored with the text version and recipients. Adding a company requires consent again.
6. **Money is integer paise** in the database, API and browser.
7. **No silent fallback.** A failed live provider produces an error and a retry, never sample text.
8. **Deletion is real.** Rows are removed. Audit events survive with a random ID, action and time, and no worker content.

## Test strategy

| Layer | What it covers |
|---|---|
| Language (pytest) | Every number word 1 to 99 in both languages, amounts, ranges, negation, age, code-mixing, noise |
| Grounding (pytest) | What a misbehaving model might return: invented quotes, wrong or impossible numbers |
| API with real PostgreSQL | Whole journey, both roles against every route, consent, sharing, deletion, audit trigger |
| Adapters (pytest) | Documented request and response formats, refusals, timeouts. Not live behaviour |
| Browser (Playwright) | Real recording code with synthetic audio, both languages, offline, retry, silence, refused microphone, axe WCAG A and AA rules |

Automated accessibility checks find only some problems. M4 needs a manual pass with TalkBack on a real, inexpensive Android phone.

## Interfaces for teammates

- **Dwijesh, audio evaluation.** Two things to start now: (1) review the sheets in `docs/review/`, plus number words in `backend/app/language/numbers.py`, trades in `backend/app/language/lexicon.py`; (2) record the acted clips listed there, kept outside git. Each is labelled in `backend/eval/clips.jsonl`:
  `{"id": "mr-01", "language": "mr", "source": "acted", "transcript": "…", "expected": {"skills": ["mason"], "experience_months": 180, "location": "पुणे", "daily_wage_paise": 90000}}`
  `app.evaluate` scores exact match per critical field, reporting acted and real clips separately with the number of clips. Missing and wrong will be counted separately, because a wrong value is worse than a question.
- **Riddhima, research and impact.** Needs from her: the source for each problem statistic, and what a worker does today without ShramSetu, for the before/after comparison.
- **Divyam, pilot.** Needs from him: whether any real participants are available, who obtains their consent, and which phones they use. Onboarding time will be measured only with real people.

## Schedule

| Dates | Milestone | Done when |
|---|---|---|
| 30 Dec | M0, M1, M1.1, wage register (done) | Passes in a browser |
| 31 Dec | Live check with a real key; clips recorded | Accuracy written in the report |
| 1 to 2 Jan | M2 employer attestations | Discrepancy and attestation shown with evidence |
| 3 to 4 Jan | M3 matching, employer screens, sign-in | Full story works on a phone |
| 5 to 6 Jan | M4 evaluation and hardening | Measured results written down |
| 7 Jan | M5 hosting, tech note, demo video | A jury member can open it |
| 8 Jan | Buffer and submission | Submitted well before 11:59 PM |

If time runs short, cut job matching first. The wage discrepancy and attestation are the heart of the demo.

## Risks

| Risk | Response |
|---|---|
| Live speech accuracy is unknown | Test real clips on day one of M2, before building further |
| Free-tier quota runs out during judging | Labelled demo mode, plus a recorded video |
| Hosting costs or exposed data | Synthetic data only; no paid service without approval |
| Many anonymous sign-ups using up quota | Per-worker limit exists; add a per-network limit before public hosting (M5) |
