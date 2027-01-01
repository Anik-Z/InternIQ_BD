"""Phase 13 coding practice lab tests: catalog, hints, runner, persistence, quotas."""
import json
import uuid

from fastapi.testclient import TestClient

from app import main as main_module
from app.coding_lab_service import catalog, get_problem
from app.entitlements import PLANS
from app.main import app
from app.rate_limit import RateLimiter


def _tag():
    return uuid.uuid4().hex[:8]


def _register(client, label="Lab"):
    tag = _tag()
    response = client.post('/api/v1/auth/register', json={
        'full_name': f'{label} Student {tag}',
        'email': f'coding-lab-{tag}@example.com',
        'password': 'SecurePass123!',
        'department': 'CSE',
    })
    assert response.status_code == 200, response.text
    body = response.json()
    return body, {'Authorization': f"Bearer {body['access_token']}"}


PAIR_SUM_SOLUTION = (
    "def pairSum(nums, target):\n"
    "    seen = {}\n"
    "    for index, value in enumerate(nums):\n"
    "        if target - value in seen:\n"
    "            return [seen[target - value], index]\n"
    "        seen[value] = index\n"
    "    return []\n"
)

PAIR_SUM_WRONG = "def pairSum(nums, target):\n    return []\n"


def test_catalog_enrichment_complete_for_all_problems():
    rows = catalog()
    assert len(rows) == 180
    ids = {row['id'] for row in rows}
    assert len(ids) == 180
    assert sum(1 for row in rows if row['difficulty'] == 'Easy') == 52
    assert sum(1 for row in rows if row['difficulty'] == 'Medium') == 88
    assert sum(1 for row in rows if row['difficulty'] == 'Hard') == 40
    assert sum(len(row['tests']) for row in rows) == 506
    for row in rows:
        assert row['function_name'] and row['parameters']
        signature = row['signature']
        assert signature['params'] and len(signature['params']) == len(row['parameters'].split(','))
        assert signature['returns']
        assert len(row['hints']) >= 3 and all(len(hint) > 10 for hint in row['hints'])
        assert row['examples'] and len(row['examples']) <= 2
        assert row['tests'] and len(row['tests']) >= len(row['examples'])
        details = row['details']
        assert details['approach'] and details['time_complexity'] and details['space_complexity']
        assert details['tags'] and details['constraints'] and details['edge_cases']
        # Public examples are always a prefix of the verification suite.
        for example, test_case in zip(row['examples'], row['tests']):
            assert example == test_case


def test_coding_lab_requires_authentication():
    with TestClient(app) as client:
        assert client.get('/api/v1/coding-lab/problems').status_code == 401
        assert client.get('/api/v1/coding-lab/problems/pair-sum-indices').status_code == 401
        assert client.get('/api/v1/coding-lab/progress').status_code == 401
        assert client.get('/api/v1/coding-lab/submissions').status_code == 401
        response = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', json={
            'language': 'python', 'code': PAIR_SUM_SOLUTION})
        assert response.status_code == 401


def test_catalog_pagination_filters_and_hidden_tests():
    with TestClient(app) as client:
        _body, headers = _register(client)
        first = client.get('/api/v1/coding-lab/problems?page=1&page_size=10', headers=headers)
        assert first.status_code == 200, first.text
        payload = first.json()
        assert payload['meta']['total'] == 180
        assert payload['meta']['total_problems'] == 180
        assert payload['meta']['pages'] == 18
        assert len(payload['items']) == 10
        assert payload['meta']['topics'] == [
            'Arrays', 'Strings', 'Hash maps', 'Stacks', 'Linked lists',
            'Trees', 'Binary search', 'Graphs', 'Greedy', 'Dynamic programming',
        ]
        second = client.get('/api/v1/coding-lab/problems?page=2&page_size=10', headers=headers).json()
        assert {row['id'] for row in payload['items']}.isdisjoint(
            {row['id'] for row in second['items']})
        # Page size is capped and invalid filters are rejected.
        assert client.get('/api/v1/coding-lab/problems?page_size=500', headers=headers).status_code == 422
        assert client.get('/api/v1/coding-lab/problems?status=unknown', headers=headers).status_code == 400
        assert client.get('/api/v1/coding-lab/problems?difficulty=Impossible', headers=headers).status_code == 400
        filtered = client.get(
            '/api/v1/coding-lab/problems?topic=Arrays&difficulty=Easy&search=pair', headers=headers).json()
        assert filtered['meta']['total'] == 1
        assert filtered['items'][0]['id'] == 'pair-sum-indices'
        empty = client.get('/api/v1/coding-lab/problems?search=zzzz-no-match', headers=headers).json()
        assert empty['meta']['total'] == 0 and empty['items'] == []

        detail = client.get('/api/v1/coding-lab/problems/pair-sum-indices', headers=headers)
        assert detail.status_code == 200, detail.text
        body = detail.json()
        assert body['title'] == 'Pair Sum Indices'
        assert len(body['examples']) == 2
        assert body['signature'] == {
            'params': [
                {'name': 'nums', 'type': 'int[]'},
                {'name': 'target', 'type': 'int'},
            ],
            'returns': 'int[]',
        }
        assert body['hints_total'] == 3
        assert body['details']['approach']
        assert body['details']['time_complexity'] == 'O(n)'
        assert 'tests' not in body
        # The third test ('[1, 5], 10') stays server-side.
        serialized = json.dumps(body)
        assert 'tests' not in serialized
        assert '[1,5]' not in serialized.replace(' ', '')
        assert client.get('/api/v1/coding-lab/problems/not-a-real-problem', headers=headers).status_code == 404


