"""A fictional Career OS for screenshots and demos: its own database, made-up employers and a made-up candidate.

    python scripts/demo.py            # (re)create the demo database and serve it on http://127.0.0.1:8791 (COS_DEMO_PORT changes the port)

Nothing here touches the real Career OS data; the demo lives in a separate database (career_os_demo) in the same
PostgreSQL instance and the server binds to localhost only. The demo data is English and fictional.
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
CANDIDATE = 'Alex Morgan'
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
            'strengths': ['Years of planning and team-lead experience', 'Builds their own spreadsheet and Python tools'], 'risks': risks,
            'level_fit': 'match', 'work_mode': '2 days remote', 'salary_note': 'Pay not stated', 'check_before_applying': ['Number of office days']}


# title, company, place, track, commute, salary, days to close, radar score, verdict, fit, stage/triage
JOBS = [
    ('Process Improvement Lead', 'Harbor Health', 'Riverton', 'public_sector_digital_process', 24, (4600, 6200), 12, 4.9,
     'apply', 4, 'new'),
    ('Supply Chain Analyst', 'Rivermark Retail', 'Riverton', 'digital_process_business_ops', 31, (4200, 5800), 9, 4.6,
     'apply', 4, 'new'),
    ('Implementation Consultant', 'Summit Software', 'Riverton · hybrid', 'tech_implementation', 18, (4500, 6200), None, 4.4,
     'stretch', 3, 'new'),
    ('Business Analyst', 'Brightline Media', 'Riverton', 'digital_process_business_ops', 33, (4300, 5900), 16, 4.2,
     'stretch', 3, 'new'),
    ('Customer Success Manager, Supply Chain', 'Routely', 'Riverton · 1 day on site', 'commercial_b2b', 44, (4200, 5600), 20, 3.9,
     'stretch', 3, 'new'),
    ('Business Process Specialist', 'Cobalt Systems', 'Riverton', 'digital_process_business_ops', 27, (4500, 6200), 7, 4.5,
     'apply', 4, 'saved'),
    ('Operations Planner, Transport & Warehousing', 'Northwind Logistics', 'Riverton', 'digital_process_business_ops', 15, (4600, 6400), 5, 4.7,
     'apply', 5, 'preparing'),
    ('Operations Specialist, Fulfilment', 'Lumen Fulfilment', 'Remote · Europe', 'tech_implementation', None, None, 11, 4.0,
     'stretch', 3, 'ready'),
    ('Warehouse Process Coordinator', 'Lakeside Systems', 'Riverton', 'digital_process_business_ops', 29, (4000, 5400), None, 4.1,
     'apply', 4, 'submitted'),
    ('SaaS Implementation Specialist', 'Civic Cloud', 'Riverton · hybrid', 'tech_implementation', 52, (4200, 5400), None, 3.8,
     'stretch', 3, 'submitted'),
    ('Account Manager, Supply Chain Software', 'Cobalt Systems', 'Riverton', 'commercial_b2b', 41, (4400, 6000), None, 3.7,
     'stretch', 3, 'in_process'),
    ('Inventory Analyst', 'Northwind Logistics', 'Riverton', 'digital_process_business_ops', 58, (4000, 5500), None, 3.6,
     'skip', 2, 'rejected'),
]


def seed(dsn: str) -> None:
    cache = ROOT / 'tests/fixtures/job_search_config_v2.yaml'
    tmp = Path('/tmp/career-os-demo-config.yaml')
    config = yaml.safe_load(cache.read_text(encoding='utf-8').replace('```yaml', '').replace('```', ''))
    config['target_region']['enabled'] = False  # the demo candidate searches locally only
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
                                  values (%s, %s, %s, %s, 'https://jobs.example.test/vacancies/demo', %s, %s, %s, %s, %s, now(), 'candidate', %s, %s, %s, %s,
                                          'open', now() - interval '2 hours', 'demo-scan', now() - interval '3 hours') returning id''',
                               (organization_id(conn, company), title, company, place,
                                'government-nl' if track == 'public_sector_digital_process' else 'employer-nl', f'demo-{i}',
                                'You plan and coordinate goods flows, monitor inventory accuracy and improve processes with data and systems. ' * 12,
                                NOW + timedelta(days=close) if close else None, NOW - timedelta(days=2 + i), score, track, Jsonb(signals),
                                'saved' if state not in ('new',) else 'new')).fetchone()['id']
            summary = 'Strong match on planning and process improvement in logistics; show specific experience with the warehouse system.'
            conn.execute('''insert into cos.assessments (opportunity_id, model, prompt_version, verdict, fit_score, summary, report)
                            values (%s, 'gpt-6.1-sol', 'fit-v2', %s, %s, %s, %s)''',
                         (oid, verdict, fit, summary,
                          Jsonb(report(verdict, fit, summary,
                                       ['Plan transport and warehouse capacity', 'Turn floor bottlenecks into process improvements',
                                        'Track KPIs and write work instructions'],
                                       ['36 hours per week', '2 days remote', 'Permanent contract after one year'],
                                       [("Bachelor's-level analytical skills", True, 'met', "Bachelor's in Logistics, 9 years of experience"),
                                        ('Planning and inventory experience', True, 'partial', 'Schedules and stock accuracy in a regional distribution center'),
                                        ('Warehouse system knowledge', False, 'unclear', '')],
                                       ['No demonstrated experience with this specific system']))))
            if state in ('preparing', 'ready', 'submitted', 'in_process', 'rejected'):
                submitted = NOW - timedelta(days=4 + i) if state in ('submitted', 'in_process', 'rejected') else None
                aid = conn.execute('insert into cos.applications (opportunity_id, stage, submitted_at) values (%s, %s, %s) returning id',
                                   (oid, state, submitted)).fetchone()['id']
                conn.execute("insert into cos.events (opportunity_id, application_id, kind, actor, summary, data) values (%s, %s, 'stage_changed', 'user', %s, %s)",
                             (oid, aid, f'→ {state}', Jsonb({'to': state})))
                if state == 'preparing':
                    conn.execute('''insert into cos.documents (kind, title, application_id, content, status, source, source_ref, notes, model)
                                    values ('letter', %s, %s, %s, 'draft', 'ai', %s, %s, 'gpt-6.1-sol')''',
                                 (f'Motivation · {company}', aid, LETTER, f'demo-{aid}', Jsonb(['Check the number of office days'])))
                if state == 'in_process':
                    conn.execute('''insert into cos.messages (provider_id, received_at, sender, subject, snippet, classification, confidence,
                                                              status, application_id, from_stage, summary, processed_at)
                                    values ('demo-mail-1', now() - interval '5 hours', 'recruitment@cobaltsystems.example', 'Interview invitation',
                                            '', 'invitation', 0.95, 'applied', %s, 'submitted', 'Cobalt Systems invited you to an interview', now())''', (aid,))
        conn.execute('''insert into cos.messages (provider_id, received_at, sender, subject, snippet, classification, confidence, status,
                                                  suggested_stage, application_id, summary, processed_at)
                        select 'demo-mail-2', now() - interval '1 day', 'noreply@civiccloud.example', 'Update on your application', '', 'rejection', 0.7,
                               'review', 'rejected', a.id, 'Civic Cloud may be moving forward with other candidates', now()
                        from cos.applications a join cos.opportunities o on o.id = a.opportunity_id where o.company = 'Civic Cloud' ''')
        for week in range(8):  # an application rhythm for Insights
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
                     (Jsonb({'name': CANDIDATE, 'now': 'Planning Team Lead · Regional Distribution Center', 'education': "Bachelor's · Logistics",
                             'next': 'Process coordinator or planner in logistics, day shift, partly remote',
                             'pitch': 'Operations planner who keeps schedules, inventory and processes in order, and builds their own tools.'}),))
        for title, skills in [('Spreadsheet planning tool for shift schedules', ['Planning', 'Automation']),
                              ('Order-picking lead-time dashboard', ['Data', 'Process']),
                              ('Inbound goods work instructions', ['Documentation']),
                              ('Warehouse scanner to stock-list integration', ['Implementation', 'API']),
                              ('Training colleagues on the new warehouse system', ['Training', 'Change']),
                              ('Inventory accuracy report', ['Data'])]:
            conn.execute("insert into cos.evidence (kind, title, summary, skills) values ('project', %s, %s, %s)",
                         (title, 'Self-started initiative on the floor: from problem to working solution with measurable time saved.', skills))
        for title, lang in [('Resume · October 2026', 'en'), ('Resume, one page · October 2026', 'en')]:
            conn.execute("insert into cos.documents (kind, title, language, external_url, status, source, source_ref) values ('cv', %s, %s, '#', 'approved', 'demo', %s)",
                         (title, lang, title))
        conn.commit()


HISTORY = [('Order Processing Team Lead', 'Northlight Fulfilment'), ('Onboarding Specialist', 'Fernway'),
           ('Account Manager', 'Meadow Data'), ('Inbound Goods Planner', 'Regional Logistics Agency'),
           ('Customer Success Specialist', 'Bikeflow'), ('Process Associate', 'Dune Transport'),
           ('Support Engineer', 'Canal Software'), ('Inventory Coordinator', 'Coastal Safety Region')]


LETTER = '''Dear Hiring Manager,

On the warehouse floor I see every day what well-organised planning delivers: less downtime, shorter lead times and colleagues who know what to expect. I want to take that further as Operations Planner, Transport & Warehousing at Northwind Logistics.

As planning team lead I steer schedules and goods flows and spot where processes stall. I have rewritten work instructions and built a planning tool that prevents duplicate entry.

I want to deepen my transport planning skills at a larger scale and bring my practical experience and my habit of organising things better to your team.

Sincerely,

Alex Morgan'''


if __name__ == '__main__':
    import uvicorn
    from careeros.api.app import create_app
    dsn = recreate()
    seed(dsn)
    port = int(os.getenv('COS_DEMO_PORT', '8791'))
    print(f'Demo on http://127.0.0.1:{port}', flush=True)
    uvicorn.run(create_app(dsn, port=port, remote={'hosts': set(), 'users': set()}), host='127.0.0.1', port=port, log_level='warning')
