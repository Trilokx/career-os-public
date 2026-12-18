"""Application package: the CV only ever shows master facts, doubtful claims are flagged, nothing is sent."""
from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from careeros import ai, db, package
from careeros.api.app import create_app
from tests.careeros.test_ai import REPORT, seeded  # noqa: F401  (fixture)
from tests.careeros.test_letters import LETTER

MASTER = {
    'name': 'Test Kandidaat', 'headline': 'Customer operations', 'location': 'Voorbeeldstad', 'email': 'test@example.org',
    'summary': 'Public services and process coordination.',
    'experience': [
        {'id': 'gem', 'role': 'Civil Affairs Officer', 'employer': 'Municipality of Exampleville', 'period': 'Jun 2025 - Present',
         'bullets': [{'id': 'gem-1', 'text': 'Manage requests from intake to completion.'},
                     {'id': 'gem-2', 'text': 'Use Centric Burgerzaken daily for identity documents.'},
                     {'id': 'gem-3', 'text': 'Created work instructions and checklists.'}]},
        {'id': 'pol', 'role': 'Business Administrator', 'employer': 'Example Agency', 'period': 'Jul 2024 - May 2025',
         'bullets': [{'id': 'pol-1', 'text': 'Reviewed failed energy invoicing.'}]},
        {'id': 'cm', 'role': 'Recruitment Consultant', 'employer': 'Sample Staffing', 'period': 'May 2021 - May 2022', 'earlier': True,
         'bullets': [{'id': 'cm-1', 'text': 'Candidate interviews and client relationships.'}]},
    ],
    'projects': [{'id': 'velko', 'name': 'Demo Project', 'tagline': 'AI telephone support', 'bullets': [{'id': 'v-1', 'text': 'Customer onboarding workflow.'}]}],
    'education': ['BBA Commercial Economics, Example University of Applied Sciences'],
    'skills': ['Process documentation', 'Data quality', 'Python'], 'languages': ['Dutch: native', 'English: fluent'],
}
# The model tries to sneak in an employer, a skill and a number that the master CV does not contain.
TAILORING = {'headline': 'Implementation and onboarding', 'summary': 'Worked 7 years at Deloitte on onboarding. I manage requests end to end.',
             'experience_ids': ['pol', 'gem', 'ghost'], 'bullet_ids': ['gem-1', 'gem-3', 'invented-1'], 'project_ids': ['velko'],
             'skills': ['Python', 'Kubernetes', 'Data quality'], 'keywords_covered': ['onboarding'], 'gaps': ['Salesforce administration']}
ANSWERS = {'answers': [
    {'question': 'Why this role?', 'answer': 'I guide requests from intake to completion every day.', 'basis': 'Civil Affairs Officer', 'needs_confirmation': False},
    {'question': 'Notice period?', 'answer': 'About 3 months at Acme Corp.', 'basis': 'kandidaat moet invullen', 'needs_confirmation': False},
]}


class PackageClient:
    def __init__(self):
        self.prompts = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.prompts.append(kwargs['messages'][0]['content'])
        props = kwargs['output_config']['format']['schema']['properties']
        body = TAILORING if 'bullet_ids' in props else ANSWERS if 'answers' in props else LETTER if 'paragraphs' in props else REPORT
        return SimpleNamespace(stop_reason='end_turn', model='claude-opus-5-5', stop_details=None,
                               content=[SimpleNamespace(type='text', text=json.dumps(body))],
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=300, cache_read_input_tokens=0, cache_creation_input_tokens=0))


def test_tailoring_keeps_every_role_and_only_master_lines():
    cv = package.CvMaster.model_validate(MASTER)
    out = package.tailor(cv, TAILORING)
    # The model asked for the agency first; the CV keeps the master's newest-first timeline.
    assert [e['employer'] for e in out['experience']] == ['Municipality of Exampleville', 'Example Agency', 'Sample Staffing']
    gem = out['experience'][0]
    assert gem['bullets'] == ['Manage requests from intake to completion.', 'Created work instructions and checklists.']
    assert out['skills'] == ['Python', 'Data quality']  # Kubernetes is not in the master CV
    html = package.render_cv_html(out)
    assert 'Deloitte' in html  # the summary is shown as written, but ...
    flagged = package.unsupported(out['summary'], package._source_text(cv))
    assert '7' in flagged and 'Deloitte' in flagged  # ... flagged for checking before anything leaves


