# Phase 8 — Monetization, Email Identity & Distributed Security

> **Status (Dec 2026):** email identity, refresh-token rotation, MFA
> enrollment, private CV upload and the Redis-backed limiter from this spec
> are implemented. Payments (section 1) remain **deferred** — spec only.
> Learning resources (section 5) are delivered in Phase 9 under
> `/api/v1/career/resources` and `/api/v1/admin/resources` (approval-gated,
> plan-gated, admin-audited; no delete endpoint or reporting workflow); see
> `PHASE_9_AI_CAREER_DEVELOPMENT.md`. The Phase 8 milestone is application
> intelligence; see `PHASE_8_APPLICATION_INTELLIGENCE.md`.

## Scope

Phase 8 completes the monetization layer (payments, subscription lifecycle), email-based identity flows (verification, password reset), and distributed security controls (Redis rate limiting, refresh token rotation/revocation, admin MFA). It also lays the foundation for private CV storage and completes the learning library. These are pre-public-beta hardening items deferred from Phases 2–6.

## 1. Payment provider integration (monetization)

### Goals
- Connect a payment provider (Stripe sandbox first) for subscription collection.
- Subscription state machine: `active` → `past_due` → `canceled` → `expired`, with a reconciliation job.
- Signed webhook verification and idempotency keys so retries are safe.
- Payment receipts / invoices endpoint; usage telemetry per plan.

### New database tables
- `payment_transactions`: provider, external reference, amount, currency, status, created at.
- `invoices`: invoice URL, PDF reference, period, amount, status.
- `user_subscriptions` gains: `payment_provider`, `external_reference`, `invoice_url`, `canceled_at`, `current_period_start`, `current_period_end`.

### New endpoints
| Endpoint | Purpose | Auth |
|---|---|---|
| `POST /api/v1/payments/checkout` | Create a checkout session for a plan | Student |
| `POST /api/v1/payments/webhook` | Provider webhook (signed, idempotent) | Public (signature verified) |
| `GET /api/v1/subscriptions/invoices` | List user invoices | Student |
| `POST /api/v1/subscriptions/cancel` | Cancel subscription at period end | Student |
| `POST /api/v1/subscriptions/reactivate` | Reactivate a canceled subscription | Student |
| `POST /api/v1/admin/subscriptions/reconcile` | Run subscription reconciliation (past_due → expired) | Admin |

### Acceptance
- [ ] Stripe sandbox webhook creates/updates subscriptions idempotently.
- [ ] Checkout creates a session and returns a URL; no card data touches InternIQ.
- [ ] Cancellation sets `canceled_at`; access continues until period end.
- [ ] Reconciliation moves `past_due` subscriptions past their grace period to `expired`.
- [ ] Invoices are listed per user; no sensitive card data returned.

## 2. Email identity flows

### Goals
- Email verification on registration (user cannot use authenticated endpoints until verified; dev mode can bypass).
- Password reset: request → time-limited token → reset, with rate limiting.
- Resend verification email with its own rate limit.
- Configurable SMTP settings and `FROM_EMAIL`.

### New database tables
- `email_verifications`: user_id, token, expires_at, used flag.
- `password_resets`: user_id, token, expires_at, used flag.

### New endpoints
| Endpoint | Purpose | Auth |
|---|---|---|
| `POST /auth/verify-email` | Verify email with token | Public |
| `POST /auth/resend-verification` | Resend verification email | Public (rate limited) |
| `POST /auth/forgot-password` | Request password reset token | Public (rate limited) |
| `POST /auth/reset-password` | Reset password with token | Public |

### Acceptance
- [ ] Registration sends a verification email; token is single-use and time-limited.
- [ ] Unverified users cannot call authenticated endpoints (403).
- [ ] Password reset token expires (default 1 hour) and is single-use.
- [ ] Rate limits: 3 resend-verification/hour, 5 forgot-password/hour per IP/email.
- [ ] Dev mode (`APP_ENV=development`) auto-verifies email unless `REQUIRE_EMAIL_VERIFY=true`.

