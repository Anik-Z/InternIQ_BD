"""Phase 10 assessment & interview platform tests."""
import json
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
        'full_name': f'P10 Student {tag}', 'email': f'student-{tag}@example.com',
        'password': 'SecurePass123!', 'department': 'CSE'})
    assert r.status_code == 200, r.text
    body = r.json()
    headers = {'Authorization': f"Bearer {body['access_token']}"}
    if skills is not None:
        patched = client.patch('/api/v1/students/me', headers=headers, json={'skills': skills})
        assert patched.status_code == 200, patched.text
    return body, headers


def _make_recruiter(client, admin_headers, *, verify=True, listing=True, skills=None):
    tag = _tag()
    r = client.post('/api/v1/recruiters/register', json={
        'full_name': f'P10 Recruiter {tag}', 'email': f'recruiter-{tag}@example.com',
        'password': 'SecurePass123!', 'company_name': f'P10 Recruiter Co {tag}',
        'industry': 'Technology', 'website': 'https://example.com',
        'description': 'A Phase 10 test employer profile description.'})
    assert r.status_code == 200, r.text
    headers = {'Authorization': f"Bearer {r.json()['access_token']}"}
    company_id = client.get('/api/v1/recruiter/company', headers=headers).json()['id']
    if not verify:
        return headers, company_id, None
    approved = client.patch(f'/api/v1/admin/companies/{company_id}/verification',
                            headers=admin_headers, json={'approved': True})
    assert approved.status_code == 200, approved.text
    listing_data = None
    if listing:
        created = client.post('/api/v1/recruiter/listings', headers=headers, json={
            'title': f'P10 Intern {tag}', 'category': 'Technology', 'deadline': '31 December',
            'description': 'A sufficiently detailed Phase 10 test internship description.',
            'skills': skills or ['Python', 'SQL']})
        assert created.status_code == 200, created.text
        listing_data = created.json()
        verified = client.patch(
            f"/api/v1/admin/internships/{listing_data['id']}/verification",
            headers=admin_headers, json={'verification_status': 'verified'})
        assert verified.status_code == 200, verified.text
    return headers, company_id, listing_data


def _question_payloads():
    return [
        {
            'question_type': 'mcq',
            'prompt': 'Which SQL clause filters grouped rows after aggregation?',
            'points': 10,
            'options': ['WHERE', 'HAVING', 'ORDER BY'],
            'correct_option': 1,
            'model_answer': 'HAVING filters groups after aggregation.',
        },
        {
            'question_type': 'technical',
            'prompt': 'Explain how you would join two tables in SQL.',
            'points': 10,
            'expected_keywords': ['SQL', 'JOIN', 'condition'],
            'model_answer': 'Use a JOIN with an ON condition to combine rows from both tables.',
        },
        {
            'question_type': 'coding',
            'prompt': 'Write a function double_all(nums) that returns each number doubled.',
            'points': 20,
            'language': 'python',
            'function_name': 'double_all',
            'starter_code': 'def double_all(nums):\n    pass',
            'test_cases': [
                {'args': [[1, 2, 3]], 'expected': [2, 4, 6]},
                {'args': [[]], 'expected': []},
            ],
            'model_answer': 'def double_all(nums):\n    return [n * 2 for n in nums]',
        },
    ]


def _assessment_payload(**overrides):
    payload = {
        'title': f'P10 Assessment {_tag()}',
        'description': 'Phase 10 test assessment description.',
        'assessment_type': 'mixed',
        'difficulty': 'intermediate',
        'duration_minutes': 30,
        'pass_score': 60,
        'max_attempts': 1,
        'skills': ['SQL', 'Python'],
        'questions': _question_payloads(),
    }
    payload.update(overrides)
    return payload


def _published_assessment(client, recruiter_headers, **overrides):
    payload = _assessment_payload(**overrides)
    created = client.post('/api/v1/recruiter/assessments', headers=recruiter_headers, json=payload)
    assert created.status_code == 201, created.text
    published = client.patch(f"/api/v1/recruiter/assessments/{created.json()['id']}",
                             headers=recruiter_headers, json={'status': 'published'})
    assert published.status_code == 200, published.text
    return published.json()


def _strong_answer(question):
    keywords = list(question.get('expected_keywords') or [])
    return (
        'When I worked on a project, I analyzed the requirement and built a practical plan. '
        'I communicated with the team, tested each step, and delivered the result. '
        'Specifically, the outcome improved by 30 percent and I learned '
        + ', '.join(keywords) + '. '
        'I handled the action with ownership and reviewed the outcome.'
    )


