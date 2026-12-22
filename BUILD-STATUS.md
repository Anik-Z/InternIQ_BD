# InternIQ BD — Phase 6 Build Status

## Included

Cumulative application containing Phases 1–5 plus Phase 6 production-readiness changes.

- API: FastAPI, SQLAlchemy, Alembic, JWT auth, role separation, internship lifecycle, applications, subscriptions, AI preparation, feed ingestion.
- Frontend: Next.js 15 / React 19 / Tailwind 4.
- Infrastructure: PostgreSQL 16, API, single feed worker, web service via Docker Compose.
- Phase 6: readiness endpoint, security headers, strict production CORS validation, request Content-Length limit, non-root API and web containers, CI workflows, database backup/restore scripts, operational documentation.

## Checks completed for this archive

- `PYTHONPATH=apps/api DATABASE_URL=sqlite:////tmp/interniq-phase6-final.db pytest -q apps/api/tests/test_smoke.py` — **31 passed**.
- `python -m compileall -q apps/api/app apps/api/tests` — passed.
- `docker-compose.yml` parsed successfully; services `db`, `api`, `feed_worker`, `web` present.
- ZIP integrity test — passed.

## Not verified here

- Docker image builds and live PostgreSQL deployment.
- Next.js production build; local npm dependency installation timed out. CI workflow is included to run it in GitHub Actions.
- External AI provider calls and third-party dependency vulnerability scans.

## Important launch limitations

See `docs/PHASE_6_PRODUCTION_READINESS.md`. In particular, the in-memory rate limiter is not distributed, feed-worker locking is single-replica only, feed DNS validation is not connection-pinned, and this release is not a security certification or penetration-test report.
