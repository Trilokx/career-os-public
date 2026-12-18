from __future__ import annotations

import struct

import httpx
from fastapi.testclient import TestClient

from careeros import db, logos, worker
from careeros.api.app import create_app


def png(px: int) -> bytes:
    return b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR' + struct.pack('>II', px, px) + b'\x08\x06\x00\x00\x00' + b'\x00' * 40


def site(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if url == 'https://formwerk.com/':
        return httpx.Response(200, headers={'content-type': 'text/html'},
                              text='<title>Formwerk: forms</title><link rel="apple-touch-icon" sizes="180x180" href="/touch.png">')
    if url == 'https://formwerk.com/touch.png':
        return httpx.Response(200, headers={'content-type': 'image/png'}, content=png(180))
    if url == 'https://centric.nl/':  # right name in the domain is not enough for a guess: the title must say so
        return httpx.Response(200, headers={'content-type': 'text/html'}, text='<title>Centric Software | PLM</title>')
    if url == 'https://tinyicon.com/':
        return httpx.Response(200, headers={'content-type': 'text/html'}, text='<title>Tinyicon</title><link rel="icon" href="/f.png">')
    if 'gstatic' in url and 'denhaag.nl' in url:
        return httpx.Response(200, headers={'content-type': 'image/png'}, content=png(128))
    if url.startswith('https://tinyicon.com/') or 'gstatic' in url:
        return httpx.Response(200, headers={'content-type': 'image/png'}, content=png(16))
    if 'denhaag.nl' in url and 'gstatic' not in url:
        return httpx.Response(403)
    return httpx.Response(404)


def test_only_trustworthy_sites_and_sharp_icons_become_logos():
    with httpx.Client(transport=httpx.MockTransport(site), follow_redirects=True) as c:
        found = logos.find_logo(c, 'Formwerk', 'https://jobs.ashbyhq.com/formwerk/1', 'Join [Formwerk](https://www.formwerk.com/)', 'ats')
        assert found and found[0] == 'formwerk.com' and found[2] == 'image/png'
        assert logos.find_logo(c, 'Centric', 'https://centric.recruitee.com/o/x', '', 'employer-nl') is None
        assert logos.find_logo(c, 'Tinyicon', None, '', 'ats') is None  # a 16px favicon looks worse than a monogram
        assert logos.find_logo(c, 'Gemeente Den Haag', 'https://werkenvoor.denhaag.nl/v/1', '', 'government-nl')[0] == 'denhaag.nl'  # homepage blocks robots
    assert ('denhaag.nl', True) in logos.candidates('Gemeente Den Haag', 'https://werkenvoor.denhaag.nl/vacature/x/', '', 'government-nl')
    # A municipality's name.nl is only a guess: westland.nl is a militaria shop.
    assert logos.candidates('Gemeente Westland', None, '', 'government-nl')[:2] == [('westland.nl', False), ('gemeentewestland.nl', False)]
    assert ('ashbyhq.com', True) in logos.candidates('ashby', 'https://jobs.ashbyhq.com/ashby/1', '', 'ats')
    assert logos.title_matches('<head><style>' + 'x' * 400_000 + '</style><title>Wealth | Xapo Bank</title></head>', 'Xapo Bank')
    assert logos.candidates('Ministerie van Financiën', 'https://www.werkenvoornederland.nl/v/1', '', 'government-nl')[0] == ('rijksoverheid.nl', True)
    assert logos.image_ok(b'<svg onload="x"/>', 'text/html') is None
    assert logos.image_ok(b'<svg><style>@media (prefers-color-scheme: dark){path{fill:#fff}}</style></svg>', 'image/svg+xml') is None


def test_worker_stores_logos_and_the_api_serves_them_sandboxed(database):
    with db.connect(database['admin']) as conn:
        org = conn.execute("insert into cos.organizations (name, name_key) values ('Formwerk', 'formwerk') returning id").fetchone()['id']
        conn.execute('''insert into cos.opportunities (organization_id, title, company, source, source_ref, url, description, triage)
                        values (%s, 'Ops', 'Formwerk', 'ats', 'x', 'https://jobs.ashbyhq.com/formwerk/1', 'See https://www.formwerk.com/', 'saved')''', (org,))
        conn.commit()
    http = httpx.Client(transport=httpx.MockTransport(site), follow_redirects=True)
    with db.connect(database['app']) as conn:
        assert worker.fetch_logos(conn, None, http=http) == {'found': 1, 'missing': 0}
        assert not worker.logos_pending(conn, None)
    with TestClient(create_app(database['app'], remote={'hosts': set(), 'users': set()}), base_url='http://127.0.0.1:8790') as client:
        r = client.get(f'/api/logos/{org}')
        assert r.status_code == 200 and r.headers['content-type'] == 'image/png'
        assert 'sandbox' in r.headers['content-security-policy'] and 'max-age' in r.headers['cache-control']
        assert client.get('/api/opportunities?view=saved').json()['items'][0]['has_logo'] is True