def test_progressive_hints():
    with TestClient(app) as client:
        _body, headers = _register(client)
        hints = []
        for index in range(3):
            response = client.get(
                f'/api/v1/coding-lab/problems/pair-sum-indices/hints/{index}', headers=headers)
            assert response.status_code == 200, response.text
            data = response.json()
            assert data['index'] == index and data['total'] == 3 and data['hint']
            hints.append(data['hint'])
        assert len(set(hints)) == 3
        assert client.get(
            '/api/v1/coding-lab/problems/pair-sum-indices/hints/3', headers=headers).status_code == 404
        assert client.get(
            '/api/v1/coding-lab/problems/pair-sum-indices/hints/-1', headers=headers).status_code == 400
        assert client.get(
            '/api/v1/coding-lab/problems/missing/hints/0', headers=headers).status_code == 404


def test_python_run_execution_and_disabled_fallback(monkeypatch):
    with TestClient(app) as client:
        _body, headers = _register(client)
        monkeypatch.setenv('CODE_RUNNER_ENABLED', 'true')
        response = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=headers, json={
            'language': 'python', 'code': PAIR_SUM_SOLUTION})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data['enabled'] is True and data['evaluated'] is True
        assert data['status'] == 'accepted'
        assert data['passed'] == 2 and data['total'] == 2
        assert len(data['outcomes']) == 2
        assert all(row['passed'] for row in data['outcomes'])
        assert data['outcomes'][0]['actual'] == [0, 1]

        wrong = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=headers, json={
            'language': 'python', 'code': PAIR_SUM_WRONG})
        assert wrong.status_code == 200, wrong.text
        assert wrong.json()['status'] == 'wrong_answer'
        assert wrong.json()['passed'] == 0
        assert wrong.json()['outcomes'][0]['actual'] == []

        invalid = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=headers, json={
            'language': 'python', 'code': 'import os\nprint(os.getcwd())\n'})
        assert invalid.status_code == 200, invalid.text
        assert invalid.json()['status'] == 'invalid_submission'
        assert invalid.json()['outcomes'] == []
        assert 'import' in invalid.json()['detail'].lower()

        javascript = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=headers, json={
            'language': 'javascript', 'code': 'function pairSum() { return []; }'})
        assert javascript.status_code == 400

        # Disabled runner falls back cleanly instead of failing.
        monkeypatch.setenv('CODE_RUNNER_ENABLED', 'false')
        disabled_run = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=headers, json={
            'language': 'python', 'code': PAIR_SUM_SOLUTION})
        assert disabled_run.status_code == 200, disabled_run.text
        assert disabled_run.json()['enabled'] is False
        assert disabled_run.json()['status'] == 'runner_disabled'
        assert disabled_run.json()['outcomes'] == []

        disabled_submit = client.post(
            '/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=headers, json={
                'language': 'python', 'code': PAIR_SUM_SOLUTION})
        assert disabled_submit.status_code == 200, disabled_submit.text
        disabled_body = disabled_submit.json()
        assert disabled_body['evaluated'] is False
        assert disabled_body['status'] == 'runner_disabled'
        assert disabled_body['submission'] is None
        # No submission or quota usage is recorded while the runner is disabled.
        submissions = client.get('/api/v1/coding-lab/submissions', headers=headers).json()
        assert submissions['total'] == 0
        progress = client.get('/api/v1/coding-lab/progress', headers=headers).json()
        assert progress['monthly_submissions']['used'] == 0


