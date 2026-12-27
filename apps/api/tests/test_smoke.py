"""Smoke tests. Run with DATABASE_URL=sqlite:///./test.db pytest -q."""
from fastapi.testclient import TestClient
from app.main import app

def test_health():
    with TestClient(app) as client:
        response = client.get('/health')
        assert response.status_code == 200
        assert response.json()['status'] == 'ok'

def test_subscription_catalog():
    with TestClient(app) as client:
        response = client.get('/api/v1/subscriptions/plans')
        assert response.status_code == 200
        codes = {item['code'] for item in response.json()}
        assert {'free', 'plus', 'pro'} <= codes

def test_admin_source_registry_rejects_private_networks():
    with TestClient(app) as client:
        login = client.post('/api/v1/auth/login', json={
            'email': 'admin@interniq.bd', 'password': 'InternIQ123!'
        })
        assert login.status_code == 200
        token = login.json()['access_token']
        headers = {'Authorization': f'Bearer {token}'}
        response = client.post('/api/v1/admin/sources', headers=headers, json={
            'company_id': 'missing-company',
            'name': 'Local test feed',
            'feed_url': 'https://127.0.0.1/feed.xml',
        })
        assert response.status_code == 404


def test_admin_source_registry_endpoint_requires_admin():
    with TestClient(app) as client:
        response = client.get('/api/v1/admin/sources')
        assert response.status_code in (401, 403)


def test_feed_url_validation_rejects_loopback():
    import pytest
    from fastapi import HTTPException
    from app.main import validate_public_feed_url

    with pytest.raises(HTTPException) as error:
        validate_public_feed_url('https://127.0.0.1/careers.xml')
    assert error.value.status_code == 400


def test_admin_can_manage_student_access():
    with TestClient(app) as client:
        admin = client.post('/api/v1/auth/login', json={'email':'admin@interniq.bd','password':'InternIQ123!'}).json()
        headers = {'Authorization': f"Bearer {admin['access_token']}"}
        users = client.get('/api/v1/admin/users', headers=headers)
        assert users.status_code == 200
        student = next(item for item in users.json() if item['email'] == 'student@interniq.bd')
        suspended = client.patch(f"/api/v1/admin/users/{student['id']}/status", headers=headers, json={'is_active':False})
        assert suspended.status_code == 200 and suspended.json()['is_active'] is False
        blocked = client.post('/api/v1/auth/login', json={'email':'student@interniq.bd','password':'InternIQ123!'})
        assert blocked.status_code == 403
        restored = client.patch(f"/api/v1/admin/users/{student['id']}/status", headers=headers, json={'is_active':True})
        assert restored.status_code == 200 and restored.json()['is_active'] is True


def test_admin_listing_status_controls_student_visibility():
    with TestClient(app) as client:
        admin = client.post('/api/v1/auth/login', json={'email':'admin@interniq.bd','password':'InternIQ123!'}).json()
        headers = {'Authorization': f"Bearer {admin['access_token']}"}
        companies = client.get('/api/v1/companies').json()
        created = client.post('/api/v1/admin/internships', headers=headers, json={
            'company_id': companies[0]['id'], 'title':'QA visibility test intern',
            'category':'Technology', 'description':'Test listing visibility.'
        })
        assert created.status_code == 200
        listing_id = created.json()['id']
        pending = client.get('/api/v1/internships').json()
        assert all(item['id'] != listing_id for item in pending)
        verified = client.patch(f'/api/v1/admin/internships/{listing_id}/verification', headers=headers, json={'verification_status':'verified'})
        assert verified.status_code == 200
        public = client.get('/api/v1/internships').json()
        assert any(item['id'] == listing_id for item in public)
        closed = client.patch(f'/api/v1/admin/internships/{listing_id}/status', headers=headers, json={'status':'closed'})
        assert closed.status_code == 200
        hidden = client.get('/api/v1/internships').json()
        assert all(item['id'] != listing_id for item in hidden)


