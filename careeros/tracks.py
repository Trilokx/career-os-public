"""Which career direction a vacancy belongs to, for vacancies the radar did not classify (older imports)."""
from __future__ import annotations

import re

# Checked in order after the configured track titles; the first direction with a hit wins.
FALLBACK = (
    ('public_sector_digital_process', ('burgerzaken', 'gemeente', 'brp', 'dienstverlening', 'overheid', 'publieke sector')),
    ('tech_implementation', ('implementation', 'implementatie', 'onboarding', 'automation', 'ai', 'saas', 'technical')),
    ('commercial_b2b', ('account', 'accountmanager', 'customer', 'partner', 'b2b', 'business development', 'sales', 'cx')),
    ('digital_process_business_ops', ('operations', 'operational', 'process', 'proces', 'analyst', 'beheerder', 'coordinator')),
)


def _text(value: str) -> str:
    return ' '.join(re.findall(r'[a-z0-9]+', value.lower().replace('ö', 'o')))


def _has(text: str, phrase: str) -> bool:
    return re.search(rf'(?<![a-z0-9]){re.escape(_text(phrase))}(?![a-z0-9])', text) is not None


def classify(title: str, tracks: dict | None) -> str | None:
    text = _text(title)
    for name, track in (tracks or {}).items():
        if any(_has(text, t) for t in track.get('titles', [])):
            return name
    return next((name for name, words in FALLBACK if any(_has(text, w) for w in words)), None)


def backfill(conn) -> int:
    """Give unclassified opportunities a direction so 'Koers' can compare directions. Idempotent."""
    row = conn.execute('select config from cos.criteria order by version desc limit 1').fetchone()
    tracks = (row['config'] if row else {}).get('career_tracks') or {}
    rows = conn.execute("select id, title from cos.opportunities where track is null or track = 'unknown'").fetchall()
    updated = 0
    for r in rows:
        track = classify(r['title'], tracks)
        if track:
            conn.execute('update cos.opportunities set track = %s where id = %s', (track, r['id']))
            updated += 1
    return updated
