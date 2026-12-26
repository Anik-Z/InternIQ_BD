# Phase 8 — Application Intelligence

Phase 8 turns InternIQ BD from a listing platform into an application
pipeline: students are matched to roles from their profile + CV, recruiters
rank and shortlist candidates, every stage change emails the candidate, and
interviews are scheduled inside the platform. Migration:
`0006_application_intelligence`.

## Student flow

1. Upload a CV (`POST /api/v1/cv/upload`, PDF/DOCX/TXT, ≤10 MB). Raw text is
   **never stored** — only detected skill names and a SHA-256 text hash.
2. Apply to an internship. The match is computed at apply time from profile
   skills + CV skills (a CV attached via `cv_upload_id`, else the latest CV)
   and stored on the application: `match_score`, `matched_skills`,
   `missing_skills`. Re-applying never downgrades a submitted application.
3. Track analytics + upcoming interviews in the dashboard ("My applications"
   shows match chips, shortlist badges, average match, and Confirm/Decline
   buttons for scheduled interviews).

## Matching (deterministic, explainable)

`app/matching.py`: required skills = the listing's declared skills plus
common skills evidenced in its description. Candidate coverage is the
share of required skills evidenced (aliases canonicalised, e.g.
`Node` → `Node.js`). Score = matched ÷ required × 100, or `null` when the
listing declares no skills. No LLM is involved, so scores are reproducible
and auditable; an LLM summary may be layered on later without changing the
stored score.

## Recruiter flow

- `GET /recruiter/applications?sort=ranked` and
  `GET /recruiter/listings/{id}/ranked-applicants` (with `rank`, optional
  `min_score` / `shortlisted_only` filters).
- `POST /recruiter/applications/{id}/shortlist` `{shortlisted}` — shortlisting
  is a flag, not a pipeline stage; the candidate is emailed.
- `POST /recruiter/listings/{id}/shortlist-top` `{limit, min_score}` —
  shortlists the top-ranked eligible applicants in one call.
- `GET /recruiter/applications/{id}/cv` — downloads the CV **only if the
  student attached it to that application** (explicit consent). Profile-only
  applications expose no file.
- Status changes (`assessment|interview|offered|rejected`) email the student.

## Interview scheduling

`interview_schedules` rows are created by recruiters for their own company's
applications (`POST /recruiter/interviews`, future dates only, 15–240 min,
Online/On-site/Phone). Scheduling moves the application to `interview`.
Candidates see interviews at `GET /students/me/interviews` and respond with
`POST .../respond` (`confirmed|declined`), which emails the recruiter.
Recruiters reschedule (`PATCH` with a new `scheduled_at` resets the response
and re-notifies) or cancel/complete. Cancelled interviews cannot be edited.

## Notifications

Every event writes a `notifications` row (in-app inbox:
`GET /notifications/me`) and attempts email delivery. With no `SMTP_HOST`
configured (local dev) mail is logged and the row status is `logged` — never
faked as `sent`. Failed deliveries can be retried:
`POST /notifications/{id}/retry` (owner or admin). Events: application
received (recruiter), status changed, shortlisted, withdrawn (recruiter),
interview scheduled/rescheduled/cancelled/completed/confirmed/declined.

## Analytics

- Student: `GET /students/me/application-analytics` — totals, by-status,
  average/best match, shortlisted count, upcoming interviews, by-month.
- Recruiter: `GET /recruiter/analytics` — per-listing funnel, average match,
  shortlist rate, interview counts.
- Admin: `GET /admin/analytics/applications` — platform totals, top
  companies by applications, notification delivery by status.

## Also fixed/wired in this phase (earlier deferred items)

- `app/email.py` crashed on import (`now` imported from `app.security`
  did not exist; `datetime` used but never imported) — rewritten; expiry
  comparisons now normalise SQLite's naive datetimes.
- Email verification + password reset endpoints
  (`/auth/verify-email`, `/resend-verification` 3/hr, `/forgot-password`
  5/hr, `/reset-password`) — always-success responses prevent enumeration;
  reset revokes all sessions. Set `REQUIRE_EMAIL_VERIFY=true` to block
  unverified users (403); default off for development.
- Refresh-token rotation/revocation (`/auth/refresh`,
  `/auth/revoke-sessions`); login/register now return `refresh_token`.
- MFA enroll/verify/disable (`/auth/mfa/*`). Fixed: verification previously
  accepted **any** code and stored an irreversible hash of the secret. The
  secret is now stored XOR-encrypted with a JWT_SECRET-derived keystream.
  Enforcement of MFA on sensitive admin actions is **not** yet wired (no
  lockout risk taken in this phase) — tracked as follow-up.
- The in-memory request limiter now delegates to `app/rate_limit.py`
  (Redis-backed when `REDIS_URL` is set, in-memory fallback; fixed a
  sentinel bug where a failed Redis client was returned as truthy).
- Frontend `preparing` application status was rejected by the API (422) —
  added to the allowed pattern. `Internship` TS type gained
  `expires_at`/`moderation_reason` (3 pre-existing `tsc` errors).

## Deferred (documented in PHASE_8_MONETIZATION_IDENTITY.md, not claimed here)

Stripe payments/invoices and the learning-resources endpoints from the
earlier Phase 8 monetization spec were **not implemented in Phase 8**. Their
models and schemas exist. Learning resources, approval and plan-gated
browsing are now delivered in Phase 9 under `/api/v1/career/resources` and
`/api/v1/admin/resources` (see `PHASE_9_AI_CAREER_DEVELOPMENT.md`); payment
collection and invoicing remain unimplemented (need provider credentials and
sandbox testing). `docs/PHASE_8_API.md` retains the original spec with a
status note.

## Verification

- `pytest apps/api/tests` — 42 passed (33 pre-existing + 9 Phase 8).
- Alembic: fresh upgrade to head, downgrade to `0005_recruiter_portal`,
  re-upgrade — passed on SQLite (0006 is guarded for databases where the
  0001 `create_all` baseline already created newer tables).
- `npm run typecheck` and `npm run build` — passed.
- Docker/PostgreSQL not exercised in this environment; Compose adds a
  `redis` service and a persistent `interniq_cvdata` volume for CV files.
