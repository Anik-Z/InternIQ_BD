"""Phase 12 communication & automation tests."""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app import notifications as notify_service
from app.entitlements import PLANS
from app.main import app


def _tag():
    return uuid.uuid4().hex[:8]


def _admin_headers(client):
    r = client.post('/api/v1/auth/login', json={'email': 'admin@interniq.bd', 'password': 'InternIQ123!'})
    assert r.status_code == 200, r.text
    return {'Authorization': f"Bearer {r.json()['access_token']}"}


def _register_student(client, label='P12 Student'):
    tag = _tag()
    r = client.post('/api/v1/auth/register', json={
        'full_name': f'{label} {tag}', 'email': f'student-{tag}@example.com',
        'password': 'SecurePass123!', 'department': 'CSE'})
    assert r.status_code == 200, r.text
    body = r.json()
    return body, {'Authorization': f"Bearer {body['access_token']}"}


def _make_recruiter_with_listing(client, admin_headers, *, prefix='P12', expires_at=None, skills=None):
    tag = _tag()
    r = client.post('/api/v1/recruiters/register', json={
        'full_name': f'{prefix} Recruiter {tag}', 'email': f'recruiter-{tag}@example.com',
        'password': 'SecurePass123!', 'company_name': f'{prefix} Co {tag}',
        'industry': 'Technology', 'website': 'https://example.com',
        'description': 'A Phase 12 test employer profile description.'})
    assert r.status_code == 200, r.text
    body = r.json()
    headers = {'Authorization': f"Bearer {body['access_token']}"}
    company_id = client.get('/api/v1/recruiter/company', headers=headers).json()['id']
    approved = client.patch(f'/api/v1/admin/companies/{company_id}/verification',
                            headers=admin_headers, json={'approved': True})
    assert approved.status_code == 200, approved.text
    payload = {
        'title': f'{prefix} Intern {tag}', 'category': 'Technology',
        'deadline': '31 December',
        'description': 'A sufficiently detailed Phase 12 test internship description for messaging and automation.',
        'skills': skills or ['React', 'Communication'],
    }
    if expires_at:
        payload['expires_at'] = expires_at
    listing = client.post('/api/v1/recruiter/listings', headers=headers, json=payload)
    assert listing.status_code == 200, listing.text
    listing_id = listing.json()['id']
    verified = client.patch(f'/api/v1/admin/internships/{listing_id}/verification',
                            headers=admin_headers, json={'verification_status': 'verified'})
    assert verified.status_code == 200, verified.text
    return body, headers, verified.json(), company_id


def _apply(client, headers, listing_id, status='applied'):
    r = client.post('/api/v1/applications', headers=headers, json={
        'internship_id': listing_id, 'status': status})
    assert r.status_code == 200, r.text
    return r.json()


def test_notification_preferences_validation_and_whatsapp_opt_in():
    with TestClient(app) as client:
        _student, headers = _register_student(client)
        prefs = client.get('/api/v1/notifications/preferences', headers=headers)
        assert prefs.status_code == 200, prefs.text
        data = prefs.json()
        assert data['email_enabled'] is True and data['whatsapp_enabled'] is False
        assert data['whatsapp_number'] == '' and data['whatsapp_opted_in_at'] is None
        assert data['application_updates'] is True and data['interview_reminders'] is True
        assert data['recruiter_messages'] is True

        # Enabling WhatsApp without a number or with a malformed number is rejected.
        assert client.patch('/api/v1/notifications/preferences', headers=headers,
                            json={'whatsapp_enabled': True}).status_code == 422
        assert client.patch('/api/v1/notifications/preferences', headers=headers,
                            json={'whatsapp_number': '12345'}).status_code == 422
        assert client.patch('/api/v1/notifications/preferences', headers=headers,
                            json={'whatsapp_number': 'not-a-number'}).status_code == 422

        updated = client.patch('/api/v1/notifications/preferences', headers=headers, json={
            'whatsapp_number': '01712345678', 'whatsapp_enabled': True,
            'interview_reminders': False, 'email_enabled': True})
        assert updated.status_code == 200, updated.text
        body = updated.json()
        assert body['whatsapp_number'] == '+8801712345678'
        assert body['whatsapp_enabled'] is True
        assert body['whatsapp_opted_in_at'] is not None
        assert body['interview_reminders'] is False and body['email_enabled'] is True

        # Clearing the number while WhatsApp is enabled is rejected without side effects.
        blocked = client.patch('/api/v1/notifications/preferences', headers=headers,
                               json={'whatsapp_number': ''})
        assert blocked.status_code == 422
        after = client.get('/api/v1/notifications/preferences', headers=headers).json()
        assert after['whatsapp_number'] == '+8801712345678' and after['whatsapp_enabled'] is True

        # Re-formatting the same number does not reset opt-in when unchanged; changing it updates opt-in.
        changed = client.patch('/api/v1/notifications/preferences', headers=headers, json={
            'whatsapp_number': '+880 1812-345678'})
        assert changed.status_code == 200 and changed.json()['whatsapp_number'] == '+8801812345678'

        cleared = client.patch('/api/v1/notifications/preferences', headers=headers, json={
            'whatsapp_enabled': False, 'whatsapp_number': ''})
        assert cleared.status_code == 200
        assert cleared.json()['whatsapp_number'] == '' and cleared.json()['whatsapp_enabled'] is False
        assert client.get('/api/v1/notifications/preferences').status_code == 401