## 3. Distributed security controls

### Redis-backed rate limiter
- Replace the per-process in-memory rate limiter with a Redis-backed sliding-window counter shared across API replicas.
- Limits: 30 auth requests/minute, 180 API requests/minute per identifier (IP or user ID when authenticated).
- Fallback to in-memory limiter if Redis is unavailable (degraded mode, logged).

### Refresh token rotation + revocation
- New `refresh_tokens` table: user_id, token_hash, expires_at, revoked_at, replaced_by_token_hash, created_at.
- Login issues an access token (short-lived) and a refresh token (longer-lived).
- `POST /auth/refresh`: rotate — validate refresh token, issue new access + new refresh, revoke old.
- `POST /auth/revoke-sessions`: revoke all refresh tokens for the authenticated user.
- Password change / admin suspend revokes all sessions.

### Admin MFA (TOTP)
- New `mfa_secrets` table (or column on user): user_id, secret_hash, enabled flag, enrolled_at.
- `POST /auth/mfa/enroll`: generate TOTP secret, return QR provisioning URI (not stored plaintext).
- `POST /auth/mfa/verify`: validate TOTP code, enable MFA.
- MFA required for sensitive admin actions: subscription assignment, company archive, feed sync, user status change.
- `POST /auth/mfa/disable`: disable MFA (requires current password + valid TOTP).

### New endpoints
| Endpoint | Purpose | Auth |
|---|---|---|
| `POST /auth/refresh` | Rotate access + refresh tokens | Public (refresh token) |
| `POST /auth/revoke-sessions` | Revoke all user sessions | Authenticated |
| `POST /auth/mfa/enroll` | Enroll TOTP MFA | Authenticated |
| `POST /auth/mfa/verify` | Verify TOTP and enable MFA | Authenticated |
| `POST /auth/mfa/disable` | Disable MFA | Authenticated |

### Acceptance
- [ ] Redis rate limiter shared across 2 API replicas (tested).
- [ ] Refresh token rotation: old token invalidated on use, new pair issued.
- [ ] Revoke all sessions invalidates all outstanding refresh tokens.
- [ ] Admin MFA enforced for subscription assignment and company archive.
- [ ] In-memory fallback works when Redis is down.

## 4. Private CV storage & parsing (foundation for AI)

### Goals
- Isolated object storage (S3-compatible or local dev) for CV uploads.
- MIME/content validation, size limits (max 10 MB), malware scan hook.
- CV text extraction (PDF/DOCX) — not persisted to DB tables; sent to AI provider only when configured.
- CV skill-gap analysis endpoint extending the Phase 5 CV analyzer.

### New database tables
- `cv_uploads`: user_id, storage_key, original_filename, content_type, size_bytes, uploaded_at, parsed_text_hash (not the text itself).

### New endpoints
| Endpoint | Purpose | Auth |
|---|---|---|
| `POST /cv/upload` | Upload a CV (validated, scanned) | Student |
| `GET /cv/me` | Get own CV metadata (no text) | Student |
| `DELETE /cv/me` | Delete own CV and object | Student |
| `POST /cv/skill-gap` | Analyze CV against target role/skills | Student |

### Acceptance
- [ ] CV upload validated (MIME: application/pdf, application/msword, application/vnd.openxmlformats-officedocument.wordprocessingml.document; size ≤ 10 MB).
- [ ] CV text not persisted to InternIQ DB tables.
- [ ] Delete removes object from storage and metadata row.
- [ ] Skill-gap analysis works with no AI provider (heuristic fallback).

## 5. Learning library completion

> **Superseded (Dec 2026):** delivered in Phase 9 with different paths and a
> narrower scope (approval, plan gating, admin audit; no delete or reporting
> workflow). See `docs/PHASE_9_AI_CAREER_DEVELOPMENT.md`. Original spec kept
> below.

