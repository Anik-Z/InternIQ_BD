"""Phase 9 AI career development tests. Run: DATABASE_URL=sqlite:///./test.db pytest -q"""
import uuid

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
        'full_name': f'P9 Student {tag}', 'email': f'student-{tag}@example.com',
        'password': 'SecurePass123!', 'department': 'CSE'})
    assert r.status_code == 200, r.text
    body = r.json()
    headers = {'Authorization': f"Bearer {body['access_token']}"}
    if skills is not None:
        patched = client.patch('/api/v1/students/me', headers=headers, json={'skills': skills})
        assert patched.status_code == 200, patched.text
    return body, headers


def _make_open_listing(client, admin_headers, skills, title=None):
    tag = _tag()
    company = client.post('/api/v1/admin/companies', headers=admin_headers, json={
        'name': f'P9 Company {tag}', 'industry': 'Technology',
        'website': 'https://example.com', 'description': 'Phase 9 test company.'})
    assert company.status_code == 200, company.text
    listing = client.post('/api/v1/admin/internships', headers=admin_headers, json={
        'company_id': company.json()['id'], 'title': title or f'P9 Intern {tag}',
        'category': 'Technology', 'description': 'A role used by Phase 9 tests.', 'skills': skills})
    assert listing.status_code == 200, listing.text
    verified = client.patch(f"/api/v1/admin/internships/{listing.json()['id']}/verification",
                            headers=admin_headers, json={'verification_status': 'verified'})
    assert verified.status_code == 200, verified.text
    return verified.json()


