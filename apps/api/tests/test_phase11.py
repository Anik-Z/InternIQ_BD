"""Phase 11 university & campus integration tests."""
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


def _register_student(client, *, department='CSE'):
    tag = _tag()
    r = client.post('/api/v1/auth/register', json={
        'full_name': f'P11 Student {tag}', 'email': f'student-{tag}@example.com',
        'password': 'SecurePass123!', 'department': department})
    assert r.status_code == 200, r.text
    body = r.json()
    return body, {'Authorization': f"Bearer {body['access_token']}"}


def _register_university(client, admin_headers, *, approve=True, name=None):
    tag = _tag()
    payload = {
        'full_name': f'P11 Officer {tag}',
        'email': f'university-{tag}@example.com',
        'password': 'SecurePass123!',
        'university_name': name or f'P11 University {tag}',
        'location': 'Dhaka, Bangladesh',
        'website': 'https://university.example.com',
        'description': 'A Phase 11 test university profile for campus integration verification.',
    }
    r = client.post('/api/v1/universities/register', json=payload)
    assert r.status_code == 200, r.text
    body = r.json()
    university_id = body['university']['id']
    headers = {'Authorization': f"Bearer {body['access_token']}"}
    if approve:
        approved = client.patch(f'/api/v1/admin/universities/{university_id}/verification',
                                headers=admin_headers, json={'approved': True, 'reason': 'Verified for tests'})
        assert approved.status_code == 200, approved.text
    return headers, university_id, body, payload


def _make_company(client, admin_headers, *, verified=True):
    tag = _tag()
    r = client.post('/api/v1/recruiters/register', json={
        'full_name': f'P11 Recruiter {tag}',
        'email': f'recruiter-{tag}@example.com',
        'password': 'SecurePass123!',
        'company_name': f'P11 Company {tag}',
        'industry': 'Technology',
        'website': 'https://company.example.com',
        'description': 'A Phase 11 test employer profile description for campus listings.',
    })
    assert r.status_code == 200, r.text
    headers = {'Authorization': f"Bearer {r.json()['access_token']}"}
    company_id = client.get('/api/v1/recruiter/company', headers=headers).json()['id']
    if verified:
        approved = client.patch(f'/api/v1/admin/companies/{company_id}/verification',
                                headers=admin_headers, json={'approved': True})
        assert approved.status_code == 200, approved.text
    return company_id, headers


def _set_company_flags(company_id, *, active, verified):
    from app.database import SessionLocal
    from app.models import Company
    db = SessionLocal()
    try:
        company = db.get(Company, company_id)
        company.is_active = active
        company.is_verified = verified
        db.commit()
    finally:
        db.close()


def _expire_listing(listing_id):
    from app.database import SessionLocal
    from app.models import Internship
    db = SessionLocal()
    try:
        listing = db.get(Internship, listing_id)
        listing.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
    finally:
        db.close()


def _verify_student_at(client, university_headers, university_id, student_headers, *, identifier=None):
    r = client.post('/api/v1/students/me/university-verification', headers=student_headers, json={
        'university_id': university_id,
        'student_identifier': identifier or f'STU-{_tag()}',
        'department': 'CSE',
        'graduation_year': 2027,
        'note': 'Phase 11 test verification request.',
    })
    assert r.status_code == 201, r.text
    verification_id = r.json()['id']
    approved = client.patch(f'/api/v1/university/verifications/{verification_id}',
                            headers=university_headers,
                            json={'status': 'verified', 'reason': 'Confirmed enrollment'})
    assert approved.status_code == 200, approved.text
    return approved.json()


def _listing_payload(company_id, **overrides):
    payload = {
        'company_id': company_id,
        'title': f'P11 Campus Intern {_tag()}',
        'category': 'Technology',
        'location': 'Dhaka, Bangladesh',
        'work_mode': 'On-site',
        'stipend': 'Not disclosed',
        'duration': '3 months',
        'deadline': '31 December',
        'description': 'A sufficiently detailed Phase 11 campus internship listing description.',
        'skills': ['Python', 'SQL'],
        'source_url': 'https://company.example.com/careers',
        'expires_at': None,
    }
    payload.update(overrides)
    return payload


def _program_payload(**overrides):
    start = datetime.now(timezone.utc) + timedelta(days=3)
    end = start + timedelta(hours=4)
    payload = {
        'title': f'P11 Campus Program {_tag()}',
        'description': 'A Phase 11 campus recruitment program description for verified students.',
        'program_type': 'career_fair',
        'starts_at': start.isoformat(),
        'ends_at': end.isoformat(),
        'location': 'Campus Auditorium',
        'mode': 'On-campus',
        'capacity': 10,
        'skills': ['Python', 'SQL'],
        'company_id': None,
        'status': 'draft',
    }
    payload.update(overrides)
    return payload


def _notification_types(rows):
    return {row['type'] for row in rows}


