"""A fictional Career OS for screenshots and demos: its own database, made-up employers and a made-up candidate.

    python scripts/demo.py            # (re)create the demo database and serve it on http://127.0.0.1:8791 (COS_DEMO_PORT changes the port)

Nothing here touches the real Career OS data; the demo lives in a separate database (career_os_demo) in the same
Postgres container and the server binds to localhost only.
"""
from __future__ import annotations

import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import yaml
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from careeros import db  # noqa: E402
from careeros.criteria import adopt_profile_file  # noqa: E402
from careeros.organizations import organization_id  # noqa: E402

DEMO_DB = 'career_os_demo'
NOW = datetime.now(UTC)


def demo_dsn() -> str:
    base = db.admin_dsn()
    return base.rsplit('/', 1)[0] + f'/{DEMO_DB}'


def recreate() -> str:
    with psycopg.connect(db.admin_dsn(), autocommit=True) as conn:
        conn.execute(f'drop database if exists {DEMO_DB} with (force)')
        conn.execute(f'create database {DEMO_DB}')
    dsn = demo_dsn()
    db.migrate(dsn)
    return dsn


def report(verdict, score, summary, about, offer, reqs, risks):
    return {'verdict': verdict, 'fit_score': score, 'summary': summary, 'about_role': about, 'offer': offer,
            'requirements': [{'requirement': r, 'essential': e, 'status': s, 'evidence': ev} for r, e, s, ev in reqs],
            'strengths': ['Jarenlange ervaring in planning en teamleiding', 'Bouwt zelf Excel- en Python-tools'], 'risks': risks,
            'level_fit': 'match', 'work_mode': '2 dagen thuis', 'salary_note': 'CAO Logistiek', 'check_before_applying': ['Aantal kantoordagen']}


# title, company, place, track, commute, salary, days to close, radar score, verdict, fit, stage/triage
JOBS = [
    ('Adviseur Haven- en Vervoersprocessen', 'Gemeente Voorbeeldstad', 'Voorbeeldstad', 'public_sector_digital_process', 24, (3900, 5500), 12, 4.9,
     'apply', 4, 'new'),
    ('Procesadviseur Logistieke Dienstverlening', 'Havenbedrijf Zuidkust', 'Zuidkust', 'digital_process_business_ops', 31, (4100, 5900), 9, 4.6,
     'apply', 4, 'new'),
    ('Implementation Consultant WMS', 'Noordwind Software', 'Utrecht · hybride', 'tech_implementation', 18, (4200, 5600), None, 4.4,
     'stretch', 3, 'new'),
    ('Informatieadviseur Mobiliteit', 'Provincie Zuidkust', 'Zuidkust', 'public_sector_digital_process', 33, (4300, 6100), 16, 4.2,
     'stretch', 3, 'new'),
    ('Customer Success Manager Supply Chain', 'Routely', 'Utrecht · 1 dag kantoor', 'commercial_b2b', 44, (4000, 5200), 20, 3.9,
     'stretch', 3, 'new'),
    ('Business Analist Magazijnprocessen', 'Distributie Midden', 'Nieuwegein', 'digital_process_business_ops', 27, (4500, 6300), 7, 4.5,
     'apply', 4, 'saved'),
    ('Planner Transport & Warehousing', 'Havenstad Cargo', 'Havenstad', 'digital_process_business_ops', 15, (4200, 6000), 5, 4.7,
     'apply', 5, 'preparing'),
    ('Operations Specialist Fulfilment', 'Lumen Fulfilment', 'Remote · Europa', 'tech_implementation', None, None, 11, 4.0,
     'stretch', 3, 'ready'),
    ('Procescoördinator Magazijn', 'Rivierland Logistics', 'Tiel', 'digital_process_business_ops', 29, (3700, 5100), None, 4.1,
     'apply', 4, 'submitted'),
    ('Implementatiespecialist SaaS', 'Civic Cloud', 'Amsterdam · hybride', 'tech_implementation', 52, (4100, 5400), None, 3.8,
     'stretch', 3, 'submitted'),
    ('Accountmanager Supply Chain Software', 'Stadsplein Systemen', 'Utrecht', 'commercial_b2b', 41, (4400, 6000), None, 3.7,
     'stretch', 3, 'in_process'),
    ('Voorraadanalist', 'Datastroom Oost', 'Apeldoorn', 'digital_process_business_ops', 58, (4000, 5600), None, 3.6,
     'skip', 2, 'rejected'),
]


