# Phase 11 — University & Campus Integration

Phase 11 adds a university workspace and campus layer on top of the existing
InternIQ BD student, recruiter and admin platform:

- Verified university accounts with a dedicated portal and dashboard.
- Student affiliation verification managed by the university's career services
  office, with admin oversight of university accounts.
- Career services management (workshops, advising, resources and events).
- University-specific internship listings that are visible and applicable only
  to verified students of that university, while still requiring admin listing
  verification before publication.
- Campus recruitment programs (career fairs, drives, hackathons, mentorship,
  workshops) with verified-student registration and capacity limits.
- Student **Campus & university** view for verification, campus listings,
  career services and programs, plus admin **Universities** management.

The implementation builds on the existing FastAPI + SQLAlchemy + Alembic API
and the Next.js 15 / React 19 frontend. All behaviour is deterministic and
provider-free: no AI provider, CV parsing or new external service is required.

> Status: implementation plan and delivered contract. Verification results are
> recorded at the bottom of this document.

## 1. Scope

### In scope

1. University registration (`/api/v1/universities/register`) creating a
   `university` role account linked to one university profile. New accounts
   start unverified/inactive and are approved or revoked by an admin.
2. University dashboard and scoped management endpoints for the owner account.
3. Student verification workflow: student submits a verification request with
   university, student identifier, department, graduation year and optional
   note; the university approves or rejects it with a reason; only one active
   (pending or verified) request is allowed per student.
4. Career services CRUD for the verified university; published services are
   visible only to that university's verified students.
5. University-specific internship listings linked to an approved company
   directory record and to the university. They are administered by the
   university, still require admin listing verification, are excluded from
   public discovery and are only visible/applicable to verified students of
   that university.
6. Campus recruitment programs managed by the university with draft/published/
   closed/archived states, optional partner company, schedule, capacity and
   skills. Verified students can register/cancel within capacity; the
   university can review registrations.
7. Notifications for verification requests/decisions and program
   registrations; admin audit log entries for university verification changes.
8. Migration `0009_university_campus_integration` (guarded, additive), Phase 11
   pytest coverage, student/university/admin UI and documentation updates.

### Out of scope / limitations

- No document upload (transcripts, ID cards) or automated identity checks.
  Student verification is a university-reviewed attestation based on submitted
  identifier fields and an optional note.
- No SSO, university email-domain auto-verification, or bulk student roster
  import.
- University-specific listings are linked to an existing approved company
  record; universities cannot create companies through this workflow. Global
  admin verification of each listing remains mandatory.
- No campus program payments, ticketing, attendance check-in, waitlists or
  calendar sync. Registration is a simple registered/cancelled state with a
  hard capacity count.
- Recruiter-targeted university listings, messaging between universities and
  recruiters, and campus placement analytics are not included.
- AI providers are not used by Phase 11. All counts, ordering and eligibility
  checks are deterministic.
- No CSV export of verification queues or program rosters.

## 2. Data model

Migration `0009_university_campus_integration` revises
`0008_assessment_interview_platform`. It creates new tables and adds two
nullable/defaulted columns to the existing `internships` table.

### `universities`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | UUID |
| `name` | String(180), unique, indexed | institution name |
| `location` | String(180) | default `Dhaka, Bangladesh` |
| `website` | String(500) | validated `http://` or `https://` |
| `description` | Text | institution overview |
| `logo_text` | String(8) | initials used in UI |
| `owner_user_id` | FK users.id SET NULL, nullable, indexed | `university` role account |
| `is_verified` | Boolean | admin approval |
| `is_active` | Boolean | admin approval/suspension |
| `created_at` | DateTime(tz) | |

### `university_student_verifications`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `university_id` | FK universities.id CASCADE, indexed | |
| `student_user_id` | FK users.id CASCADE, indexed | student account |
| `student_identifier` | String(80) | student/roll identifier |
| `department` | String(100) | student-supplied department |
| `graduation_year` | Integer nullable | |
| `note` | Text | optional note to reviewer |
| `status` | String(20), indexed | `pending`, `verified`, `rejected` |
| `review_reason` | Text | optional decision reason |
| `reviewed_by_user_id` | FK users.id SET NULL, nullable | university reviewer |
| `reviewed_at` | DateTime(tz) nullable | |
| `created_at`, `updated_at` | DateTime(tz) | |

Unique constraint `uq_university_student_verification` on
`(university_id, student_user_id)`. Application logic enforces one active
(pending or verified) request per student across universities.