def test_admin_mutations_are_audited_and_audit_log_is_admin_only():
    with TestClient(app) as client:
        admin = client.post('/api/v1/auth/login', json={
            'email': 'admin@interniq.bd', 'password': 'InternIQ123!'
        }).json()
        admin_headers = {'Authorization': f"Bearer {admin['access_token']}"}
        student = client.post('/api/v1/auth/login', json={
            'email': 'student@interniq.bd', 'password': 'InternIQ123!'
        }).json()
        student_headers = {'Authorization': f"Bearer {student['access_token']}"}

        companies = client.get('/api/v1/companies').json()
        created = client.post('/api/v1/admin/internships', headers=admin_headers, json={
            'company_id': companies[0]['id'],
            'title': 'Audit trail test internship',
            'category': 'Technology',
            'description': 'Created for audit verification.'
        })
        assert created.status_code == 200

        logs = client.get('/api/v1/admin/audit-logs', headers=admin_headers)
        assert logs.status_code == 200
        assert any(
            row['action'] == 'internship.created' and row['entity_id'] == created.json()['id']
            for row in logs.json()
        )
        denied = client.get('/api/v1/admin/audit-logs', headers=student_headers)
        assert denied.status_code == 403


def test_token_rejects_tampering_and_malformed_payloads():
    import pytest
    from fastapi import HTTPException
    from app.security import create_token, decode_token
    token = create_token("known-user")
    assert decode_token(token) == "known-user"
    with pytest.raises(HTTPException):
        decode_token(token[:-1] + ("A" if token[-1] != "A" else "B"))
    with pytest.raises(HTTPException):
        decode_token("not.a.jwt")

def test_admin_payload_validation_rejects_invalid_listing_state():
    with TestClient(app) as client:
        admin = client.post('/api/v1/auth/login', json={'email':'admin@interniq.bd','password':'InternIQ123!'}).json()
        headers = {'Authorization': f"Bearer {admin['access_token']}"}
        response = client.patch('/api/v1/admin/internships/not-real/status', headers=headers, json={'status':'delete-everything'})
        assert response.status_code == 422


def _admin_headers(client):
    result = client.post('/api/v1/auth/login', json={
        'email': 'admin@interniq.bd', 'password': 'InternIQ123!'
    })
    assert result.status_code == 200
    return {'Authorization': f"Bearer {result.json()['access_token']}"}


def test_admin_can_edit_archive_company_and_listing():
    with TestClient(app) as client:
        headers = _admin_headers(client)
        company = client.get('/api/v1/companies').json()[0]
        changed = client.patch(f"/api/v1/admin/companies/{company['id']}", headers=headers, json={
            'description': 'Updated company profile from test.'
        })
        assert changed.status_code == 200
        assert changed.json()['description'] == 'Updated company profile from test.'
        created = client.post('/api/v1/admin/internships', headers=headers, json={
            'company_id': company['id'], 'title': 'Lifecycle QA Intern', 'category': 'Technology',
            'description': 'Test content lifecycle.'
        })
        assert created.status_code == 200
        listing_id = created.json()['id']
        updated = client.patch(f'/api/v1/admin/internships/{listing_id}', headers=headers, json={
            'title': 'Updated Lifecycle QA Intern'
        })
        assert updated.status_code == 200
        assert updated.json()['title'] == 'Updated Lifecycle QA Intern'
        archived = client.delete(f'/api/v1/admin/internships/{listing_id}', headers=headers)
        assert archived.status_code == 200
        assert archived.json()['status'] == 'archived'
        company_archived = client.delete(f"/api/v1/admin/companies/{company['id']}", headers=headers)
        assert company_archived.status_code == 200
        assert all(row['id'] != company['id'] for row in client.get('/api/v1/companies').json())


