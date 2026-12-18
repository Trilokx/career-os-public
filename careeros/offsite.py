"""Off-site backup: the nightly dump, encrypted with age, in a Google Drive folder. Two weeks are kept.

The Mac holds only the age *recipient* (public key): it can encrypt but never decrypt. The identity (private key) is
shown once by `careeros offsite-setup` and lives with the owner, e.g. in a password manager. Drive access uses the
drive.file scope, so Career OS can only see and remove the files it created itself.

Restore: download a file from the folder, then
    age -d -i key.txt cos-YYYYMMDD.dump.age > cos.dump    (and pg_restore as in docs/operations.md)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import httpx

from . import gmail

SCOPE = 'https://www.googleapis.com/auth/drive.file'
CONFIG_FILE = gmail.CONFIG / 'offsite.env'
FOLDER = 'Career OS backups'
KEEP = 14
API = 'https://www.googleapis.com/drive/v3/files'
UPLOAD = 'https://www.googleapis.com/upload/drive/v3/files'
AGE = shutil.which('age') or '/opt/homebrew/bin/age'


def recipient() -> str | None:
    try:
        for line in CONFIG_FILE.read_text().splitlines():
            if line.startswith('COS_OFFSITE_RECIPIENT='):
                return line.split('=', 1)[1].strip() or None
    except OSError:
        return None
    return None


def connected() -> bool:
    try:
        return SCOPE in (json.loads(gmail.TOKEN_FILE.read_text()).get('scopes') or [])
    except (OSError, ValueError):
        return False


def setup() -> None:
    """Interactive, on the Mac: create the key pair, keep the recipient, show the identity once."""
    if recipient():
        raise SystemExit(f'Er is al een sleutel ingesteld ({CONFIG_FILE}). Verwijder dat bestand eerst als je een nieuwe wilt.')
    keygen = shutil.which('age-keygen') or '/opt/homebrew/bin/age-keygen'
    identity = subprocess.run([keygen], capture_output=True, text=True, check=True).stdout
    public = next(line.split(':', 1)[1].strip() for line in identity.splitlines() if line.startswith('# public key:'))
    gmail.CONFIG.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(f'COS_OFFSITE_RECIPIENT={public}\n')
    CONFIG_FILE.chmod(0o600)
    print('Bewaar de sleutel hieronder nu in je wachtwoordmanager. Hij wordt nergens opgeslagen; zonder deze sleutel')
    print('kan niemand de back-ups openen, ook jij niet.\n')
    print(identity)


def encrypt(dump: Path, target: Path, to: str) -> None:
    subprocess.run([AGE, '-r', to, '-o', str(target), str(dump)], check=True, capture_output=True, timeout=600)


class Drive:
    def __init__(self, token: str | None = None, http: httpx.Client | None = None):
        self.http = http or httpx.Client(timeout=httpx.Timeout(120.0, connect=10.0))
        self.headers = {'Authorization': f'Bearer {token or gmail.access_token()}'}

    def folder(self) -> str:
        q = f"name = '{FOLDER}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
        r = self.http.get(API, params={'q': q, 'fields': 'files(id)'}, headers=self.headers)
        r.raise_for_status()
        if found := r.json().get('files'):
            return found[0]['id']
        r = self.http.post(API, json={'name': FOLDER, 'mimeType': 'application/vnd.google-apps.folder'}, headers=self.headers)
        r.raise_for_status()
        return r.json()['id']

    def upload(self, path: Path, folder_id: str) -> str:
        metadata = json.dumps({'name': path.name, 'parents': [folder_id]})
        files = {'metadata': ('metadata', metadata, 'application/json; charset=UTF-8'),
                 'file': (path.name, path.read_bytes(), 'application/octet-stream')}
        r = self.http.post(UPLOAD, params={'uploadType': 'multipart'}, files=files, headers=self.headers)
        r.raise_for_status()
        return r.json()['id']

    def backups(self, folder_id: str) -> list[dict]:
        q = f"'{folder_id}' in parents and trashed = false"
        r = self.http.get(API, params={'q': q, 'fields': 'files(id,name,createdTime)', 'orderBy': 'createdTime desc', 'pageSize': 100},
                          headers=self.headers)
        r.raise_for_status()
        return r.json().get('files', [])

    def delete(self, file_id: str) -> None:
        self.http.delete(f'{API}/{file_id}', headers=self.headers).raise_for_status()


def run(dump: Path, drive: Drive | None = None, to: str | None = None) -> dict:
    """Encrypt and upload one dump, then keep only the newest KEEP backups in the folder."""
    to = to or recipient()
    if not to:
        return {'skipped': 'no recipient configured (careeros offsite-setup)'}
    drive = drive or Drive()
    target = dump.with_name(dump.name + '.age')
    try:
        encrypt(dump, target, to)
        folder_id = drive.folder()
        existing = drive.backups(folder_id)
        if any(f['name'] == target.name for f in existing):
            return {'skipped': f'{target.name} already uploaded'}
        drive.upload(target, folder_id)
        removed = 0
        for old in drive.backups(folder_id)[KEEP:]:
            drive.delete(old['id'])
            removed += 1
        return {'uploaded': target.name, 'bytes': target.stat().st_size, 'removed': removed}
    finally:
        target.unlink(missing_ok=True)  # the encrypted copy only travels; the plain dump stays local as before


def pending_for(dump: Path | None) -> bool:
    return dump is not None and recipient() is not None and connected() and os.path.exists(AGE)