def test_java_and_cpp_language_contracts_and_persistence(monkeypatch):
    fake_available = {
        'enabled': True, 'ok': True,
        'results': [{'passed': True, 'error': None, 'actual': [0, 1]},
                    {'passed': True, 'error': None, 'actual': [1, 2]},
                    {'passed': True, 'error': None, 'actual': []}],
        'passed': 3, 'total': 3, 'error': None, 'detail': '',
        'timed_out': False, 'runner': 'java', 'runtime_ms': 12,
    }
    java_code = (
        'class Solution {\n'
        '    public int[] pairSum(int[] nums, int target) { return new int[]{}; }\n'
        '}'
    )
    cpp_code = (
        'class Solution {\n'
        'public:\n'
        '    vector<int> pairSum(vector<int> nums, int target) { return {}; }\n'
        '};'
    )
    with TestClient(app) as client:
        _body, headers = _register(client, label='Compiled')
        monkeypatch.setenv('CODE_RUNNER_ENABLED', 'true')

        # Unknown languages are rejected by schema validation; JavaScript stays browser-local.
        invalid_language = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=headers, json={
            'language': 'ruby', 'code': 'def pairSum(nums, target); []; end'})
        assert invalid_language.status_code == 422
        javascript = client.post('/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=headers, json={
            'language': 'javascript', 'code': 'function pairSum() { return []; }'})
        assert javascript.status_code == 400

        # Temporary availability failures are explicit 503s and persist nothing.
        unavailable = {
            'enabled': True, 'ok': False, 'results': [], 'passed': 0, 'total': 3,
            'error': 'runner_unavailable', 'detail': 'Compiler is not installed on this server',
            'timed_out': False, 'runner': 'cpp', 'runtime_ms': 0,
        }
        monkeypatch.setattr(main_module, 'run_cpp_tests', lambda *args, **kwargs: dict(unavailable))
        cpp_unavailable = client.post('/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=headers, json={
            'language': 'cpp', 'code': cpp_code})
        assert cpp_unavailable.status_code == 503, cpp_unavailable.text
        assert cpp_unavailable.json()['detail']['code'] == 'CODE_RUNNER_UNAVAILABLE'
        assert client.get('/api/v1/coding-lab/submissions', headers=headers).json()['total'] == 0

        # Java execution path dispatches to the Java runner with the typed signature.
        captured = {}

        def fake_java(code, function_name, signature, tests, *, include_actual=False):
            captured.update({
                'code': code, 'function_name': function_name,
                'signature': signature, 'tests': tests, 'include_actual': include_actual,
            })
            result = dict(fake_available)
            if include_actual:
                result['results'] = fake_available['results'][:2]
                result['passed'] = 2
                result['total'] = 2
            return result

        monkeypatch.setattr(main_module, 'run_java_tests', fake_java)
        java_run = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=headers, json={
            'language': 'java', 'code': java_code})
        assert java_run.status_code == 200, java_run.text
        run_body = java_run.json()
        assert run_body['language'] == 'java' and run_body['status'] == 'accepted'
        assert run_body['passed'] == 2 and run_body['total'] == 2
        assert run_body['outcomes'][0]['actual'] == [0, 1]
        assert captured['function_name'] == 'pairSum'
        assert captured['include_actual'] is True
        assert len(captured['tests']) == 2
        assert captured['signature']['returns'] == 'int[]'

        java_submit = client.post('/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=headers, json={
            'language': 'java', 'code': java_code})
        assert java_submit.status_code == 200, java_submit.text
        submit_body = java_submit.json()
        assert submit_body['language'] == 'java'
        assert submit_body['status'] == 'accepted' and submit_body['solved'] is True
        assert set(submit_body['results'][0].keys()) == {'passed', 'error'}
        assert captured['include_actual'] is False
        assert len(captured['tests']) == 3
        submission_id = submit_body['submission']['id']

        detail = client.get(f'/api/v1/coding-lab/submissions/{submission_id}', headers=headers).json()
        assert detail['language'] == 'java'
        assert detail['code'] == java_code
        history = client.get('/api/v1/coding-lab/submissions?page_size=5', headers=headers).json()
        assert history['items'][0]['language'] == 'java'

        # C++ disabled runner returns runner_disabled and never persists or charges quota.
        monkeypatch.setenv('CODE_RUNNER_ENABLED', 'false')
        cpp_disabled = client.post('/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=headers, json={
            'language': 'cpp', 'code': cpp_code})
        assert cpp_disabled.status_code == 200, cpp_disabled.text
        disabled_body = cpp_disabled.json()
        assert disabled_body['language'] == 'cpp'
        assert disabled_body['enabled'] is False and disabled_body['status'] == 'runner_disabled'
        assert disabled_body['submission'] is None
        progress = client.get('/api/v1/coding-lab/progress', headers=headers).json()
        assert progress['monthly_submissions']['used'] == 1