def _stored_interview_questions(session_id):
    from app.database import SessionLocal
    from app.models import InterviewSession
    db = SessionLocal()
    try:
        row = db.get(InterviewSession, session_id)
        return list(row.questions or [])
    finally:
        db.close()


def test_recruiter_assessment_crud_validation_and_grading():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        recruiter_headers, _company_id, own_listing = _make_recruiter(client, admin)
        other_headers, _other_company, other_listing = _make_recruiter(client, admin)
        _student, student_headers = _register_student(client, skills=['SQL', 'Python'])

        # Validation errors do not create assessments.
        mismatched = client.post('/api/v1/recruiter/assessments', headers=recruiter_headers,
                                 json=_assessment_payload(assessment_type='mcq'))
        assert mismatched.status_code == 400, mismatched.text
        bad_mcq = _assessment_payload(assessment_type='mcq')
        bad_mcq['questions'] = [{
            'question_type': 'mcq', 'prompt': 'Pick the right answer from these options.',
            'options': ['Same', 'same'], 'correct_option': 0, 'points': 5}]
        assert client.post('/api/v1/recruiter/assessments', headers=recruiter_headers,
                           json=bad_mcq).status_code == 400
        bad_coding = _assessment_payload(assessment_type='coding')
        bad_coding['questions'] = [{
            'question_type': 'coding', 'prompt': 'Write a function that doubles numbers.',
            'function_name': 'bad__name', 'test_cases': [{'args': [1], 'expected': 2}]}]
        assert client.post('/api/v1/recruiter/assessments', headers=recruiter_headers,
                           json=bad_coding).status_code == 400
        no_cases = _assessment_payload(assessment_type='coding')
        no_cases['questions'] = [{
            'question_type': 'coding', 'prompt': 'Write a function that doubles numbers.',
            'function_name': 'double', 'test_cases': []}]
        assert client.post('/api/v1/recruiter/assessments', headers=recruiter_headers,
                           json=no_cases).status_code == 400
        foreign_listing = client.post('/api/v1/recruiter/assessments', headers=recruiter_headers,
                                      json=_assessment_payload(internship_id=other_listing['id']))
        assert foreign_listing.status_code == 400, foreign_listing.text
        assert client.get('/api/v1/recruiter/assessments', headers=recruiter_headers).json() == []

        # Draft created with hidden answer keys visible to the owning recruiter.
        created = client.post('/api/v1/recruiter/assessments', headers=recruiter_headers,
                              json=_assessment_payload())
        assert created.status_code == 201, created.text
        draft = created.json()
        assessment_id = draft['id']
        assert draft['status'] == 'draft' and draft['question_count'] == 3
        assert draft['total_points'] == 40 and draft['attempts_count'] == 0
        assert draft['internship_id'] is None
        assert draft['questions'][0]['correct_option'] == 1
        assert draft['questions'][2]['test_cases']

        # Editing questions is allowed before any attempt.
        replacement = _question_payloads()
        replacement[0]['points'] = 10
        patched = client.patch(f'/api/v1/recruiter/assessments/{assessment_id}',
                               headers=recruiter_headers,
                               json={'title': f"P10 Edited {_tag()}", 'questions': replacement})
        assert patched.status_code == 200, patched.text
        draft = patched.json()
        assert draft['title'].startswith('P10 Edited')
        old_ids = {q['id'] for q in created.json()['questions']}
        new_ids = {q['id'] for q in draft['questions']}
        assert old_ids.isdisjoint(new_ids)
        published = client.patch(f'/api/v1/recruiter/assessments/{assessment_id}',
                                 headers=recruiter_headers, json={'status': 'published'})
        assert published.status_code == 200, published.text
        questions = published.json()['questions']
        assert published.json()['status'] == 'published'

        # Student visibility: draft hidden was checked implicitly by publish flow.
        listed = client.get('/api/v1/assessments', headers=student_headers).json()
        match = next(item for item in listed if item['id'] == assessment_id)
        assert match['my_attempts']['can_start'] is True
        assert match['my_attempts']['attempts_remaining'] == 1
        assert 'correct_option' not in json.dumps(listed)
        assert 'test_cases' not in json.dumps(listed)

        detail = client.get(f'/api/v1/assessments/{assessment_id}', headers=student_headers)
        assert detail.status_code == 200, detail.text
        public_questions = detail.json()['questions']
        assert len(public_questions) == 3
        for question in public_questions:
            for hidden in ('correct_option', 'expected_keywords', 'model_answer', 'test_cases'):
                assert hidden not in question, f'hidden field {hidden} leaked'
        coding_public = next(q for q in public_questions if q['question_type'] == 'coding')
        assert coding_public['function_name'] == 'double_all'
        assert 'def double_all' in coding_public['starter_code']
        mcq_public = next(q for q in public_questions if q['question_type'] == 'mcq')
        assert mcq_public['options'] == ['WHERE', 'HAVING', 'ORDER BY']

        started = client.post(f'/api/v1/assessments/{assessment_id}/attempts', headers=student_headers)
        assert started.status_code == 201, started.text
        attempt = started.json()
        attempt_id = attempt['id']
        assert attempt['status'] == 'in_progress' and len(attempt['questions']) == 3
        assert attempt['expires_at']
        resumed = client.post(f'/api/v1/assessments/{assessment_id}/attempts', headers=student_headers)
        assert resumed.status_code == 200 and resumed.json()['id'] == attempt_id

        q_by_type = {q['question_type']: q for q in public_questions}
        good_answers = [
            {'question_id': q_by_type['mcq']['id'], 'selected_option': 1},
            {'question_id': q_by_type['technical']['id'],
             'answer': 'Use SQL with a JOIN condition to combine rows from both tables, then verify the result with a sample query.'},
            {'question_id': q_by_type['coding']['id'],
             'code': 'def double_all(nums):\n    return [n * 2 for n in nums]'},
        ]
        submit_url = f'/api/v1/assessments/attempts/{attempt_id}/submit'
        assert client.post(submit_url, headers=student_headers,
                           json={'answers': good_answers[:2]}).status_code == 400
        assert client.post(submit_url, headers=student_headers,
                           json={'answers': good_answers + [good_answers[0]]}).status_code == 400
        bad_option = json.loads(json.dumps(good_answers))
        bad_option[0]['selected_option'] = 9
        assert client.post(submit_url, headers=student_headers,
                           json={'answers': bad_option}).status_code == 400
        empty_technical = json.loads(json.dumps(good_answers))
        empty_technical[1]['answer'] = '   '
        assert client.post(submit_url, headers=student_headers,
                           json={'answers': empty_technical}).status_code == 400
        still_open = client.get(f'/api/v1/assessments/attempts/{attempt_id}', headers=student_headers).json()
        assert still_open['status'] == 'in_progress' and still_open['result'] is None

        submitted = client.post(submit_url, headers=student_headers, json={'answers': good_answers})
        assert submitted.status_code == 200, submitted.text
        completed = submitted.json()
        result = completed['result']
        assert completed['status'] == 'completed'
        assert result['evaluation_type'] == 'deterministic_rubric'
        assert result['score'] == 40 and result['max_score'] == 40
        assert result['percent'] == 100 and result['passed'] is True
        assert result['level'] == 'strong' and result['time_limit_exceeded'] is False
        assert len(result['breakdown']) == 3
        by_type = {row['question_type']: row for row in result['breakdown']}
        assert by_type['mcq']['awarded'] == 10
        assert by_type['mcq']['review']['correct_option'] == 1
        assert by_type['technical']['awarded'] == 10
        assert set(by_type['technical']['review']['matched_keywords']) == {'SQL', 'JOIN', 'condition'}
        assert by_type['coding']['awarded'] == 20
        summary = by_type['coding']['review']['test_summary']
        assert summary['mode'] == 'python' and summary['executed'] is True
        assert summary['passed'] == 2 and summary['total'] == 2
        combined = json.dumps(result)
        assert 'test_cases' not in combined and '[2, 4, 6]' not in combined
        assert len(completed['answers']) == 3

        detail_after = client.get(f'/api/v1/assessments/attempts/{attempt_id}', headers=student_headers).json()
        assert detail_after['result']['percent'] == 100 and detail_after['questions'] == []
        assert client.post(submit_url, headers=student_headers,
                           json={'answers': good_answers}).status_code == 409
        assert client.post(f'/api/v1/assessments/{assessment_id}/attempts',
                           headers=student_headers).status_code == 409

        attempt_list = client.get('/api/v1/assessments/attempts', headers=student_headers)
        assert attempt_list.status_code == 200
        own = next(row for row in attempt_list.json() if row['id'] == attempt_id)
        assert own['status'] == 'completed' and own['percent'] == 100

        # Recruiter review, notification and question lock.
        recruiter_attempts = client.get(f'/api/v1/recruiter/assessments/{assessment_id}/attempts',
                                        headers=recruiter_headers)
        assert recruiter_attempts.status_code == 200
        rows = recruiter_attempts.json()
        assert len(rows) == 1 and rows[0]['percent'] == 100 and rows[0]['passed'] is True
        recruiter_detail = client.get(
            f'/api/v1/recruiter/assessments/{assessment_id}/attempts/{attempt_id}',
            headers=recruiter_headers)
        assert recruiter_detail.status_code == 200
        assert len(recruiter_detail.json()['answers']) == 3
        assert recruiter_detail.json()['result']['score'] == 40
        inbox = client.get('/api/v1/notifications/me', headers=recruiter_headers).json()
        assert any(n['type'] == 'assessment_attempt_submitted' for n in inbox)
        locked = client.patch(f'/api/v1/recruiter/assessments/{assessment_id}',
                              headers=recruiter_headers,
                              json={'questions': _question_payloads()})
        assert locked.status_code == 409
        renamed = client.patch(f'/api/v1/recruiter/assessments/{assessment_id}',
                               headers=recruiter_headers, json={'title': f"P10 Renamed {_tag()}"})
        assert renamed.status_code == 200 and renamed.json()['status'] == 'published'
        forbidden = client.get(f'/api/v1/recruiter/assessments/{assessment_id}/attempts',
                               headers=student_headers)
        assert forbidden.status_code == 403


