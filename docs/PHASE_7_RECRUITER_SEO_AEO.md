# Phase 7 — Recruiter Portal, SEO and AEO

## Scope delivered

### Recruiter and company portal
- Recruiter self-registration creates a `recruiter` user and a company profile in pending review state.
- A company must be approved by an administrator before its recruiter can publish listings.
- Recruiters can view their company profile and listing metrics, submit internship listings, review applicants, and move applicants through assessment, interview, offer or rejection stages.
- Recruiter listing edits return the listing to pending moderation. A recruiter cannot change the company ID or access another company's listings/applications.
- Existing admin company creation marks the company as verified; recruiter-created companies require an explicit admin decision.
- Admin dashboard company cards now expose approve/revoke verification controls.

### API additions
- `POST /api/v1/recruiters/register`
- `GET /api/v1/recruiter/company`
- `GET /api/v1/recruiter/dashboard`
- `POST /api/v1/recruiter/listings`
- `PATCH /api/v1/recruiter/listings/{listing_id}`
- `GET /api/v1/recruiter/applications`
- `PATCH /api/v1/recruiter/applications/{application_id}`
- `PATCH /api/v1/admin/companies/{company_id}/verification`

### Database
Migration `0005_recruiter_portal` adds nullable `companies.owner_user_id` and `companies.is_verified`. It uses Alembic batch operations for SQLite compatibility. Upgrade and downgrade/re-upgrade were exercised against SQLite.

## SEO implementation
- Metadata defaults, title templates, description, canonical URL, Open Graph, Twitter cards and language metadata.
- Dynamic `sitemap.xml` containing public static pages, verified open internship pages and active company pages.
- `robots.txt` disallows account/admin/recruiter surfaces and references the sitemap.
- Server-rendered index pages at `/internships` and `/companies`.
- Server-rendered detail pages at `/internships/{id}` and `/companies/{id}` with unique metadata and canonical URLs.
- Schema.org `JobPosting` markup is emitted only for verified listings. Sample listings are noindexed and are not placed in the sitemap.
- Schema.org `Organization` markup for InternIQ BD and employer profiles.
- `manifest.webmanifest` and `/llms.txt` public machine-readable platform description.
- Public company detail API now excludes pending, rejected, closed and expired listings.

## AEO / answer engine content
- `/guides` provides direct, concise answers to common Bangladesh internship questions.
- FAQ structured data describes the visible FAQ content; do not add hidden or misleading FAQ markup.
- `/llms.txt` states platform scope, trust labels and the difference between sample and verified opportunities.
- Public detail pages use clear headings, concise role facts and official source links.

## Required deployment configuration
For local development use `http://localhost:3000`. Before production, set the actual public domain and API origin; do not leave the example value:

```env
NEXT_PUBLIC_SITE_URL=https://YOUR-REAL-DOMAIN
INTERNAL_API_URL=http://api:8000/api/v1
NEXT_PUBLIC_API_URL=https://YOUR-REAL-DOMAIN/api/v1
```

Configure a reverse proxy so the public API is available at the intended `NEXT_PUBLIC_API_URL`, or change that value to the real public API origin. The default fallback domain is a development placeholder and must be replaced before launch.

## Admin company approval
1. Sign in with an administrator account.
2. Open **Companies & feeds**.
3. Review the company name, website, location and description.
4. Select **Approve company** only after independently verifying the business and recruiter relationship.
5. The recruiter can then submit listings. Each listing still requires separate listing moderation before public visibility.

## Recruiter usage
1. Open `/company`.
2. Register the recruiter and company profile, or sign in with an existing recruiter account.
3. Wait for admin company verification.
4. Submit an internship listing with accurate requirements and deadline.
5. After listing moderation, monitor applications and update candidate status.

## Search engine launch checklist (manual)
1. Connect Google Search Console and Bing Webmaster Tools for the actual domain.
2. Verify domain ownership using DNS or provider-supported verification.
3. Submit `https://YOUR-REAL-DOMAIN/sitemap.xml`.
4. Inspect the homepage, `/internships`, one verified internship and one company URL for indexing and canonical correctness.
5. Test JobPosting and Organization markup with the relevant Schema.org/Google validators. Rich results are never guaranteed.
6. Configure analytics and consent/privacy notices appropriate to the deployment and applicable law; no analytics ID is bundled.
7. Add a real Open Graph/social sharing image and favicon/brand assets before launch.
8. Keep listings fresh: close filled/expired roles promptly, use accurate deadlines, and avoid indexing sample or unverified listings.
9. Earn legitimate links from university career offices, employer career pages, professional communities and relevant Bangladesh education/career resources. Do not buy spam links.
10. Monitor Search Console indexing, Core Web Vitals, crawl errors, search queries and conversions monthly.

## AEO/editorial checklist
- Answer the question directly in the first paragraph.
- Use specific Bangladesh context only where accurate and supportable.
- State publication/update dates for time-sensitive advice.
- Attribute employer facts to official company sources.
- Clearly label sample, pending and verified content.
- Publish original practical guidance; do not mass-generate near-duplicate city/keyword pages.
- Avoid unsupported claims such as guaranteed placements, salary guarantees or “best” rankings.

## Limitations / not included
- No search ranking or AI answer placement is guaranteed.
- Google/Bing verification, analytics, advertising, backlink outreach and IndexNow credentials require the real domain and owner accounts.
- No employer email-domain verification, document/KYB upload or multi-user company team invitations yet.
- No applicant CV download or file storage was added; recruiter sees only the applicant name, email and application status currently stored by the platform.
- Recruiter portal is a functional baseline; add email notifications, audit events, candidate consent controls and company-team RBAC before large-scale commercial launch.