### `university_career_services`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `university_id` | FK universities.id CASCADE, indexed | |
| `created_by_user_id` | FK users.id SET NULL, nullable | |
| `title` | String(220) | |
| `service_type` | String(30) | `workshop`, `advising`, `resource`, `event` |
| `description` | Text | |
| `url` | String(700) | optional; must be HTTPS when present |
| `location` | String(180) | optional |
| `scheduled_at` | DateTime(tz) nullable | optional event/workshop time |
| `is_published` | Boolean, indexed | visible to verified students |
| `created_at`, `updated_at` | DateTime(tz) | |

### `campus_programs`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `university_id` | FK universities.id CASCADE, indexed | |
| `created_by_user_id` | FK users.id SET NULL, nullable | |
| `company_id` | FK companies.id SET NULL, nullable, indexed | optional partner |
| `title` | String(220) | |
| `description` | Text | |
| `program_type` | String(30) | `career_fair`, `recruitment_drive`, `hackathon`, `mentorship`, `workshop`, `other` |
| `starts_at` | DateTime(tz) | required |
| `ends_at` | DateTime(tz) nullable | must be after `starts_at` |
| `location` | String(180) | |
| `mode` | String(40) | default `On-campus` |
| `capacity` | Integer nullable | optional hard cap |
| `skills` | JSON list | focus skills |
| `status` | String(20), indexed | `draft`, `published`, `closed`, `archived` |
| `created_at`, `updated_at` | DateTime(tz) | |

### `campus_program_registrations`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `program_id` | FK campus_programs.id CASCADE, indexed | |
| `user_id` | FK users.id CASCADE, indexed | verified student |
| `status` | String(20), indexed | `registered`, `cancelled` |
| `created_at`, `updated_at` | DateTime(tz) | |

Unique constraint `uq_campus_program_registration` on `(program_id, user_id)`.

### Existing table changes: `internships`

| Column | Type | Notes |
|---|---|---|
| `university_id` | FK universities.id SET NULL, nullable, indexed | set for campus listings |
| `visibility` | String(20), default `public` | `public` or `university_only` |

Existing rows receive `visibility = 'public'`. Public listing discovery,
company detail pages, public internship detail and AI assistant retrieval only
include public listings. Campus listings are returned only by campus endpoints
to verified students of the owning university.

### Migration notes

- Table, column and index creation is guarded with SQLAlchemy inspection so
  databases where `0001_initial_schema` already created model tables upgrade
  cleanly.
- `downgrade()` drops the Phase 11 tables (children first), removes the
  `ix_internships_university_id` index and the two new internship columns when
  present, then drops `universities`.

## 3. University accounts and admin oversight

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/universities/register` | public | Register university representative account |
| GET | `/api/v1/universities` | public | List verified active universities |
| GET | `/api/v1/universities/{id}` | public | Verified active university detail |
| GET | `/api/v1/admin/universities` | admin | All universities with owner and counts |
| POST | `/api/v1/admin/universities` | admin | Create a university and representative account directly |
| PATCH | `/api/v1/admin/universities/{id}/verification` | admin | Approve/revoke university account |
| GET | `/api/v1/university/dashboard` | university owner | University profile and metrics |

Registration rules:

- Email must be unique (409) and password 10–128 characters.
- University name is unique case-insensitively (409).
- Website must start with `http://` or `https://`; description requires at
  least 30 characters.
- Creates a `User(role="university")` and an unverified/inactive `University`.
  Login is allowed, dashboard reads work, but management mutations require
  admin approval.

Admin `POST /api/v1/admin/universities` accepts
`{name, location?, website, description (30+ chars), owner_full_name,
owner_email, owner_password (10–128), approved? (default true)}`. It creates the
university and its linked `university`-role representative account in one
transaction (`approved=true` verifies/activates immediately; `approved=false`
starts pending review). Duplicate representative email or case-insensitive
university name returns 409; invalid website/description/password returns 422.
The creation is audited as `university.created` with
`{name, approved, owner_email}` through `record_admin_action`.

Admin `PATCH .../verification` accepts `{approved: bool, reason?: str}`. It sets
both `is_verified` and `is_active` to `approved`, logs
`university.verification_changed` through `record_admin_action` with the
decision and reason, and returns the admin university shape. Revoking a
university immediately blocks its management endpoints and hides its campus
content from students.