def test_code_runner_safety_and_static_fallback(monkeypatch):
    from app.code_runner import run_python_tests, validate_python_submission
    from app.assessment_service import grade_assessment

    monkeypatch.setenv('CODE_RUNNER_ENABLED', 'true')
    cases = [
        {'args': [[1, 2, 3]], 'expected': [2, 4, 6]},
        {'args': [[]], 'expected': []},
    ]
    good = 'def double_all(nums):\n    return [n * 2 for n in nums]'
    good_result = run_python_tests(good, 'double_all', cases)
    assert good_result['ok'] is True and good_result['passed'] == 2 and good_result['total'] == 2
    assert all(set(row) == {'passed', 'error'} for row in good_result['results'])

    wrong = 'def double_all(nums):\n    return nums'
    wrong_result = run_python_tests(wrong, 'double_all', cases)
    assert wrong_result['ok'] is True and wrong_result['passed'] == 1
    assert 'expected' not in json.dumps(wrong_result)

    rejected_cases = [
        'import os\ndef double_all(nums):\n    return nums',
        'def double_all(nums):\n    return nums.__class__',
        'def double_all(nums):\n    return open("x")',
        'def double_all(nums):\n    return getattr(nums, "a")',
    ]
    for code in rejected_cases:
        ok, message = validate_python_submission(code, 'double_all')
        assert ok is False and message
        blocked = run_python_tests(code, 'double_all', cases)
        assert blocked['ok'] is False and blocked['error'] == 'invalid_submission'
        assert blocked['passed'] == 0 and blocked['results'] == []

    monkeypatch.setenv('CODE_RUNNER_TIMEOUT_SECONDS', '1')
    spin = 'def double_all(nums):\n    total = 0\n    while True:\n        total = total + 1\n    return total'
    timeout = run_python_tests(spin, 'double_all', cases)
    assert timeout['timed_out'] is True and timeout['error'] == 'time_limit_exceeded'
    assert timeout['passed'] == 0

    # Static fallback when execution is disabled.
    monkeypatch.setenv('CODE_RUNNER_ENABLED', 'false')
    disabled = run_python_tests(good, 'double_all', cases)
    assert disabled['enabled'] is False and disabled['error'] == 'runner_disabled'

    question = {
        'id': 'q1', 'order_index': 1, 'question_type': 'coding', 'points': 20,
        'prompt': 'Write double_all(nums).', 'function_name': 'double_all',
        'test_cases': cases, 'starter_code': '', 'model_answer': '',
    }
    strong_static = grade_assessment(
        [question], [{'question_id': 'q1', 'code': good}], pass_score=60,
        title='Static', assessment_type='coding')
    row = strong_static['breakdown'][0]
    assert row['awarded'] == 20
    assert row['review']['test_summary']['mode'] == 'static'
    assert row['review']['test_summary']['executed'] is False
    assert 'Static review' in row['feedback']
    trivial_static = grade_assessment(
        [question], [{'question_id': 'q1', 'code': 'def double_all(nums):\n    return nums'}],
        pass_score=60, title='Static', assessment_type='coding')
    assert trivial_static['breakdown'][0]['awarded'] < row['awarded']


