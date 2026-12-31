# Account recovery and deployment controls

Reviewed 31 December 2026. **Nothing is deployed.** Do not deploy with real people's data.

## Account recovery

| Question | How it works |
|---|---|
| How does a worker return on a new phone? | A 16-digit code they create, write down and enter. No phone number, email or password is collected |
| What does the server keep? | A keyed hash. The code is shown once |
| Lost or stolen phone? | Using the code signs out every other phone. Making a new code cancels the old one |
| Guessing? | 10^16 possible codes, and at most 30 wrong entries every 15 minutes across the installation |
| Shared phone? | Sign out, with a warning if no code exists |

**Accepted risks.** Anyone holding the paper can open the profile. A worker with no code who loses their phone loses the profile, and we cannot restore it. The shared limit lets an attacker block code entry for 15 minutes at a time. Phone-number sign-in would fix the first two but needs a paid SMS service and more personal data, so it is a decision for the team.

## Enforced by the code

With `APP_ENV=production` the backend refuses to start if:
- `APP_SECRET` is short or the development value
- `COOKIE_SECURE` is false
- `DATABASE_URL` still has the development password
- a live provider is selected without `LIVE_VOICE_VALIDATED=true`

It also hides the API reference. In every mode: session cookies are unreadable by page scripts, secrets are stored as keyed hashes, request size is capped and a length must be declared, an employer cannot sign in over a worker's session, every attempt at a live provider is counted before it is made (100 per worker and 800 in total per day, by default), answers are not cached, audit rows cannot be changed, new profiles and provider calls have hourly or daily ceilings, and errors never repeat what was typed.

## Must be done by whoever deploys

- [ ] HTTPS in front of the frontend. The microphone does not work without it
- [ ] Backend and database not reachable from the internet; only the frontend is public
- [ ] Limit body size and requests per address at the proxy (the app cannot trust client addresses)
- [ ] Check that the proxy forwards `Content-Length`; chunked uploads are refused
- [ ] Separate database user without permission to change tables; run migrations with another
- [ ] Database encryption and backups at the host, and a decision on how long backups keep deleted profiles
- [ ] Keys in the host's secret store, never in the repository or the frontend
- [ ] A spending limit of zero, or a project without billing, on each provider
- [ ] Synthetic data only, and the demo label left on

## Before any real worker uses it

- [ ] Live accuracy measured on reviewed clips
- [ ] Hindi and Marathi consent wording approved by native speakers
- [ ] Privacy obligations in India, including the DPDP Act, checked with someone qualified. This review is not legal advice
- [ ] A provider plan that does not use submitted voices to improve its products
- [ ] A named person who handles deletion requests and incidents