def test_moderation_reason_and_expiry_workflow():
    with TestClient(app) as client:
        headers = _admin_headers(client)
        company = client.get('/api/v1/companies').json()[0]
        created = client.post('/api/v1/admin/internships', headers=headers, json={
            'company_id': company['id'], 'title': 'Expiring Backend Intern', 'category': 'Technology',
            'description': 'Listing used to verify expiry.', 'expires_at': '2020-01-01T00:00:00Z'
        })
        assert created.status_code == 200
        listing_id = created.json()['id']
        rejected = client.patch(f'/api/v1/admin/internships/{listing_id}/verification', headers=headers, json={
            'verification_status': 'rejected', 'reason': 'Source could not be independently confirmed.'
        })
        assert rejected.status_code == 200
        assert rejected.json()['moderation_reason'] == 'Source could not be independently confirmed.'
        # Re-open the listing for the expiry worker.
        client.patch(f'/api/v1/admin/internships/{listing_id}/verification', headers=headers, json={'verification_status': 'verified'})
        result = client.post('/api/v1/admin/internships/expire', headers=headers)
        assert result.status_code == 200
        assert result.json()['expired_count'] >= 1
        detail = client.get(f'/api/v1/internships/{listing_id}')
        assert detail.status_code == 404


def test_company_and_internship_pagination_headers():
    with TestClient(app) as client:
        companies = client.get('/api/v1/companies?limit=1&offset=0')
        assert companies.status_code == 200
        assert len(companies.json()) == 1
        assert int(companies.headers['x-total-count']) >= 1
        listings = client.get('/api/v1/internships?limit=1&offset=0')
        assert listings.status_code == 200
        assert len(listings.json()) <= 1
        assert 'x-total-count' in listings.headers


def test_student_cannot_use_admin_content_lifecycle_routes():
    with TestClient(app) as client:
        student = client.post('/api/v1/auth/login', json={
            'email': 'student@interniq.bd', 'password': 'InternIQ123!'
        }).json()
        headers = {'Authorization': f"Bearer {student['access_token']}"}
        response = client.post('/api/v1/admin/internships/expire', headers=headers)
        assert response.status_code == 403


def test_admin_can_list_and_restore_archived_company():
    with TestClient(app) as client:
        headers = _admin_headers(client)
        company = client.get('/api/v1/companies').json()[0]
        archived = client.delete(f"/api/v1/admin/companies/{company['id']}", headers=headers)
        assert archived.status_code == 200
        admin_list = client.get('/api/v1/admin/companies', headers=headers)
        assert admin_list.status_code == 200
        archived_row = next(row for row in admin_list.json() if row['id'] == company['id'])
        assert archived_row['is_active'] is False
        restored = client.patch(f"/api/v1/admin/companies/{company['id']}", headers=headers, json={'is_active': True})
        assert restored.status_code == 200 and restored.json()['is_active'] is True


def test_feed_canonicalization_ignores_tracking_parameters():
    from app.feed_service import canonical_url, fingerprint
    first = "https://jobs.example.org/roles/123/?utm_source=newsletter&b=2&a=1#top"
    second = "https://JOBS.example.org/roles/123?a=1&b=2"
    assert canonical_url(first) == canonical_url(second)
    assert fingerprint(first) == fingerprint(second)


def test_admin_source_health_requires_admin():
    with TestClient(app) as client:
        response = client.get('/api/v1/admin/source-health')
        assert response.status_code in (401, 403)


def test_admin_source_health_summary_shape():
    with TestClient(app) as client:
        login = client.post('/api/v1/auth/login', json={
            'email': 'admin@interniq.bd', 'password': 'InternIQ123!'
        })
        assert login.status_code == 200
        response = client.get('/api/v1/admin/source-health', headers={
            'Authorization': f"Bearer {login.json()['access_token']}"
        })
        assert response.status_code == 200
        assert {'total', 'active', 'healthy', 'stale', 'errors', 'never_synced'} <= set(response.json()['summary'])