def test_multi_channel_delivery_inbox_read_and_retry(monkeypatch):
    with TestClient(app) as client:
        admin = _admin_headers(client)
        _recruiter, recruiter_headers, listing, _company = _make_recruiter_with_listing(client, admin)
        _student, student_headers = _register_student(client)
        assert client.patch('/api/v1/notifications/preferences', headers=student_headers, json={
            'whatsapp_number': '+8801712345678', 'whatsapp_enabled': True}).status_code == 200
        application = _apply(client, student_headers, listing['id'], 'applied')
        app_id = application['id']
        moved = client.patch(f'/api/v1/recruiter/applications/{app_id}', headers=recruiter_headers,
                             json={'status': 'assessment'})
        assert moved.status_code == 200, moved.text

        inbox = client.get('/api/v1/notifications/me?category=application', headers=student_headers)
        assert inbox.status_code == 200
        target = next(n for n in inbox.json() if n['type'] == 'application_status_changed')
        assert target['category'] == 'application'
        assert target['action_url'] == f'/applications/{app_id}'
        assert target['is_read'] is False and target['read_at'] is None
        channels = {d['channel']: d for d in target['deliveries']}
        assert set(channels) == {'email', 'whatsapp'}
        assert channels['email']['status'] == 'logged' and channels['whatsapp']['status'] == 'logged'
        assert target['status'] == 'logged' and target['attempts'] == 2

        summary = client.get('/api/v1/notifications/me/summary', headers=student_headers).json()
        assert summary['unread'] >= 1
        assert summary['by_category']['application']['unread'] >= 1
        read = client.post(f"/api/v1/notifications/{target['id']}/read", headers=student_headers)
        assert read.status_code == 200 and read.json()['is_read'] is True
        assert read.json()['read_at'] is not None
        unread = client.get('/api/v1/notifications/me?unread_only=true&category=application',
                            headers=student_headers).json()
        assert all(n['id'] != target['id'] for n in unread)

        # A different user cannot read or retry someone else's notification.
        _other, other_headers = _register_student(client)
        assert client.post(f"/api/v1/notifications/{target['id']}/read",
                           headers=other_headers).status_code == 404
        assert client.post(f"/api/v1/notifications/{target['id']}/retry",
                           headers=other_headers).status_code == 404

        # Simulate an email failure and verify the retry path recovers both channels.
        monkeypatch.setattr(notify_service.email_service, "send_email", lambda *a, **k: False)
        failed_move = client.patch(f'/api/v1/recruiter/applications/{app_id}',
                                   headers=recruiter_headers, json={'status': 'interview'})
        assert failed_move.status_code == 200
        rows = client.get('/api/v1/notifications/me?category=application',
                          headers=student_headers).json()
        failed = next(n for n in rows if n['type'] == 'application_status_changed')
        failed_deliveries = {d['channel']: d for d in failed['deliveries']}
        assert failed['status'] == 'failed'
        assert failed_deliveries['email']['status'] == 'failed'
        assert 'SMTP delivery failed' in failed_deliveries['email']['last_error']
        assert failed_deliveries['whatsapp']['status'] == 'logged'

        monkeypatch.setattr(notify_service.email_service, "send_email", lambda *a, **k: True)
        retried = client.post(f"/api/v1/notifications/{failed['id']}/retry", headers=student_headers)
        assert retried.status_code == 200
        retried_body = retried.json()
        assert retried_body['status'] == 'logged'
        retried_channels = {d['channel']: d for d in retried_body['deliveries']}
        assert retried_channels['email']['status'] == 'logged'
        assert retried_channels['email']['attempts'] == 2
        assert retried_channels['whatsapp']['attempts'] == 1

        marked = client.post('/api/v1/notifications/read-all', headers=student_headers)
        assert marked.status_code == 200 and marked.json()['marked_read'] >= 1
        assert client.get('/api/v1/notifications/me/summary',
                          headers=student_headers).json()['unread'] == 0


