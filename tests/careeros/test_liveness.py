from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx

from careeros import db, liveness, worker

ASHBY_OPEN = '11111111-1111-1111-1111-111111111111'


def handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if url.startswith('https://api.ashbyhq.com/posting-api/job-board/acme'):
        return httpx.Response(200, json={'jobs': [{'id': ASHBY_OPEN}]})
    if url == 'https://boards-api.greenhouse.io/v1/boards/acme/jobs/1':
        return httpx.Response(404)
    if url == 'https://www.gemeentebanen.nl/vacatures/83348/gemeente-x/brp-specialist':
        return httpx.Response(301, headers={'Location': 'https://www.gemeentebanen.nl/vacatures/zuid-holland'})
    if url == 'https://www.gemeentebanen.nl/vacatures/zuid-holland':
        return httpx.Response(200, text='overzicht')
    if 'weworkremotely' in url:
        return httpx.Response(403)
    return httpx.Response(200, text='<html>vacature</html>')


def client():
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def test_each_platform_is_checked_at_its_source():
    with client() as c:
        assert liveness.check(c, f'https://jobs.ashbyhq.com/acme/{ASHBY_OPEN}') == 'open'
        # An Ashby page loads fine for a closed job; only the job board API knows.
        assert liveness.check(c, 'https://jobs.ashbyhq.com/acme/22222222-2222-2222-2222-222222222222') == 'closed'
        assert liveness.check(c, 'https://job-boards.greenhouse.io/acme/jobs/1') == 'closed'
        assert liveness.check(c, 'https://www.gemeentebanen.nl/vacatures/83348/gemeente-x/brp-specialist') == 'closed'
        assert liveness.check(c, 'https://weworkremotely.com/remote-jobs/x') == 'unknown'
        assert liveness.check(c, 'https://werkenvoor.denhaag.nl/vacature/informatieadviseur/') == 'open'
        assert liveness.check(c, 'https://werkenvoor.denhaag.nl/vacature/x/', datetime.now(UTC) - timedelta(days=1)) == 'closed'


def test_closed_vacancies_leave_your_attention_with_a_trace(database):
    with db.connect(database['admin']) as conn:
        conn.execute("insert into cos.runs (id, job, started_at, status) values ('scan-1', 'radar_scan', now(), 'success')")
        for ref, url in [('dead', 'https://job-boards.greenhouse.io/acme/jobs/1'), ('live', f'https://jobs.ashbyhq.com/acme/{ASHBY_OPEN}')]:
            conn.execute("insert into cos.opportunities (title, source, source_ref, url, selected_run) values (%s, 'test', %s, %s, 'scan-1')", (ref, ref, url))
        conn.commit()
    with db.connect(database['app']) as conn:
        assert worker.verify_liveness(conn, None, http=client()) == {'open': 1, 'closed': 1, 'unknown': 0}
        assert not worker.verify_pending(conn, None)
    with db.connect(database['admin']) as conn:
        rows = {r['title']: r for r in conn.execute('select title, triage, liveness, triage_reason from cos.opportunities')}
        assert rows['dead']['triage'] == 'dismissed' and rows['dead']['triage_reason'] == 'Vacature gesloten'
        assert rows['live']['triage'] == 'new' and rows['live']['liveness'] == 'open'
        assert conn.execute("select summary from cos.events where kind = 'closed'").fetchone()['summary'] == 'Vacature is gesloten'