### Goals
- Full admin CRUD for learning resources: title, category, skill level, access level (free/plus/pro), source URL, review date.
- Resource moderation (approve/reject), reporting workflow.
- Student browsing with entitlement gating (premium resources require Plus/Pro).

### New database tables
- `resources`: id, title, category, skill_level, access_level, source_url, description, is_approved, reviewed_by_user_id, reviewed_at, created_at.

### New endpoints
| Endpoint | Purpose | Auth |
|---|---|---|
| `GET /resources` | List approved resources (entitlement filtered) | Student |
| `GET /resources/{id}` | Resource detail | Student |
| `POST /admin/resources` | Create resource (pending approval) | Admin |
| `PATCH /admin/resources/{id}` | Update resource | Admin |
| `PATCH /admin/resources/{id}/approve` | Approve/reject resource | Admin |
| `DELETE /admin/resources/{id}` | Delete resource | Admin |

### Acceptance
- [ ] Only approved resources visible to students.
- [ ] Plus/Pro resources gated by subscription entitlement (402 if not entitled).
- [ ] Admin approval/reject records reviewer and timestamp in audit log.

## 6. Remaining Phase 4/5 items

### Distributed worker lease/locking
- PostgreSQL advisory lock on `feed_worker` so only one replica runs at a time.
- Second replica fails to acquire the lock and exits cleanly.

### Fuzzy duplicate matching
- Title + company similarity check (token set ratio) in addition to URL fingerprint.
- Configurable threshold (default 0.85).

### Acceptance
- [ ] Feed worker acquires PostgreSQL advisory lock; second replica logs and exits.
- [ ] Fuzzy duplicate detection suppresses near-duplicate imports.

## Files to create / modify

| File | Action |
|---|---|
| `docs/PHASE_8_MONETIZATION_IDENTITY.md` | Create (this spec) |
| `docs/PHASE_8_API.md` | Create (new endpoint reference) |
| `apps/api/app/models.py` | Add: RefreshToken, EmailVerification, PasswordReset, MfaSecret, CvUpload, Resource, PaymentTransaction, Invoice |
| `apps/api/app/schemas.py` | Add request/response schemas for all new endpoints |
| `apps/api/app/payments.py` | Create: Stripe adapter, webhook, subscription state machine |
| `apps/api/app/email.py` | Create: email sending, verification/reset tokens, SMTP |
| `apps/api/app/mfa.py` | Create: TOTP enrollment/verification |
| `apps/api/app/tokens.py` | Create: refresh token rotation/revocation |
| `apps/api/app/cv.py` | Create: CV upload, extraction, skill-gap analysis |
| `apps/api/app/resources.py` | Create: learning library CRUD + moderation |
| `apps/api/app/rate_limit.py` | Create: Redis-backed sliding-window rate limiter |
| `apps/api/app/main.py` | Wire new routers, refresh token middleware, MFA guards |
| `apps/api/app/security.py` | Add refresh token creation/decode, MFA helpers |
| `apps/api/alembic/versions/0004_phase8_identity_payments.py` | Create migration |
| `apps/api/requirements.txt` | Add: stripe, python-jose[cryptography], pyotp, boto3, python-multipart |
| `apps/api/requirements-dev.txt` | Add: pytest-asyncio, responses |
| `.env.example` | Add: STRIPE_*, SMTP_*, FROM_EMAIL, REDIS_URL, STORAGE_BUCKET, REQUIRE_EMAIL_VERIFY |
| `docker-compose.yml` | Add `redis` service; wire REDIS_URL into api and feed_worker |

## Launch gate (after Phase 8)

- [ ] Penetration test / security audit.
- [ ] Controlled public beta with real recruiter and student accounts.
- [ ] Backup/restore drill on production-like PostgreSQL.
- [ ] Privacy policy, terms, retention/deletion policy reviewed.
- [ ] All 31+ existing smoke tests pass; new Phase 8 tests pass.