def test_assessment_exam_time_limit_and_max_attempts():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        recruiter_headers, _company_id, _listing = _make_recruiter(client, admin, listing=False)
        _student, student_headers = _register_student(client)
        question = [{
            'question_type': 'mcq', 'prompt': 'Which of these is a Python list method?',
            'points': 1, 'options': ['append', 'select', 'commit'], 'correct_option': 0,
            'model_answer': 'append adds an item to a list.'}]
        assessment = _published_assessment(
            client, recruiter_headers, assessment_type='mcq', questions=question,
            max_attempts=2, duration_minutes=5, pass_score=50)
        assessment_id = assessment['id']
        question_id = assessment['questions'][0]['id']

        first = client.post(f'/api/v1/assessments/{assessment_id}/attempts', headers=student_headers)
        assert first.status_code == 201, first.text
        first_id = first.json()['id']

        from app.database import SessionLocal
        from app.models import AssessmentAttempt
        db = SessionLocal()
        try:
            row = db.get(AssessmentAttempt, first_id)
            row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()
        finally:
            db.close()

        submitted = client.post(
            f'/api/v1/assessments/attempts/{first_id}/submit', headers=student_headers,
            json={'answers': [{'question_id': question_id, 'selected_option': 0}]})
        assert submitted.status_code == 200, submitted.text
        result = submitted.json()['result']
        assert result['time_limit_exceeded'] is True
        assert result['passed'] is True and result['percent'] == 100

        second = client.post(f'/api/v1/assessments/{assessment_id}/attempts', headers=student_headers)
        assert second.status_code == 201, second.text
        second_id = second.json()['id']
        assert second_id != first_id
        wrong = client.post(
            f'/api/v1/assessments/attempts/{second_id}/submit', headers=student_headers,
            json={'answers': [{'question_id': question_id, 'selected_option': 2}]})
        assert wrong.status_code == 200, wrong.text
        wrong_result = wrong.json()['result']
        assert wrong_result['passed'] is False and wrong_result['percent'] == 0
        assert wrong_result['time_limit_exceeded'] is False
        assert wrong_result['level'] == 'needs_practice'
        assert client.post(f'/api/v1/assessments/{assessment_id}/attempts',
                           headers=student_headers).status_code == 409