def test_notification_preferences_gate_external_channels_not_in_app():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        _recruiter, recruiter_headers, listing, _company = _make_recruiter_with_listing(client, admin)
        _student, student_headers = _register_student(client)
        application = _apply(client, student_headers, listing['id'], 'applied')
        app_id = application['id']

        # Disable all external delivery: the in-app row is still created.
        pref = client.patch('/api/v1/notifications/preferences', headers=student_headers,
                            json={'email_enabled': False})
        assert pref.status_code == 200
        assert client.patch(f'/api/v1/recruiter/applications/{app_id}', headers=recruiter_headers,
                            json={'status': 'assessment'}).status_code == 200
        inbox = client.get('/api/v1/notifications/me?category=application',
                           headers=student_headers).json()
        silent = next(n for n in inbox if n['type'] == 'application_status_changed')
        assert silent['status'] == 'in_app' and silent['deliveries'] == []
        assert silent['is_read'] is False

        # Email on, but the application category is muted: still no external delivery.
        assert client.patch('/api/v1/notifications/preferences', headers=student_headers, json={
            'email_enabled': True, 'application_updates': False}).status_code == 200
        assert client.patch(f'/api/v1/recruiter/applications/{app_id}', headers=recruiter_headers,
                            json={'status': 'interview'}).status_code == 200
        inbox = client.get('/api/v1/notifications/me?category=application',
                           headers=student_headers).json()
        muted = next(n for n in inbox if n['type'] == 'application_status_changed')
        assert muted['deliveries'] == [] and muted['status'] == 'in_app'

        # Interview notifications are a different category and still email the student.
        future = (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat()
        scheduled = client.post('/api/v1/recruiter/interviews', headers=recruiter_headers, json={
            'application_id': app_id, 'scheduled_at': future, 'mode': 'Online',
            'location': 'meet.example.com/p12'})
        assert scheduled.status_code == 201, scheduled.text
        interview_inbox = client.get('/api/v1/notifications/me?category=interview',
                                     headers=student_headers).json()
        event = next(n for n in interview_inbox if n['type'] == 'interview_scheduled')
        channels = {d['channel']: d for d in event['deliveries']}
        assert channels['email']['status'] == 'logged'


def test_whatsapp_quota_enforced_via_check_entitlement(monkeypatch):
    monkeypatch.setitem(PLANS['free']['entitlements'], 'whatsapp_notifications_per_month', 1)
    with TestClient(app) as client:
        admin = _admin_headers(client)
        _recruiter, recruiter_headers, listing, _company = _make_recruiter_with_listing(client, admin)
        student, student_headers = _register_student(client)
        student_id = student['user']['id']
        assert client.patch('/api/v1/notifications/preferences', headers=student_headers, json={
            'whatsapp_number': '01712345678', 'whatsapp_enabled': True}).status_code == 200
        app_id = _apply(client, student_headers, listing['id'], 'applied')['id']
        for status in ('assessment', 'interview'):
            assert client.patch(f'/api/v1/recruiter/applications/{app_id}',
                                headers=recruiter_headers, json={'status': status}).status_code == 200

        inbox = [n for n in client.get('/api/v1/notifications/me?limit=100&category=application',
                                       headers=student_headers).json()
                 if n['type'] == 'application_status_changed']
        ordered = sorted(inbox, key=lambda n: n['created_at'])
        first, second = ordered[0], ordered[1]
        first_channels = {d['channel']: d for d in first['deliveries']}
        second_channels = {d['channel']: d for d in second['deliveries']}
        assert first_channels['whatsapp']['status'] == 'logged'
        assert second_channels['whatsapp']['status'] == 'skipped'
        assert 'limit reached' in second_channels['whatsapp']['last_error'].lower()
        assert second_channels['email']['status'] == 'logged'
        assert second['status'] == 'logged'  # email remains the primary summary channel

        usage = client.get('/api/v1/subscriptions/usage', headers=student_headers).json()['usage']
        assert usage.get('whatsapp_notification') == 1

        # Upgrading the plan and retrying the skipped delivery sends it.
        upgraded = client.patch(f'/api/v1/admin/users/{student_id}/subscription',
                                headers=admin, json={'plan_code': 'plus'})
        assert upgraded.status_code == 200, upgraded.text
        retried = client.post(f"/api/v1/notifications/{second['id']}/retry", headers=student_headers)
        assert retried.status_code == 200
        retried_channels = {d['channel']: d for d in retried.json()['deliveries']}
        assert retried_channels['whatsapp']['status'] == 'logged'
        usage = client.get('/api/v1/subscriptions/usage', headers=student_headers).json()['usage']
        assert usage.get('whatsapp_notification') == 2


def test_recruiter_student_messaging_flow_and_isolation():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        recruiter_a, headers_a, listing_a, _company_a = _make_recruiter_with_listing(
            client, admin, prefix='MsgA')
        _recruiter_b, headers_b, listing_b, _company_b = _make_recruiter_with_listing(
            client, admin, prefix='MsgB')
        student, student_headers = _register_student(client, 'Messaging Student')
        other_student, other_headers = _register_student(client, 'Other Student')

        app_a = _apply(client, student_headers, listing_a['id'], 'applied')
        app_b = _apply(client, student_headers, listing_b['id'], 'applied')
        saved_other = _apply(client, other_headers, listing_a['id'], 'saved')

        # Saved applications cannot be messaged; foreign recruiters cannot message.
        assert client.post('/api/v1/messages/threads', headers=headers_a, json={
            'application_id': saved_other['id'], 'body': 'Too early'}).status_code == 409
        assert client.post('/api/v1/messages/threads', headers=headers_b, json={
            'application_id': app_a['id'], 'body': 'Not my applicant'}).status_code == 404
        assert client.post('/api/v1/messages/threads', headers=headers_a, json={
            'application_id': app_a['id'], 'body': '   '}).status_code == 422

        created = client.post('/api/v1/messages/threads', headers=headers_a, json={
            'application_id': app_a['id'], 'body': 'Hello, please share your portfolio.'})
        assert created.status_code == 201, created.text
        thread = created.json()
        thread_id = thread['id']
        assert thread['status'] == 'open' and len(thread['messages']) == 1
        assert thread['messages'][0]['sender_role'] == 'recruiter'
        assert thread['application_status'] == 'applied'
        assert thread['job_title'] == listing_a['title']
        assert thread['company_id'] == _company_a

        # Student receives a privacy-preserving message notification (no message text).
        student_inbox = client.get('/api/v1/notifications/me?category=messages',
                                   headers=student_headers).json()
        notice = next(n for n in student_inbox if n['type'] == 'recruiter_message')
        assert notice['action_url'] == f'/messages?thread={thread_id}'
        assert 'please share your portfolio' not in notice['body'].lower()
        assert 'please share your portfolio' not in notice['subject'].lower()
        assert {d['channel']: d for d in notice['deliveries']}['email']['status'] == 'logged'

        # Posting to the existing application thread appends (200) and keeps one thread.
        appended = client.post('/api/v1/messages/threads', headers=headers_a, json={
            'application_id': app_a['id'], 'body': 'Following up on your application.'})
        assert appended.status_code == 200, appended.text
        assert appended.json()['id'] == thread_id
        assert len(appended.json()['messages']) == 2

        # Student lists the thread with unread counts, reads it, and replies.
        threads = client.get('/api/v1/messages/threads', headers=student_headers).json()
        assert [t['id'] for t in threads] == [thread_id]
        assert threads[0]['unread_count'] == 2 and threads[0]['message_count'] == 2
        assert threads[0]['counterpart']['name'] == recruiter_a['user']['full_name']
        assert threads[0]['last_message_preview'] == 'Following up on your application.'
        detail = client.get(f'/api/v1/messages/threads/{thread_id}', headers=student_headers)
        assert detail.status_code == 200 and len(detail.json()['messages']) == 2
        read = client.post(f'/api/v1/messages/threads/{thread_id}/read', headers=student_headers)
        assert read.status_code == 200 and read.json()['marked_read'] == 2
        assert client.get('/api/v1/messages/threads',
                          headers=student_headers).json()[0]['unread_count'] == 0
        reply = client.post(f'/api/v1/messages/threads/{thread_id}/messages',
                            headers=student_headers,
                            json={'body': 'Sure, here is my portfolio link.'})
        assert reply.status_code == 201, reply.text
        assert reply.json()['sender_role'] == 'student'

        # Recruiter gets a reply notification without message text and an unread thread.
        recruiter_inbox = client.get('/api/v1/notifications/me?category=messages',
                                     headers=headers_a).json()
        reply_notice = next(n for n in recruiter_inbox if n['type'] == 'student_message')
        assert reply_notice['action_url'] == '/company'
        assert 'portfolio link' not in reply_notice['body'].lower()
        recruiter_threads = client.get('/api/v1/messages/threads', headers=headers_a).json()
        assert len(recruiter_threads) == 1 and recruiter_threads[0]['unread_count'] == 1
        assert client.post(f'/api/v1/messages/threads/{thread_id}/read',
                           headers=headers_a).json()['marked_read'] == 1

        # Cross-company and cross-student isolation.
        assert client.get(f'/api/v1/messages/threads/{thread_id}', headers=headers_b).status_code == 404
        assert client.post(f'/api/v1/messages/threads/{thread_id}/messages', headers=headers_b,
                           json={'body': 'Intrusion'}).status_code == 404
        assert client.get(f'/api/v1/messages/threads/{thread_id}',
                          headers=other_headers).status_code == 404
        assert client.get('/api/v1/messages/threads', headers=other_headers).json() == []
        assert client.get('/api/v1/messages/threads', headers=admin).status_code == 403
        assert len(client.get('/api/v1/messages/threads', headers=headers_b).json()) == 0
        # Other company's application thread does not expose data to recruiter A either.
        assert client.get('/api/v1/messages/threads', headers=headers_a).json()[0]['application_id'] == app_a['id']

        # Closing blocks new messages until reopened.
        closed = client.patch(f'/api/v1/messages/threads/{thread_id}', headers=headers_a,
                              json={'status': 'closed'})
        assert closed.status_code == 200 and closed.json()['status'] == 'closed'
        assert client.post(f'/api/v1/messages/threads/{thread_id}/messages',
                           headers=student_headers, json={'body': 'Still there?'}).status_code == 409
        assert client.post('/api/v1/messages/threads', headers=headers_a, json={
            'application_id': app_a['id'], 'body': 'Reopen attempt'}).status_code == 409
        reopened = client.patch(f'/api/v1/messages/threads/{thread_id}', headers=student_headers,
                                json={'status': 'open'})
        assert reopened.status_code == 200 and reopened.json()['status'] == 'open'
        assert client.post(f'/api/v1/messages/threads/{thread_id}/messages',
                           headers=student_headers, json={'body': 'Thanks for reopening.'}).status_code == 201
        # Inactive/foreign applications produce no recruiter threads.
        assert len(client.get('/api/v1/messages/threads', headers=headers_b).json()) == 0
        assert app_b['id'] != app_a['id']


def test_recruiter_message_quota_and_student_reply_exemption(monkeypatch):
    monkeypatch.setitem(PLANS['free']['entitlements'], 'recruiter_messages_per_month', 2)
    with TestClient(app) as client:
        admin = _admin_headers(client)
        recruiter, recruiter_headers, listing, _company = _make_recruiter_with_listing(
            client, admin, prefix='Quota')
        recruiter_id = recruiter['user']['id']
        _student, student_headers = _register_student(client, 'Quota Student')
        app_id = _apply(client, student_headers, listing['id'], 'applied')['id']

        first = client.post('/api/v1/messages/threads', headers=recruiter_headers, json={
            'application_id': app_id, 'body': 'First message from recruiter.'})
        assert first.status_code == 201, first.text
        thread_id = first.json()['id']
        second = client.post(f'/api/v1/messages/threads/{thread_id}/messages',
                             headers=recruiter_headers, json={'body': 'Second message from recruiter.'})
        assert second.status_code == 201, second.text
        blocked = client.post(f'/api/v1/messages/threads/{thread_id}/messages',
                              headers=recruiter_headers, json={'body': 'Third message should be blocked.'})
        assert blocked.status_code == 402, blocked.text
        detail = blocked.json()['detail']
        assert detail['code'] == 'PLAN_LIMIT_REACHED'
        assert 'recruiter message' in detail['message'].lower()
        assert detail['limit'] == 2 and detail['used'] == 2

        # Student replies are not metered and still work while the recruiter is at quota.
        reply = client.post(f'/api/v1/messages/threads/{thread_id}/messages',
                            headers=student_headers, json={'body': 'Student reply is always allowed.'})
        assert reply.status_code == 201, reply.text
        recruiter_usage = client.get('/api/v1/subscriptions/usage',
                                     headers=recruiter_headers).json()['usage']
        assert recruiter_usage.get('recruiter_message') == 2
        student_usage = client.get('/api/v1/subscriptions/usage',
                                   headers=student_headers).json()['usage']
        assert 'recruiter_message' not in student_usage

        # Upgrading the recruiter plan lifts the limit.
        upgraded = client.patch(f'/api/v1/admin/users/{recruiter_id}/subscription',
                                headers=admin, json={'plan_code': 'plus'})
        assert upgraded.status_code == 200, upgraded.text
        after_upgrade = client.post(f'/api/v1/messages/threads/{thread_id}/messages',
                                    headers=recruiter_headers, json={'body': 'Allowed after upgrade.'})
        assert after_upgrade.status_code == 201, after_upgrade.text
        recruiter_usage = client.get('/api/v1/subscriptions/usage',
                                     headers=recruiter_headers).json()['usage']
        assert recruiter_usage.get('recruiter_message') == 3
        student_notices = [n for n in client.get('/api/v1/notifications/me?limit=100&category=messages',
                                                 headers=student_headers).json()
                           if n['type'] == 'recruiter_message']
        assert len(student_notices) == 3


def test_interview_reminders_and_application_deadline_automations():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        now = datetime.now(timezone.utc)
        expires_soon = (now + timedelta(days=2)).isoformat()
        _recruiter, recruiter_headers, listing_a, _company_a = _make_recruiter_with_listing(
            client, admin, prefix='AutoA')
        _recruiter, _headers_b, listing_b, _company_b = _make_recruiter_with_listing(
            client, admin, prefix='AutoB', expires_at=expires_soon)

        student_a, headers_a = _register_student(client, 'Automation A')
        student_b, headers_b = _register_student(client, 'Automation B')
        assert client.patch('/api/v1/notifications/preferences', headers=headers_a, json={
            'whatsapp_number': '01712345678', 'whatsapp_enabled': True}).status_code == 200
        assert client.patch('/api/v1/notifications/preferences', headers=headers_b, json={
            'interview_reminders': False, 'application_updates': False}).status_code == 200

        # Student A: one interview within the reminder window and one saved listing expiring soon.
        app_a = _apply(client, headers_a, listing_a['id'], 'applied')['id']
        interview_a = client.post('/api/v1/recruiter/interviews', headers=recruiter_headers, json={
            'application_id': app_a, 'scheduled_at': (now + timedelta(hours=12)).isoformat(),
            'mode': 'Online', 'location': 'meet.example.com/auto'})
        assert interview_a.status_code == 201, interview_a.text
        saved_a = _apply(client, headers_a, listing_b['id'], 'saved')

        # Student B: same two triggers, but reminders are muted in preferences.
        app_b = _apply(client, headers_b, listing_a['id'], 'applied')['id']
        interview_b = client.post('/api/v1/recruiter/interviews', headers=recruiter_headers, json={
            'application_id': app_b, 'scheduled_at': (now + timedelta(hours=12)).isoformat(),
            'mode': 'Online', 'location': 'meet.example.com/auto'})
        assert interview_b.status_code == 201, interview_b.text
        saved_b = _apply(client, headers_b, listing_b['id'], 'saved')

        # Only admins can trigger sweeps.
        assert client.post('/api/v1/admin/automations/run', headers=headers_a,
                           json={'run_type': 'all'}).status_code == 403
        assert client.post('/api/v1/admin/automations/run', headers=admin,
                           json={'run_type': 'not_a_sweep'}).status_code == 422

        run = client.post('/api/v1/admin/automations/run', headers=admin, json={'run_type': 'all'})
        assert run.status_code == 200, run.text
        run_body = run.json()
        assert run_body['run_type'] == 'all' and run_body['triggered_by_user_id']
        assert run_body['scanned'] >= 4 and run_body['sent'] >= 2 and run_body['skipped'] >= 2
        sweeps = run_body['details']['sweeps']
        assert sweeps['interview_reminders']['sent'] >= 1
        assert sweeps['application_reminders']['sent'] >= 1

        inbox_a = client.get('/api/v1/notifications/me?limit=100', headers=headers_a).json()
        interview_reminder = next(n for n in inbox_a if n['type'] == 'interview_reminder')
        assert interview_reminder['category'] == 'interview'
        assert interview_reminder['action_url'] == '/interviews'
        assert interview_reminder['interview_schedule_id'] == interview_a.json()['id']
        reminder_channels = {d['channel']: d for d in interview_reminder['deliveries']}
        assert reminder_channels['email']['status'] == 'logged'
        assert reminder_channels['whatsapp']['status'] == 'logged'
        deadline_reminder = next(n for n in inbox_a if n['type'] == 'application_deadline_reminder')
        assert deadline_reminder['category'] == 'application'
        assert deadline_reminder['application_id'] == saved_a['id']
        assert deadline_reminder['action_url'] == f"/applications/{saved_a['id']}"
        assert deadline_reminder['dedupe_key'].startswith(f"application_deadline_reminder:{saved_a['id']}:")
        assert {d['channel']: d for d in deadline_reminder['deliveries']}['email']['status'] == 'logged'

        inbox_b = client.get('/api/v1/notifications/me?limit=100', headers=headers_b).json()
        assert not any(n['type'] == 'interview_reminder' for n in inbox_b)
        assert not any(n['type'] == 'application_deadline_reminder' for n in inbox_b)
        assert saved_b['status'] == 'saved'

        # A second sweep is idempotent: nothing new is sent.
        again = client.post('/api/v1/admin/automations/run', headers=admin, json={'run_type': 'all'})
        assert again.status_code == 200
        assert again.json()['sent'] == 0 and again.json()['skipped'] >= again.json()['scanned'] - 0
        assert again.json()['details']['sweeps']['interview_reminders']['sent'] == 0
        assert again.json()['details']['sweeps']['application_reminders']['sent'] == 0

        # Rescheduling produces a fresh reminder for the new interview time.
        new_time = now + timedelta(hours=18)
        rescheduled = client.patch(f"/api/v1/recruiter/interviews/{interview_a.json()['id']}",
                                   headers=recruiter_headers,
                                   json={'scheduled_at': new_time.isoformat()})
        assert rescheduled.status_code == 200, rescheduled.text
        rerun = client.post('/api/v1/admin/automations/run', headers=admin,
                            json={'run_type': 'interview_reminders'})
        assert rerun.status_code == 200 and rerun.json()['sent'] >= 1
        interview_reminders = [n for n in client.get('/api/v1/notifications/me?limit=100',
                                                     headers=headers_a).json()
                               if n['type'] == 'interview_reminder']
        assert len(interview_reminders) == 2

        # The single-instance worker runs the same idempotent sweep and records a run.
        from app import notification_worker
        worker_run = notification_worker.run_once()
        assert worker_run['run_type'] == 'scheduled_sweep'
        assert worker_run['sent'] == 0 and worker_run['scanned'] >= 4

        runs = client.get('/api/v1/admin/automations/runs', headers=admin)
        assert runs.status_code == 200 and len(runs.json()) >= 4
        assert any(r['run_type'] == 'scheduled_sweep' for r in runs.json())
        assert client.get('/api/v1/admin/automations/runs', headers=headers_a).status_code == 403

        audit = client.get('/api/v1/admin/audit-logs?limit=100', headers=admin).json()
        triggered = [row for row in audit if row['action'] == 'automation.run_triggered']
        by_entity = {row['entity_id']: row for row in triggered}
        assert by_entity[run_body['id']]['details']['run_type'] == 'all'
        assert by_entity[again.json()['id']]['details']['run_type'] == 'all'
        assert by_entity[rerun.json()['id']]['details']['run_type'] == 'interview_reminders'


def test_admin_communication_observability_and_delivery_retry(monkeypatch):
    with TestClient(app) as client:
        admin = _admin_headers(client)
        _recruiter, recruiter_headers, listing, _company = _make_recruiter_with_listing(
            client, admin, prefix='Ops')
        _student, student_headers = _register_student(client, 'Ops Student')
        app_id = _apply(client, student_headers, listing['id'], 'applied')['id']

        monkeypatch.setattr(notify_service.email_service, "send_email", lambda *a, **k: False)
        assert client.patch(f'/api/v1/recruiter/applications/{app_id}',
                            headers=recruiter_headers, json={'status': 'assessment'}).status_code == 200
        monkeypatch.setattr(notify_service.email_service, "send_email", lambda *a, **k: True)

        assert client.get('/api/v1/admin/communication/summary',
                          headers=student_headers).status_code == 403
        summary = client.get('/api/v1/admin/communication/summary', headers=admin)
        assert summary.status_code == 200, summary.text
        data = summary.json()
        assert data['email_mode'] == 'dev_log' and data['whatsapp_mode'] == 'dev_log'
        assert data['notifications_total'] >= 1 and data['failed_deliveries'] >= 1
        assert 'email' in data['deliveries_by_channel']
        assert data['reminder_window_hours'] >= 1 and data['deadline_window_days'] >= 0.5
        assert 'threads_total' in data and 'messages_total' in data

        assert client.get('/api/v1/admin/notifications/deliveries',
                          headers=student_headers).status_code == 403
        failed = client.get('/api/v1/admin/notifications/deliveries?status=failed&channel=email',
                            headers=admin)
        assert failed.status_code == 200
        delivery = next(d for d in failed.json() if d['recipient_email'] == client.get(
            '/api/v1/auth/me', headers=student_headers).json()['email'])
        assert delivery['notification_type'] == 'application_status_changed'
        assert delivery['channel'] == 'email' and 'SMTP delivery failed' in delivery['last_error']

        retried = client.post(f"/api/v1/admin/notifications/deliveries/{delivery['id']}/retry",
                              headers=admin)
        assert retried.status_code == 200, retried.text
        retried_body = retried.json()
        assert retried_body['status'] == 'logged' and retried_body['attempts'] == 2
        assert delivery['id'] not in [d['id'] for d in client.get(
            '/api/v1/admin/notifications/deliveries?status=failed&channel=email',
            headers=admin).json()]

        # Retrying a missing delivery is a 404; non-admin cannot retry.
        assert client.post('/api/v1/admin/notifications/deliveries/missing/retry',
                           headers=admin).status_code == 404
        assert client.post(f"/api/v1/admin/notifications/deliveries/{delivery['id']}/retry",
                           headers=student_headers).status_code == 403

        audit = client.get('/api/v1/admin/audit-logs?limit=100', headers=admin).json()
        assert any(row['action'] == 'notification.delivery_retried'
                   and row['entity_id'] == delivery['id'] for row in audit)

        # Admin retrying a user's notification (all failed channels) is audited too.
        monkeypatch.setattr(notify_service.email_service, "send_email", lambda *a, **k: False)
        assert client.patch(f'/api/v1/recruiter/applications/{app_id}',
                            headers=recruiter_headers, json={'status': 'interview'}).status_code == 200
        monkeypatch.setattr(notify_service.email_service, "send_email", lambda *a, **k: True)
        student_inbox = client.get('/api/v1/notifications/me?limit=100', headers=student_headers).json()
        failed_notice = next(n for n in student_inbox if n['status'] == 'failed')
        admin_retry = client.post(f"/api/v1/notifications/{failed_notice['id']}/retry", headers=admin)
        assert admin_retry.status_code == 200 and admin_retry.json()['status'] == 'logged'
        audit = client.get('/api/v1/admin/audit-logs?limit=100', headers=admin).json()
        assert any(row['action'] == 'notification.retried_for_user'
                   and row['entity_id'] == failed_notice['id'] for row in audit)
