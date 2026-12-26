# Phase 6 — Production Readiness, Testing & Deployment

## Scope delivered

Phase 6 hardens the existing Phase 1–5 application without introducing recruiter, payment, or growth features.

### API and security
- Added `/ready`, a database-aware readiness endpoint. `/health` remains a lightweight process liveness endpoint.
- Added baseline response headers: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and API `Cache-Control`.
- HSTS is emitted only when `APP_ENV=production`; terminate TLS at a trusted reverse proxy and do not expose plain HTTP publicly.
- Production startup rejects wildcard, empty, and non-HTTPS CORS origins.
- Added a configurable Content-Length request-body guard (`MAX_REQUEST_BODY_BYTES`, default 1 MiB).
- API container now runs as an unprivileged user.
- Existing JWT secret validation, role authorization, parameterized SQLAlchemy queries, AI knowledge approval gate, feed URL validation, and audit records remain in place.

### Quality and delivery
- Added GitHub Actions CI for Python tests/compile checks and Next.js production build.
- Added PostgreSQL backup and restore scripts for PowerShell and POSIX shells.
- Docker API health check now uses database readiness rather than process liveness.
- Added release, rollback, backup, monitoring, and go-live checklists below.

## Verification performed in this build environment

| Check | Result |
|---|---|
| API smoke/integration tests | 31 passed |
| Python compile check | Run before release; command below |
| Alembic migration chain | Existing Phase 5 migrations retained; production API startup runs `alembic upgrade head` |
| Docker image build / live PostgreSQL | Not run in this environment |
| Next.js production build | CI workflow added; local dependency installation timed out, so build not verified here |
| External AI provider | Not tested; configure credentials only in deployment secrets |
| Third-party vulnerability scan | Not run; run `pip-audit` and `npm audit` in CI/release pipeline |

## Production deployment requirements

1. Use a managed PostgreSQL instance or persistent PostgreSQL volume with automated backups and tested restore.
2. Set `APP_ENV=production`.
3. Generate a unique `JWT_SECRET` with at least 48 characters. Never reuse the example value.
4. Set `POSTGRES_PASSWORD` and make sure `DATABASE_URL` uses the same credentials.
5. Set `CORS_ORIGINS` to exact HTTPS frontend origins. Do not use `*`.
6. Set `NEXT_PUBLIC_API_URL` to the public HTTPS API URL.
7. Put the web and API services behind a TLS reverse proxy/WAF. Restrict direct access to database port 5432; do not publish it.
8. Store `.env` and AI provider keys in a secret manager. Never commit them or include them in an image.
9. Run only one feed worker replica until distributed job locking is implemented.
10. Configure external rate limiting at the reverse proxy or a shared Redis-backed gateway before horizontal scaling. The current in-process limiter is an emergency guard, not a distributed control.

## Release procedure

```powershell
# 1. Back up the database before updating
.\scripts\backup-postgres.ps1

# 2. Check configuration and build
Copy-Item .env .env.backup
# Edit .env with production values in the deployment environment.
docker compose config
docker compose build --no-cache

# 3. Deploy (API container runs Alembic upgrade head before serving)
docker compose up -d

# 4. Verify service health and logs
docker compose ps
docker compose logs --tail=200 api web feed_worker
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/ready
```

Do not run `docker compose down -v` during a normal update. It removes named volumes and can delete database data.

## Rollback

- Keep the previous image/tag and database backup for each release.
- If only application code is faulty, redeploy the previous image while preserving the database volume.
- If a migration is not backward compatible, stop writes and restore the pre-release database backup using `scripts/restore-postgres.ps1`. Restore is destructive and requires explicit confirmation.
- Do not assume an Alembic downgrade is safe for production data. Review the migration and backup first.

## Monitoring and incident response

Monitor `/health`, `/ready`, container restart counts, API 4xx/5xx rates, 429 rates, database disk/connection usage, worker sync failures, stale sources, AI provider latency/errors, and backup age. Alert on repeated readiness failures, repeated worker errors, disk pressure, and missed backups. Keep logs free of passwords, bearer tokens, CV contents, and AI secrets.

## Known limitations / launch blockers

- Rate limiting is per process and memory-backed; a shared edge/Redis limiter is required for multiple API replicas.
- Feed URL DNS validation is not connection-pinned; use outbound egress controls or DNS pinning before accepting arbitrary public feed URLs in a hostile production environment.
- Feed worker has no distributed lease; deploy one worker only.
- Upload storage and malware scanning are not implemented; do not enable arbitrary file uploads without an isolated object store, MIME/content validation, size limits, and malware scanning.
- No payment gateway, recruiter portal, email delivery, or SLA/alerting integration is included.
- AI responses can be inaccurate; keep human review for consequential decisions and never use AI scores as the sole hiring criterion.
- This is a production-readiness engineering baseline, not a security certification or penetration-test report.

## Go-live checklist

- [ ] Production secrets generated and stored outside source control
- [ ] HTTPS, DNS, reverse proxy, WAF, and exact CORS origins configured
- [ ] PostgreSQL persistence, backup schedule, and restore drill verified
- [ ] CI passes on the exact release commit
- [ ] Database migration reviewed and applied
- [ ] Demo credentials and development seed data are not available in production
- [ ] Admin accounts use unique strong passwords and least privilege
- [ ] Logs/metrics/alerts configured; no secrets or sensitive user content logged
- [ ] Privacy policy, terms, data retention, and user support process reviewed
- [ ] AI limitations and human-review policy disclosed
- [ ] Feed worker limited to one replica; egress policy applied
- [ ] Rollback owner and previous release artifact identified
