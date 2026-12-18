from __future__ import annotations

from datetime import UTC, datetime, timedelta

from careeros import db
from careeros.api.app import health_checks
from careeros.sink import record_scan
from src.pipeline.normalize import normalize_row


def job(ref, title, score, result='candidate'):
    j = normalize_row({'url': f'https://example.org/vacatures/{ref}', 'title': title, 'company': 'Gemeente Voorbeeld',
                       'ats_type': 'gemeentebanen', 'ats_id': ref, 'location': 'Voorbeeldstad'}, 'government-nl')
    j.filter_result, j.priority_score, j.commute_minutes = result, score, 25
    return j


def test_scan_is_recorded_with_selection_and_one_discovery_event(database):
    a, b, rejected = job('1', 'Functioneel Beheerder', 4.0), job('2', 'Procesadviseur', 3.0), job('3', 'Chauffeur', 0, 'relevance_reject')
    first = record_scan('run-1', '2026-10-04T06:00:00+00:00', '2026-10-04T06:05:00+00:00', 'SUCCESS', {'examined': 3},
                        [a, b, rejected], [a], [], dsn=database['app'])
    assert first == {'jobs': 3, 'created': 3, 'selected': 1}
    # Same run again is idempotent; the next run selects the other job and keeps the earlier selection history.
    record_scan('run-1', '2026-10-04T06:00:00+00:00', '2026-10-04T06:05:00+00:00', 'SUCCESS', {}, [a, b, rejected], [a], [], dsn=database['app'])
    record_scan('run-2', '2026-10-05T06:00:00+00:00', '2026-10-05T06:05:00+00:00', 'DEGRADED', {}, [a, b], [b], ['bron x'], dsn=database['app'])
    with db.connect(database['admin']) as conn:
        rows = {r['title']: r for r in conn.execute('select title, selected_run, signals, radar_result from cos.opportunities')}
        assert rows['Functioneel Beheerder']['selected_run'] == 'run-1'
        assert rows['Procesadviseur']['selected_run'] == 'run-2'
        assert rows['Chauffeur']['selected_run'] is None and rows['Chauffeur']['radar_result'] == 'relevance_reject'
        assert rows['Functioneel Beheerder']['signals']['commute_minutes'] == 25
        assert conn.execute("select count(*) as n from cos.events where kind = 'discovered'").fetchone()['n'] == 2
        runs = {r['id']: r for r in conn.execute('select id, status, error from cos.runs')}
        assert runs['run-2']['status'] == 'degraded' and runs['run-2']['error'] == 'bron x'


def test_health_flags_stale_scans_and_sources_that_suddenly_drop():
    now = datetime(2026, 10, 5, 12, tzinfo=UTC)
    fresh = {'started_at': now - timedelta(hours=4), 'status': 'success'}
    normal = {'providers': {'gemeentebanen': 20, 'werkenvoornederland': 15}}
    assert health_checks(fresh, [normal] * 5, now) == []
    dropped = {'providers': {'gemeentebanen': 0, 'werkenvoornederland': 14}}
    assert [c['check'] for c in health_checks(fresh, [dropped] + [normal] * 4, now)] == ['source:gemeentebanen']
    # A new search profile (e.g. the Netherlands switched off) is a choice, not a broken source.
    new_profile = {**dropped, 'criteria_snapshot': {'sha256': 'v7'}}
    assert health_checks(fresh, [new_profile] + [{**normal, 'criteria_snapshot': {'sha256': 'v6'}}] * 4, now) == []
    stale = {'started_at': now - timedelta(hours=30), 'status': 'success'}
    assert health_checks(stale, [normal] * 5, now)[0]['level'] == 'red'
    assert health_checks(None, [], now)[0]['detail'] == 'No scan has run yet'


def test_criteria_live_in_career_os_and_decisions_exclude_jobs(database, tmp_path):
    from pathlib import Path
    from careeros.api.app import backup_checks
    from careeros.criteria import adopt_profile_file, load_criteria, reviewed
    cache = tmp_path / 'cache.yaml'
    cache.write_text(Path('tests/fixtures/job_search_config_v2.yaml').read_text(encoding='utf-8').replace('```yaml', '').replace('```', ''), encoding='utf-8')
    with db.connect(database['admin']) as conn:
        assert adopt_profile_file(conn, cache)['changed'] is True
        assert adopt_profile_file(conn, cache)['changed'] is False
        conn.execute('''insert into cos.opportunities (title, source, source_ref, url, triage)
                        values ('Gezien', 'government-nl', 'job-1', 'https://example.org/1', 'skipped'),
                               ('Nieuw', 'government-nl', 'job-2', 'https://example.org/2', 'new')''')
        conn.commit()
    loaded = load_criteria(database['app'])
    assert loaded.source == 'career-os' and loaded.config.config_version
    assert reviewed(database['app']) == ({'job-1'}, {'https://example.org/1'})
    now = datetime(2026, 10, 5, tzinfo=UTC)
    assert backup_checks(now - timedelta(hours=5), now) == []
    assert backup_checks(None, now)[0]['level'] == 'red'