def seed(dsn: str) -> None:
    cache = ROOT / 'tests/fixtures/job_search_config_v2.yaml'
    tmp = Path('/tmp/career-os-demo-config.yaml')
    config = yaml.safe_load(cache.read_text(encoding='utf-8').replace('```yaml', '').replace('```', ''))
    config['target_region']['enabled'] = False  # the demo candidate searches in the Netherlands only
    tmp.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding='utf-8')
    with db.connect(dsn) as conn:
        adopt_profile_file(conn, tmp)
        conn.execute("insert into cos.runs (id, job, started_at, finished_at, status, stats) values ('demo-scan', 'radar_scan', %s, %s, 'success', '{}')",
                     (NOW - timedelta(hours=3), NOW - timedelta(hours=3) + timedelta(minutes=2)))
        for job in ('verify_liveness', 'assess_selected', 'backup', 'fetch_logos', 'scan_mail', 'backup_verify'):
            conn.execute("insert into cos.runs (id, job, started_at, finished_at, status, stats) values (%s, %s, %s, %s, 'success', '{}')",
                         (f'demo-{job}', job, NOW - timedelta(minutes=40), NOW - timedelta(minutes=39)))
        for i, (title, company, place, track, commute, salary, close, score, verdict, fit, state) in enumerate(JOBS):
            signals = {'commute_minutes': commute, 'work_mode': 'hybrid'}
            if salary:
                signals['salary_month'] = list(salary)
            if 'Remote' in place:
                signals['work_mode'] = 'remote'
            oid = conn.execute('''insert into cos.opportunities (organization_id, title, company, location, url, source, source_ref, description,
                                    closes_at, first_seen_at, last_seen_at, radar_result, radar_score, track, signals, triage, liveness, verified_at,
                                    selected_run, selected_at)
                                  values (%s, %s, %s, %s, 'https://example.org/vacature', %s, %s, %s, %s, %s, now(), 'candidate', %s, %s, %s, %s,
                                          'open', now() - interval '2 hours', 'demo-scan', now() - interval '3 hours') returning id''',
                               (organization_id(conn, company), title, company, place,
                                'government-nl' if track == 'public_sector_digital_process' else 'employer-nl', f'demo-{i}',
                                'Je plant en coördineert goederenstromen, bewaakt de voorraadnauwkeurigheid en verbetert processen met data en systemen. ' * 12,
                                NOW + timedelta(days=close) if close else None, NOW - timedelta(days=2 + i), score, track, Jsonb(signals),
                                'saved' if state not in ('new',) else 'new')).fetchone()['id']
            conn.execute('''insert into cos.assessments (opportunity_id, model, prompt_version, verdict, fit_score, summary, report)
                            values (%s, 'gpt-6.1-sol', 'fit-v2', %s, %s, %s, %s)''',
                         (oid, verdict, fit,
                          'Sterke match op planning en procesverbetering in de logistiek; specifieke ervaring met het systeem moet je laten zien.',
                          Jsonb(report(verdict, fit,
                                       'Sterke match op planning en procesverbetering in de logistiek; specifieke ervaring met het systeem moet je laten zien.',
                                       ['Je plant transport en magazijncapaciteit', 'Je vertaalt knelpunten uit de vloer naar procesverbeteringen',
                                        'Je bewaakt KPI\'s en schrijft werkinstructies'],
                                       ['CAO Logistiek, max. € 5.500 bruto per maand', '36 uur, 2 dagen thuis', 'Vast contract na een jaar'],
                                       [('MBO 4 / HBO werk- en denkniveau', True, 'met', 'MBO 4 Logistiek, 9 jaar ervaring'),
                                        ('Ervaring met planning en voorraadbeheer', True, 'partial', 'Roosters en voorraadnauwkeurigheid in het distributiecentrum'),
                                        ('Kennis van een WMS', False, 'unclear', '')],
                                       ['Geen aantoonbare ervaring met dit specifieke systeem']))))
            if state in ('preparing', 'ready', 'submitted', 'in_process', 'rejected'):
                submitted = NOW - timedelta(days=4 + i) if state in ('submitted', 'in_process', 'rejected') else None
                aid = conn.execute('insert into cos.applications (opportunity_id, stage, submitted_at) values (%s, %s, %s) returning id',
                                   (oid, state, submitted)).fetchone()['id']
                conn.execute("insert into cos.events (opportunity_id, application_id, kind, actor, summary, data) values (%s, %s, 'stage_changed', 'user', %s, %s)",
                             (oid, aid, f'→ {state}', Jsonb({'to': state})))
                if state == 'preparing':
                    conn.execute('''insert into cos.documents (kind, title, application_id, content, status, source, source_ref, notes, model)
                                    values ('letter', %s, %s, %s, 'draft', 'ai', %s, %s, 'gpt-6.1-sol')''',
                                 (f'Motivatie · {company}', aid, LETTER, f'demo-{aid}', Jsonb(['Controleer het aantal kantoordagen'])))
                if state == 'in_process':
                    conn.execute('''insert into cos.messages (provider_id, received_at, sender, subject, snippet, classification, confidence,
                                                              status, application_id, from_stage, summary, processed_at)
                                    values ('demo-mail-1', now() - interval '5 hours', 'recruitment@stadspleinsystemen.example', 'Uitnodiging kennismakingsgesprek',
                                            '', 'invitation', 0.95, 'applied', %s, 'submitted', 'Stadsplein Systemen nodigt je uit voor een gesprek', now())''', (aid,))
        conn.execute('''insert into cos.messages (provider_id, received_at, sender, subject, snippet, classification, confidence, status,
                                                  suggested_stage, application_id, summary, processed_at)
                        select 'demo-mail-2', now() - interval '1 day', 'noreply@civiccloud.example', 'Update over je sollicitatie', '', 'rejection', 0.7,
                               'review', 'rejected', a.id, 'Civic Cloud gaat mogelijk verder met andere kandidaten', now()
                        from cos.applications a join cos.opportunities o on o.id = a.opportunity_id where o.company = 'Civic Cloud' ''')
        for week in range(8):  # an applications rhythm for Koers
            for n in range(week % 3 + 1):
                o = conn.execute('''insert into cos.opportunities (title, company, source, source_ref, radar_result, track, triage, last_seen_at)
                                    values (%s, %s, 'employer-nl', %s, 'candidate', %s, 'saved', now() - %s::interval)
                                    returning id''', (*HISTORY[(week * 3 + n) % len(HISTORY)], f'hist-{week}-{n}',
                                                      ['tech_implementation', 'public_sector_digital_process', 'commercial_b2b'][n % 3],
                                                      f'{week * 7 + 20} days')).fetchone()['id']
                conn.execute("insert into cos.applications (opportunity_id, stage, submitted_at) values (%s, %s, now() - %s::interval)",
                             (o, 'rejected' if (week + n) % 2 else 'closed', f'{week * 7 + 1} days'))
        conn.execute('''insert into cos.settings (key, value) values ('profile', %s), ('ai', '{"model": "gpt-6.1-sol", "auto": "board"}'),
                        ('weekly_goal', '{"target": 5}') on conflict (key) do update set value = excluded.value''',
                     (Jsonb({'name': 'Noor Bakker', 'now': 'Teamleider Planning · Distributiecentrum Voorbeeldhaven', 'education': 'MBO 4 · Logistiek',
                             'next': 'Procescoördinator of planner in de logistiek, dagdienst, deels thuiswerken',
                             'pitch': 'Planner uit de logistiek die roosters, voorraad en processen op orde houdt en zelf tools bouwt.'}),))
        for title, skills in [('Excel-planningstool voor dienstroosters', ['Planning', 'Automation']), ('Dashboard doorlooptijd orderpicking', ['Data', 'Proces']),
                              ('Werkinstructies inkomende goederen', ['Documentatie']), ('Koppeling magazijnscanners met voorraadlijst', ['Implementation', 'API']),
                              ('Training collega\'s nieuw WMS', ['Training', 'Change']), ('Rapportage voorraadnauwkeurigheid', ['Data'])]:
            conn.execute("insert into cos.evidence (kind, title, summary, skills) values ('project', %s, %s, %s)",
                         (title, 'Eigen initiatief op de werkvloer: van probleem naar werkende oplossing, met meetbare tijdwinst.', skills))
        for title, lang in [('CV NL · december 2026', 'nl'), ('CV EN · december 2026', 'en')]:
            conn.execute("insert into cos.documents (kind, title, language, external_url, status, source, source_ref) values ('cv', %s, %s, '#', 'approved', 'demo', %s)",
                         (title, lang, title))
        conn.commit()