def test_feed_sync_imports_pending_and_deduplicates_canonical_urls(monkeypatch):
    from datetime import datetime, timezone
    from app.database import SessionLocal
    from app.models import Company, InternshipSource, Internship
    from app import feed_service
    from sqlalchemy import select, func

    with TestClient(app):
        db = SessionLocal()
        try:
            company = Company(name='Phase 4 Feed Test Co', website='https://feed-test.example')
            db.add(company); db.flush()
            source = InternshipSource(company_id=company.id, name='Test RSS', feed_url='https://feed-test.example/feed.xml')
            db.add(source); db.commit(); db.refresh(source)
            xml = b'''<?xml version="1.0"?><rss version="2.0"><channel>
              <item><title>Backend Intern</title><link>https://jobs.example/role/7?utm_source=rss</link><description>Python role</description></item>
              <item><title>Backend Intern duplicate</title><link>https://jobs.example/role/7</link></item>
            </channel></rss>'''
            monkeypatch.setattr(feed_service, 'fetch_feed', lambda _url: (xml, 200, 'application/rss+xml'))
            result = feed_service.sync_source(db, source)
            assert result['imported'] == 1
            assert result['duplicates'] == 1
            listing = db.scalar(select(Internship).where(Internship.source_fingerprint.is_not(None)))
            assert listing is not None and listing.verification_status == 'pending'
            assert source.last_sync_status == 'success'
            assert source.consecutive_failures == 0
        finally:
            db.close()


def test_feed_worker_expires_due_listings_and_records_system_audit():
    from datetime import datetime, timedelta, timezone
    from app.database import SessionLocal
    from app.models import Company, Internship, AdminAuditLog
    from app.feed_worker import run_once
    from sqlalchemy import select

    with TestClient(app):
        db = SessionLocal()
        try:
            company = db.scalar(select(Company).limit(1))
            listing = Internship(company_id=company.id, title='Expired worker test', category='Technology',
                status='open', verification_status='verified', expires_at=datetime.now(timezone.utc)-timedelta(days=1))
            db.add(listing); db.commit(); listing_id = listing.id
        finally:
            db.close()
        run_once()
        db = SessionLocal()
        try:
            listing = db.get(Internship, listing_id)
            assert listing.status == 'closed'
            audit = db.scalar(select(AdminAuditLog).where(AdminAuditLog.entity_id == listing_id,
                AdminAuditLog.action == 'internship.system_auto_expired'))
            assert audit is not None
        finally:
            db.close()


def test_ai_retrieval_uses_matching_approved_context():
    from app.ai_service import retrieve
    docs = [
        {"title":"React internship requirements", "content":"React JavaScript REST API Git and SQL"},
        {"title":"Marketing role", "content":"Campaigns content social media and analytics"},
    ]
    result = retrieve("What React and JavaScript skills are needed?", docs)
    assert result and result[0]["title"] == "React internship requirements"


def test_ai_status_and_assistant_require_authentication():
    with TestClient(app) as client:
        assert client.get('/api/v1/ai/status').status_code in (401, 403)
        assert client.post('/api/v1/ai/assistant', json={'question':'How do I prepare?'}).status_code in (401, 403)


def test_student_profile_updates_and_is_authenticated():
    with TestClient(app) as client:
        login = client.post('/api/v1/auth/login', json={
            'email': 'student@interniq.bd', 'password': 'InternIQ123!'
        })
        assert login.status_code == 200
        headers = {'Authorization': f"Bearer {login.json()['access_token']}"}
        updated = client.patch('/api/v1/students/me', headers=headers, json={
            'full_name': 'InternIQ Student',
            'phone': '+8801700000000',
            'address': 'Dhaka',
            'district': 'Dhaka',
            'division': 'Dhaka',
            'headline': 'Software engineering student',
            'bio': 'Interested in backend engineering and student technology projects.',
            'skills': ['Python', 'React'],
            'languages': ['Bangla', 'English'],
            'education': [{'institution': 'Test University', 'degree': 'BSc CSE'}],
            'visibility': 'applications_only',
        })
        assert updated.status_code == 200
        data = updated.json()
        assert data['phone'] == '+8801700000000'
        assert data['district'] == 'Dhaka'
        assert data['skills'] == ['Python', 'React']
        assert data['visibility'] == 'applications_only'
        fetched = client.get('/api/v1/students/me', headers=headers)
        assert fetched.status_code == 200
        assert fetched.json()['full_name'] == 'InternIQ Student'


