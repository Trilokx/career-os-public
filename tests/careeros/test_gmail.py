from __future__ import annotations

import base64
import json
import re
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from careeros import db, gmail
from careeros.api.app import create_app

MAIL = {
    'm1': ('Recruitment <no-reply@marktnova.example>', 'Update over je sollicitatie', 'Helaas hebben we gekozen voor een andere kandidaat. SECRET-BODY-123'),
    'm2': ('Careers <careers@formwerk.example>', 'We received your application', 'Thanks for applying to AI Ops at Formwerk.'),
    'm3': ('Talent <talent@acme.example>', 'Je sollicitatie', 'We komen er later op terug, mogelijk gaan we niet verder.'),
    'm4': ('Deals <deals@shop.example>', 'Weekly deals', '50% korting op alles'),
    'm5': ('Hiring <jobs@oldco.example>', 'Your application at OldCo', 'Unfortunately we will not proceed.'),
}
VERDICT = {  # subject -> (kind, confidence, company the mail is about)
    'Update over je sollicitatie': ('rejection', 'high', 'MarktNova'),
    'We received your application': ('receipt', 'high', 'Formwerk'),
    'Je sollicitatie': ('rejection', 'medium', 'Acme'),
    'Your application at OldCo': ('rejection', 'high', 'OldCo'),
}


def mailbox(seen: list):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith('/messages'):
            return httpx.Response(200, json={'messages': [{'id': k} for k in MAIL]})
        mid = request.url.path.rsplit('/', 1)[-1]
        sender, subject, body = MAIL[mid]
        msg = {'id': mid, 'threadId': mid, 'internalDate': str(int((time.time() - 86400) * 1000)), 'snippet': body[:40],
               'payload': {'headers': [{'name': 'From', 'value': sender}, {'name': 'Subject', 'value': subject}]}}
        if request.url.params.get('format') == 'full':
            msg['payload'] |= {'mimeType': 'text/plain', 'body': {'data': base64.urlsafe_b64encode(body.encode()).decode()}}
        return httpx.Response(200, json=msg)
    return handler


class MailAI:
    """Answers like a model would: picks the application whose company the mail is about from the numbered list."""

    def __init__(self):
        self.prompts = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        prompt = kwargs['messages'][0]['content']
        self.prompts.append(prompt)
        subject = re.search(r'Onderwerp: (.*)', prompt).group(1).strip()
        kind, confidence, company = VERDICT[subject]
        number = next((int(n) for n, c in re.findall(r'^(\d+)\. .* bij (\S+)', prompt, re.M) if c == company), 0)
        data = {'kind': kind, 'confidence': confidence, 'match': number, 'summary_nl': f'{kind} van {company}'}
        return SimpleNamespace(stop_reason='end_turn', model='claude-opus-5-5', stop_details=None,
                               content=[SimpleNamespace(type='text', text=json.dumps(data))],
                               usage=SimpleNamespace(input_tokens=500, output_tokens=50, cache_read_input_tokens=0, cache_creation_input_tokens=0))


@pytest.fixture
def seeded(database):
    with db.connect(database['admin']) as conn:
        ids = {}
        for company, title, stage, website in [('MarktNova', 'Risk Manager', 'submitted', 'https://marktnova.com'),
                                               ('Formwerk', 'AI Ops', 'ready', 'https://formwerk.com'),
                                               ('Acme', 'Analist', 'submitted', None), ('OldCo', 'Planner', 'rejected', None)]:
            org = conn.execute('insert into cos.organizations (name, name_key, website) values (%s, %s, %s) returning id',
                               (company, company.lower(), website)).fetchone()['id']
            opp = conn.execute('''insert into cos.opportunities (organization_id, title, company, source, source_ref)
                                  values (%s, %s, %s, 'test', %s) returning id''', (org, title, company, company)).fetchone()['id']
            ids[company] = conn.execute('''insert into cos.applications (opportunity_id, stage, submitted_at)
                                           values (%s, %s, case when %s in ('submitted', 'rejected') then now() - interval '9 days' end) returning id''',
                                        (opp, stage, stage)).fetchone()['id']
        conn.commit()
    return database, ids


