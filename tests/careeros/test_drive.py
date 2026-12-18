from __future__ import annotations

import json

import httpx

from careeros import db, drive, gmail

FILES = [  # newest first, as the folder looked after the October upload
    {'id': 'nl-tech', 'name': 'CV-Jane-Doe-NL-tech.pdf', 'modifiedTime': '2026-10-04T09:47:33Z'},
    {'id': 'nl-gov', 'name': 'CV-Jane-Doe-NL-overheid.pdf', 'modifiedTime': '2026-10-04T09:47:27Z'},
    {'id': 'en-tech', 'name': 'CV-Jane-Doe-EN-tech.pdf', 'modifiedTime': '2026-10-04T09:47:43Z'},
    {'id': 'en-gov', 'name': 'CV-Jane-Doe-EN-overheid.pdf', 'modifiedTime': '2026-10-04T09:47:37Z'},
    {'id': 'nl-sep', 'name': 'CV-Jane-Doe-NL-2026-09-06.pdf', 'modifiedTime': '2026-09-06T09:06:33Z'},
    {'id': 'nl-aug', 'name': 'CV — Jane Doe — NL.pdf', 'modifiedTime': '2026-08-20T10:00:00Z'},
    {'id': 'photo', 'name': 'pasfoto.pdf', 'modifiedTime': '2026-10-04T10:00:00Z'},
]


def active(conn) -> dict[str, str]:
    return {r['source_ref']: r['title'] for r in conn.execute(
        "select source_ref, title from cos.documents where kind = 'cv' and status <> 'archived'")}


def test_parse_names():
    assert drive.parse('CV-Jane-Doe-NL-overheid.pdf') == ('nl', 'overheid')
    assert drive.parse('CV-Jane-Doe-EN-tech.pdf') == ('en', 'tech')
    assert drive.parse('CV-Jane-Doe-NL-2026-09-06.pdf') == ('nl', None)
    assert drive.parse('CV — Jane Doe — NL.pdf') == ('nl', None)
    assert drive.parse('pasfoto.pdf') is None
    assert drive.parse('Overzicht CVS-export.pdf') is None


def test_variants_replace_the_general_cv():
    assert {f['id'] for f in drive.current(FILES)} == {'nl-tech', 'nl-gov', 'en-tech', 'en-gov'}


def test_newer_general_cv_replaces_all_variants():
    newer = {'id': 'nl-nov', 'name': 'CV-Jane-Doe-NL.pdf', 'modifiedTime': '2026-11-01T08:00:00Z'}
    assert {f['id'] for f in drive.current([newer, *FILES])} == {'nl-nov', 'en-tech', 'en-gov'}


def test_newer_variant_replaces_only_that_variant():
    newer = {'id': 'nl-tech-2', 'name': 'CV-Jane-Doe-NL-tech.pdf', 'modifiedTime': '2026-11-01T08:00:00Z'}
    assert {f['id'] for f in drive.current([newer, *FILES])} == {'nl-tech-2', 'nl-gov', 'en-tech', 'en-gov'}


def test_apply_adds_current_and_archives_the_rest(database):
    with db.connect(database['app']) as conn:
        conn.execute("""insert into cos.documents (kind, title, language, status, source, source_ref)
                        values ('cv', 'CV NL · september 2026', 'nl', 'approved', 'drive', 'nl-sep'),
                               ('cv', 'Handmatig CV', 'nl', 'approved', 'manual', 'by-hand')""")
        result = drive.apply(conn, FILES)
        assert result == {'current': 4, 'added': 4, 'archived': 1}
        titles = active(conn)
        assert titles['nl-gov'] == 'CV NL · Overheid · oktober 2026'
        assert set(titles) == {'nl-tech', 'nl-gov', 'en-tech', 'en-gov', 'by-hand'}  # a manual CV is left alone
        assert drive.apply(conn, FILES) == {'current': 4, 'added': 0, 'archived': 0}  # idempotent


def test_an_empty_folder_never_archives_everything(database):
    with db.connect(database['app']) as conn:
        drive.apply(conn, FILES)
        assert drive.apply(conn, []) == {'current': 0, 'added': 0, 'archived': 0}
        assert len(active(conn)) == 4


def test_sync_reads_only_names_from_the_configured_folder(database):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={'files': FILES})

    with db.connect(database['app']) as conn:
        assert drive.sync(conn, http=httpx.Client(transport=httpx.MockTransport(handler)), token='t') == {'skipped': 'no cv_folder setting'}
        conn.execute("insert into cos.settings (key, value) values ('cv_folder', '{\"id\": \"folder-1\"}')")
        result = drive.sync(conn, http=httpx.Client(transport=httpx.MockTransport(handler)), token='t')
    assert result['current'] == 4
    params = seen[0].url.params
    assert "'folder-1' in parents" in params['q'] and 'trashed = false' in params['q']
    assert params['fields'] == 'files(id,name,modifiedTime)'  # names and dates only, never contents
    assert seen[0].headers['authorization'] == 'Bearer t'


def test_connected_needs_the_drive_scope(tmp_path, monkeypatch):
    token = tmp_path / 'google-token.json'
    monkeypatch.setattr(gmail, 'TOKEN_FILE', token)
    assert not drive.connected()
    token.write_text(json.dumps({'scopes': ['https://www.googleapis.com/auth/gmail.readonly']}))
    assert not drive.connected()
    token.write_text(json.dumps({'scopes': gmail.SCOPES}))
    assert drive.connected()