def test_listing_linked_assessment_eligibility_and_isolation():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        recruiter_a, _company_a, listing_a = _make_recruiter(client, admin)
        recruiter_b, _company_b, listing_b = _make_recruiter(client, admin)
        unverified, _company_u, _ = _make_recruiter(client, admin, verify=False, listing=False)
        user_a, student_a = _register_student(client, skills=['SQL'])
        _user_b, student_b = _register_student(client, skills=['SQL'])

        sample_payload = _assessment_payload(assessment_type='mcq', questions=[{
            'question_type': 'mcq', 'prompt': 'Which keyword defines a Python function?',
            'points': 5, 'options': ['def', 'func', 'function'], 'correct_option': 0}])

        assert client.post('/api/v1/recruiter/assessments', headers=unverified,
                           json=sample_payload).status_code == 403
        assert client.post('/api/v1/recruiter/assessments', headers=student_a,
                           json=sample_payload).status_code == 403
        assert client.post('/api/v1/recruiter/assessments', headers=recruiter_a,
                           json=_assessment_payload(internship_id=listing_b['id'])).status_code == 400
        assert client.post('/api/v1/recruiter/assessments', headers=recruiter_b,
                           json=_assessment_payload(internship_id=listing_a['id'])).status_code == 400

        created = client.post('/api/v1/recruiter/assessments', headers=recruiter_a,
                              json=_assessment_payload(assessment_type='mcq', questions=sample_payload['questions'],
                                                       internship_id=listing_a['id']))
        assert created.status_code == 201, created.text
        assessment_id = created.json()['id']
        published = client.patch(f'/api/v1/recruiter/assessments/{assessment_id}',
                                 headers=recruiter_a, json={'status': 'published'})
        assert published.status_code == 200
        question_id = published.json()['questions'][0]['id']

        # Students without an application cannot see or start the linked assessment.
        assert all(row['id'] != assessment_id
                   for row in client.get('/api/v1/assessments', headers=student_a).json())
        assert client.get(f'/api/v1/assessments/{assessment_id}',
                          headers=student_a).status_code == 403
        assert client.post(f'/api/v1/assessments/{assessment_id}/attempts',
                           headers=student_a).status_code == 403

        applied = client.post('/api/v1/applications', headers=student_a, json={
            'internship_id': listing_a['id'], 'status': 'applied'})
        assert applied.status_code == 200, applied.text
        application_id = applied.json()['id']

        visible = client.get('/api/v1/assessments', headers=student_a).json()
        assert any(row['id'] == assessment_id for row in visible)
        assert client.get(f'/api/v1/assessments/{assessment_id}',
                          headers=student_b).status_code == 403

        started = client.post(f'/api/v1/assessments/{assessment_id}/attempts', headers=student_a)
        assert started.status_code == 201, started.text
        attempt_id = started.json()['id']
        assert started.json()['application_id'] == application_id

        # Other company's recruiter cannot read or modify assessment/attempts.
        assert client.get(f'/api/v1/recruiter/assessments/{assessment_id}',
                          headers=recruiter_b).status_code == 404
        assert client.patch(f'/api/v1/recruiter/assessments/{assessment_id}',
                            headers=recruiter_b, json={'title': 'Hijacked title'}).status_code == 404
        assert client.get(f'/api/v1/recruiter/assessments/{assessment_id}/attempts',
                          headers=recruiter_b).status_code == 404
        assert client.get(
            f'/api/v1/recruiter/assessments/{assessment_id}/attempts/{attempt_id}',
            headers=recruiter_b).status_code == 404

        # Another student cannot read or submit the attempt.
        assert client.get(f'/api/v1/assessments/attempts/{attempt_id}',
                          headers=student_b).status_code == 404
        assert client.post(f'/api/v1/assessments/attempts/{attempt_id}/submit', headers=student_b,
                           json={'answers': [{'question_id': question_id, 'selected_option': 0}]}).status_code == 404

        attempts = client.get(f'/api/v1/recruiter/assessments/{assessment_id}/attempts',
                              headers=recruiter_a)
        assert attempts.status_code == 200 and len(attempts.json()) == 1
        assert attempts.json()[0]['status'] == 'in_progress'
        detail = client.get(f'/api/v1/recruiter/assessments/{assessment_id}/attempts/{attempt_id}',
                            headers=recruiter_a)
        assert detail.status_code == 200 and detail.json()['result'] == {}

        # Questions lock once an attempt exists; metadata and archive still work.
        assert client.patch(f'/api/v1/recruiter/assessments/{assessment_id}', headers=recruiter_a,
                            json={'questions': sample_payload['questions']}).status_code == 409
        renamed = client.patch(f'/api/v1/recruiter/assessments/{assessment_id}',
                               headers=recruiter_a, json={'title': f'P10 Linked {_tag()}'})
        assert renamed.status_code == 200
        archived = client.patch(f'/api/v1/recruiter/assessments/{assessment_id}',
                                headers=recruiter_a, json={'status': 'archived'})
        assert archived.status_code == 200 and archived.json()['status'] == 'archived'
        assert client.get(f'/api/v1/assessments/{assessment_id}',
                          headers=student_a).status_code == 404
        assert all(row['id'] != assessment_id
                   for row in client.get('/api/v1/assessments', headers=student_a).json())
        recruiter_list = client.get('/api/v1/recruiter/assessments', headers=recruiter_a).json()
        assert any(row['id'] == assessment_id and row['status'] == 'archived' for row in recruiter_list)