def test_timeout_is_sanitized(monkeypatch):
    with TestClient(app) as client:
        _body, headers = _register(client)
        monkeypatch.setenv('CODE_RUNNER_ENABLED', 'true')
        monkeypatch.setenv('CODE_RUNNER_TIMEOUT_SECONDS', '1')
        code = "def pairSum(nums, target):\n    while True:\n        pass\n"
        response = client.post('/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=headers, json={
            'language': 'python', 'code': code})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data['status'] == 'time_limit_exceeded'
        assert data['passed'] == 0
        assert data['results'] == []
        assert data['submission']['status'] == 'time_limit_exceeded'


def test_submissions_progress_and_quota(monkeypatch):
    with TestClient(app) as client:
        _body, headers = _register(client)
        _other_body, other_headers = _register(client, label='Other')
        monkeypatch.setenv('CODE_RUNNER_ENABLED', 'true')

        wrong = client.post('/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=headers, json={
            'language': 'python', 'code': PAIR_SUM_WRONG})
        assert wrong.status_code == 200, wrong.text
        wrong_body = wrong.json()
        assert wrong_body['status'] == 'wrong_answer'
        assert wrong_body['passed'] == 1 and wrong_body['total'] == 3
        assert wrong_body['solved'] is False
        assert len(wrong_body['results']) == 3
        # Hidden inputs, expected outputs and candidate outputs are never persisted.
        stored_results = wrong_body['results']
        for row in stored_results:
            assert set(row.keys()) == {'passed', 'error'}
        assert 'tests' not in json.dumps(wrong_body)
        assert '[1,5]' not in json.dumps(wrong_body).replace(' ', '')

        accepted = client.post('/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=headers, json={
            'language': 'python', 'code': PAIR_SUM_SOLUTION})
        assert accepted.status_code == 200, accepted.text
        accepted_body = accepted.json()
        assert accepted_body['status'] == 'accepted' and accepted_body['solved'] is True
        assert accepted_body['progress'] == {'solved_count': 1, 'total_problems': 180}
        submission_id = accepted_body['submission']['id']

        # Submitting again (even wrong) keeps solved status derived from accepted submissions.
        retry_wrong = client.post('/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=headers, json={
            'language': 'python', 'code': PAIR_SUM_WRONG})
        assert retry_wrong.status_code == 200
        assert retry_wrong.json()['solved'] is True

        history = client.get('/api/v1/coding-lab/submissions?problem_id=pair-sum-indices&page_size=2', headers=headers)
        assert history.status_code == 200, history.text
        history_body = history.json()
        assert history_body['total'] == 3
        assert len(history_body['items']) == 2
        assert history_body['items'][0]['status'] == 'wrong_answer'
        assert all('code' not in item for item in history_body['items'])
        accepted_history = client.get(
            '/api/v1/coding-lab/submissions?status=accepted', headers=headers).json()
        assert accepted_history['total'] == 1
        assert accepted_history['items'][0]['id'] == submission_id
        assert client.get(
            '/api/v1/coding-lab/submissions?status=bogus', headers=headers).status_code == 400

        detail = client.get(f'/api/v1/coding-lab/submissions/{submission_id}', headers=headers)
        assert detail.status_code == 200, detail.text
        detail_body = detail.json()
        assert detail_body['code'] == PAIR_SUM_SOLUTION
        assert len(detail_body['results']) == 3
        # Other users cannot read or list this submission.
        assert client.get(f'/api/v1/coding-lab/submissions/{submission_id}', headers=other_headers).status_code == 404
        assert client.get('/api/v1/coding-lab/submissions', headers=other_headers).json()['total'] == 0

        progress = client.get('/api/v1/coding-lab/progress', headers=headers).json()
        assert progress['solved_count'] == 1
        assert progress['solved_ids'] == ['pair-sum-indices']
        assert progress['attempts_total'] == 3
        assert progress['accepted_submissions'] == 1
        assert progress['monthly_submissions'] == {
            'plan_code': 'free', 'limit': 60, 'used': 3, 'remaining': 57}
        topics = {row['topic']: row for row in progress['by_topic']}
        assert topics['Arrays']['solved'] == 1 and topics['Arrays']['total'] == 19
        difficulty = {row['difficulty']: row for row in progress['by_difficulty']}
        assert difficulty['Easy']['total'] == 52
        assert len(progress['recent_submissions']) == 3

        solved_list = client.get('/api/v1/coding-lab/problems?status=solved', headers=headers).json()
        assert solved_list['meta']['total'] == 1
        assert solved_list['items'][0]['id'] == 'pair-sum-indices'
        assert solved_list['items'][0]['solved'] is True
        assert solved_list['items'][0]['attempts'] == 3
        assert solved_list['items'][0]['accepted'] == 1
        unsolved_arrays = client.get(
            '/api/v1/coding-lab/problems?status=unsolved&topic=Arrays', headers=headers).json()
        assert unsolved_arrays['meta']['total'] == 18

        # Server-side quota enforced through check_entitlement.
        monkeypatch.setitem(PLANS['free']['entitlements'], 'coding_submissions_per_month', 3)
        blocked = client.post('/api/v1/coding-lab/problems/best-single-trade/submit', headers=headers, json={
            'language': 'python', 'code': 'def bestTrade(prices):\n    return 0\n'})
        assert blocked.status_code == 402, blocked.text
        assert blocked.json()['detail']['code'] == 'PLAN_LIMIT_REACHED'

    # Sanity check the catalog problem used above still exists with hidden tests.
    problem = get_problem('pair-sum-indices')
    assert problem and len(problem['tests']) == 3


