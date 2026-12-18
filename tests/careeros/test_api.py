from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from psycopg.types.json import Jsonb

from careeros import db
from careeros.api.app import create_app

LOCAL = 'http://127.0.0.1:8790'
TAILNET = 'macmini.example.ts.net:8443'
OWNER = {'hosts': {TAILNET}, 'users': {'owner@example.com'}}


@pytest.fixture
def client(database):
    with db.connect(database['admin']) as conn:
        now = datetime.now(UTC)
        conn.execute("insert into cos.runs (id, job, started_at, finished_at, status) values ('run-1', 'radar_scan', %s, %s, 'success')", (now, now))
        ids = [conn.execute('''insert into cos.opportunities (title, company, source, source_ref, radar_result, radar_score, last_seen_at, selected_run)
                               values (%s, 'Gemeente Voorbeeld', 'test', %s, 'candidate', %s, %s, 'run-1') returning id''',
                            (title, title, score, now)).fetchone()['id'] for title, score in [('Specialist Burgerzaken', 4.0), ('Functioneel Beheerder', 3.5)]]
        conn.commit()
    with TestClient(create_app(database['app'], remote=OWNER), base_url=LOCAL) as c:
        c.ids = ids
        yield c


def test_access_requires_local_host_or_tailnet_identity(client):
    assert client.get('/api/health').status_code == 200
    assert client.get('/api/health', headers={'Host': 'evil.example'}).status_code == 403
    proxied = {'X-Forwarded-For': '100.64.0.9'}
    # A proxied request claiming a local Host is still a remote request.
    assert client.get('/api/health', headers={**proxied, 'Host': '127.0.0.1:8790'}).status_code == 403
    assert client.get('/api/health', headers={**proxied, 'Host': TAILNET}).status_code == 403
    assert client.get('/api/health', headers={**proxied, 'Host': TAILNET, 'Tailscale-User-Login': 'someone@else'}).status_code == 403
    assert client.get('/api/health', headers={**proxied, 'Host': TAILNET, 'Tailscale-User-Login': 'Owner@example.com'}).status_code == 200


def test_mutations_require_the_app_header_and_a_same_origin(client):
    url = f'/api/opportunities/{client.ids[0]}/triage'
    assert client.post(url, json={'triage': 'saved'}).status_code == 403
    assert client.post(url, json={'triage': 'saved'}, headers={'X-COS': '1', 'Origin': 'https://evil.example'}).status_code == 403
    assert client.post(url, json={'triage': 'saved'}, headers={'X-COS': '1'}).status_code == 200


def test_today_and_current_view_list_new_candidates_by_score(client):
    today = client.get('/api/today').json()
    assert [o['title'] for o in today['picks']] == ['Specialist Burgerzaken', 'Functioneel Beheerder']
    assert today['focus']['kind'] == 'pick' and today['focus']['item']['title'] == 'Specialist Burgerzaken'
    client.post(f'/api/opportunities/{client.ids[0]}/triage', json={'triage': 'skipped', 'reason': 'te ver'}, headers={'X-COS': '1'})
    current = client.get('/api/opportunities?view=current').json()
    assert [o['title'] for o in current['items']] == ['Functioneel Beheerder']
    detail = client.get(f'/api/opportunities/{client.ids[0]}').json()
    assert detail['events'][0]['summary'] == 'Overgeslagen'


def test_application_stages_follow_the_allowed_path(client):
    h = {'X-COS': '1'}
    app = client.post(f'/api/opportunities/{client.ids[1]}/application', json={}, headers=h).json()
    assert client.post(f'/api/opportunities/{client.ids[1]}/application', json={}, headers=h).status_code == 409
    assert client.post(f"/api/applications/{app['id']}/stage", json={'stage': 'submitted'}, headers=h).status_code == 409
    assert client.post(f"/api/applications/{app['id']}/stage", json={'stage': 'preparing'}, headers=h).status_code == 200
    today = client.get('/api/today').json()
    # Your own unfinished application outranks anything new.
    assert today['focus']['kind'] == 'prepare' and today['focus']['item']['title'] == 'Functioneel Beheerder'
    for stage in ['ready', 'submitted']:
        assert client.post(f"/api/applications/{app['id']}/stage", json={'stage': stage}, headers=h).status_code == 200
    today = client.get('/api/today').json()
    assert today['todo'] == [] and today['focus']['kind'] == 'pick' and today['picks'][0]['title'] == 'Specialist Burgerzaken'
    assert today['pipeline']['active'] == 1
    detail = client.get(f'/api/opportunities/{client.ids[1]}').json()
    assert detail['application']['stage'] == 'submitted' and detail['application']['submitted_at']
    assert [e['summary'] for e in detail['events']][:2] == ['ready → submitted', 'preparing → ready']