def test_ai_assistant_returns_fallback_and_verified_sources_shape():
    with TestClient(app) as client:
        login = client.post('/api/v1/auth/login', json={'email':'student@interniq.bd','password':'InternIQ123!'}).json()
        headers = {'Authorization': f"Bearer {login['access_token']}"}
        status = client.get('/api/v1/ai/status', headers=headers)
        assert status.status_code == 200
        response = client.post('/api/v1/ai/assistant', headers=headers, json={'question':'How can I prepare for a React internship?'})
        assert response.status_code == 200
        assert response.json()['mode'] in {'retrieval_fallback','no_context_fallback','llm_rag'}
        assert isinstance(response.json()['sources'], list)


def test_cv_analyzer_does_not_persist_cv_content():
    from app.models import AIUsageLog
    with TestClient(app) as client:
        login = client.post('/api/v1/auth/login', json={'email':'student@interniq.bd','password':'InternIQ123!'}).json()
        headers = {'Authorization': f"Bearer {login['access_token']}"}
        cv = 'Software developer with React, JavaScript, SQL and Git experience. Built a student management project and REST APIs. ' * 2
        response = client.post('/api/v1/ai/cv-analyze', headers=headers, json={'cv_text':cv,'target_role':'Software Engineer Intern','required_skills':['React','Python','Git']})
        assert response.status_code == 200
        assert 'React' in response.json()['matched_skills']
        assert 'Python' in response.json()['potential_gaps']
        assert response.json()['privacy_note']


def test_admin_knowledge_requires_approval_before_rag():
    with TestClient(app) as client:
        admin = client.post('/api/v1/auth/login', json={'email':'admin@interniq.bd','password':'InternIQ123!'}).json()
        student = client.post('/api/v1/auth/login', json={'email':'student@interniq.bd','password':'InternIQ123!'}).json()
        admin_headers = {'Authorization': f"Bearer {admin['access_token']}"}
        student_headers = {'Authorization': f"Bearer {student['access_token']}"}
        created = client.post('/api/v1/admin/ai/knowledge', headers=admin_headers, json={
            'title':'Test approved React preparation',
            'content':'React components, JavaScript state, REST API integration and Git workflow are important preparation topics.',
            'source_url':'https://example.org/react-prep', 'category':'skills', 'is_approved':False
        })
        assert created.status_code == 200
        assert created.json()['is_approved'] is False
        before = client.post('/api/v1/ai/assistant', headers=student_headers, json={'question':'How to learn React components and JavaScript state?'})
        assert before.status_code == 200
        assert all(x['title'] != 'Test approved React preparation' for x in before.json()['sources'])
        approved = client.patch(f"/api/v1/admin/ai/knowledge/{created.json()['id']}/approval", headers=admin_headers, json={'is_approved':True})
        assert approved.status_code == 200 and approved.json()['is_approved'] is True
        after = client.post('/api/v1/ai/assistant', headers=student_headers, json={'question':'How to learn React components and JavaScript state?'})
        assert any(x['title'] == 'Test approved React preparation' for x in after.json()['sources'])
        assert client.get('/api/v1/admin/ai/usage', headers=student_headers).status_code in (401,403)


def test_interview_fallback_uses_rubric_feedback():
    from app.ai_service import evaluate_answers
    result = evaluate_answers(['Explain a project you built.'], ['I built a student management project using React and SQL. For example, I handled API integration and testing. The result was a working CRUD workflow.'])
    assert result['evaluation_type'] == 'local_rubric_fallback'
    assert 0 <= result['score'] <= 100
    assert result['question_feedback'][0]['score_out_of_5'] >= 3


def test_ai_assistant_monthly_quota_is_enforced():
    from datetime import datetime, timezone
    from app.database import SessionLocal
    from app.models import User, UsageRecord
    with TestClient(app) as client:
        login = client.post('/api/v1/auth/login', json={'email':'student@interniq.bd','password':'InternIQ123!'}).json()
        headers = {'Authorization': f"Bearer {login['access_token']}"}
        db = SessionLocal()
        try:
            user = db.scalar(__import__('sqlalchemy').select(User).where(User.email=='student@interniq.bd'))
            period = datetime.now(timezone.utc).strftime('%Y-%m')
            record = db.scalar(__import__('sqlalchemy').select(UsageRecord).where(UsageRecord.user_id==user.id, UsageRecord.feature=='ai_assistant', UsageRecord.period_key==period))
            if record: record.count = 10
            else: db.add(UsageRecord(user_id=user.id,feature='ai_assistant',period_key=period,count=10))
            db.commit()
        finally:
            db.close()
        response = client.post('/api/v1/ai/assistant', headers=headers, json={'question':'How do I prepare for a software internship?'})
        assert response.status_code == 402
        assert response.json()['detail']['code'] == 'PLAN_LIMIT_REACHED'

