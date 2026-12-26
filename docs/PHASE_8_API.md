# Phase 8 API Reference

> **Status correction (Dec 2026):** the identity/CV endpoints below are
> implemented. The **Payments** section describes a planned workstream that
> is **not yet implemented** (no `/payments/*` routes exist). Learning
> resources were delivered in Phase 9 using different paths
> (`/api/v1/career/resources`, `/api/v1/admin/resources`, approval at
> `/api/v1/admin/resources/{id}/approval`); the section below is retained as
> the original spec. Phase 8 application intelligence endpoints are
> documented in `docs/PHASE_8_APPLICATION_INTELLIGENCE.md`, and Phase 9 in
> `docs/PHASE_9_AI_CAREER_DEVELOPMENT.md`.

New endpoints introduced in Phase 8. Base prefix: `/api/v1` unless noted.
Identity endpoints are mounted under both `/api/v1/auth/*` and `/auth/*`;
login/register responses now also include `refresh_token`.

## Authentication (root prefix, no `/api/v1`)

### POST /auth/verify-email
Verify email address with a one-time token.

Body: `{ "token": "string" }`
Success: 200 `{ "verified": true }`
Errors: 400 invalid/expired token, 409 already verified.

### POST /auth/resend-verification
Resend email verification link. Rate limited: 3/hour per IP/email.

Body: `{ "email": "string" }`
Success: 200 `{ "sent": true }`

### POST /auth/forgot-password
Request password reset token. Rate limited: 5/hour per IP/email.

Body: `{ "email": "string" }`
Success: 200 `{ "sent": true }` (always returns success to prevent email enumeration)

### POST /auth/reset-password
Reset password with a time-limited token.

Body: `{ "token": "string", "password": "string" }`
Success: 200 `{ "reset": true }`
Errors: 400 invalid/expired token, 422 weak password.

### POST /auth/refresh
Rotate access + refresh tokens.

Body: `{ "refresh_token": "string" }`
Success: 200 `{ "access_token": "...", "refresh_token": "...", "token_type": "bearer" }`
Errors: 401 invalid/revoked/expired refresh token.

### POST /auth/revoke-sessions
Revoke all refresh tokens for the authenticated user.

Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "revoked": <count> }`

### POST /auth/mfa/enroll
Enroll TOTP MFA. Returns provisioning URI (QR code) and recovery codes.

Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "provisioning_uri": "otpauth://...", "recovery_codes": ["...", "..."] }`

### POST /auth/mfa/verify
Verify a TOTP code and enable MFA.

Body: `{ "code": "string" }`
Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "mfa_enabled": true }`

### POST /auth/mfa/disable
Disable MFA. Requires current password + valid TOTP.

Body: `{ "password": "string", "code": "string" }`
Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "mfa_enabled": false }`

## Payments (`/api/v1/payments`)

### POST /payments/checkout
Create a checkout session for a subscription plan.

Body: `{ "plan_code": "free|plus|pro" }`
Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "checkout_url": "https://..." }`
Errors: 402 plan limit, 409 already active on that plan.

### POST /payments/webhook
Provider webhook (Stripe). Signature verified; idempotent by event ID.

Headers: `Stripe-Signature: <sig>`
Body: raw webhook payload
Success: 200 `{ "received": true }`

### GET /subscriptions/invoices
List the authenticated user's invoices.

Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "invoices": [{ "id", "invoice_url", "amount", "currency", "status", "period_start", "period_end", "created_at" }] }`

### POST /subscriptions/cancel
Cancel subscription at period end.

Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "plan_code": "...", "status": "canceled", "current_period_end": "..." }`

### POST /subscriptions/reactivate
Reactivate a canceled subscription before period end.

Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "plan_code": "...", "status": "active" }`

### POST /admin/subscriptions/reconcile
Run subscription reconciliation: move past_due subscriptions past grace to expired.

Headers: `Authorization: Bearer <access_token>` (admin required)
Success: 200 `{ "processed": <count>, "expired": <count> }`

## CV (`/api/v1/cv`)

### POST /cv/upload
Upload a CV file. Validated for MIME type and size (≤ 10 MB).

Headers: `Authorization: Bearer <access_token>`
Form: `file` (multipart)
Success: 200 `{ "id": "...", "original_filename": "...", "content_type": "...", "size_bytes": <n>, "uploaded_at": "..." }`
Errors: 413 too large, 415 unsupported type.

### GET /cv/me
Get own CV metadata (text not returned).

Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "id": "...", "original_filename": "...", "content_type": "...", "size_bytes": <n>, "uploaded_at": "..." }` or `{ }` if none.

### DELETE /cv/me
Delete own CV and remove from storage.

Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "deleted": true }`

### POST /cv/skill-gap
Analyze CV against a target role and skill list. Heuristic fallback when no AI provider configured.

Body: `{ "target_role": "string", "required_skills": ["string", ...] }`
Headers: `Authorization: Bearer <access_token>`
Success: 200 `{ "matched_skills": [...], "missing_skills": [...], "gap_score": <0-100>, "advice": "..." }`

## Learning Resources (`/api/v1/resources`)

> **Superseded (Dec 2026):** Phase 9 implements learning resources at
> `/api/v1/career/resources` and `/api/v1/admin/resources` with approval at
> `PATCH /api/v1/admin/resources/{id}/approval` and no delete endpoint. See
> `docs/PHASE_9_AI_CAREER_DEVELOPMENT.md`. The original spec is kept below.

### GET /resources
List approved resources, filtered by subscription entitlement.

Headers: `Authorization: Bearer <access_token>`
Query: `?category=...&access_level=free|plus|pro`
Success: 200 `{ "resources": [{ "id", "title", "category", "skill_level", "access_level", "source_url", "description", "is_approved", "created_at" }] }`

### GET /resources/{id}
Resource detail.

Headers: `Authorization: Bearer <access_token>`
Success: 200 resource object
Errors: 404 not found, 402 not entitled for plus/pro resources.

### POST /admin/resources
Create a resource (starts unapproved).

Headers: `Authorization: Bearer <access_token>` (admin required)
Body: `{ "title", "category", "skill_level", "access_level", "source_url", "description" }`
Success: 201 resource object

### PATCH /admin/resources/{id}
Update a resource.

Headers: `Authorization: Bearer <access_token>` (admin required)
Success: 200 updated resource

### PATCH /admin/resources/{id}/approve
Approve or reject a resource. Records reviewer and timestamp.

Headers: `Authorization: Bearer <access_token>` (admin required)
Body: `{ "is_approved": true|false, "reason": "string" }`
Success: 200 updated resource

### DELETE /admin/resources/{id}
Delete a resource.

Headers: `Authorization: Bearer <access_token>` (admin required)
Success: 200 `{ "deleted": true }`

## Error responses

All errors return:
```json
{ "detail": "human-readable message" }
```
Plus `Retry-After` header on 429 rate-limit responses.

## Security notes

- Access tokens: 60 minutes (configurable, capped 24h).
- Refresh tokens: 7 days, single-use, rotated on refresh.
- Email verification / password reset tokens: 1 hour, single-use.
- MFA TOTP: 30-second codes, 6 digits.
- Rate limits are Redis-backed and shared across API replicas; in-memory fallback if Redis is down.
