"""Employers, matched by a normalised name key."""
from __future__ import annotations

import re


def name_key(name: str) -> str:
    return ' '.join(re.findall(r'[a-z0-9]+', (name or '').lower()))


def organization_id(conn, name: str):
    key = name_key(name)
    if not key:
        return None
    row = conn.execute('''insert into cos.organizations (name, name_key) values (%s, %s)
                          on conflict (name_key) do update set name_key = excluded.name_key returning id''',
                       (name.strip(), key)).fetchone()
    return row['id']