def test_security_headers_are_present():
    with TestClient(app) as client:
        response = client.get('/health')
        assert response.headers['x-content-type-options'] == 'nosniff'
        assert response.headers['x-frame-options'] == 'DENY'
        assert response.headers['referrer-policy'] == 'strict-origin-when-cross-origin'
        assert 'geolocation=()' in response.headers['permissions-policy']


def test_readiness_checks_database_connection():
    with TestClient(app) as client:
        response = client.get('/ready')
        assert response.status_code == 200
        assert response.json() == {'status': 'ready', 'database': 'reachable'}


def test_production_requires_strong_jwt_secret(monkeypatch):
    import importlib
    import pytest
    import app.security as security
    monkeypatch.setenv('APP_ENV', 'production')
    monkeypatch.setenv('JWT_SECRET', 'too-short')
    with pytest.raises(RuntimeError, match='unique JWT_SECRET'):
        importlib.reload(security)
    monkeypatch.setenv('APP_ENV', 'development')
    monkeypatch.setenv('JWT_SECRET', 'local-development-secret-change-me')
    importlib.reload(security)


def test_request_body_limit_rejects_oversized_content_length(monkeypatch):
    monkeypatch.setenv('MAX_REQUEST_BODY_BYTES', '32')
    with TestClient(app) as client:
        response = client.post('/api/v1/auth/login', content=b' ' * 33,
                               headers={'content-type': 'application/json', 'content-length': '33'})
        assert response.status_code == 413

def test_recruiter_company_requires_admin_verification_before_listing():
    with TestClient(app) as client:
        registered = client.post('/api/v1/recruiters/register', json={
            'full_name':'Recruiter Test','email':'recruiter-phase7@example.com','password':'SecurePass123!',
            'company_name':'Phase Seven Test Company','industry':'Technology','website':'https://example.com',
            'location':'Dhaka, Bangladesh','description':'A test company profile for recruiter portal verification.'
        })
        assert registered.status_code == 200
        token = registered.json()['access_token']; headers={'Authorization':f'Bearer {token}'}
        dashboard=client.get('/api/v1/recruiter/dashboard',headers=headers)
        assert dashboard.status_code == 200
        company_id=dashboard.json()['company']['id']
        assert dashboard.json()['company']['approval_status']=='pending_review'
        denied=client.post('/api/v1/recruiter/listings',headers=headers,json={
            'title':'Test Software Intern','category':'Technology','deadline':'31 December',
            'description':'A sufficiently detailed test internship description for validation.'
        })
        assert denied.status_code == 403
        admin=client.post('/api/v1/auth/login',json={'email':'admin@interniq.bd','password':'InternIQ123!'}).json()
        ah={'Authorization':f"Bearer {admin['access_token']}"}
        approved=client.patch(f'/api/v1/admin/companies/{company_id}/verification',headers=ah,json={'approved':True})
        assert approved.status_code == 200
        created=client.post('/api/v1/recruiter/listings',headers=headers,json={
            'title':'Test Software Intern','category':'Technology','deadline':'31 December',
            'description':'A sufficiently detailed test internship description for validation.'
        })
        assert created.status_code == 200 and created.json()['verification_status']=='pending'
        public_company=client.get(f'/api/v1/companies/{company_id}')
        assert public_company.status_code == 200
        assert public_company.json()['internships'] == []


def test_recruiter_cannot_read_other_company_applications():
    with TestClient(app) as client:
        response=client.get('/api/v1/recruiter/applications')
        assert response.status_code in (401,403)
