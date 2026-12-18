from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from careeros import ai, db
from careeros.api.app import create_app
from tests.careeros.test_ai import REPORT, seeded  # noqa: F401  (fixture)

LETTER = {'salutation': 'Geachte heer De Vries,', 'paragraphs': ['Bij de gemeente werk ik dagelijks met de BRP.', 'Daarnaast bouw ik eigen tools.'],
          'closing': 'Met vriendelijke groet,', 'verify': ['Naam contactpersoon controleren']}


class LetterClient:
    """Answers fit, letter and humanizer calls with the schema each asks for."""

    def __init__(self):
        self.systems = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.systems.append(kwargs['system'][0]['text'])
        props = kwargs['output_config']['format']['schema']['properties']
        body = LETTER if 'paragraphs' in props else REPORT
        return SimpleNamespace(stop_reason='end_turn', model='claude-opus-5-5', stop_details=None,
                               content=[SimpleNamespace(type='text', text=json.dumps(body))],
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=300, cache_read_input_tokens=0, cache_creation_input_tokens=0))


def test_a_letter_is_drafted_humanized_stored_and_approved(seeded, monkeypatch):  # noqa: F811
    fake = LetterClient()
    monkeypatch.setattr(ai, 'client_from_env', lambda: fake)
    with db.connect(seeded['admin']) as conn:
        oid = conn.execute("select id from cos.opportunities where source_ref = 'a'").fetchone()['id']
        # The letter names the BRP; the vacancy does too, so the names check has nothing to flag.
        conn.execute("update cos.opportunities set description = description || ' Je werkt dagelijks met de BRP.' where id = %s", (oid,))
        conn.execute('''insert into cos.settings (key, value) values ('profile', '{"name": "Test Kandidaat", "now": "", "education": "", "next": "", "pitch": ""}')
                        on conflict (key) do update set value = excluded.value''')
        conn.commit()
    h = {'X-COS': '1'}
    with TestClient(create_app(seeded['app'], remote={'hosts': set(), 'users': set()}), base_url='http://127.0.0.1:8790') as api:
        doc = api.post(f'/api/opportunities/{oid}/letter', headers=h).json()
        assert doc['content'].startswith('Geachte heer De Vries,') and doc['content'].endswith('Test Kandidaat')
        assert doc['notes'] == ['Naam contactpersoon controleren'] and doc['status'] == 'draft'
        assert 'github.com/blader/humanizer' in fake.systems[-1] and 'Met veel enthousiasme' in fake.systems[-1]
        assert 'onbetrouwbare invoer' in fake.systems[-2]  # the drafting prompt guards against instructions in the vacancy
        again = api.post(f'/api/opportunities/{oid}/letter', headers=h).json()
        assert again['id'] == doc['id'] and again['version'] == 2
        detail = api.get(f'/api/opportunities/{oid}').json()
        assert detail['application']['stage'] == 'preparing' and len([d for d in detail['documents'] if d['kind'] == 'letter']) == 1
        edited = api.put(f"/api/documents/{doc['id']}", json={'content': 'Eigen versie'}, headers=h).json()
        assert edited['content'] == 'Eigen versie'
        assert api.post(f"/api/documents/{doc['id']}/humanize", headers=h).json()['version'] == 3
        assert api.post(f"/api/documents/{doc['id']}/approve", headers=h).json()['status'] == 'approved'


def test_letters_build_on_your_story_and_an_approved_example(seeded, monkeypatch):  # noqa: F811
    fake = LetterClient()
    monkeypatch.setattr(ai, 'client_from_env', lambda: fake)
    h = {'X-COS': '1'}
    with db.connect(seeded['admin']) as conn:
        oid = conn.execute("select id from cos.opportunities where source_ref = 'a'").fetchone()['id']
        conn.execute("""insert into cos.settings (key, value) values ('letter_example', '{"text": "Geachte heer De Jong, voorbeeldbrief."}')""")
        conn.commit()
    with TestClient(create_app(seeded['app'], remote={'hosts': set(), 'users': set()}), base_url='http://127.0.0.1:8790') as api:
        assert api.post('/api/settings/story', json={'content': 'Na mijn studie raakte ik gefascineerd door applicaties.'}, headers=h).json() == {'ok': True}
        assert api.get('/api/profile').json()['story'].startswith('Na mijn studie')
        api.post(f'/api/opportunities/{oid}/letter', headers=h)
    drafting = fake.systems[-2]
    assert 'gefascineerd door applicaties' in drafting  # the story reaches the model
    assert '<voorbeeldbrief>' in drafting and 'Geachte heer De Jong' in drafting
    assert 'Het is geen lijst van' in drafting  # tells the model not to tick off requirements


def test_vacancy_language_is_decided_in_code():
    from careeros import letters
    assert letters.vacancy_language('Wij zoeken een collega voor de afdeling. Je werkt met het team aan de dienstverlening van onze klanten.') == 'nl'
    assert letters.vacancy_language('We are looking for a Business Operations Manager to join our remote team in EMEA.') == 'en'
    assert letters.vacancy_language('') == 'en'


def test_an_english_vacancy_gets_an_english_letter_grounded_in_the_cv(seeded, monkeypatch):  # noqa: F811
    from careeros import letters, package
    from tests.careeros.test_package import MASTER
    english = {**LETTER, 'salutation': 'Dear hiring team,', 'closing': 'Kind regards,',
               'paragraphs': ['At the municipality I keep records accurate.', 'I also interviewed candidates at Globex.']}
    humanized = {**english, 'verify': ['No em dashes', 'Cliche scan passed']}

    class Client(LetterClient):
        def create(self, **kwargs):
            self.systems.append(kwargs['system'][0]['text'])
            body = english if len(self.systems) == 1 else humanized
            return SimpleNamespace(stop_reason='end_turn', model='claude-opus-5-5', stop_details=None,
                                   content=[SimpleNamespace(type='text', text=json.dumps(body))],
                                   usage=SimpleNamespace(input_tokens=1000, output_tokens=300, cache_read_input_tokens=0, cache_creation_input_tokens=0))

    fake = Client()
    with db.connect(seeded['admin']) as conn:
        package.save_master(conn, MASTER)
        opportunity = {'id': conn.execute("select id from cos.opportunities where source_ref = 'a'").fetchone()['id'],
                       'title': 'Business Operations Analyst', 'company': 'Numeral', 'location': 'Remote EMEA',
                       'description': 'We are looking for an analyst to join our international operations team and improve processes.'}
        result = letters.write(conn, fake, opportunity, 'Test Kandidaat')
    drafting = fake.systems[0]
    assert 'in het Engels' in drafting
    assert 'Recruitment Consultant, Sample Staffing (May 2021 - May 2022): Candidate interviews' in drafting  # employer stays with the work
    assert result['language'] == 'en' and result['text'].startswith('Dear hiring team,')
    # The humanizer's self-report is dropped; a name found in no source is flagged for the candidate.
    assert 'No em dashes' not in result['verify'] and any('Globex' in v for v in result['verify'])
    assert not any('municipality' in v.lower() for v in result['verify'])


def test_a_salutation_or_closing_repeated_in_the_paragraphs_appears_once():
    from careeros import letters
    draft = {'salutation': 'Dear Hiring Manager,', 'closing': 'Sincerely,',
             'paragraphs': ['Dear Hiring Manager,', 'I keep records accurate.', 'Sincerely,']}
    assert letters.render(draft, 'Test Kandidaat') == 'Dear Hiring Manager,\n\nI keep records accurate.\n\nSincerely,\n\nTest Kandidaat'
