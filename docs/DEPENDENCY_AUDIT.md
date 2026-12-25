# Dependency & Build Audit — Phase 3

## Declared backend dependencies

| Package | Pinned version | Purpose |
|---|---:|---|
| FastAPI | 0.115.12 | HTTP API |
| Uvicorn | 0.34.0 | ASGI server |
| SQLAlchemy | 2.0.39 | ORM |
| psycopg[binary] | 3.2.6 | PostgreSQL driver |
| Pydantic | 2.10.6 | Request validation |
| Alembic | 1.15.1 | Database migrations |

## Declared frontend dependencies

| Package | Version | Purpose |
|---|---:|---|
| Next.js | 15.2.4 | Web framework |
| React / React DOM | 19.0.0 | UI runtime |
| lucide-react | ^0.468.0 | Icons |
| Tailwind CSS | ^4.0.12 | Styling |
| TypeScript | ^5.8.2 | Type checking |
| @tailwindcss/postcss | ^4.0.12 | CSS processing |
| @types/node/react/react-dom | pinned ranges | Type declarations |

## Phase 2 changes
- Added Alembic configuration and initial schema baseline.
- API Docker image now includes migrations and runs `alembic upgrade head` before Uvicorn.
- Production mode disables automatic schema creation and demo account/data seeding.
- `.env.example` now contains explicit development placeholders; compose requires database and JWT secrets instead of silently using the old default JWT secret.
- No additional runtime dependency was introduced for rate limiting or Phase 3. Unused `pydantic-settings` and `python-multipart` declarations were removed. Test-only packages were moved to `requirements-dev.txt`; the API Docker image installs runtime dependencies only. Frontend direct dependency ranges were changed to exact versions. A generated npm lockfile is still required for fully reproducible transitive dependency installs.

## Validation performed
- Python compileall: passed.
- Backend pytest: 15 passed.
- Alembic migration: run separately in the release check; do not infer production DB compatibility from SQLite alone.
- Frontend direct package versions are pinned exactly, but dependencies are not installed in this environment; Next production build must be run in an environment with npm registry access.
- `npm install` / lockfile generation was not claimed as successful here.
- Vulnerability scan (pip-audit/npm audit), Docker image scan and live PostgreSQL integration test remain release gates.

## Required next commands (PowerShell)
```powershell
Copy-Item .env.example .env
# Edit .env and set strong unique POSTGRES_PASSWORD and JWT_SECRET values.
docker compose build --no-cache
docker compose up -d
docker compose logs -f api
```

For a local migration check without Docker:
```powershell
cd apps/api
$env:DATABASE_URL = "sqlite:///./migration-check.db"
python -m alembic upgrade head
python -m alembic current
```

Before deployment, add and commit a generated `package-lock.json` and use `npm ci` in the web Docker build for reproducible frontend dependency resolution.


## Phase 3 dependency and validation update

No new runtime package was introduced for Phase 3. The implementation uses the existing FastAPI, Pydantic, SQLAlchemy and Alembic dependencies. A new Alembic revision `0002_content_moderation` adds content lifecycle fields.

Validation performed in the build environment:
- Python compilation: passed.
- Backend automated tests: 14 passed.
- Alembic upgrade to `0002_content_moderation` and downgrade to base on a fresh SQLite database: passed.
- PostgreSQL integration: not run (no live PostgreSQL service available in the validation environment).
- Frontend production build: not run because project node modules are not installed in this environment. TypeScript syntax transpilation is checked separately.

No claim of a completed CVE vulnerability scan is made. Run `pip-audit` and `npm audit` in CI once package registries and lockfiles are available.

## Phase 4 dependency and worker audit

No new Python package was added for Phase 4. The ingestion service uses Python standard-library networking, hashing, XML parsing and scheduling primitives plus the existing FastAPI/SQLAlchemy/Alembic stack. A separate `feed_worker` container reuses the API image and database configuration; it does not add another runtime dependency or frontend package.

Validation performed for Phase 4:
- Python compileall: passed.
- Backend automated tests: 20 passed.
- Feed canonicalization and duplicate-import behavior: tested with mocked RSS data; no external feed requests made.
- Automatic expiry and system audit record: tested.
- Alembic upgrade, downgrade to `0002_content_moderation`, and re-upgrade to head on SQLite: passed.
- Frontend TSX transpile syntax check: passed.
- Docker Compose runtime/build, live PostgreSQL, Next.js production build and vulnerability scans: not run in this environment.

No CVE scan is claimed. Run `pip-audit`, `npm audit` after generating a lockfile, and a container image scan in CI. The worker is intentionally configured as one replica; distributed locking is not yet implemented.

## Phase 5 dependency review

- No new Python or Node runtime dependencies were added for AI integration. The provider adapter uses Python standard-library `urllib` and JSON.
- AI is optional and uses an OpenAI-compatible chat-completions endpoint when configured.
- RAG retrieval is lexical and database-backed; pgvector and embedding packages are intentionally not installed in this phase.
- Existing dependency pins are unchanged. Docker image build and live external-provider calls were not available in the implementation environment and remain deployment checks.

## Phase 6 release validation

CI installs the pinned API dependencies and runs tests/compile checks; the frontend CI job installs dependencies and runs the Next.js production build. A third-party vulnerability scan is not included in this phase; run `pip-audit` and `npm audit` and review findings before production release. Docker/live PostgreSQL validation must be performed in the deployment environment.

## Phase 7 dependency review
- No new third-party runtime packages were added.
- Recruiter portal uses the existing FastAPI, SQLAlchemy, Pydantic, Next.js and React stack.
- SEO sitemap/robots/manifest use built-in Next.js Metadata Route APIs.
- Structured data is emitted as JSON-LD without adding a schema package.
- Continue routine vulnerability scanning and lockfile review before production deployment.