def test_rate_limits_and_runner_capacity_failures(monkeypatch):
    with TestClient(app) as client:
        _body, headers = _register(client, label='Limited')
        monkeypatch.setenv('CODE_RUNNER_ENABLED', 'true')
        monkeypatch.setattr(main_module, 'CODING_RUN_LIMITER', RateLimiter(limit=1, window_seconds=60))
        first = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=headers, json={
            'language': 'python', 'code': PAIR_SUM_WRONG})
        assert first.status_code == 200, first.text
        limited = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=headers, json={
            'language': 'python', 'code': PAIR_SUM_WRONG})
        assert limited.status_code == 429, limited.text
        assert limited.json()['detail']['code'] == 'RATE_LIMITED'
        assert int(limited.headers['Retry-After']) >= 1

        # Runner capacity failures surface explicitly and never become local/server results.
        _other_body, other_headers = _register(client, label='Capacity')
        busy = {
            'enabled': True, 'ok': False, 'results': [], 'passed': 0, 'total': 3,
            'error': 'runner_busy', 'detail': 'Code runner is busy; try again shortly',
            'timed_out': False, 'runner': 'python', 'runtime_ms': 0,
        }
        monkeypatch.setattr(main_module, 'run_python_tests', lambda *args, **kwargs: dict(busy))
        busy_run = client.post('/api/v1/coding-lab/problems/pair-sum-indices/run', headers=other_headers, json={
            'language': 'python', 'code': PAIR_SUM_WRONG})
        assert busy_run.status_code == 429, busy_run.text
        assert busy_run.json()['detail']['code'] == 'CODE_RUNNER_BUSY'
        busy_submit = client.post('/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=other_headers, json={
            'language': 'python', 'code': PAIR_SUM_WRONG})
        assert busy_submit.status_code == 429, busy_submit.text
        assert busy_submit.json()['detail']['code'] == 'CODE_RUNNER_BUSY'

        unavailable = {**busy, 'error': 'runner_unavailable', 'detail': 'Code runner could not start'}
        monkeypatch.setattr(main_module, 'run_python_tests', lambda *args, **kwargs: dict(unavailable))
        unavailable_submit = client.post(
            '/api/v1/coding-lab/problems/pair-sum-indices/submit', headers=other_headers, json={
                'language': 'python', 'code': PAIR_SUM_SOLUTION})
        assert unavailable_submit.status_code == 503, unavailable_submit.text
        assert unavailable_submit.json()['detail']['code'] == 'CODE_RUNNER_UNAVAILABLE'

        # Failed capacity attempts do not persist submissions or consume monthly quota.
        history = client.get('/api/v1/coding-lab/submissions', headers=other_headers).json()
        assert history['total'] == 0
        progress = client.get('/api/v1/coding-lab/progress', headers=other_headers).json()
        assert progress['attempts_total'] == 0
        assert progress['monthly_submissions']['used'] == 0