def test_long_silence_is_offered_as_closed_instead_of_a_follow_up(client, database):
    from careeros import db
    h = {'X-COS': '1'}
    app = client.post(f'/api/opportunities/{client.ids[1]}/application', json={'stage': 'preparing'}, headers=h).json()
    for stage in ['ready', 'submitted']:
        client.post(f"/api/applications/{app['id']}/stage", json={'stage': stage}, headers=h)
    with db.connect(database['admin']) as conn:
        conn.execute("update cos.applications set submitted_at = now() - interval '48 days'")
        conn.commit()
    today = client.get('/api/today').json()
    assert today['follow_up'] == [] and [a['title'] for a in today['silent']] == ['Functioneel Beheerder']
    assert client.post(f"/api/applications/{app['id']}/stage", json={'stage': 'rejected', 'note': 'Geen reactie'}, headers=h).json()['closed_reason'] == 'Geen reactie'
    assert client.get('/api/today').json()['silent'] == []


def test_search_profile_changes_become_a_new_criteria_version_the_radar_can_load(client, database, tmp_path):
    from pathlib import Path
    from careeros.criteria import adopt_profile_file, load_criteria
    cache = tmp_path / 'cache.yaml'
    cache.write_text(Path('tests/fixtures/job_search_config_v2.yaml').read_text(encoding='utf-8').replace('```yaml', '').replace('```', ''), encoding='utf-8')
    with db.connect(database['admin']) as conn:
        first = adopt_profile_file(conn, cache)['criteria_version']
        conn.commit()
    h = {'X-COS': '1'}
    change = {'commute_max_minutes': 30, 'max_office_days': 1, 'salary_floor_month': 4000,
              'track_weights': {'commercial_b2b': 0.4}, 'exclude_title_terms': ['Crypto', 'crypto', ' casino ']}
    saved = client.post('/api/criteria', json=change, headers=h).json()
    assert saved['changed'] and saved['version'] == first + 1 and 'reistijd' in saved['note']
    assert client.post('/api/criteria', json=change, headers=h).json() == {'version': first + 1, 'changed': False}
    config = load_criteria(database['app']).config
    assert config.location.commute_max_minutes == 30 and config.location.reject_office_days_per_week_gte == 2
    assert config.preferences.salary_hard_floor == 48000 and config.career_tracks.commercial_b2b.weight == 0.4
    assert config.exclude_title_terms == ['crypto', 'casino']
    assert client.post('/api/criteria', json={'commute_max_minutes': 0}, headers=h).status_code == 422
    titles = client.post('/api/criteria', json={'track_titles': {'tech_implementation': ['Implementation Consultant', ' ', 'Implementation Consultant', 'SaaS Onboarding']}}, headers=h).json()
    assert 'zoektermen' in titles['note']
    assert load_criteria(database['app']).config.career_tracks.tech_implementation.titles == ['Implementation Consultant', 'SaaS Onboarding']
    assert client.post('/api/criteria', json={'track_titles': {'tech_implementation': []}}, headers=h).status_code == 422
    assert client.post('/api/criteria', json={'recruitee': ['Centric', 'yoast ', 'centric']}, headers=h).json()['changed']
    assert load_criteria(database['app']).config.model_dump().get('employer_sources', {}).get('recruitee') == ['centric', 'yoast']
    assert client.post('/api/criteria', json={'recruitee': ['../evil']}, headers=h).status_code == 422
    profile = client.get('/api/profile').json()
    assert profile['criteria']['version'] == first + 3 and profile['criteria_history'][0]['actor'] == 'user'
    assert profile['header']['now'].startswith('Your current role')
    header = {'name': 'Test', 'now': 'Adviseur', 'education': 'HBO', 'next': 'Schaal 10', 'pitch': 'Kort'}
    assert client.post('/api/profile', json=header, headers=h).json() == header
    assert client.get('/api/profile').json()['header'] == header


