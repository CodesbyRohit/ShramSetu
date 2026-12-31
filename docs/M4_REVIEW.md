# M4 review: evaluation and hardening

31 December 2026. Base: `0e997d5`. **M4 is partial.** ShramSetu is not ready for real workers or their data, and nothing is deployed.

## Gates

| Gate | Status |
|---|---|
| Live Hindi and Marathi speech recognition | **PENDING**: one acted Hindi ASR smoke test only (below) |
| Native-speaker language review | **BLOCKED**: review pack ready, no line reviewed |
| Real Android phone, microphone, HTTPS | **BLOCKED**: no phone, no HTTPS host |
| Security and reliability tests | Verified locally, with the limits below |
| Narrow screens, keyboard, automated accessibility | Verified in Chromium emulation only |
| Clean migrations and regression on a fresh clone | Verified locally |
| GitHub Actions on this change | **Untested**: not pushed |

## Live speech

**One Hindi ASR smoke test, reported by the user on 31 December 2026.** An acted M4A recording from Windows Sound Recorder, sent to Sarvam in a direct HTTP request with its `.m4a` name and `audio/mp4`, returned HTTP 200 and a correct Hindi transcript. This verifies speech recognition for that one clip and nothing else.

The same kind of file failed with HTTP 400 through `app.check_live`, because the adapter sent it as `clip` with `audio/m4a`. The adapter now sends a matching file name and type. The fix is tested against a stand-in; **the corrected adapter was re-run successfully against Sarvam.**

Still pending: extraction, grounding and worker confirmation on live text, Marathi, and the full evaluation. There are no measured figures for accuracy, word error rate or latency.

Earlier, from the build workspace, no recording was sent anywhere:

- `backend/.env` did not exist and no provider variable was set. `check_live models` reports both keys missing.
- The workspace network refused `generativelanguage.googleapis.com` and `api.sarvam.ai`.
- The request and response shapes in the adapters matched the provider documentation that could be read. Whether `gemini-3.8-flash` is available to your key is **unverified**.

`app.evaluate` now reports latency per provider call, lists clips with no recording, and counts a clip the provider fails on as wrong. Before, such clips were left out of the end-to-end figure, which would have overstated it.

From the **written** scripts (no audio), the offline rules got 27 of 28 critical fields in Hindi and 27 of 28 in Marathi, with one missing value and no wrong value in each. The scripts were invented alongside the parser. This says nothing about speech.

## Defects found and fixed

| Defect | Fix |
|---|---|
| Failed, silent and retried provider calls did not count towards any ceiling | Every attempt at a live provider is counted before it is made |
| A body sent without a declared length skipped the size limit | Refused with 411 |
| Signing in as employer replaced the worker's session, which could lose a profile with no recovery code | Refused while a worker is signed in |
| A worker page in an employer-signed browser showed a server error and stayed there | Starts again at language choice |
| Active share codes looked identical ("stop sharing 1, 2") | Each shows the record it shares |
| Consent said only words and wages are stored; employer answers and job interest are too | Wording corrected, consent version `2026-12-31.1` |
| Wage screen said the employer had not confirmed, even after they had | Wording corrected |

The two new Hindi and Marathi sentences are **not reviewed**.

## Security and reliability

| Area | What the tests cover |
|---|---|
| Role isolation | Signed-out, cross-role and cross-worker access; one employer cannot touch another's listing |
| Consent | Required before storage, re-asked for a new company, withdrawal erases transcripts |
| Record versions | Stale confirmation refused; a changed wage record or job needs a new answer |
| Sharing | Scoped, expiring, revocable, one answer per code |
| Job interest | Explicit yes, withdrawal, closed and changed listings |
| Recovery | New code cancels the old; using one signs out other phones |
| Deletion | No worker row remains in any table; content-free audit rows stay |
| Limits | Wrong codes, new profiles, notes, provider attempts, body size |
| Errors and secrets | Input not echoed, unexpected errors say nothing, settings errors hide secrets |