def test_university_registration_admin_verification_and_role_isolation():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        student, student_headers = _register_student(client)
        tag = _tag()
        base = {
            'full_name': f'P11 Officer {tag}',
            'email': f'uni-{tag}@example.com',
            'password': 'SecurePass123!',
            'university_name': f'P11 University {tag}',
            'location': 'Dhaka, Bangladesh',
            'website': 'https://university.example.com',
            'description': 'A Phase 11 test university profile for campus integration verification.',
        }

        bad_website = {**base, 'website': 'ftp://university.example.com'}
        assert client.post('/api/v1/universities/register', json=bad_website).status_code == 422
        bad_description = {**base, 'description': 'Too short'}
        assert client.post('/api/v1/universities/register', json=bad_description).status_code == 422

        registered = client.post('/api/v1/universities/register', json=base)
        assert registered.status_code == 200, registered.text
        body = registered.json()
        university_id = body['university']['id']
        assert body['university_status'] == 'pending_review'
        assert body['university']['is_verified'] is False
        assert body['user']['role'] == 'university'
        uni_headers = {'Authorization': f"Bearer {body['access_token']}"}

        duplicate_email = {**base, 'university_name': base['university_name'] + ' Two'}
        assert client.post('/api/v1/universities/register', json=duplicate_email).status_code == 409
        duplicate_name = {**base, 'email': f'uni-dup-{tag}@example.com',
                          'university_name': base['university_name'].upper()}
        assert client.post('/api/v1/universities/register', json=duplicate_name).status_code == 409

        pending_dashboard = client.get('/api/v1/university/dashboard', headers=uni_headers)
        assert pending_dashboard.status_code == 200, pending_dashboard.text
        assert pending_dashboard.json()['university']['is_verified'] is False
        assert client.get('/api/v1/university/career-services', headers=uni_headers).status_code == 403
        assert university_id not in [u['id'] for u in client.get('/api/v1/universities').json()]
        assert client.get(f'/api/v1/universities/{university_id}').status_code == 404

        # Role isolation: only admins can administer universities.
        assert client.get('/api/v1/admin/universities', headers=uni_headers).status_code == 403
        assert client.get('/api/v1/admin/universities', headers=student_headers).status_code == 403
        assert client.get('/api/v1/university/dashboard', headers=student_headers).status_code == 403
        assert client.get('/api/v1/university/dashboard', headers=admin).status_code == 403

        admin_rows = client.get('/api/v1/admin/universities', headers=admin)
        assert admin_rows.status_code == 200
        row = next(item for item in admin_rows.json() if item['id'] == university_id)
        assert row['owner_email'] == base['email']
        assert row['approval_status'] == 'pending_review'
        assert row['verified_students'] == 0

        approved = client.patch(f'/api/v1/admin/universities/{university_id}/verification',
                                headers=admin, json={'approved': True, 'reason': 'Documents reviewed'})
        assert approved.status_code == 200, approved.text
        approved_body = approved.json()
        assert approved_body['is_verified'] is True
        assert approved_body['is_active'] is True
        assert approved_body['approval_status'] == 'approved'

        public_ids = [u['id'] for u in client.get('/api/v1/universities').json()]
        assert university_id in public_ids
        detail = client.get(f'/api/v1/universities/{university_id}')
        assert detail.status_code == 200 and detail.json()['name'] == base['university_name']
        assert client.get('/api/v1/university/career-services', headers=uni_headers).status_code == 200

        audit = client.get('/api/v1/admin/audit-logs?limit=250', headers=admin).json()
        event = next(item for item in audit
                     if item['action'] == 'university.verification_changed'
                     and item['entity_id'] == university_id)
        assert event['details']['approved'] is True
        assert event['details']['reason'] == 'Documents reviewed'

        overview = client.get('/api/v1/admin/overview', headers=admin).json()
        assert overview['universities'] >= 1
        assert 'pending_universities' in overview

        revoked = client.patch(f'/api/v1/admin/universities/{university_id}/verification',
                               headers=admin, json={'approved': False, 'reason': 'Suspended'})
        assert revoked.status_code == 200, revoked.text
        assert revoked.json()['is_verified'] is False
        assert revoked.json()['is_active'] is False
        assert client.get(f'/api/v1/universities/{university_id}').status_code == 404
        assert university_id not in [u['id'] for u in client.get('/api/v1/universities').json()]
        assert client.get('/api/v1/university/career-services', headers=uni_headers).status_code == 403
        assert client.get('/api/v1/university/listings', headers=uni_headers).status_code == 403
        assert client.get('/api/v1/university/programs', headers=uni_headers).status_code == 403


