from __future__ import annotations

import json

import httpx

from careeros import db, texts


def page(description: str, body: str) -> str:
    posting = {'@context': 'https://schema.org', '@type': 'JobPosting', 'title': 'Adviseur BRP', 'description': description,
               'hiringOrganization': {'name': 'Gemeente X'}}
    return f'<html><script type="application/ld+json">{json.dumps(posting)}</script><main><p>{body}</p></main></html>'


def test_thin_board_texts_are_fetched_once_and_reassessed(database):
    full = 'Je adviseert over de basisregistratie personen en werkt met ketenpartners. ' * 30
    with db.connect(database['admin']) as conn:
        oid = conn.execute('''insert into cos.opportunities (title, company, source, source_ref, url, description, triage, raw)
                              values ('Adviseur BRP', 'Gemeente X', 'government-nl', 'x', 'https://www.gemeentebanen.nl/vacatures/1/x/a',
                                      'Korte teaser.', 'saved', '{"portal": "gemeentebanen"}') returning id''').fetchone()['id']
        conn.execute("insert into cos.assessments (opportunity_id, model, prompt_version, verdict, fit_score, summary, report) values (%s, 'm', 'fit-v2', 'skip', 1, 'op teaser', '{}')", (oid,))
        conn.commit()
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=page('Korte teaser.', full))))
    with db.connect(database['app']) as conn:
        assert texts.pending(conn)
        assert texts.refresh(conn, http=http) == {'longer': 1, 'unchanged': 0, 'failed': 0}
        assert not texts.pending(conn)  # once per vacancy
        row = conn.execute('select description from cos.opportunities where id = %s', (oid,)).fetchone()
        assert 'ketenpartners' in row['description']
        assert conn.execute("select prompt_version from cos.assessments").fetchone()['prompt_version'] == 'fit-v2-teaser'  # judged again