def test_ai_interview_end_to_end_voice_report_and_weak_comparison():
    from app.assessment_service import generate_interview_questions
    with TestClient(app) as client:
        _student, headers = _register_student(client, skills=['Python', 'SQL'])

        first_payload = {
            'role_title': 'Backend Developer Intern', 'interview_type': 'Technical',
            'difficulty': 'intermediate', 'mode': 'voice',
            'question_count': 4}
        started = client.post('/api/v1/ai-interviews', headers=headers, json=first_payload)
        assert started.status_code == 201, started.text
        session = started.json()
        session_id = session['id']
        assert session['status'] == 'in_progress'
        assert session['usage']['plan_code'] == 'free' and session['usage']['remaining'] == 1
        assert len(session['questions']) == 4
        for question in session['questions']:
            assert set(question) >= {'index', 'prompt', 'kind', 'guidance', 'time_limit_seconds'}
            assert 'expected_keywords' not in question
        assert 'deterministic' in session['notice'].lower()

        detail = client.get(f'/api/v1/ai-interviews/{session_id}', headers=headers)
        assert detail.status_code == 200 and detail.json()['report'] is None
        assert all('expected_keywords' not in q for q in detail.json()['questions'])

        assert client.post(f'/api/v1/ai-interviews/{session_id}/answers', headers=headers,
                           json={'question_index': 20, 'answer': 'Valid answer'}).status_code == 404
        assert client.post(f'/api/v1/ai-interviews/{session_id}/answers', headers=headers,
                           json={'question_index': 0, 'answer': '   '}).status_code == 422

        early = client.post(f'/api/v1/ai-interviews/{session_id}/complete', headers=headers)
        assert early.status_code == 400
        assert early.json()['detail']['missing_question_numbers'] == [1, 2, 3, 4]
        assert client.get(f'/api/v1/ai-interviews/{session_id}/report',
                          headers=headers).status_code == 409

        stored_questions = _stored_interview_questions(session_id)
        assert len(stored_questions) == 4
        # Replace an early partial answer to verify saving is idempotent per question.
        replaced = client.post(f'/api/v1/ai-interviews/{session_id}/answers', headers=headers, json={
            'question_index': 0, 'answer': 'Short first try.', 'input_mode': 'text'})
        assert replaced.status_code == 200 and replaced.json()['answered_count'] == 1

        words_re = __import__('re')
        for index in range(4):
            answer_text = _strong_answer(stored_questions[index])
            word_count = len(words_re.findall(r"[a-zA-Z0-9+#']+", answer_text))
            duration = round(word_count / 130.0 * 60.0, 2)
            saved = client.post(f'/api/v1/ai-interviews/{session_id}/answers', headers=headers, json={
                'question_index': index, 'answer': answer_text,
                'input_mode': 'voice', 'duration_seconds': duration})
            assert saved.status_code == 200, saved.text
        final_detail = client.get(f'/api/v1/ai-interviews/{session_id}', headers=headers).json()
        assert final_detail['answered_count'] == 4
        assert len(final_detail['answers']) == 4
        assert [a['question_index'] for a in final_detail['answers']] == [0, 1, 2, 3]
        assert all(a['input_mode'] == 'voice' for a in final_detail['answers'])

        completed = client.post(f'/api/v1/ai-interviews/{session_id}/complete', headers=headers)
        assert completed.status_code == 200, completed.text
        report = completed.json()
        assert report['session_id'] == session_id and report['status'] == 'completed'
        assert report['overall_score'] >= 90 and report['readiness_level'] == 'strong'
        assert report['source'] == 'deterministic_rubric'
        assert report['evaluation_type'] == 'deterministic_rubric'
        assert 'disclaimer' in report and report['generated_at']
        assert [d['name'] for d in report['dimensions']] == ['relevance', 'depth', 'structure', 'clarity']
        assert len(report['question_feedback']) == 4
        for feedback, question in zip(report['question_feedback'], stored_questions):
            assert set(feedback['matched_keywords']) == set(question['expected_keywords'])
            assert feedback['missing_keywords'] == []
            assert feedback['feedback'] and feedback['sample_answer']
        assert report['strengths'] and report['improvement_areas'] and report['next_steps']
        delivery = report['delivery']
        assert delivery['voice_answers'] == 4 and delivery['text_answers'] == 0
        assert delivery['audio_stored'] is False
        assert delivery['total_speaking_seconds'] > 0
        assert 80 <= delivery['average_words_per_minute'] <= 180
        assert isinstance(report['recommended_resources'], list)
        assert all(r['access_level'] == 'free' for r in report['recommended_resources'])

        fetched = client.get(f'/api/v1/ai-interviews/{session_id}/report', headers=headers)
        assert fetched.status_code == 200 and fetched.json()['overall_score'] == report['overall_score']
        assert client.post(f'/api/v1/ai-interviews/{session_id}/complete',
                           headers=headers).status_code == 409
        assert client.post(f'/api/v1/ai-interviews/{session_id}/answers', headers=headers,
                           json={'question_index': 0, 'answer': 'After completion'}).status_code == 409

        sessions = client.get('/api/v1/ai-interviews', headers=headers).json()
        listed = next(row for row in sessions if row['id'] == session_id)
        assert listed['status'] == 'completed' and listed['score'] == report['overall_score']
        assert listed['readiness_level'] == 'strong' and listed['answered_count'] == 4
        detail_after = client.get(f'/api/v1/ai-interviews/{session_id}', headers=headers).json()
        assert detail_after['report']['overall_score'] == report['overall_score']
        assert all('expected_keywords' not in q for q in detail_after['questions'])

        # Weaker responses on a second session produce a clearly lower deterministic score.
        weak_payload = {
            'role_title': 'Backend Developer Intern', 'interview_type': 'HR',
            'difficulty': 'beginner', 'mode': 'text', 'question_count': 3}
        weak_start = client.post('/api/v1/ai-interviews', headers=headers, json=weak_payload)
        assert weak_start.status_code == 201, weak_start.text
        weak_id = weak_start.json()['id']
        assert weak_start.json()['usage']['remaining'] == 0
        for index in range(3):
            saved = client.post(f'/api/v1/ai-interviews/{weak_id}/answers', headers=headers, json={
                'question_index': index, 'answer': 'I think I can do it.', 'input_mode': 'text'})
            assert saved.status_code == 200, saved.text
        weak_report = client.post(f'/api/v1/ai-interviews/{weak_id}/complete', headers=headers).json()
        assert weak_report['overall_score'] < report['overall_score'] - 25
        assert weak_report['readiness_level'] in ('developing', 'needs_practice')
        assert any(row['missing_keywords'] for row in weak_report['question_feedback'])
        assert weak_report['delivery']['voice_answers'] == 0
        assert weak_report['delivery']['text_answers'] == 3
        assert weak_report['delivery']['total_speaking_seconds'] == 0.0
        assert weak_report['delivery']['average_words_per_minute'] is None

        # Same inputs generate identical question sets; difficulty changes the set.
        generated = generate_interview_questions('Backend Developer', 'Technical', 'advanced', 4,
                                                 ['Python', 'SQL'])
        again = generate_interview_questions('Backend Developer', 'Technical', 'advanced', 4,
                                             ['Python', 'SQL'])
        assert generated == again
        beginner = generate_interview_questions('Backend Developer', 'Technical', 'beginner', 4,
                                                ['Python', 'SQL'])
        assert generated != beginner
        assert any('trade-offs' in q['prompt'] for q in generated)

        exhausted = client.post('/api/v1/ai-interviews', headers=headers, json=first_payload)
        assert exhausted.status_code == 402
        assert exhausted.json()['detail']['code'] == 'PLAN_LIMIT_REACHED'