def test_unclassified_vacancies_get_a_direction():
    from careeros.tracks import classify
    tracks = {'public_sector_digital_process': {'titles': ['Functioneel Beheerder Burgerzaken']},
              'digital_process_business_ops': {'titles': ['Functioneel Beheerder']}}
    assert classify('Functioneel Beheerder Burgerzaken', tracks) == 'public_sector_digital_process'
    assert classify('Senior functioneel beheerder', tracks) == 'digital_process_business_ops'
    assert classify('CX AI & Automation Lead', tracks) == 'tech_implementation'
    assert classify('B2B Partner Operations Specialist', tracks) == 'commercial_b2b'
    assert classify('Operational Excellence Analyst', tracks) == 'digital_process_business_ops'
    assert classify('FP&A Graduate', tracks) is None


def test_the_board_shows_the_whole_flow_and_moves_take_real_steps(client):
    h = {'X-COS': '1'}
    board = client.get('/api/board').json()['columns']
    assert [o['title'] for o in board['nieuw']['items']] == ['Specialist Burgerzaken', 'Functioneel Beheerder']  # highest score first
    first, second = client.ids
    assert client.post('/api/board/move', json={'opportunity_id': str(first), 'to': 'klaar'}, headers=h).json() == {'ok': True, 'stage': 'ready'}
    detail = client.get(f'/api/opportunities/{first}').json()
    assert [e['data'].get('to') for e in detail['events'] if e['kind'] == 'stage_changed'][:2] == ['ready', 'preparing']  # every step on the timeline
    client.post('/api/board/move', json={'opportunity_id': str(first), 'to': 'verstuurd'}, headers=h)
    board = client.get('/api/board').json()['columns']
    assert board['verstuurd']['items'][0]['title'] == 'Specialist Burgerzaken' and board['verstuurd']['items'][0]['submitted_at']
    assert client.post('/api/board/move', json={'opportunity_id': str(first), 'to': 'nieuw'}, headers=h).status_code == 409
    assert client.post('/api/board/move', json={'opportunity_id': str(second), 'to': 'afgewezen'}, headers=h).status_code == 409  # never sent
    client.post('/api/board/move', json={'opportunity_id': str(first), 'to': 'afgewezen', 'note': 'Afgewezen per mail'}, headers=h)
    client.post('/api/board/move', json={'opportunity_id': str(second), 'to': 'afgerond'}, headers=h)
    board = client.get('/api/board').json()['columns']
    assert board['afgewezen']['items'][0]['stage'] == 'rejected' and board['nieuw']['total'] == 0 and board['afgerond']['total'] == 0
    assert client.get(f'/api/opportunities/{second}').json()['opportunity']['triage'] == 'skipped'


def test_lists_sort_by_score_and_filter_by_direction(client, database):
    with db.connect(database['admin']) as conn:
        conn.execute("update cos.opportunities set track = 'public_sector_digital_process' where title = 'Specialist Burgerzaken'")
        conn.commit()
    items = client.get('/api/opportunities?view=all&sort=score').json()['items']
    assert [o['title'] for o in items] == ['Specialist Burgerzaken', 'Functioneel Beheerder']
    assert client.get('/api/opportunities?view=all&track=public_sector_digital_process').json()['total'] == 1


def test_links_from_other_sites_open_the_page_but_never_the_api(client):
    nav = {'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Mode': 'navigate'}
    assert client.get('/', headers=nav).status_code in (200, 503)  # 503 only when the web app is not built in CI
    assert client.get('/api/today', headers=nav).status_code == 403
    assert client.get('/api/today', headers={'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Mode': 'cors'}).status_code == 403
    assert client.post('/api/criteria', json={}, headers={**nav, 'X-COS': '1'}).status_code == 403