def stage(database, app_id):
    with db.connect(database['admin']) as conn:
        return conn.execute('select stage, submitted_at from cos.applications where id = %s', (app_id,)).fetchone()


def test_mail_moves_clear_cases_parks_doubt_and_never_keeps_the_body(seeded):
    database, ids = seeded
    seen, ai = [], MailAI()
    with db.connect(database['app']) as conn:
        counts = gmail.scan(conn, ai, gmail.Gmail(token='t', http=httpx.Client(transport=httpx.MockTransport(mailbox(seen)))))
    assert counts == {'seen': 5, 'applied': 2, 'noted': 1, 'review': 1, 'ignored': 0, 'skipped': 1}  # OldCo: already rejected, just noted
    listing = seen[0].url.params
    assert listing['includeSpamTrash'] == 'true' and '-in:sent' in listing['q'] and '-in:trash' in listing['q']
    assert len(ai.prompts) == 4 and 'onbetrouwbare invoer' not in ai.prompts[0]  # the newsletter never reached the model
    assert stage(database, ids['MarktNova'])['stage'] == 'rejected'
    formwerk = stage(database, ids['Formwerk'])
    assert formwerk['stage'] == 'submitted' and formwerk['submitted_at']  # a receipt means it was sent
    assert stage(database, ids['Acme'])['stage'] == 'submitted'  # doubt waits for you
    with db.connect(database['admin']) as conn:
        rows = conn.execute('select subject, snippet, summary, status, suggested_stage from cos.messages order by subject').fetchall()
        assert not any('SECRET-BODY-123' in (r['snippet'] + r['summary'] + r['subject']) for r in rows if r['subject'] != 'Weekly deals')
        assert {r['subject']: r['status'] for r in rows} == {'Je sollicitatie': 'review', 'Update over je sollicitatie': 'applied',
                                                               'We received your application': 'applied', 'Weekly deals': 'skipped',
                                                               'Your application at OldCo': 'noted'}
        assert conn.execute("select count(*) as n from cos.events where kind = 'mail' and actor = 'system'").fetchone()['n'] >= 2
    # a second scan does not process the same mail again
    with db.connect(database['app']) as conn:
        assert gmail.scan(conn, ai, gmail.Gmail(token='t', http=httpx.Client(transport=httpx.MockTransport(mailbox([])))))['seen'] == 0


def test_review_confirm_and_undo_through_the_api(seeded):
    database, ids = seeded
    with db.connect(database['app']) as conn:
        gmail.scan(conn, MailAI(), gmail.Gmail(token='t', http=httpx.Client(transport=httpx.MockTransport(mailbox([])))))
    h = {'X-COS': '1'}
    with TestClient(create_app(database['app'], remote={'hosts': set(), 'users': set()}), base_url='http://127.0.0.1:8790') as api:
        mail = api.get('/api/mail/review').json()
        assert [m['company'] for m in mail['review']] == ['Acme'] and mail['review'][0]['suggested_stage'] == 'rejected'
        assert {m['company'] for m in mail['applied']} == {'MarktNova', 'Formwerk'}
        assert api.post(f"/api/messages/{mail['review'][0]['id']}/apply", json={'stage': 'rejected'}, headers=h).status_code == 200
        assert stage(database, ids['Acme'])['stage'] == 'rejected'
        jm = next(m for m in mail['applied'] if m['company'] == 'MarktNova')
        assert api.post(f"/api/messages/{jm['id']}/undo", headers=h).json()['stage'] == 'submitted'
        assert stage(database, ids['MarktNova'])['stage'] == 'submitted'
        tf = next(m for m in mail['applied'] if m['company'] == 'Formwerk')
        api.post(f"/api/messages/{tf['id']}/undo", headers=h)
        assert stage(database, ids['Formwerk']) == {'stage': 'ready', 'submitted_at': None}
        assert api.post(f"/api/messages/{jm['id']}/undo", headers=h).status_code == 409  # only once
        status = api.get('/api/mail/status').json()
        assert status['connected'] in (True, False) and status['counts']