Secret scan of tracked files and the new commits for common key formats and private keys: nothing found; the only `.env` file is the example. `pip-audit` (runtime requirements) and `npm audit`: no known vulnerabilities on this date. A pattern scan and these audits are not a penetration test.

Production mode was run locally over plain HTTP: insecure defaults were refused; with safe settings the app started, API docs returned 404 and security headers were present. Secure cookies over real HTTPS were not exercised.

**Still open**

- The wrong-code limit is shared by everyone, so one person can block code entry for 15 minutes.
- No per-address limit; the proxy must do it.
- The per-worker ceiling resets with a new profile (the installation total does not). Simultaneous requests can slightly exceed either.
- Workers who consented to the earlier wording are not asked again.
- No separate database user, backup policy or incident owner. See `DEPLOYMENT_SECURITY.md`.

## Mobile and accessibility

Chromium at 320 and 360 px wide: the main worker screens and employer screens pass axe (WCAG 2.0 to 2.2 A/AA rules), have no sideways scrolling and no control under 24 px. The Marathi journey from consent to job interest works with Tab and Enter; fields and the sample picker are filled by the test directly.

**Untested:** any real phone, TalkBack or other screen reader, large system font, a real microphone, slow mobile networks, in-app browsers such as WhatsApp's. Employer screens are English with Hindi dates and trade names.

## Results on a fresh clone

| Check | Result |
|---|---|
| Migrations on an empty PostgreSQL 16: up, check, down, up | Passed, head `0004` |
| `ruff check`, `pytest --cov=app` | 381 passed, 96% coverage |
| Frontend typecheck, lint, unit tests | Passed, 19 tests |
| Playwright, demo mode and stand-in provider | 25 passed |
| Production build | Passed |

No test failed in the final run. The stand-in provider is a local script: it tests error handling, not recognition. `next build` with a custom output folder rewrites `tsconfig.json`; discard that change.

## To finish M4

**Rohit: live speech** (on your computer, after Dwijesh's clips arrive)

1. Put a key from a project **without billing** in `backend/.env`. Never paste it into chat or commit it. Set `ASR_PROVIDER=gemini` (or `sarvam` with `SARVAM_API_KEY`) and `EXTRACTION_PROVIDER=gemini`, which needs a Gemini key either way.
2. In `backend`: `python -m app.check_live models`
3. `python -m app.check_live clip /path/outside/repo/hi-01.webm hi --yes`, then one Marathi clip.
4. `python -m app.evaluate eval/clips.jsonl --audio /path/outside/repo/clips --yes --misses > m4-live.json`
5. Worker confirmation: run the app, have each speaker record a script, and note which fields they corrected.
6. Record results here. Report wrong and missing separately. Set `LIVE_VOICE_VALIDATED=true` only if the team accepts them; no wrong wage or experience value should be acceptable without the worker being asked.

**Dwijesh:** follow `docs/review/README.md`: review `copy.csv` (consent rows first) and `employer.csv`, then collect the 14 acted clips from at least three consenting speakers.

**Either: real phone** (Android, USB cable, free)

1. Enable USB debugging. On the computer, run the app and open `chrome://inspect` in Chrome.
2. Port forwarding: `3000` to `localhost:3000`. On the phone open `http://localhost:3000`.
3. In fixture or live mode, try: allow and deny the microphone, record, lock the screen mid-recording, airplane mode then resend, large font, TalkBack.

This tests the real phone and microphone, **not HTTPS**. The HTTPS check needs an approved host and stays open.


### M4.1 live provider fixes

Live Hindi ASR succeeds through the fixed Sarvam adapter. Gemini returned HTTP 200 with a simplified schema in an isolated text-only diagnostic; integrated extraction returned HTTP 503 on retry. All 28 isolated adapter tests passed. Marathi, full live evaluation, native-speaker review and real-phone testing remain pending.
