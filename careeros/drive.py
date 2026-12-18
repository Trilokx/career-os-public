"""CVs from a Google Drive folder: a new PDF there becomes your current CV in Career OS, the one it replaces is archived.

Only file names and dates are read (drive.metadata.readonly); the CVs themselves stay on Drive and open from there.
Which files count as current, per language:
- the newest CV always does;
- a CV with a variant in its name (e.g. "-NL-overheid") stays current until a newer one of the same variant arrives;
- a CV without a variant only counts when it is the newest of its language, and then it replaces all variants.
"""
from __future__ import annotations

import json
import re
from datetime import datetime

import httpx

from . import gmail

SCOPE = 'https://www.googleapis.com/auth/drive.metadata.readonly'
API = 'https://www.googleapis.com/drive/v3/files'
MONTHS = ['januari', 'februari', 'maart', 'april', 'mei', 'juni', 'juli', 'augustus', 'september', 'oktober', 'november', 'december']


def connected() -> bool:
    """True once the Google token includes Drive (after `careeros google-auth` with the Drive scope)."""
    try:
        return SCOPE in (json.loads(gmail.TOKEN_FILE.read_text()).get('scopes') or [])
    except (OSError, ValueError):
        return False


def folder(conn) -> str | None:
    row = conn.execute("select value from cos.settings where key = 'cv_folder'").fetchone()
    return (row['value'] or {}).get('id') if row else None


def list_pdfs(folder_id: str, http: httpx.Client | None = None, token: str | None = None) -> list[dict]:
    http = http or httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0))
    params = {'q': f"'{folder_id}' in parents and trashed = false and mimeType = 'application/pdf'",
              'fields': 'files(id,name,modifiedTime)', 'pageSize': 200, 'orderBy': 'modifiedTime desc'}
    r = http.get(API, params=params, headers={'Authorization': f'Bearer {token or gmail.access_token()}'})
    r.raise_for_status()
    return r.json().get('files', [])


def parse(name: str) -> tuple[str, str | None] | None:
    """(language, variant) from a file name like 'CV-Name-NL-overheid.pdf'; None when it is not a CV."""
    stem = re.sub(r'\.pdf$', '', name, flags=re.I)
    if not re.search(r'(?<![a-z])cv(?![a-z])|curriculum', stem, re.I):
        return None
    parts = [p for p in re.split(r'[\s_\-—–·]+', stem) if p]
    lang = next((p.lower() for p in parts if p.upper() in ('NL', 'EN')), 'nl')
    after = parts[[p.lower() for p in parts].index(lang) + 1:] if lang in [p.lower() for p in parts] else []
    variant = next((p.lower() for p in after if p.isalpha() and len(p) > 2), None)
    return lang, variant


def current(files: list[dict]) -> list[dict]:
    """The files that count as current CVs (see module docstring), newest first."""
    keep, by_lang = [], {}
    for f in sorted(files, key=lambda f: f['modifiedTime'], reverse=True):
        meta = parse(f['name'])
        if not meta:
            continue
        lang, variant = meta
        seen = by_lang.setdefault(lang, {'variants': set(), 'closed': False})
        if seen['closed']:
            continue
        first = not seen['variants'] and not any(k['lang'] == lang for k in keep)
        if variant is None:
            if first:
                keep.append({**f, 'lang': lang, 'variant': None})
                seen['closed'] = True
            continue
        if variant not in seen['variants']:
            seen['variants'].add(variant)
            keep.append({**f, 'lang': lang, 'variant': variant})
    return keep


def title(f: dict) -> str:
    when = datetime.fromisoformat(f['modifiedTime'].replace('Z', '+00:00'))
    parts = [f"CV {f['lang'].upper()}", *([f['variant'].capitalize()] if f['variant'] else []), f'{MONTHS[when.month - 1]} {when.year}']
    return ' · '.join(parts)


def apply(conn, files: list[dict]) -> dict:
    """Make the current files the active CVs and archive every other Drive CV. Idempotent."""
    keep = current(files)
    if not keep:  # an empty or wrong folder must never archive every CV
        return {'current': 0, 'added': 0, 'archived': 0}
    ids = [f['id'] for f in keep]
    added = 0
    for f in keep:
        row = conn.execute("select id, status from cos.documents where kind = 'cv' and source = 'drive' and source_ref = %s", (f['id'],)).fetchone()
        if row:
            if row['status'] == 'archived':
                conn.execute("update cos.documents set status = 'approved', updated_at = now() where id = %s", (row['id'],))
                added += 1
            continue
        conn.execute('''insert into cos.documents (kind, title, language, external_url, drive_file_id, status, source, source_ref)
                        values ('cv', %s, %s, %s, %s, 'approved', 'drive', %s)''',
                     (title(f), f['lang'], f"https://drive.google.com/file/d/{f['id']}/view", f['id'], f['id']))
        added += 1
    # Only Drive CVs are managed here; a CV added another way stays as it is.
    archived = conn.execute('''update cos.documents set status = 'archived', updated_at = now()
                               where kind = 'cv' and source = 'drive' and status <> 'archived' and source_ref <> all(%s)
                               returning id''', (ids,)).fetchall()
    return {'current': len(keep), 'added': added, 'archived': len(archived)}


def sync(conn, http: httpx.Client | None = None, token: str | None = None) -> dict:
    folder_id = folder(conn)
    if not folder_id:
        return {'skipped': 'no cv_folder setting'}
    result = apply(conn, list_pdfs(folder_id, http, token))
    conn.commit()
    return result
