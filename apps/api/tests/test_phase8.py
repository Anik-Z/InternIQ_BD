"""Phase 8 application-intelligence tests. Run: DATABASE_URL=sqlite:///./test.db pytest -q"""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app


def _tag():
    return uuid.uuid4().hex[:8]


def _admin_headers(client):
    r = client.post('/api/v1/auth/login', json={'email': 'admin@interniq.bd', 'password': 'InternIQ123!'})
    assert r.status_code == 200, r.text
    return {'Authorization': f"Bearer {r.json()['access_token']}"}


def _register_student(client, skills=None):
    tag = _tag()
    r = client.post('/api/v1/auth/register', json={
        'full_name': f'P8 Student {tag}', 'email': f'student-{tag}@example.com',
        'password': 'SecurePass123!', 'department': 'CSE'})
    assert r.status_code == 200, r.text
    headers = {'Authorization': f"Bearer {r.json()['access_token']}"}
    if skills is not None:
        patched = client.patch('/api/v1/students/me', headers=headers, json={'skills': skills})
        assert patched.status_code == 200, patched.text
    return r.json(), headers


def _make_open_listing(client, admin_headers, skills, title=None):
    tag = _tag()
    company = client.post('/api/v1/admin/companies', headers=admin_headers, json={
        'name': f'P8 Company {tag}', 'industry': 'Technology',
        'website': 'https://example.com', 'description': 'Phase 8 test company.'})
    assert company.status_code == 200, company.text
    listing = client.post('/api/v1/admin/internships', headers=admin_headers, json={
        'company_id': company.json()['id'], 'title': title or f'P8 Intern {tag}',
        'category': 'Technology', 'description': 'A role used by Phase 8 tests.', 'skills': skills})
    assert listing.status_code == 200, listing.text
    verified = client.patch(f"/api/v1/admin/internships/{listing.json()['id']}/verification",
                            headers=admin_headers, json={'verification_status': 'verified'})
    assert verified.status_code == 200, verified.text
    return company.json(), verified.json()


def _make_recruiter_with_listing(client, admin_headers, skills):
    tag = _tag()
    r = client.post('/api/v1/recruiters/register', json={
        'full_name': f'P8 Recruiter {tag}', 'email': f'recruiter-{tag}@example.com',
        'password': 'SecurePass123!', 'company_name': f'P8 Recruiter Co {tag}',
        'industry': 'Technology', 'website': 'https://example.com',
        'description': 'A Phase 8 test employer profile description.'})
    assert r.status_code == 200, r.text
    headers = {'Authorization': f"Bearer {r.json()['access_token']}"}
    company_id = client.get('/api/v1/recruiter/company', headers=headers).json()['id']
    approved = client.patch(f'/api/v1/admin/companies/{company_id}/verification',
                            headers=admin_headers, json={'approved': True})
    assert approved.status_code == 200, approved.text
    listing = client.post('/api/v1/recruiter/listings', headers=headers, json={
        'title': f'P8 Ranked Intern {tag}', 'category': 'Technology', 'deadline': '31 December',
        'description': 'A sufficiently detailed Phase 8 test internship description.',
        'skills': skills})
    assert listing.status_code == 200, listing.text
    client.patch(f"/api/v1/admin/internships/{listing.json()['id']}/verification",
                 headers=admin_headers, json={'verification_status': 'verified'})
    return headers, listing.json()


def test_cv_upload_txt_and_skill_gap():
    with TestClient(app) as client:
        _user, headers = _register_student(client)
        cv_text = (b"Software developer skilled in React, JavaScript, Git and SQL. "
                   b"Built REST API projects and dashboards with React.")
        upload = client.post('/api/v1/cv/upload', headers=headers,
                             files={'file': ('cv.txt', cv_text, 'text/plain')})
        assert upload.status_code == 200, upload.text
        assert 'React' in upload.json()['extracted_skills']
        assert upload.json()['id']
        gap = client.post('/api/v1/cv/skill-gap', headers=headers, json={
            'target_role': 'Software Engineer Intern', 'required_skills': ['React', 'Python', 'Git']})
        assert gap.status_code == 200, gap.text
        assert gap.json()['matched_skills'] == ['React', 'Git']
        assert gap.json()['missing_skills'] == ['Python']
        assert gap.json()['gap_score'] == 67
        bad = client.post('/api/v1/cv/upload', headers=headers,
                          files={'file': ('cv.exe', b'MZ', 'application/octet-stream')})
        assert bad.status_code == 415
        mine = client.get('/api/v1/cv/me', headers=headers)
        assert mine.json()['id'] == upload.json()['id']
        deleted = client.delete('/api/v1/cv/me', headers=headers)
        assert deleted.status_code == 200 and deleted.json()['deleted'] is True


