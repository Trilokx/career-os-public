"""End-to-end Career OS demo with ONE fictional vacancy, fully offline and simulated.

    .venv/bin/python examples/demo.py

What runs, all against a throwaway database (`career_os_example`) in your local Postgres:

  1. radar   – the fictional vacancy goes through normalise -> dedupe -> filters of the real discovery pipeline
  2. sink    – the scan is stored in Career OS (opportunity + run ledger)
  3. AI      – fit report and motivation letter, written by a SIMULATED model (no provider, no API key, no network)
  4. board   – the application is walked Nieuw -> Voorbereiden -> Klaar -> Verstuurd -> Gesprek via the real API

Nothing is sent, no mail account is used. Employer, candidate, CV and letter are made up (`.example` / `.test` domains).
The database is chosen like everywhere else: `state/career-os/runtime.json` (see README) or `COS_ADMIN_DATABASE_URL`.
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

from careeros import ai, db, sink  # noqa: E402
from careeros.api.app import create_app  # noqa: E402
from careeros.criteria import adopt_profile_file  # noqa: E402
from src.config.loader import parse_and_validate  # noqa: E402
from src.pipeline.deduplicate import deduplicate  # noqa: E402
from src.pipeline.filters import apply_filters  # noqa: E402
from src.pipeline.normalize import normalize_row  # noqa: E402

DEMO_DB = 'career_os_example'
CONFIG = ROOT / 'tests/fixtures/job_search_config_v2.yaml'

# The one fictional vacancy (listed twice, as two tracking URLs, to show deduplication).
VACANCY = {
    'title': 'Procescoördinator Logistieke Operatie', 'company': 'Havenstad Cargo', 'ats_type': 'example', 'ats_id': 'demo-001',
    'url': 'https://jobs.example.test/vacature/demo-001', 'location': 'Havenstad · hybride',
    'description': ('Je coördineert de goederenstromen in het distributiecentrum, verbetert processen met data en '
                    'schrijft werkinstructies. Hybride werken: 1 dag per week op kantoor. CAO Logistiek, 36 uur.'),
}

# What the simulated model "writes". A real run asks the configured provider with the same schemas.
FIT = {
    'verdict': 'apply', 'fit_score': 4, 'summary': 'Sterke match op planning en procesverbetering in de logistiek (fictieve beoordeling).',
    'about_role': ['Je coördineert de goederenstromen', 'Je schrijft werkinstructies'],
    'offer': ['CAO Logistiek', '36 uur, 1 dag kantoor'],
    'requirements': [{'requirement': 'Ervaring met planning en procesverbetering', 'essential': True, 'status': 'partial',
                      'evidence': 'Planning en eigen tools in het distributiecentrum (demo-cv)'}],
    'strengths': ['Bouwt zelf planningstools'], 'risks': ['Systeemkennis ontbreekt'], 'level_fit': 'match',
    'work_mode': '1 dag kantoor', 'salary_note': 'CAO Logistiek', 'check_before_applying': ['Aantal kantoordagen'],
}
LETTER = {
    'salutation': 'Geachte heer, mevrouw,',
    'paragraphs': ['Op de werkvloer zie ik dagelijks wat een goed ingericht proces oplevert. Dat wil ik verder brengen als procescoördinator.',
                   'Ik heb werkinstructies herschreven en een kleine automatisering gebouwd die dubbele invoer voorkomt.'],
    'closing': 'Met vriendelijke groet,', 'verify': ['Controleer het aantal kantoordagen'],
}


class SimulatedModel:
    """Stands in for the AI provider: same call shape as the real client, canned fictional answers, zero network."""

    def __init__(self):
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    @staticmethod
    def _create(**kwargs):
        props = kwargs['output_config']['format']['schema']['properties']
        body = LETTER if 'paragraphs' in props else FIT
        return SimpleNamespace(stop_reason='end_turn', model='simulated-model', stop_details=None,
                               content=[SimpleNamespace(type='text', text=json.dumps(body))],
                               usage=SimpleNamespace(input_tokens=0, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0))


def recreate_database() -> str:
    admin = db.admin_dsn()
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'drop database if exists {DEMO_DB} with (force)')
        conn.execute(f'create database {DEMO_DB}')
    dsn = admin.rsplit('/', 1)[0] + f'/{DEMO_DB}'
    db.migrate(dsn)
    return dsn


def radar(dsn: str) -> dict:
    """Run the fictional vacancy through the real filters and store the scan."""
    text = CONFIG.read_text(encoding='utf-8')
    config = parse_and_validate(text)
    rows = [VACANCY, {**VACANCY, 'url': VACANCY['url'] + '?utm_source=demo'}]
    jobs, aliases = deduplicate([apply_filters(normalize_row(row, 'example-feed'), config) for row in rows])
    selected = [j for j in jobs if j.filter_result == 'candidate']
    with tempfile.TemporaryDirectory() as tmp:
        profile = Path(tmp) / 'profile.yaml'
        profile.write_text(text, encoding='utf-8')
        with db.connect(dsn) as conn:
            adopt_profile_file(conn, profile)
            conn.execute('''insert into cos.settings (key, value) values ('profile', %s) on conflict (key) do update set value = excluded.value''',
                         (Jsonb({'name': 'Noor Bakker', 'now': 'Teamleider Planning · Distributiecentrum Voorbeeldhaven', 'education': 'MBO 4 · Logistiek',
                                 'next': 'Procescoördinator in de logistiek', 'pitch': 'Planner die processen op orde houdt en zelf tools bouwt.'}),))
            conn.commit()
    now = datetime.now(UTC).isoformat()  # the board only shows what the radar saw recently
    stored = sink.record_scan('example-scan', now, now, 'SUCCESS', {'raw': len(rows)}, jobs, selected, [], dsn=dsn)
    return {'raw': len(rows), 'unique': len(jobs), 'duplicates': len(aliases), 'selected': len(selected), **stored}


def main() -> int:
    dsn = recreate_database()
    out: dict = {'fictional_data': True, 'simulated_ai': True, 'radar': radar(dsn)}
    h = {'X-COS': '1'}
    with mock.patch.object(ai, 'client_from_env', lambda: SimulatedModel()):
        with TestClient(create_app(dsn, remote={'hosts': set(), 'users': set()}), base_url='http://127.0.0.1:8790') as api:
            def column_sizes() -> dict:
                return {k: v['total'] for k, v in api.get('/api/board').json()['columns'].items() if v['total']}

            oid = api.get('/api/board').json()['columns']['nieuw']['items'][0]['id']
            out['board_after_radar'] = column_sizes()
            fit = api.post(f'/api/opportunities/{oid}/assess', headers=h).json()
            out['fit'] = {'status': fit['status'], 'verdict': fit['report']['verdict'], 'score': fit['report']['fit_score']}
            letter = api.post(f'/api/opportunities/{oid}/letter', headers=h).json()
            out['letter'] = {'status': letter['status'], 'first_line': letter['content'].splitlines()[0],
                             'signed_by': letter['content'].splitlines()[-1]}
            api.post(f"/api/documents/{letter['id']}/approve", headers=h)
            out['board_after_letter'] = column_sizes()
            application = api.get(f'/api/opportunities/{oid}').json()['application']
            for stage in ('ready', 'submitted', 'in_process'):
                api.post(f"/api/applications/{application['id']}/stage", json={'stage': stage}, headers=h).raise_for_status()
                out[f'board_{stage}'] = column_sizes()
            out['timeline'] = [e['summary'] for e in api.get(f'/api/opportunities/{oid}').json()['events']][::-1]
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