def test_student_verification_workflow_cross_university_isolation_and_notifications():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        uni_a_headers, uni_a_id, uni_a, _ = _register_university(client, admin)
        uni_b_headers, uni_b_id, uni_b, _ = _register_university(client, admin)
        pending_headers, pending_id, _, _ = _register_university(client, admin, approve=False)
        student_one, student_one_headers = _register_student(client)
        _student_two, student_two_headers = _register_student(client)

        request_body = {
            'university_id': uni_a_id,
            'student_identifier': f'ID-{_tag()}',
            'department': 'CSE',
            'graduation_year': 2027,
            'note': 'Phase 11 verification request note.',
        }
        # Validation, missing/unapproved university and non-student isolation.
        assert client.post('/api/v1/students/me/university-verification', headers=student_one_headers,
                           json={**request_body, 'student_identifier': 'x'}).status_code == 422
        assert client.post('/api/v1/students/me/university-verification', headers=student_one_headers,
                           json={**request_body, 'university_id': 'missing-university'}).status_code == 404
        assert client.post('/api/v1/students/me/university-verification', headers=student_one_headers,
                           json={**request_body, 'university_id': pending_id}).status_code == 400
        assert client.post('/api/v1/students/me/university-verification', headers=uni_a_headers,
                           json=request_body).status_code == 403
        assert client.get('/api/v1/students/me/university-verification',
                          headers=uni_a_headers).status_code == 403

        submitted = client.post('/api/v1/students/me/university-verification',
                                headers=student_one_headers, json=request_body)
        assert submitted.status_code == 201, submitted.text
        verification = submitted.json()
        verification_id = verification['id']
        assert verification['status'] == 'pending'
        assert verification['university_name'] == uni_a['university']['name']
        assert verification['student_email'] == student_one['user']['email']

        # Only one active request, scoped to one university at a time.
        assert client.post('/api/v1/students/me/university-verification',
                           headers=student_one_headers, json=request_body).status_code == 409
        assert client.post('/api/v1/students/me/university-verification',
                           headers=student_one_headers,
                           json={**request_body, 'university_id': uni_b_id}).status_code == 409

        own_rows = client.get('/api/v1/students/me/university-verification', headers=student_one_headers).json()
        assert own_rows[0]['id'] == verification_id

        owner_notifications = client.get('/api/v1/notifications/me', headers=uni_a_headers).json()
        assert 'university_verification_requested' in _notification_types(owner_notifications)
        assert any(student_one['user']['full_name'] in row['subject']
                   for row in owner_notifications
                   if row['type'] == 'university_verification_requested')

        # Another university cannot read or decide this request.
        b_queue = client.get('/api/v1/university/verifications', headers=uni_b_headers).json()
        assert verification_id not in [row['id'] for row in b_queue]
        assert client.patch(f'/api/v1/university/verifications/{verification_id}',
                            headers=uni_b_headers,
                            json={'status': 'verified'}).status_code == 404

        a_queue = client.get('/api/v1/university/verifications?status=pending', headers=uni_a_headers).json()
        assert verification_id in [row['id'] for row in a_queue]

        rejected = client.patch(f'/api/v1/university/verifications/{verification_id}',
                                headers=uni_a_headers,
                                json={'status': 'rejected', 'reason': 'Invalid student ID'})
        assert rejected.status_code == 200, rejected.text
        rejected_body = rejected.json()
        assert rejected_body['status'] == 'rejected'
        assert rejected_body['review_reason'] == 'Invalid student ID'
        assert rejected_body['reviewed_by_user_id']
        assert rejected_body['reviewed_at']

        student_notifications = client.get('/api/v1/notifications/me', headers=student_one_headers).json()
        assert 'university_verification_rejected' in _notification_types(student_notifications)
        assert any('Invalid student ID' in row['body'] for row in student_notifications
                   if row['type'] == 'university_verification_rejected')

        # Rejected requests can be edited and resubmitted in place.
        resubmitted = client.post('/api/v1/students/me/university-verification',
                                  headers=student_one_headers, json={
                                      **request_body,
                                      'student_identifier': f'NEW-{_tag()}',
                                      'department': 'EEE',
                                      'graduation_year': 2028,
                                      'note': 'Updated identifier and department.',
                                  })
        assert resubmitted.status_code == 200, resubmitted.text
        resubmitted_body = resubmitted.json()
        assert resubmitted_body['id'] == verification_id
        assert resubmitted_body['status'] == 'pending'
        assert resubmitted_body['review_reason'] == ''
        assert resubmitted_body['reviewed_at'] is None
        assert resubmitted_body['department'] == 'EEE'

        approved = client.patch(f'/api/v1/university/verifications/{verification_id}',
                                headers=uni_a_headers,
                                json={'status': 'verified', 'reason': 'Confirmed enrollment'})
        assert approved.status_code == 200, approved.text
        assert approved.json()['status'] == 'verified'

        notifications = client.get('/api/v1/notifications/me', headers=student_one_headers).json()
        assert 'university_verification_approved' in _notification_types(notifications)

        me = client.get('/api/v1/auth/me', headers=student_one_headers).json()
        assert me['profile']['university'] == uni_a['university']['name']

        # A verified student cannot open a second active affiliation.
        assert client.post('/api/v1/students/me/university-verification',
                           headers=student_one_headers, json=request_body).status_code == 409
        assert client.post('/api/v1/students/me/university-verification',
                           headers=student_one_headers,
                           json={**request_body, 'university_id': uni_b_id}).status_code == 409

        dashboard = client.get('/api/v1/university/dashboard', headers=uni_a_headers).json()
        assert dashboard['metrics']['verified_students'] >= 1
        # The unverified student still has no campus access.
        assert client.get('/api/v1/campus/career-services',
                          headers=student_two_headers).status_code == 403