HISTORY = [('Teamleider Orderverwerking', 'Fulfilment Noord'), ('Onboarding Specialist', 'Tulpware'), ('Accountmanager', 'Polderdata'),
           ('Planner Inkomende Goederen', 'Omgevingsdienst Logistiek'), ('Customer Success Specialist', 'Fietsflow'),
           ('Procesmedewerker', 'Transport Duinwijk'), ('Support Engineer', 'Grachtsoft'), ('Voorraadcoördinator', 'Veiligheidsregio Kust')]


LETTER = '''Geachte heer, mevrouw,

In het distributiecentrum zie ik dagelijks wat een goed ingerichte planning oplevert: minder stilstand, kortere doorlooptijden en collega's die weten waar ze aan toe zijn. Die kant van het werk wil ik verder brengen als Planner Transport & Warehousing bij Havenstad Cargo.

Als teamleider planning stuur ik roosters en goederenstromen aan en signaleer ik waar processen haperen. Ik heb werkinstructies herschreven en een planningstool gebouwd die dubbele invoer voorkomt.

Ik wil me verder verdiepen in transportplanning op grotere schaal en neem mijn praktijkervaring en mijn neiging om dingen beter te organiseren graag mee naar uw team.

Met vriendelijke groet,

Noor Bakker'''


if __name__ == '__main__':
    import uvicorn
    from careeros.api.app import create_app
    dsn = recreate()
    seed(dsn)
    port = int(os.getenv('COS_DEMO_PORT', '8791'))
    print(f'Demo on http://127.0.0.1:{port}', flush=True)
    uvicorn.run(create_app(dsn, port=port, remote={'hosts': set(), 'users': set()}), host='127.0.0.1', port=port, log_level='warning')