def test_match_score_computed_on_apply_and_no_downgrade():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        _company, listing = _make_open_listing(client, admin, ['React', 'Python', 'Git', 'SQL'])
        _user, headers = _register_student(client, skills=['React', 'Git'])
        live = client.get(f"/api/v1/internships/{listing['id']}/match", headers=headers)
        assert live.status_code == 200 and live.json()['score'] == 50, live.text
        applied = client.post('/api/v1/applications', headers=headers, json={
            'internship_id': listing['id'], 'status': 'applied'})
        assert applied.status_code == 200, applied.text
        assert applied.json()['match_score'] == 50
        assert applied.json()['matched_skills'] == ['React', 'Git']
        assert set(applied.json()['missing_skills']) == {'Python', 'SQL'}
        # Re-saving must not downgrade an already-submitted application.
        again = client.post('/api/v1/applications', headers=headers, json={
            'internship_id': listing['id'], 'status': 'saved'})
        assert again.json()['status'] == 'applied'


def test_recruiter_ranking_shortlist_and_notifications():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        recruiter_headers, listing = _make_recruiter_with_listing(
            client, admin, ['React', 'Python', 'Git'])
        strong_user, strong_headers = _register_student(client, skills=['React', 'Python', 'Git'])
        weak_user, weak_headers = _register_student(client, skills=['React'])
        for headers in (strong_headers, weak_headers):
            r = client.post('/api/v1/applications', headers=headers, json={
                'internship_id': listing['id'], 'status': 'applied'})
            assert r.status_code == 200, r.text
        ranked = client.get(f"/api/v1/recruiter/listings/{listing['id']}/ranked-applicants",
                            headers=recruiter_headers)
        assert ranked.status_code == 200, ranked.text
        applicants = ranked.json()['applicants']
        assert applicants[0]['student_id'] == strong_user['user']['id']
        assert applicants[0]['rank'] == 1 and applicants[0]['match_score'] == 100
        assert applicants[1]['match_score'] is not None and applicants[1]['match_score'] < 100
        bulk = client.post(f"/api/v1/recruiter/listings/{listing['id']}/shortlist-top",
                           headers=recruiter_headers, json={'limit': 1, 'min_score': 90})
        assert bulk.status_code == 200 and bulk.json()['shortlisted'] == 1, bulk.text
        inbox = client.get('/api/v1/notifications/me', headers=strong_headers)
        assert any(n['type'] == 'application_shortlisted' for n in inbox.json())
        # Unshortlist via the single-application endpoint.
        app_id = bulk.json()['application_ids'][0]
        off = client.post(f'/api/v1/recruiter/applications/{app_id}/shortlist',
                          headers=recruiter_headers, json={'shortlisted': False})
        assert off.status_code == 200 and off.json()['is_shortlisted'] is False


def test_interview_scheduling_lifecycle():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        recruiter_headers, listing = _make_recruiter_with_listing(client, admin, ['React'])
        _user, student_headers = _register_student(client, skills=['React'])
        applied = client.post('/api/v1/applications', headers=student_headers, json={
            'internship_id': listing['id'], 'status': 'applied'})
        assert applied.status_code == 200, applied.text
        application_id = applied.json()['id']
        past = client.post('/api/v1/recruiter/interviews', headers=recruiter_headers, json={
            'application_id': application_id, 'scheduled_at': '2020-01-01T10:00:00Z'})
        assert past.status_code == 400
        future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
        created = client.post('/api/v1/recruiter/interviews', headers=recruiter_headers, json={
            'application_id': application_id, 'scheduled_at': future,
            'duration_minutes': 45, 'mode': 'Online', 'location': 'meet.example.com/p8'})
        assert created.status_code == 201, created.text
        schedule_id = created.json()['id']
        mine = client.get('/api/v1/students/me/interviews', headers=student_headers)
        assert any(s['id'] == schedule_id for s in mine.json())
        responded = client.post(f'/api/v1/students/me/interviews/{schedule_id}/respond',
                                headers=student_headers, json={'response': 'confirmed'})
        assert responded.status_code == 200 and responded.json()['status'] == 'confirmed'
        recruiter_inbox = client.get('/api/v1/notifications/me', headers=recruiter_headers)
        assert any(n['type'] == 'interview_confirmed' for n in recruiter_inbox.json())
        new_future = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
        moved = client.patch(f'/api/v1/recruiter/interviews/{schedule_id}',
                             headers=recruiter_headers, json={'scheduled_at': new_future})
        assert moved.status_code == 200 and moved.json()['status'] == 'scheduled', moved.text
        cancelled = client.patch(f'/api/v1/recruiter/interviews/{schedule_id}',
                                 headers=recruiter_headers, json={'status': 'cancelled'})
        assert cancelled.status_code == 200 and cancelled.json()['status'] == 'cancelled'
        blocked = client.patch(f'/api/v1/recruiter/interviews/{schedule_id}',
                               headers=recruiter_headers, json={'notes': 'too late'})
        assert blocked.status_code == 409