## 4. Student verification workflow

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/students/me/university-verification` | student | Submit or resubmit a verification request |
| GET | `/api/v1/students/me/university-verification` | student | Own verification requests (newest update first) |
| GET | `/api/v1/university/verifications?status=` | verified university | Own verification queue |
| PATCH | `/api/v1/university/verifications/{id}` | verified university | Approve/reject with optional reason |

Rules:

- The target university must be verified and active (400 otherwise, 404 for
  unknown IDs).
- A student cannot have a pending or verified request at another university
  (409). A verified student cannot request another university (409).
- Submitting to the same university while pending or verified returns 409.
  A previously rejected request is updated back to `pending` (200) with review
  metadata cleared; a new request returns 201.
- Submitting notifies the university owner. Approving/rejecting notifies the
  student and records reviewer, timestamp and reason. Approval sets
  `StudentProfile.university` to the canonical university name and refuses
  (409) if the student is already verified with another university.
- Reviewers can only access their own university's records; other universities
  receive 404. Non-student accounts cannot submit student requests (403).

Student verification response includes student name/email, university name,
identifier, department, graduation year, note, status, decision reason,
reviewer and timestamps.

## 5. Career services management

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| GET | `/api/v1/university/career-services` | verified university | List own services (published or draft) |
| POST | `/api/v1/university/career-services` | verified university | Create service (201) |
| PATCH | `/api/v1/university/career-services/{id}` | verified university | Update service |
| DELETE | `/api/v1/university/career-services/{id}` | verified university | Delete own service |
| GET | `/api/v1/campus/career-services` | verified student | Published services of own university |

Validation: `service_type` in `workshop|advising|resource|event`, title 3–220,
description 10–10,000, optional URL must use HTTPS, optional `scheduled_at`
must be ISO-8601. Ownership is enforced on every update/delete (404 otherwise).
Deleting a career service is a hard delete because nothing references it.

## 6. University-specific internship listings

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| GET | `/api/v1/university/listings` | verified university | List own campus listings |
| POST | `/api/v1/university/listings` | verified university | Create campus listing (pending admin review) |
| PATCH | `/api/v1/university/listings/{id}` | verified university | Update own listing or status |
| GET | `/api/v1/campus/internships` | verified student | Open verified campus listings for own university |
| GET | `/api/v1/campus/internships/{id}` | verified student | One accessible campus listing |
| POST | `/api/v1/applications` | verified student | Existing application endpoint enforces campus eligibility |

Rules:

- University must be verified and active. The referenced company must exist,
  be active and be verified (404/400 otherwise).
- New campus listings use `visibility="university_only"`,
  `university_id=<own university>`, `verification_status="pending"`,
  `status="open"`, `source_name="University campus portal"`.
- Content edits reset listing verification to `pending`, clear reviewer and
  moderation reason, and require fresh admin verification. A status-only change
  (`open|closed|archived`) does not reset verification.
- Campus listings never appear in public `/api/v1/internships`, public
  `/api/v1/internships/{id}`, company public detail or AI assistant retrieval.
- Campus students see only verified, open, non-expired campus listings where
  the listing belongs to their university and the university remains verified
  and active. Applications and match lookups enforce the same eligibility.
- Admin listing approval remains the existing
  `PATCH /api/v1/admin/internships/{id}/verification` endpoint and is required
  before any student can see or apply to the listing.

## 7. Campus recruitment programs

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| GET | `/api/v1/university/programs` | verified university | List own programs with registration counts |
| POST | `/api/v1/university/programs` | verified university | Create program (201, default draft) |
| PATCH | `/api/v1/university/programs/{id}` | verified university | Update program metadata/status |
| GET | `/api/v1/university/programs/{id}/registrations` | verified university | Registration roster for own program |
| GET | `/api/v1/campus/programs` | verified student | Published programs for own university |
| POST | `/api/v1/campus/programs/{id}/register` | verified student | Register (201; 409 full/already/closed) |
| DELETE | `/api/v1/campus/programs/{id}/register` | verified student | Cancel own active registration |

Program validation:

- `program_type` in `career_fair|recruitment_drive|hackathon|mentorship|workshop|other`.
- `starts_at` is required and ISO-8601; optional `ends_at` must be after
  `starts_at`. Optional partner `company_id` must reference an active verified
  company.
- Capacity, when present, is 1–10,000. Skills are cleaned/deduplicated.
- Status is `draft|published|closed|archived`; students only see and register
  for `published` programs belonging to their verified university.
- Registration is unique per program/student. Re-registering while already
  registered returns 409; capacity counts active registrations. A cancelled
  registration can be re-activated if space exists. Programs whose `ends_at`
  has passed reject new registrations (409). Registering notifies the
  university owner; cancellation marks the row `cancelled` and frees a seat.

## 8. Student campus overview

`GET /api/v1/campus/overview` (student role) returns:

- `is_verified`: whether the student has an active verified affiliation with
  an admin-approved university.
- `verification`: the current verified request if present, otherwise the most
  recently updated request (pending/rejected), or null.
- `verified_university`: canonical university shape when verified, otherwise
  null.
- `career_services`: published career services of the verified university.
- `listings`: verified open non-expired campus internships of the university.
- `programs`: published campus programs with `registered_count` and
  `my_registration_status`.
- `disclaimer`: explanation that affiliation is verified by the university
  career services office and campus content is restricted to verified students.

When the student is not verified, campus content arrays are empty. Direct
campus content endpoints (`/campus/internships`, `/campus/career-services`,
`/campus/programs`, `/campus/programs/{id}/register`) return 403 for
unverified students.

## 9. Frontend

- **`/university`** (`apps/web/app/university/page.tsx` +
  `UniversityPortal.tsx`): dedicated university portal with register/login,
  approval status, dashboard metrics, verification queue approve/reject,
  career services management, campus listing creation/editing and program
  management with registration rosters. Uses
  `localStorage` key `interniq_university_token`.
- **Student workspace** (`apps/web/app/page.tsx`): new WORKSPACE navigation
  item **Campus & university** rendering `CampusHub.tsx`; university-role
  sign-in on the root login form redirects to `/university`.
- **Admin console**: new **Universities** navigation item rendering
  `AdminUniversities.tsx` with account counts and approve/revoke controls.
  Admin overview also exposes university counts.

## 10. Tests and verification

Phase 11 tests (`apps/api/tests/test_phase11.py`) cover:

- University registration validation, duplicate checks, pending state, admin
  approval/revocation, audit log, public listing and role isolation.
- Student verification request uniqueness, cross-university isolation,
  approval/profile update, rejection/re-submission and notifications.
- Career services publishing/URL validation, campus listing creation requiring
  verified companies, admin listing verification, public discovery exclusion
  and verified-student-only listing/application/match access.
- Campus program validation, draft/published visibility, capacity, duplicate
  registration, cancellation/re-registration, roster access and ended/closed
  program enforcement.
- Admin direct university creation (`POST /api/v1/admin/universities`) with
  representative account, validation, duplicate checks, immediate approval vs
  pending review, representative login, public visibility and
  `university.created` audit (`test_admin_can_add_university_with_representative_account`).

Run:

```powershell
$env:PYTHONPATH="apps/api"
$env:DATABASE_URL="sqlite:///C:/Users/HP/AppData/Local/Temp/opencode/_verify11.db"
$env:CV_STORAGE_DIR="C:/Users/HP/AppData/Local/Temp/opencode/_cvverify11"
$env:CODE_RUNNER_ENABLED="true"
.\.venv\Scripts\python.exe -m pytest apps/api/tests -q
```

Full verification results are recorded below after implementation.

## 11. Verification results

Verified in this build environment (Windows, Python 3.13):

- `python -m compileall apps/api/app` — passed.
- `pytest apps/api/tests -q` on a fresh SQLite database with
  `CODE_RUNNER_ENABLED=true` — **59 passed** (54 prior phases + 5 Phase 11
  tests in `tests/test_phase11.py`). The same suite also passed against a
  fresh PostgreSQL 16 database.
- Later admin Add-university extension: the new
  `test_admin_can_add_university_with_representative_account` passed; the full
  suite is **68 passed** on a fresh SQLite database (68 tests including newer
  phases); PostgreSQL was not re-run for this small addition. The admin
  **Universities → Add university** browser flow was also verified live on
  temporary development servers (filled form → created and approved a
  university plus representative login, row appeared with counts and the
  representative email).
- Alembic cycle on SQLite and PostgreSQL 16: fresh `upgrade head` →
  `downgrade 0008_assessment_interview_platform` → `upgrade head`, ending at
  `0009_university_campus_integration (head)`. All five Phase 11 tables and
  the `internships.university_id` / `internships.visibility` columns plus the
  university index are dropped and re-created cleanly. SQLite uses batch mode
  for both upgrade and downgrade because SQLite cannot add or drop FK-bound
  columns directly; the added FK is explicitly named for batch mode.
- PostgreSQL rehearsal exposed Alembic's default
  `alembic_version.version_num VARCHAR(32)` being shorter than Phase 10/11
  revision IDs; `alembic/env.py` now widens that column to `VARCHAR(128)` on
  PostgreSQL before migrations run (revision IDs are unchanged).
- `npm run typecheck` and `npm run build` in `apps/web` — passed (includes
  the `/university` route).
- Live browser flow against temporary API/web servers: university
  registration → admin approval → student affiliation request → university
  approval → verified student view → university publishes a career service
  (`CV Clinic Live`) → student sees it. The only browser console errors were
  `/favicon.ico` 404s; the app now ships `apps/web/app/icon.svg`.

Not verified / not included:

- Real microphone speech recognition, browser TTS and real SMTP delivery are
  outside Phase 11 scope.
- No optional LLM provider is used by Phase 11; all Phase 11 behaviour is
  deterministic and provider-free.
- Student verification remains an attestation based on submitted details (no
  document upload/verification provider); campus programs have no payment or
  attendance check-in workflow; career-services analytics are not implemented.