def test_ai_interview_quota_sharing_and_ownership():
    with TestClient(app) as client:
        _student, headers = _register_student(client, skills=['Python'])
        _other_user, other_headers = _register_student(client, skills=['Python'])

        # Failed validation/not-found never consumes quota.
        missing_listing = client.post('/api/v1/ai-interviews', headers=headers, json={
            'role_title': 'Backend Developer Intern', 'interview_type': 'HR',
            'mode': 'text', 'question_count': 3, 'internship_id': 'missing-listing'})
        assert missing_listing.status_code == 404
        too_short = client.post('/api/v1/ai-interviews', headers=headers, json={
            'role_title': 'Backend Developer Intern', 'interview_type': 'HR',
            'mode': 'text', 'question_count': 2})
        assert too_short.status_code == 422
        assert client.get('/api/v1/ai-interviews', headers=headers).json() == []

        legacy = client.post('/api/v1/interviews/start', headers=headers, json={
            'role_title': 'Backend Developer Intern', 'interview_type': 'Technical'})
        assert legacy.status_code == 200, legacy.text
        assert legacy.json()['usage']['remaining'] == 1

        started = client.post('/api/v1/ai-interviews', headers=headers, json={
            'role_title': 'Backend Developer Intern', 'interview_type': 'HR',
            'difficulty': 'intermediate', 'mode': 'text', 'question_count': 3})
        assert started.status_code == 201, started.text
        assert started.json()['usage']['remaining'] == 0
        session_id = started.json()['id']

        # Failed AI start after reaching the shared limit is rejected; the legacy endpoint too.
        blocked = client.post('/api/v1/ai-interviews', headers=headers, json={
            'role_title': 'Backend Developer Intern', 'interview_type': 'HR',
            'mode': 'text', 'question_count': 3})
        assert blocked.status_code == 402
        assert blocked.json()['detail']['code'] == 'PLAN_LIMIT_REACHED'
        legacy_blocked = client.post('/api/v1/interviews/start', headers=headers, json={
            'role_title': 'Backend Developer Intern', 'interview_type': 'HR'})
        assert legacy_blocked.status_code == 402

        # Another student cannot read or modify the session.
        assert client.get('/api/v1/ai-interviews', headers=other_headers).json() == []
        assert client.get(f'/api/v1/ai-interviews/{session_id}',
                          headers=other_headers).status_code == 404
        assert client.post(f'/api/v1/ai-interviews/{session_id}/answers', headers=other_headers,
                           json={'question_index': 0, 'answer': 'Trying to write'}).status_code == 404
        assert client.post(f'/api/v1/ai-interviews/{session_id}/complete',
                           headers=other_headers).status_code == 404
        assert client.get(f'/api/v1/ai-interviews/{session_id}/report',
                          headers=other_headers).status_code == 404
        own = client.post(f'/api/v1/ai-interviews/{session_id}/answers', headers=headers,
                          json={'question_index': 0, 'answer': 'My own answer', 'input_mode': 'text'})
        assert own.status_code == 200 and own.json()['answered_count'] == 1