def test_university_career_services_crud_validation_and_student_visibility():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        uni_a_headers, uni_a_id, _, _ = _register_university(client, admin)
        uni_b_headers, _, _, _ = _register_university(client, admin)
        _student_body, student_headers = _register_student(client)
        _student_two_body, unverified_headers = _register_student(client)
        _verify_student_at(client, uni_a_headers, uni_a_id, student_headers)

        payload = {
            'title': 'Resume Clinic',
            'service_type': 'workshop',
            'description': 'Hands-on resume review workshop for final-year students.',
            'url': 'https://university.example.com/resume-clinic',
            'location': 'Career Centre',
            'scheduled_at': (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
            'is_published': False,
        }
        for invalid in (
            {**payload, 'url': 'http://insecure.example.com'},
            {**payload, 'service_type': 'party'},
            {**payload, 'description': 'Too short'},
            {**payload, 'scheduled_at': 'not-a-date'},
        ):
            assert client.post('/api/v1/university/career-services',
                               headers=uni_a_headers, json=invalid).status_code == 422

        created = client.post('/api/v1/university/career-services', headers=uni_a_headers, json=payload)
        assert created.status_code == 201, created.text
        service = created.json()
        service_id = service['id']
        assert service['is_published'] is False
        assert service['scheduled_at']

        own = client.get('/api/v1/university/career-services', headers=uni_a_headers).json()
        assert service_id in [row['id'] for row in own]

        # Ownership and cross-university isolation.
        assert client.patch(f'/api/v1/university/career-services/{service_id}',
                            headers=uni_b_headers, json={'title': 'Hijacked service'}).status_code == 404
        assert client.delete(f'/api/v1/university/career-services/{service_id}',
                             headers=uni_b_headers).status_code == 404

        # Unpublished services are not visible to students.
        student_services = client.get('/api/v1/campus/career-services', headers=student_headers).json()
        assert service_id not in [row['id'] for row in student_services]

        published = client.patch(f'/api/v1/university/career-services/{service_id}',
                                 headers=uni_a_headers,
                                 json={'is_published': True, 'location': 'Campus Career Centre'})
        assert published.status_code == 200, published.text
        assert published.json()['is_published'] is True
        assert published.json()['location'] == 'Campus Career Centre'

        student_services = client.get('/api/v1/campus/career-services', headers=student_headers).json()
        assert service_id in [row['id'] for row in student_services]
        assert client.get('/api/v1/campus/career-services', headers=unverified_headers).status_code == 403
        assert client.get('/api/v1/campus/career-services', headers=uni_a_headers).status_code == 403

        # Patch validation and clearing scheduled_at.
        assert client.patch(f'/api/v1/university/career-services/{service_id}',
                            headers=uni_a_headers, json={'title': None}).status_code == 422
        assert client.patch(f'/api/v1/university/career-services/{service_id}',
                            headers=uni_a_headers, json={'url': 'http://insecure.example.com'}).status_code == 422
        assert client.patch(f'/api/v1/university/career-services/{service_id}',
                            headers=uni_a_headers, json={'scheduled_at': 'bad'}).status_code == 422
        cleared = client.patch(f'/api/v1/university/career-services/{service_id}',
                               headers=uni_a_headers, json={'scheduled_at': ''})
        assert cleared.status_code == 200 and cleared.json()['scheduled_at'] is None
        edited = client.patch(f'/api/v1/university/career-services/{service_id}',
                              headers=uni_a_headers,
                              json={'title': 'Career Fair Preparation', 'service_type': 'advising'})
        assert edited.status_code == 200
        assert edited.json()['title'] == 'Career Fair Preparation'
        assert edited.json()['service_type'] == 'advising'

        overview = client.get('/api/v1/campus/overview', headers=student_headers).json()
        assert overview['is_verified'] is True
        assert overview['verified_university']['id'] == uni_a_id
        assert service_id in [row['id'] for row in overview['career_services']]
        assert 'verified' in overview['disclaimer'].lower()

        deleted = client.delete(f'/api/v1/university/career-services/{service_id}', headers=uni_a_headers)
        assert deleted.status_code == 200 and deleted.json()['deleted'] is True
        assert client.delete(f'/api/v1/university/career-services/{service_id}',
                             headers=uni_a_headers).status_code == 404
        assert service_id not in [row['id'] for row in
                                  client.get('/api/v1/campus/career-services', headers=student_headers).json()]


def test_campus_listing_visibility_verification_and_eligible_access():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        uni_a_headers, uni_a_id, uni_a, _ = _register_university(client, admin)
        uni_b_headers, uni_b_id, uni_b, _ = _register_university(client, admin)
        company_id, _ = _make_company(client, admin, verified=True)
        pending_company_id, _ = _make_company(client, admin, verified=False)
        _set_company_flags(pending_company_id, active=True, verified=False)

        _student_a, student_a_headers = _register_student(client)
        _verify_student_at(client, uni_a_headers, uni_a_id, student_a_headers)
        _student_b, student_b_headers = _register_student(client)
        _verify_student_at(client, uni_b_headers, uni_b_id, student_b_headers)
        _student_unverified, unverified_headers = _register_student(client)

        valid = _listing_payload(company_id)
        assert client.post('/api/v1/university/listings', headers=uni_a_headers,
                           json={**valid, 'company_id': 'missing-company'}).status_code == 404
        assert client.post('/api/v1/university/listings', headers=uni_a_headers,
                           json={**valid, 'company_id': pending_company_id}).status_code == 400
        assert client.post('/api/v1/university/listings', headers=uni_a_headers,
                           json={**valid, 'description': 'Too short.'}).status_code == 422
        assert client.post('/api/v1/university/listings', headers=uni_a_headers,
                           json={**valid, 'expires_at': 'not-a-date'}).status_code == 422

        created = client.post('/api/v1/university/listings', headers=uni_a_headers, json=valid)
        assert created.status_code == 201, created.text
        listing = created.json()
        listing_id = listing['id']
        assert listing['visibility'] == 'university_only'
        assert listing['university_id'] == uni_a_id
        assert listing['university_name'] == uni_a['university']['name']
        assert listing['verification_status'] == 'pending'
        assert listing['status'] == 'open'
        assert listing['source_name'] == 'University campus portal'

        # Own listing management and cross-university isolation.
        assert listing_id in [row['id'] for row in
                              client.get('/api/v1/university/listings', headers=uni_a_headers).json()]
        assert listing_id not in [row['id'] for row in
                                  client.get('/api/v1/university/listings', headers=uni_b_headers).json()]
        assert client.patch(f'/api/v1/university/listings/{listing_id}',
                            headers=uni_b_headers, json={'status': 'closed'}).status_code == 404

        # Before admin verification no student can see or act on the listing.
        assert listing_id not in [row['id'] for row in
                                  client.get('/api/v1/campus/internships', headers=student_a_headers).json()]
        assert client.get(f'/api/v1/campus/internships/{listing_id}',
                          headers=student_a_headers).status_code == 404
        assert client.post('/api/v1/applications', headers=student_a_headers,
                           json={'internship_id': listing_id, 'status': 'saved'}).status_code == 404
        assert client.get(f'/api/v1/internships/{listing_id}/match',
                          headers=student_a_headers).status_code == 404

        verified = client.patch(f'/api/v1/admin/internships/{listing_id}/verification',
                                headers=admin, json={'verification_status': 'verified'})
        assert verified.status_code == 200, verified.text

        # Verified campus listings stay out of all public discovery surfaces.
        public_ids = [row['id'] for row in client.get('/api/v1/internships?limit=100').json()]
        assert listing_id not in public_ids
        assert client.get(f'/api/v1/internships/{listing_id}').status_code == 404
        company_public = client.get(f'/api/v1/companies/{company_id}').json()
        assert listing_id not in [row['id'] for row in company_public['internships']]

        # Verified students of the owning university can view, match and apply.
        campus_rows = client.get('/api/v1/campus/internships', headers=student_a_headers).json()
        assert listing_id in [row['id'] for row in campus_rows]
        detail = client.get(f'/api/v1/campus/internships/{listing_id}', headers=student_a_headers)
        assert detail.status_code == 200 and detail.json()['id'] == listing_id
        applied = client.post('/api/v1/applications', headers=student_a_headers,
                              json={'internship_id': listing_id, 'status': 'saved'})
        assert applied.status_code == 200, applied.text
        assert applied.json()['internship_id'] == listing_id
        matched = client.get(f'/api/v1/internships/{listing_id}/match', headers=student_a_headers)
        assert matched.status_code == 200 and matched.json()['internship_id'] == listing_id

        # Unverified students and students of another university are blocked.
        assert client.get('/api/v1/campus/internships', headers=unverified_headers).status_code == 403
        assert client.get(f'/api/v1/campus/internships/{listing_id}',
                          headers=unverified_headers).status_code == 403
        assert client.post('/api/v1/applications', headers=unverified_headers,
                           json={'internship_id': listing_id, 'status': 'saved'}).status_code == 403
        assert client.get(f'/api/v1/internships/{listing_id}/match',
                          headers=unverified_headers).status_code == 403

        assert listing_id not in [row['id'] for row in
                                  client.get('/api/v1/campus/internships', headers=student_b_headers).json()]
        assert client.get(f'/api/v1/campus/internships/{listing_id}',
                          headers=student_b_headers).status_code == 404
        assert client.post('/api/v1/applications', headers=student_b_headers,
                           json={'internship_id': listing_id, 'status': 'saved'}).status_code == 403
        assert client.get(f'/api/v1/internships/{listing_id}/match',
                          headers=student_b_headers).status_code == 403

        # Status-only edits preserve verification; campus visibility follows status.
        closed = client.patch(f'/api/v1/university/listings/{listing_id}',
                              headers=uni_a_headers, json={'status': 'closed'})
        assert closed.status_code == 200
        assert closed.json()['verification_status'] == 'verified'
        assert listing_id not in [row['id'] for row in
                                  client.get('/api/v1/campus/internships', headers=student_a_headers).json()]
        reopened = client.patch(f'/api/v1/university/listings/{listing_id}',
                                headers=uni_a_headers, json={'status': 'open'})
        assert reopened.status_code == 200
        assert reopened.json()['verification_status'] == 'verified'
        assert listing_id in [row['id'] for row in
                              client.get('/api/v1/campus/internships', headers=student_a_headers).json()]

        # Content edits reset listing verification and require fresh admin review.
        edited = client.patch(f'/api/v1/university/listings/{listing_id}',
                              headers=uni_a_headers, json={'title': 'Updated Campus Internship Title'})
        assert edited.status_code == 200
        assert edited.json()['verification_status'] == 'pending'
        assert edited.json()['moderation_reason'] == ''
        assert listing_id not in [row['id'] for row in
                                  client.get('/api/v1/campus/internships', headers=student_a_headers).json()]
        assert client.get(f'/api/v1/internships/{listing_id}/match',
                          headers=student_a_headers).status_code == 404
        assert client.patch(f'/api/v1/admin/internships/{listing_id}/verification',
                            headers=admin, json={'verification_status': 'verified'}).status_code == 200

        # Expired campus listings disappear and cannot be matched/applied to.
        second = client.post('/api/v1/university/listings', headers=uni_a_headers,
                             json=_listing_payload(company_id)).json()
        second_id = second['id']
        assert client.patch(f'/api/v1/admin/internships/{second_id}/verification',
                            headers=admin, json={'verification_status': 'verified'}).status_code == 200
        _expire_listing(second_id)
        assert second_id not in [row['id'] for row in
                                 client.get('/api/v1/campus/internships', headers=student_a_headers).json()]
        assert client.post('/api/v1/applications', headers=student_a_headers,
                           json={'internship_id': second_id, 'status': 'saved'}).status_code == 409
        assert client.get(f'/api/v1/internships/{second_id}/match',
                          headers=student_a_headers).status_code == 404

        # Revoking the university hides campus content and blocks verified access.
        assert client.patch(f'/api/v1/admin/universities/{uni_a_id}/verification',
                            headers=admin, json={'approved': False, 'reason': 'Suspended'}).status_code == 200
        overview = client.get('/api/v1/campus/overview', headers=student_a_headers).json()
        assert overview['is_verified'] is False
        assert overview['verified_university'] is None
        assert overview['listings'] == []
        assert client.get('/api/v1/campus/internships', headers=student_a_headers).status_code == 403


def test_campus_programs_registration_capacity_and_rosters():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        uni_a_headers, uni_a_id, uni_a, _ = _register_university(client, admin)
        uni_b_headers, uni_b_id, _, _ = _register_university(client, admin)
        verified_company_id, _ = _make_company(client, admin, verified=True)
        pending_company_id, _ = _make_company(client, admin, verified=False)
        _set_company_flags(pending_company_id, active=True, verified=False)

        _student_one, student_one_headers = _register_student(client)
        _verify_student_at(client, uni_a_headers, uni_a_id, student_one_headers)
        _student_two, student_two_headers = _register_student(client)
        _verify_student_at(client, uni_a_headers, uni_a_id, student_two_headers)
        _student_b, student_b_headers = _register_student(client)
        _verify_student_at(client, uni_b_headers, uni_b_id, student_b_headers)
        _student_unverified, unverified_headers = _register_student(client)

        start = datetime.now(timezone.utc) + timedelta(days=4)
        invalid_cases = [
            {k: v for k, v in _program_payload().items() if k != 'starts_at'},
            _program_payload(starts_at='not-a-date'),
            _program_payload(program_type='party'),
            _program_payload(capacity=0),
            _program_payload(company_id=pending_company_id),
            _program_payload(starts_at=start.isoformat(),
                             ends_at=(start - timedelta(hours=1)).isoformat()),
        ]
        for invalid in invalid_cases:
            assert client.post('/api/v1/university/programs',
                               headers=uni_a_headers, json=invalid).status_code in (400, 422)

        draft_payload = _program_payload(company_id=verified_company_id,
                                         skills=['Python', 'python', 'SQL'])
        created = client.post('/api/v1/university/programs', headers=uni_a_headers, json=draft_payload)
        assert created.status_code == 201, created.text
        draft = created.json()
        program_id = draft['id']
        assert draft['status'] == 'draft'
        assert draft['company_name']
        assert draft['registered_count'] == 0
        assert len(draft['skills']) <= 3

        # Draft programs are invisible and not open for registration.
        assert program_id not in [row['id'] for row in
                                  client.get('/api/v1/campus/programs', headers=student_one_headers).json()]
        assert client.post(f'/api/v1/campus/programs/{program_id}/register',
                           headers=student_one_headers).status_code == 409
        assert client.get(f'/api/v1/university/programs/{program_id}/registrations',
                          headers=uni_b_headers).status_code == 404
        assert client.patch(f'/api/v1/university/programs/{program_id}',
                            headers=uni_b_headers, json={'status': 'published'}).status_code == 404

        published = client.patch(f'/api/v1/university/programs/{program_id}',
                                 headers=uni_a_headers, json={'status': 'published'})
        assert published.status_code == 200, published.text
        assert program_id in [row['id'] for row in
                              client.get('/api/v1/campus/programs', headers=student_one_headers).json()]

        # Registration enforces verified university affiliation.
        assert client.post(f'/api/v1/campus/programs/{program_id}/register',
                           headers=unverified_headers).status_code == 403
        assert client.post(f'/api/v1/campus/programs/{program_id}/register',
                           headers=student_b_headers).status_code == 404

        # Capacity, duplicate registration, cancellation and reactivation.
        capacity_payload = _program_payload(capacity=1, program_type='recruitment_drive',
                                            starts_at=(datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
                                            ends_at=(datetime.now(timezone.utc) + timedelta(days=5, hours=3)).isoformat())
        capacity_program = client.post('/api/v1/university/programs', headers=uni_a_headers,
                                       json={**capacity_payload, 'status': 'published'})
        assert capacity_program.status_code == 201, capacity_program.text
        capacity_id = capacity_program.json()['id']

        first = client.post(f'/api/v1/campus/programs/{capacity_id}/register',
                            headers=student_one_headers)
        assert first.status_code == 201, first.text
        assert first.json()['status'] == 'registered'
        assert client.post(f'/api/v1/campus/programs/{capacity_id}/register',
                           headers=student_one_headers).status_code == 409
        assert client.post(f'/api/v1/campus/programs/{capacity_id}/register',
                           headers=student_two_headers).status_code == 409

        owner_notifications = client.get('/api/v1/notifications/me', headers=uni_a_headers).json()
        assert 'campus_program_registration' in _notification_types(owner_notifications)

        cancelled = client.delete(f'/api/v1/campus/programs/{capacity_id}/register',
                                  headers=student_one_headers)
        assert cancelled.status_code == 200 and cancelled.json()['cancelled'] is True
        assert client.delete(f'/api/v1/campus/programs/{capacity_id}/register',
                             headers=student_one_headers).status_code == 404

        roster = client.get(f'/api/v1/university/programs/{capacity_id}/registrations',
                            headers=uni_a_headers)
        assert roster.status_code == 200
        assert any(row['status'] == 'cancelled' for row in roster.json())

        # Cancellation frees the seat and the existing row can be reactivated.
        second = client.post(f'/api/v1/campus/programs/{capacity_id}/register',
                             headers=student_two_headers)
        assert second.status_code == 201, second.text
        assert client.post(f'/api/v1/campus/programs/{capacity_id}/register',
                           headers=student_one_headers).status_code == 409
        reactivated = client.post(f'/api/v1/campus/programs/{capacity_id}/register',
                                  headers=student_one_headers)
        assert reactivated.status_code == 409
        client.delete(f'/api/v1/campus/programs/{capacity_id}/register', headers=student_two_headers)
        reactivated = client.post(f'/api/v1/campus/programs/{capacity_id}/register',
                                  headers=student_one_headers)
        assert reactivated.status_code == 201, reactivated.text
        assert reactivated.json()['status'] == 'registered'
        roster = client.get(f'/api/v1/university/programs/{capacity_id}/registrations',
                            headers=uni_a_headers)
        assert sum(1 for row in roster.json() if row['status'] == 'registered') == 1
        assert len(roster.json()) == 2
        assert client.get(f'/api/v1/university/programs/{capacity_id}/registrations',
                          headers=unverified_headers).status_code == 403
        assert client.get(f'/api/v1/university/programs/{capacity_id}/registrations',
                          headers=uni_b_headers).status_code == 404

        # Closed and ended programs reject registration and leave discovery.
        closed = client.patch(f'/api/v1/university/programs/{capacity_id}',
                              headers=uni_a_headers, json={'status': 'closed'})
        assert closed.status_code == 200
        assert capacity_id not in [row['id'] for row in
                                   client.get('/api/v1/campus/programs', headers=student_one_headers).json()]
        assert client.post(f'/api/v1/campus/programs/{capacity_id}/register',
                           headers=student_one_headers).status_code == 409

        past_start = datetime.now(timezone.utc) - timedelta(days=2)
        past_end = datetime.now(timezone.utc) - timedelta(days=1)
        ended_payload = _program_payload(starts_at=past_start.isoformat(),
                                         ends_at=past_end.isoformat(), status='published')
        ended = client.post('/api/v1/university/programs', headers=uni_a_headers, json=ended_payload)
        assert ended.status_code == 201, ended.text
        ended_id = ended.json()['id']
        assert client.post(f'/api/v1/campus/programs/{ended_id}/register',
                           headers=student_one_headers).status_code == 409

        # Overview exposes published programs with the student's registration state.
        overview = client.get('/api/v1/campus/overview', headers=student_one_headers).json()
        assert overview['is_verified'] is True
        overview_progs = {row['id']: row for row in overview['programs']}
        assert program_id in overview_progs
        assert capacity_id not in overview_progs
        assert overview['disclaimer']


def test_admin_can_add_university_with_representative_account():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        _student, student_headers = _register_student(client)
        tag = _tag()
        base = {
            'name': f'P11 Admin Added University {tag}',
            'location': 'Chattogram, Bangladesh',
            'website': 'https://admin-added.example.com',
            'description': 'A university profile created directly by an administrator for campus operations.',
            'owner_full_name': f'P11 Admin Rep {tag}',
            'owner_email': f'admin-uni-{tag}@example.com',
            'owner_password': 'SecurePass123!',
            'approved': True,
        }

        assert client.post('/api/v1/admin/universities', json=base).status_code == 401
        assert client.post('/api/v1/admin/universities', headers=student_headers, json=base).status_code == 403
        assert client.post('/api/v1/admin/universities', headers=admin,
                           json={**base, 'website': 'ftp://admin-added.example.com'}).status_code == 422
        assert client.post('/api/v1/admin/universities', headers=admin,
                           json={**base, 'description': 'Too short'}).status_code == 422
        assert client.post('/api/v1/admin/universities', headers=admin,
                           json={**base, 'owner_password': 'short'}).status_code == 422

        created = client.post('/api/v1/admin/universities', headers=admin, json=base)
        assert created.status_code == 201, created.text
        body = created.json()
        university_id = body['id']
        assert body['name'] == base['name']
        assert body['owner_email'] == base['owner_email']
        assert body['owner_name'] == base['owner_full_name']
        assert body['is_verified'] is True and body['is_active'] is True
        assert body['approval_status'] == 'approved'
        assert 'password' not in str(body).lower()

        assert client.post('/api/v1/admin/universities', headers=admin,
                           json={**base, 'name': base['name'] + ' Two'}).status_code == 409
        assert client.post('/api/v1/admin/universities', headers=admin,
                           json={**base, 'owner_email': f'other-{tag}@example.com'}).status_code == 409

        public_ids = [row['id'] for row in client.get('/api/v1/universities').json()]
        assert university_id in public_ids
        login = client.post('/api/v1/auth/login',
                            json={'email': base['owner_email'], 'password': base['owner_password']})
        assert login.status_code == 200, login.text
        assert login.json()['user']['role'] == 'university'
        uni_headers = {'Authorization': f"Bearer {login.json()['access_token']}"}
        assert client.get('/api/v1/university/career-services', headers=uni_headers).status_code == 200

        pending_payload = {
            **base,
            'name': f'P11 Pending Admin University {tag}',
            'owner_email': f'pending-admin-uni-{tag}@example.com',
            'approved': False,
        }
        pending = client.post('/api/v1/admin/universities', headers=admin, json=pending_payload)
        assert pending.status_code == 201, pending.text
        pending_body = pending.json()
        assert pending_body['approval_status'] == 'pending_review'
        assert pending_body['is_verified'] is False and pending_body['is_active'] is False
        assert pending_body['id'] not in [row['id'] for row in client.get('/api/v1/universities').json()]

        audit = client.get('/api/v1/admin/audit-logs?limit=250', headers=admin).json()
        event = next(row for row in audit
                     if row['action'] == 'university.created' and row['entity_id'] == university_id)
        assert event['details']['approved'] is True
        assert event['details']['owner_email'] == base['owner_email']
        assert event['details']['name'] == base['name']
        pending_event = next(row for row in audit
                             if row['action'] == 'university.created' and row['entity_id'] == pending_body['id'])
        assert pending_event['details']['approved'] is False
