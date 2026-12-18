from __future__ import annotations

import json
from pathlib import Path

import httpx

from careeros import offsite


class FakeDrive:
    """In-memory Drive folder."""

    def __init__(self, existing: int = 0):
        self.files = [{'id': f'old-{i}', 'name': f'cos-202609{i:02d}.dump.age', 'createdTime': f'2026-09-{i + 1:02d}'} for i in range(existing)]
        self.uploaded: list[tuple[str, bytes]] = []

    def folder(self):
        return 'folder-1'

    def backups(self, folder_id):
        return sorted(self.files, key=lambda f: f['createdTime'], reverse=True)

    def upload(self, path: Path, folder_id):
        self.uploaded.append((path.name, path.read_bytes()))
        self.files.append({'id': 'new', 'name': path.name, 'createdTime': '2026-10-05'})
        return 'new'

    def delete(self, file_id):
        self.files = [f for f in self.files if f['id'] != file_id]


def fake_encrypt(dump: Path, target: Path, to: str):
    target.write_bytes(b'age-encrypted:' + to.encode() + b':' + dump.read_bytes()[::-1])


def test_dump_is_encrypted_uploaded_and_only_two_weeks_kept(tmp_path, monkeypatch):
    dump = tmp_path / 'cos-20261005.dump'
    dump.write_bytes(b'PGDMP secret career data')
    monkeypatch.setattr(offsite, 'encrypt', fake_encrypt)
    drive = FakeDrive(existing=offsite.KEEP)
    result = offsite.run(dump, drive=drive, to='age1recipient')
    assert result['uploaded'] == 'cos-20261005.dump.age' and result['removed'] == 1
    name, body = drive.uploaded[0]
    assert b'secret career data' not in body  # only the encrypted copy leaves the Mac
    assert len(drive.files) == offsite.KEEP and not (tmp_path / 'cos-20261005.dump.age').exists()
    assert dump.exists()  # the local dump is untouched


def test_nothing_happens_without_a_recipient_or_twice(tmp_path, monkeypatch):
    dump = tmp_path / 'cos-20261005.dump'
    dump.write_bytes(b'x')
    monkeypatch.setattr(offsite, 'recipient', lambda: None)
    assert 'skipped' in offsite.run(dump, drive=FakeDrive())
    monkeypatch.setattr(offsite, 'encrypt', fake_encrypt)
    drive = FakeDrive()
    offsite.run(dump, drive=drive, to='age1recipient')
    assert offsite.run(dump, drive=drive, to='age1recipient') == {'skipped': 'cos-20261005.dump.age already uploaded'}
    assert len(drive.uploaded) == 1


def test_drive_client_uses_the_app_folder_and_multipart_upload(tmp_path):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == 'GET':
            return httpx.Response(200, json={'files': []})
        if 'upload' in request.url.path:
            return httpx.Response(200, json={'id': 'file-1'})
        return httpx.Response(200, json={'id': 'folder-1'})

    drive = offsite.Drive(token='t', http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert drive.folder() == 'folder-1'
    path = tmp_path / 'cos.dump.age'
    path.write_bytes(b'cipher')
    assert drive.upload(path, 'folder-1') == 'file-1'
    created = json.loads(seen[1].content)
    assert created == {'name': offsite.FOLDER, 'mimeType': 'application/vnd.google-apps.folder'}
    assert seen[2].url.params['uploadType'] == 'multipart' and seen[2].headers['authorization'] == 'Bearer t'


def test_drive_file_scope_is_requested_and_detected(tmp_path, monkeypatch):
    from careeros import gmail
    assert offsite.SCOPE in gmail.SCOPES
    token = tmp_path / 'google-token.json'
    monkeypatch.setattr(gmail, 'TOKEN_FILE', token)
    token.write_text(json.dumps({'scopes': ['https://www.googleapis.com/auth/gmail.readonly']}))
    assert not offsite.connected()
    token.write_text(json.dumps({'scopes': gmail.SCOPES}))
    assert offsite.connected()