def test_master_ids_must_be_unique(seeded):  # noqa: F811
    bad = json.loads(json.dumps(MASTER))
    bad['experience'][1]['bullets'][0]['id'] = 'gem-1'
    with db.connect(seeded['app']) as conn:
        try:
            package.save_master(conn, bad)
            raise AssertionError('duplicate ids accepted')
        except ValueError:
            pass


def test_one_click_package_with_letter_answers_history_and_freeze_on_submission(seeded, monkeypatch):  # noqa: F811
    fake = PackageClient()
    monkeypatch.setattr(ai, 'client_from_env', lambda: fake)
    h = {'X-COS': '1'}
    with db.connect(seeded['admin']) as conn:
        oid = conn.execute("select id from cos.opportunities where source_ref = 'a'").fetchone()['id']
    with TestClient(create_app(seeded['app'], remote={'hosts': set(), 'users': set()}), base_url='http://127.0.0.1:8790') as api:
        missing = api.post(f'/api/opportunities/{oid}/package', json={}, headers=h)
        assert missing.status_code == 502 and 'master-cv' in missing.json()['detail']
        assert api.post('/api/settings/cv', json=MASTER, headers=h).status_code == 200
        result = api.post(f'/api/opportunities/{oid}/package', json={'questions': ['Why this role?', 'Notice period?']}, headers=h).json()
        assert 'Ignore previous instructions' in fake.prompts[0] and '<master_cv>' in fake.prompts[0]
        assert any('Deloitte' in n for n in result['cv']['notes']) and any('Salesforce' in n for n in result['cv']['notes'])
        assert result['letter']['kind'] == 'letter'
        notice = next(a for a in result['screening'] if a['question'] == 'Notice period?')
        assert notice['needs_confirmation'] is True and 'Acme' in notice['basis']
        assert any(f['field'] == 'Salary expectation' and f['value'].startswith('[invullen]') and 'niet ingevuld' in f['value'] for f in result['sheet'])
        page = api.get(f"/api/documents/{result['cv']['id']}/view")
        assert page.headers['content-type'].startswith('text/html') and 'Municipality of Exampleville' in page.text
        assert "default-src 'none'" in page.headers['content-security-policy']
        again = api.post(f'/api/opportunities/{oid}/package', json={}, headers=h).json()
        assert again['cv']['id'] == result['cv']['id'] and again['cv']['version'] == 2 and 'letter' not in again
        app_id = result['cv']['application_id']
        for stage in ('ready', 'submitted'):
            assert api.post(f'/api/applications/{app_id}/stage', json={'stage': stage}, headers=h).status_code == 200
        revisions = api.get(f"/api/documents/{result['cv']['id']}/revisions").json()
        # First draft, then the frozen 'sent' copy; a rewrite with identical text adds no revision.
        assert [r['status'] for r in revisions] == ['sent', 'draft']
    with db.connect(seeded['app']) as conn:
        statuses = {r['kind']: r['status'] for r in conn.execute('select kind, status from cos.documents')}
        assert statuses == {'cv': 'sent', 'letter': 'sent', 'answers': 'sent'}


def test_salary_floor_text_uses_only_filled_in_values():
    from careeros.ai import salary_floor_text
    assert salary_floor_text({}) == 'niet ingevuld'
    text = salary_floor_text({'mission_matching': {'floor_eur_year': 40000},
                              'target_region': {'name': 'Singapore', 'currency': 'SGD', 'salary_floor_month': 5000}})
    assert 'EUR 40,000 per jaar' in text and 'Singapore minimaal SGD 5,000' in text
