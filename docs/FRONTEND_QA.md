# Frontend interaction QA — current pass

## Improvements in this pass

- Login and registration actions now prevent duplicate submissions and show a waiting state.
- Expired API sessions (HTTP 401) clear the stale local token and return the user to sign-in.
- Failed API refreshes show a clear message instead of silently appearing to refresh successfully.
- Preparation, application-save, mock-interview, and admin listing actions guard against duplicate requests.
- Mock interview submission requires at least one non-empty answer.
- Admin listing creation requires a company, title, and description.
- Admin can edit/archive/restore company records, edit/archive internship listings, provide a reason when rejecting a listing, and run the expiry sweep.
- Archived company state is visible in the admin company directory; archived companies are excluded from the student-facing directory.
- Modal and mobile navigation can be dismissed with Escape.
- Added `npm run typecheck` for a repeatable TypeScript check after dependencies are installed.

## Verification performed

- Backend: `python -m compileall -q app tests` — passed.
- Backend: `python -m pytest -q` — 15 passed.
- Migration: Alembic upgrade and downgrade round-trip on SQLite — passed.
- Frontend source: TypeScript compiler parsing reported no syntax/JSX parse errors.

## Verification still blocked

The frontend dependency installation could not complete because the npm registry request timed out in the build environment. Consequently, the full Next.js build and dependency-backed TypeScript typecheck have not yet been run. Run the following from `apps/web` on a machine with npm registry access:

```powershell
npm install
npm run typecheck
npm run build
```

Do not treat this QA pass as a production security or accessibility audit.

## Phase 7 QA
- Recruiter portal route `/company` supports company registration, recruiter sign-in, company approval state, listing submission and applicant status updates.
- Public server-rendered routes `/internships`, `/internships/[id]`, `/companies`, `/companies/[id]` and `/guides` provide indexable content.
- `robots.txt`, `sitemap.xml`, `manifest.webmanifest` and `llms.txt` are exposed by Next.js route/static handling.
- TypeScript transpilation syntax checks passed for all touched TS/TSX files. Full Next.js typecheck/build remains unverified because `node_modules` is not installed in this environment.

## Phase 13 coding lab QA

- `npm run typecheck` and `npm run build` pass for the rebuilt coding lab
  (`CodingLab.tsx`, `CodingLabProgress.tsx`, `codingLabClient.ts`) and
  assessment-centre reliability changes.
- Verified by code review/typecheck: abortable catalog/detail/hint/progress
  requests, timeout/error/retry states, server-backed Python run/submit,
  local JS/Pyodide fallback, cached drafts/solved state, progress and paginated
  submission history with owned detail, inline assessment load retry, local
  per-attempt draft restore and `beforeunload` warning.
- Not performed in a browser in this pass: live click-through with a running API,
  Pyodide CDN download/execution, worker cancellation and shared-device storage
  checks. These remain manual QA before release.