def test_cv_download_only_when_attached_to_application():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        recruiter_headers, listing = _make_recruiter_with_listing(client, admin, ['React'])
        other_headers, _other_listing = _make_recruiter_with_listing(client, admin, ['React'])
        _user, student_headers = _register_student(client)
        upload = client.post('/api/v1/cv/upload', headers=student_headers,
                             files={'file': ('cv.txt', b'Analyst skilled in SQL and MS Excel for dashboards.', 'text/plain')})
        assert upload.status_code == 200, upload.text
        applied = client.post('/api/v1/applications', headers=student_headers, json={
            'internship_id': listing['id'], 'status': 'applied', 'cv_upload_id': upload.json()['id']})
        assert applied.status_code == 200, applied.text
        download = client.get(f"/api/v1/recruiter/applications/{applied.json()['id']}/cv",
                              headers=recruiter_headers)
        assert download.status_code == 200 and b'SQL' in download.content
        denied = client.get(f"/api/v1/recruiter/applications/{applied.json()['id']}/cv",
                            headers=other_headers)
        assert denied.status_code == 404


def test_application_analytics_for_all_roles():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        recruiter_headers, listing = _make_recruiter_with_listing(client, admin, ['React', 'Python'])
        _user, student_headers = _register_student(client, skills=['React'])
        applied = client.post('/api/v1/applications', headers=student_headers, json={
            'internship_id': listing['id'], 'status': 'applied'})
        assert applied.status_code == 200
        student_view = client.get('/api/v1/students/me/application-analytics', headers=student_headers)
        assert student_view.status_code == 200, student_view.text
        assert student_view.json()['total_applications'] >= 1
        assert student_view.json()['average_match_score'] == 50
        recruiter_view = client.get('/api/v1/recruiter/analytics', headers=recruiter_headers)
        assert recruiter_view.status_code == 200, recruiter_view.text
        assert recruiter_view.json()['total_applications'] == 1
        assert recruiter_view.json()['listings'][0]['average_match_score'] == 50
        admin_view = client.get('/api/v1/admin/analytics/applications', headers=admin)
        assert admin_view.status_code == 200, admin_view.text
        assert admin_view.json()['total_applications'] >= 1
        assert 'notifications_by_status' in admin_view.json()
        assert client.get('/api/v1/admin/analytics/applications', headers=student_headers).status_code == 403


def test_refresh_token_rotation_and_revocation():
    with TestClient(app) as client:
        body, _headers = _register_student(client)
        first_refresh = body['refresh_token']
        rotated = client.post('/api/v1/auth/refresh', json={'refresh_token': first_refresh})
        assert rotated.status_code == 200, rotated.text
        second_refresh = rotated.json()['refresh_token']
        assert second_refresh != first_refresh
        reuse = client.post('/api/v1/auth/refresh', json={'refresh_token': first_refresh})
        assert reuse.status_code == 401
        access_headers = {'Authorization': f"Bearer {rotated.json()['access_token']}"}
        revoked = client.post('/api/v1/auth/revoke-sessions', headers=access_headers)
        assert revoked.status_code == 200 and revoked.json()['revoked'] >= 1
        after = client.post('/api/v1/auth/refresh', json={'refresh_token': second_refresh})
        assert after.status_code == 401


def test_email_verification_and_password_reset_tokens():
    from app.database import SessionLocal
    from app.email import send_password_reset, send_verification_email
    from app.models import User
    from sqlalchemy import select
    with TestClient(app) as client:
        body, _headers = _register_student(client)
        email = body['user']['email']
        db = SessionLocal()
        try:
            user = db.scalar(select(User).where(User.email == email))
            verify_token = send_verification_email(user, db)
            reset_token = send_password_reset(user, db)
        finally:
            db.close()
        assert verify_token and reset_token  # dev mode returns raw tokens
        verified = client.post('/api/v1/auth/verify-email', json={'token': verify_token})
        assert verified.status_code == 200 and verified.json()['verified'] is True
        reused = client.post('/api/v1/auth/verify-email', json={'token': verify_token})
        assert reused.status_code == 400
        reset = client.post('/api/v1/auth/reset-password', json={
            'token': reset_token, 'password': 'BrandNewPass123!'})
        assert reset.status_code == 200 and reset.json()['reset'] is True
        login = client.post('/api/v1/auth/login', json={'email': email, 'password': 'BrandNewPass123!'})
        assert login.status_code == 200
        forgot = client.post('/api/v1/auth/forgot-password', json={'email': 'nobody@example.com'})
        assert forgot.status_code == 200 and forgot.json()['sent'] is True  # no enumeration


def test_mfa_enroll_verify_and_disable():
    from app import mfa as mfa_module
    with TestClient(app) as client:
        _body, headers = _register_student(client)
        enrolled = client.post('/api/v1/auth/mfa/enroll', headers=headers)
        assert enrolled.status_code == 200, enrolled.text
        secret = enrolled.json()['secret']
        current = mfa_module._totp_now(secret)
        wrong = next(code for code in ('000000', '111111', '123456') if code != current)
        bad = client.post('/api/v1/auth/mfa/verify', headers=headers, json={'code': wrong})
        assert bad.status_code == 401
        good = client.post('/api/v1/auth/mfa/verify', headers=headers, json={'code': current})
        assert good.status_code == 200 and good.json()['mfa_enabled'] is True, good.text
        bad_disable = client.post('/api/v1/auth/mfa/disable', headers=headers,
                                  json={'password': 'WrongPass123!', 'code': current})
        assert bad_disable.status_code == 401