def test_career_roadmap_and_skill_gap_are_deterministic():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        listing = _make_open_listing(client, admin, ['React', 'Python', 'Git', 'SQL'])
        _user, headers = _register_student(client, skills=['React', 'Git', 'SQL'])

        created = client.post('/api/v1/career/roadmaps', headers=headers, json={
            'target_role': 'Software Engineer Intern', 'internship_id': listing['id'],
            'horizon_weeks': 8})
        assert created.status_code == 201, created.text
        roadmap = created.json()
        assert roadmap['source'] == 'deterministic_fallback'
        assert roadmap['readiness_percent'] == 75
        assert roadmap['missing_skills'] == ['Python']
        assert set(roadmap['matched_skills']) == {'React', 'Git', 'SQL'}
        assert len(roadmap['milestones']) == 4
        assert all(m['completed'] is False for m in roadmap['milestones'])
        assert roadmap['milestones'][0]['focus_skills']
        assert roadmap['milestones'][-1]['end_week'] == 8
        assert roadmap['recommended_resource_ids']
        assert roadmap['resources'], 'recommended resources should resolve to accessible records'
        assert all(r['access_level'] == 'free' for r in roadmap['resources'])
        assert 'No external LLM was used' in roadmap['notice']
        assert roadmap['usage']['remaining'] == 1
        assert 'deterministic' in roadmap['summary'].lower() or '75%' in roadmap['summary']

        detail = client.get(f"/api/v1/career/roadmaps/{roadmap['id']}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()['id'] == roadmap['id']
        listed = client.get('/api/v1/career/roadmaps', headers=headers)
        assert listed.status_code == 200 and len(listed.json()) == 1

        gap = client.post('/api/v1/career/skill-gap', headers=headers, json={
            'target_role': 'Software Engineer Intern', 'internship_id': listing['id']})
        assert gap.status_code == 200, gap.text
        gap_body = gap.json()
        assert gap_body['missing_skills'] == ['Python']
        assert gap_body['skills_ready_percent'] == 75
        assert gap_body['candidate_skill_source'] == 'profile'
        assert gap_body['priorities'][0]['skill'] == 'Python'
        assert gap_body['priorities'][0]['priority'] == 'high'
        assert gap_body['recommendations']
        assert all(r['access_level'] == 'free' for r in gap_body['recommendations'])
        assert 'not a hiring probability' in gap_body['disclaimer']


def test_study_plan_tasks_progress_and_shared_plan_quota():
    with TestClient(app) as client:
        _user, headers = _register_student(client, skills=['SQL'])
        created = client.post('/api/v1/career/study-plans', headers=headers, json={
            'target_role': 'Data Analyst', 'duration_days': 7, 'daily_minutes': 45,
            'focus_skills': ['SQL', 'MS Excel']})
        assert created.status_code == 201, created.text
        plan = created.json()
        assert plan['source'] == 'deterministic_fallback'
        assert len(plan['tasks']) == 7
        assert plan['tasks_done'] == 0
        assert plan['completion_percent'] == 0
        assert plan['tasks'][-1]['task_type'] == 'review'
        assert plan['coaching_tip']
        assert plan['usage']['remaining'] == 1

        first_task = client.patch(f"/api/v1/career/study-plans/{plan['id']}/tasks/1",
                                  headers=headers, json={'done': True})
        assert first_task.status_code == 200, first_task.text
        assert first_task.json()['tasks_done'] == 1
        assert first_task.json()['tasks'][0]['done'] is True
        assert first_task.json()['tasks'][0]['completed_at']
        assert first_task.json()['status'] == 'active'

        progress = client.get('/api/v1/career/progress', headers=headers).json()
        sql_skill = next(item for item in progress['skills'] if item['skill'].lower() == 'sql')
        assert sql_skill['mastery'] == 25
        assert sql_skill['status'] == 'learning'
        assert 'study task' in sql_skill['evidence'].lower()

        # The shared ai_plan quota: one study plan used, one roadmap allowed, third call blocked.
        roadmap = client.post('/api/v1/career/roadmaps', headers=headers, json={
            'target_role': 'Data Analyst', 'horizon_weeks': 4})
        assert roadmap.status_code == 201, roadmap.text
        blocked = client.post('/api/v1/career/study-plans', headers=headers, json={
            'target_role': 'Data Analyst', 'duration_days': 5})
        assert blocked.status_code == 402, blocked.text
        assert blocked.json()['detail']['code'] == 'PLAN_LIMIT_REACHED'

        for day in range(2, 8):
            done = client.patch(f"/api/v1/career/study-plans/{plan['id']}/tasks/{day}",
                                headers=headers, json={'done': True})
            assert done.status_code == 200, done.text
        assert done.json()['tasks_done'] == 7
        assert done.json()['completion_percent'] == 100
        assert done.json()['status'] == 'completed'
        reopened = client.patch(f"/api/v1/career/study-plans/{plan['id']}/tasks/1",
                                headers=headers, json={'done': False})
        assert reopened.status_code == 200 and reopened.json()['status'] == 'active'
        missing_task = client.patch(f"/api/v1/career/study-plans/{plan['id']}/tasks/99",
                                    headers=headers, json={'done': True})
        assert missing_task.status_code == 404


def test_skill_assessment_hides_rubric_then_scores_and_updates_progress():
    with TestClient(app) as client:
        _user, headers = _register_student(client, skills=[])
        started = client.post('/api/v1/career/assessments', headers=headers, json={
            'target_role': 'Software Engineer Intern', 'skill': 'Python',
            'difficulty': 'intermediate', 'question_count': 4})
        assert started.status_code == 201, started.text
        assessment = started.json()
        assert assessment['status'] == 'in_progress'
        assert len(assessment['questions']) == 4
        assert assessment['max_score'] == 40
        assert all(set(q) == {'id', 'prompt', 'question_type', 'points'} for q in assessment['questions'])
        assert 'expected_keywords' not in started.text
        assert 'model_answer' not in started.text
        assert 'feedback' not in assessment

        in_progress = client.get(f"/api/v1/career/assessments/{assessment['id']}", headers=headers)
        assert in_progress.status_code == 200
        assert 'feedback' not in in_progress.json()

        answers = [
            'A list is mutable while a tuple is immutable; the syntax uses brackets versus parentheses.',
            'Use try and except with a specific error type because a bare except hides bugs.',
            'A dict comprehension builds key and value pairs in one loop expression.',
            'Equality with == compares value while is checks object identity.',
        ]
        submitted = client.post(f"/api/v1/career/assessments/{assessment['id']}/submit",
                                headers=headers, json={'answers': answers})
        assert submitted.status_code == 200, submitted.text
        result = submitted.json()
        assert result['status'] == 'completed'
        assert result['score'] >= 80
        assert result['level'] == 'advanced'
        assert result['status_recommendation'] == 'proficient'
        assert result['evaluation_type'] == 'deterministic_rubric'
        assert len(result['question_feedback']) == 4
        assert all(row['score'] > 0 for row in result['question_feedback'])
        assert result['recommended_resources']
        assert 'deterministic rubric' in result['scoring_note'].lower()

        duplicate = client.post(f"/api/v1/career/assessments/{assessment['id']}/submit",
                                headers=headers, json={'answers': answers})
        assert duplicate.status_code == 409

        listed = client.get('/api/v1/career/assessments', headers=headers)
        assert listed.status_code == 200
        assert listed.json()[0]['status'] == 'completed'
        assert listed.json()[0]['score'] == result['score']

        progress = client.get('/api/v1/career/progress', headers=headers).json()
        assert progress['summary']['assessments_completed'] == 1
        assert progress['summary']['assessment_average_score'] == result['score']
        assert progress['latest_assessment']['id'] == assessment['id']
        python_skill = next(item for item in progress['skills'] if item['skill'] == 'Python')
        assert python_skill['mastery'] == result['score']
        assert python_skill['status'] == 'proficient'
        assert 'Skill assessment' in python_skill['evidence']


def test_learning_resources_require_approval_and_plan_access():
    with TestClient(app) as client:
        admin = _admin_headers(client)
        user, headers = _register_student(client)

        bad = client.post('/api/v1/admin/resources', headers=admin, json={
            'title': 'Bad URL resource', 'source_url': 'http://insecure.example/lesson'})
        assert bad.status_code == 400

        created = client.post('/api/v1/admin/resources', headers=admin, json={
            'title': f'P9 Free Resource {_tag()}', 'category': 'Technology', 'skill_level': 'Beginner',
            'access_level': 'free', 'source_url': 'https://example.com/lesson',
            'description': 'A free test lesson for Python practice.', 'skills': ['Python'],
            'target_roles': ['Data Analyst']})
        assert created.status_code == 201, created.text
        resource = created.json()
        assert resource['is_approved'] is False
        assert resource['target_roles'] == ['Data Analyst']

        hidden_list = client.get('/api/v1/career/resources?skill=Python', headers=headers).json()
        assert all(item['id'] != resource['id'] for item in hidden_list)
        hidden_detail = client.get(f"/api/v1/career/resources/{resource['id']}", headers=headers)
        assert hidden_detail.status_code == 404

        approved = client.patch(f"/api/v1/admin/resources/{resource['id']}/approval", headers=admin,
                                json={'is_approved': True, 'reason': 'Reviewed for Phase 9 test.'})
        assert approved.status_code == 200, approved.text
        assert approved.json()['is_approved'] is True
        assert approved.json()['reviewed_by_user_id']

        visible = client.get('/api/v1/career/resources?skill=Python', headers=headers).json()
        assert any(item['id'] == resource['id'] for item in visible)
        analyst_resources = client.get('/api/v1/career/resources?role=Data%20Analyst', headers=headers).json()
        assert any(item['id'] == resource['id'] for item in analyst_resources)
        engineer_resources = client.get('/api/v1/career/resources?role=Software%20Engineer', headers=headers).json()
        assert all(item['id'] != resource['id'] for item in engineer_resources)
        detail = client.get(f"/api/v1/career/resources/{resource['id']}", headers=headers)
        assert detail.status_code == 200 and detail.json()['title'] == resource['title']

        premium = client.post('/api/v1/admin/resources', headers=admin, json={
            'title': f'P9 Plus Resource {_tag()}', 'access_level': 'plus',
            'source_url': 'https://example.com/plus', 'skills': ['Python']})
        assert premium.status_code == 201
        premium_id = premium.json()['id']
        client.patch(f'/api/v1/admin/resources/{premium_id}/approval', headers=admin,
                     json={'is_approved': True})
        free_detail = client.get(f'/api/v1/career/resources/{premium_id}', headers=headers)
        assert free_detail.status_code == 403
        assert free_detail.json()['detail']['code'] == 'PREMIUM_RESOURCE'
        free_list = client.get('/api/v1/career/resources?skill=Python', headers=headers).json()
        assert all(item['id'] != premium_id for item in free_list)

        upgrade = client.patch(f"/api/v1/admin/users/{user['user']['id']}/subscription",
                               headers=admin, json={'plan_code': 'plus'})
        assert upgrade.status_code == 200, upgrade.text
        plus_list = client.get('/api/v1/career/resources?skill=Python', headers=headers).json()
        assert any(item['id'] == premium_id for item in plus_list)
        plus_detail = client.get(f'/api/v1/career/resources/{premium_id}', headers=headers)
        assert plus_detail.status_code == 200

        updated = client.patch(f"/api/v1/admin/resources/{resource['id']}", headers=admin,
                               json={'title': f'P9 Updated Resource {_tag()}',
                                     'target_roles': ['Software Engineer']})
        assert updated.status_code == 200 and updated.json()['title'].startswith('P9 Updated Resource')
        assert updated.json()['target_roles'] == ['Software Engineer']
        invalid_update = client.patch(f"/api/v1/admin/resources/{resource['id']}", headers=admin,
                                      json={'source_url': 'ftp://example.com/nope'})
        assert invalid_update.status_code == 400

        forbidden = client.get('/api/v1/admin/resources', headers=headers)
        assert forbidden.status_code == 403
        audit = client.get('/api/v1/admin/audit-logs?limit=100', headers=admin).json()
        assert any(log['action'] == 'resource.approval_changed' and log['entity_id'] == resource['id']
                   for log in audit)


def test_roadmap_milestones_progress_and_role_filter():
    with TestClient(app) as client:
        _user, headers = _register_student(client, skills=['React'])
        created = client.post('/api/v1/career/roadmaps', headers=headers, json={
            'target_role': 'Frontend Developer', 'horizon_weeks': 8,
            'required_skills': ['React', 'CSS', 'JavaScript', 'Git']})
        assert created.status_code == 201, created.text
        roadmap = created.json()
        assert roadmap['readiness_percent'] == 25
        assert set(roadmap['missing_skills']) == {'CSS', 'JavaScript', 'Git'}

        milestone = client.patch(f"/api/v1/career/roadmaps/{roadmap['id']}/milestones/1",
                                 headers=headers, json={'done': True})
        assert milestone.status_code == 200, milestone.text
        assert milestone.json()['milestones_completed'] == 1
        assert milestone.json()['status'] == 'active'

        progress = client.get('/api/v1/career/progress?target_role=Frontend%20Developer',
                              headers=headers).json()
        assert progress['summary']['roadmap_readiness_percent'] == 25
        skill_names = {item['skill'] for item in progress['skills']}
        assert {'CSS', 'JavaScript'}.issubset(skill_names)
        assert all(item['mastery'] == 25 for item in progress['skills'])

        for phase in range(2, len(roadmap['milestones']) + 1):
            done = client.patch(f"/api/v1/career/roadmaps/{roadmap['id']}/milestones/{phase}",
                                headers=headers, json={'done': True})
            assert done.status_code == 200, done.text
        assert done.json()['status'] == 'completed'
        assert done.json()['completion_percent'] == 100

        summary = client.get('/api/v1/career/progress', headers=headers).json()
        assert summary['summary']['roadmaps_completed'] == 1
        assert summary['summary']['milestones_completed'] == summary['summary']['milestones_total']
        assert 'not a prediction of hiring outcomes' in summary['disclaimer']

        other_role = client.get('/api/v1/career/progress?target_role=Accountant',
                                headers=headers).json()
        assert other_role['summary']['roadmaps_total'] == 0
        assert other_role['summary']['skills_tracked'] == 0
        assert other_role['summary']['roadmap_readiness_percent'] is None

        bad_phase = client.patch(f"/api/v1/career/roadmaps/{roadmap['id']}/milestones/99",
                                 headers=headers, json={'done': True})
        assert bad_phase.status_code == 404


def test_career_ownership_isolation_and_validation_does_not_consume_quota():
    with TestClient(app) as client:
        _user_one, headers_one = _register_student(client, skills=['Python'])
        _user_two, headers_two = _register_student(client, skills=['Python'])

        missing_listing = client.post('/api/v1/career/roadmaps', headers=headers_two, json={
            'target_role': 'Backend Developer', 'internship_id': 'does-not-exist'})
        assert missing_listing.status_code == 404

        roadmap = client.post('/api/v1/career/roadmaps', headers=headers_one, json={
            'target_role': 'Backend Developer', 'horizon_weeks': 4}).json()
        assert roadmap['usage']['remaining'] == 1, 'failed request must not consume quota'

        plan = client.post('/api/v1/career/study-plans', headers=headers_one, json={
            'target_role': 'Backend Developer', 'roadmap_id': roadmap['id'], 'duration_days': 3}).json()
        assessment = client.post('/api/v1/career/assessments', headers=headers_one, json={
            'target_role': 'Backend Developer', 'skill': 'Python', 'question_count': 3}).json()

        for url in (f"/api/v1/career/roadmaps/{roadmap['id']}",
                    f"/api/v1/career/study-plans/{plan['id']}",
                    f"/api/v1/career/assessments/{assessment['id']}"):
            assert client.get(url, headers=headers_two).status_code == 404
        assert client.patch(f"/api/v1/career/roadmaps/{roadmap['id']}",
                            headers=headers_two, json={'status': 'paused'}).status_code == 404
        assert client.patch(f"/api/v1/career/study-plans/{plan['id']}",
                            headers=headers_two, json={'status': 'paused'}).status_code == 404
        assert client.post(f"/api/v1/career/assessments/{assessment['id']}/submit",
                           headers=headers_two, json={'answers': ['one', 'two', 'three']}).status_code == 404
        assert client.post('/api/v1/career/study-plans', headers=headers_two, json={
            'target_role': 'Backend Developer', 'roadmap_id': roadmap['id']}).status_code == 404
        assert client.post('/api/v1/career/study-plans', headers=headers_one, json={
            'target_role': 'Backend Developer', 'roadmap_id': roadmap['id']}).status_code == 402

        wrong_answers = client.post(f"/api/v1/career/assessments/{assessment['id']}/submit",
                                    headers=headers_one, json={'answers': ['only one']})
        assert wrong_answers.status_code == 400

        recs = client.get('/api/v1/career/recommendations?target_role=Frontend%20Developer&limit=5',
                          headers=headers_one)
        assert recs.status_code == 200, recs.text
        recs_body = recs.json()
        assert {'HTML', 'CSS', 'JavaScript', 'REST API'}.issubset(set(recs_body['missing_skills']))
        assert recs_body['focus_skills'] == recs_body['missing_skills']
        assert 1 <= len(recs_body['recommendations']) <= 5
        assert all(r['access_level'] == 'free' for r in recs_body['recommendations'])

        assert client.get('/api/v1/admin/resources', headers=headers_one).status_code == 403