def test_koers_reports_totals_goal_directions_sources_and_rhythm(client, database):
    h = {'X-COS': '1'}
    first, _ = client.ids
    client.post('/api/board/move', json={'opportunity_id': str(first), 'to': 'verstuurd'}, headers=h)
    client.post('/api/board/move', json={'opportunity_id': str(first), 'to': 'afgewezen'}, headers=h)
    with db.connect(database['admin']) as conn:
        conn.execute("update cos.opportunities set track = 'public_sector_digital_process' where id = %s", (first,))
        conn.execute("update cos.applications set submitted_at = now() - interval '10 days' where opportunity_id = %s", (first,))
        conn.commit()
    data = client.get('/api/insights').json()
    assert data['totals']['submitted'] == 1 and data['totals']['rejections'] == 1 and data['totals']['responses'] == 1
    assert data['totals']['median_days_to_response'] == 10
    assert len(data['weeks']) == 8 and sum(w['submitted'] for w in data['weeks']) == 1
    assert data['per_track'][0]['track'] == 'public_sector_digital_process' and data['per_track'][0]['responded'] == 1
    assert {s['source'] for s in data['per_source']} == {'test'}
    assert data['goal'] == {'target': 5, 'this_week': 0}
    assert client.post('/api/settings/goal', json={'target': 8}, headers=h).json() == {'target': 8}
    assert client.get('/api/insights').json()['goal']['target'] == 8
    assert client.post('/api/settings/goal', json={'target': 0}, headers=h).status_code == 422


def test_nieuw_hides_jev_rejects_unless_gpt_rated_them_worth_it(client, database):
    with db.connect(database['admin']) as conn:
        now = datetime.now(UTC)
        for title, verdict in [('Stretch die Jev afwees', 'stretch'), ('Skip die Jev afwees', 'skip'), ('Onbeoordeeld afgewezen', None)]:
            oid = conn.execute('''insert into cos.opportunities (title, company, source, source_ref, radar_result, radar_score, last_seen_at)
                                  values (%s, 'Elders', 'test', %s, 'jev_reject', 3, %s) returning id''', (title, title, now)).fetchone()['id']
            if verdict:
                conn.execute("insert into cos.assessments (opportunity_id, model, prompt_version, verdict, fit_score, summary, report) "
                             "values (%s, 'm', 'fit-v2', %s, 3, 's', '{}')", (oid, verdict))
        conn.commit()
    titles = [i['title'] for i in client.get('/api/board').json()['columns']['nieuw']['items']]
    assert 'Stretch die Jev afwees' in titles  # GPT has the last word
    assert 'Skip die Jev afwees' not in titles and 'Onbeoordeeld afgewezen' not in titles
    assert {'Specialist Burgerzaken', 'Functioneel Beheerder'} <= set(titles)


def test_top_picks_leave_out_what_the_ai_advises_against(client, database):
    with db.connect(database['admin']) as conn:
        conn.execute("insert into cos.assessments (opportunity_id, model, prompt_version, verdict, fit_score, summary, report) "
                     "values (%s, 'm', 'fit-v2', 'skip', 2, 's', '{}')", (client.ids[0],))
        conn.commit()
    assert [o['title'] for o in client.get('/api/today').json()['picks']] == ['Functioneel Beheerder']


def test_search_profile_saves_work_areas_and_hard_limits(client, database, tmp_path):
    from pathlib import Path
    from careeros.criteria import adopt_profile_file
    cache = tmp_path / 'cache.yaml'
    cache.write_text(Path('tests/fixtures/job_search_config_v2.yaml').read_text(encoding='utf-8').replace('```yaml', '').replace('```', ''), encoding='utf-8')
    with db.connect(database['admin']) as conn:
        adopt_profile_file(conn, cache)
        conn.commit()
    h = {'X-COS': '1'}
    r = client.post('/api/criteria', json={'work_areas': ['nl', 'region_onsite', 'remote_anywhere'], 'accepted_languages': ['dutch', 'english'],
                                           'experience_reject_years': 3, 'reject_too_senior': True}, headers=h).json()
    assert r['changed'] and 'werkgebieden' in r['note']
    with db.connect(database['admin']) as conn:
        config = conn.execute('select config from cos.criteria order by version desc limit 1').fetchone()['config']
    assert config['work_areas'] == ['nl', 'remote_anywhere', 'region_onsite'] and config['target_region']['enabled'] is True
    assert config['preferences']['accepted_languages'] == ['dutch', 'english'] and config['career_level']['experience_reject_years'] == 3
    assert client.post('/api/criteria', json={'work_areas': []}, headers=h).status_code == 422
