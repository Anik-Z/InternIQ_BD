# InternIQ BD — Administration Guide

## Role separation

Student accounts see the student workspace: dashboard, internship discovery, company directory, preparation, interview practice, applications, learning library and progress.

Administrator accounts see a separate administration console. Student navigation and student dashboard content are not shown to administrators.

## Admin console capabilities

- **Overview:** student, company, internship and pending-review counts.
- **Student accounts:** list student accounts, inspect department and membership, suspend/reactivate access, and manually assign Free, Plus or Pro.
- **Internship management:** create listings, filter by verification status, verify/reject listings, and open/close/archive listings.
- **Companies & feeds:** add companies to the directory used by students.
- **RSS source registry:** register public HTTPS feeds, sync them, and pause/resume sources.
- **Subscriptions:** review plan entitlements and manually assign plans to students.

Suspending a student blocks login and invalidates authenticated access on subsequent API requests. Re-activation restores access. Subscription assignment is administrative only; it does not charge a payment method.

## Publication rules

A listing is visible in student discovery only when its verification status is `verified` (or it is clearly labelled sample seed data) and its status is `open` (or sample seed data). Pending, rejected, closed and archived listings are hidden from students.

## Responsive layout

The app uses a fixed, independently scrollable desktop sidebar, a sticky translucent page header, a tablet-width sidebar, and a mobile slide-in navigation drawer with a dismissible backdrop. Admin tables/cards wrap controls on narrow screens. Layout breakpoints cover desktop, tablet and mobile widths.

## Demo accounts

- Student: `student@interniq.bd`
- Admin: `admin@interniq.bd`
- Password for both: `InternIQ123!`

Change demo credentials and the JWT secret before any public deployment. Do not use the demo credentials in production.

## Phase 4 feed operations

The Internship management page shows active feed health counts, last sync outcome, consecutive failures, total imported items and the next scheduled check. Use **Sync feed** for an immediate one-source run. The worker checks due active feeds automatically. Imported items always enter the pending moderation queue; administrators must verify them before students can see them.

A feed marked stale has not succeeded within `FEED_STALE_AFTER_HOURS` (default 36). An error status means the latest attempt failed; inspect the stored message and confirm that the registered URL is a public HTTPS RSS/Atom endpoint. Pause sources that are no longer trusted or maintained. The worker also closes listings after their configured expiry timestamp.

## AI knowledge and usage (Phase 5)

Use the authenticated admin API to add knowledge documents with `POST /api/v1/admin/ai/knowledge`. New records default to unapproved; set `is_approved` true only after reviewing source accuracy and rights to use the content. Change approval through `PATCH /api/v1/admin/ai/knowledge/{id}/approval` with `{ "is_approved": true }`. Review aggregate usage with `GET /api/v1/admin/ai/usage`.

Configure the optional provider in the API service environment (`AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL`). Restart the API after changing values. Do not place provider keys in frontend variables or commit them. With blank settings the platform uses local retrieval/rubric fallbacks.

## Phase 6 operational checks

Use `/health` for process liveness and `/ready` for database readiness. Before releases, take a PostgreSQL backup with `scripts/backup-postgres.ps1`; restore only after confirming the destructive prompt. Review worker logs and source-health metrics after deployment.
