# InternIQ BD — Architecture

## Architecture style
Modular monolith plus independently deployable background workers. This keeps the initial product easy to develop and operate while preserving domain boundaries for future service extraction.

## Runtime components
- Next.js web client: student and admin experiences.
- FastAPI application: REST API, authentication, authorization and business logic.
- PostgreSQL: relational data; pgvector is the planned vector extension for RAG.
- Redis/Celery: planned background job infrastructure for collection, parsing, AI tasks and notifications.
- Object storage: planned private CV and document storage.

## Domains
Identity, student profiles, companies, internships, source provenance, company intelligence, preparation, learning, assessments, applications, subscriptions, usage metering and administration.

## Subscription architecture
Feature code calls a central entitlement/usage service. Plans define entitlements; user subscriptions reference a plan code and lifecycle status; usage records count feature consumption by month. A payment adapter will later create/renew/cancel subscriptions through verified payment webhooks. Never trust a browser-supplied payment success state.

## Data collection
Use a connector interface for authorized APIs, RSS feeds, permitted HTML pages, documents, manual entry and user-submitted URLs. Validate domains and redirects; block localhost/private IP ranges; respect terms, robots directives, rate limits and applicable law. Normalize and deduplicate before review. Preserve source URL, source name and collection timestamps.

## AI/RAG
Approved source documents are parsed, chunked, embedded and stored with source metadata. Retrieval must enforce user permissions and source freshness. AI answers distinguish official evidence, community reports and model predictions. Retrieved content is untrusted data, never system instructions.

## Security
JWT authentication, RBAC, password hashing, CORS allowlist, input validation, rate limiting, audit logs, secure file handling, SSRF protections and backups. Production deployment must use TLS, managed secrets and rotated signing keys.


## Phase 7 recruiter and public discovery flow
Recruiter registration creates a pending company profile. Admin verification activates the company. Recruiter listing submission creates a pending listing; admin moderation is still required for public visibility. Applicant queries are scoped by joining applications to internship records owned by the recruiter company. Public company details return only verified, open and unexpired listings.
