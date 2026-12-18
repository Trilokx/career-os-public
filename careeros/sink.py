"""Radar → Career OS: persist every scan directly in Postgres (opportunities, daily selection, run ledger)."""
from __future__ import annotations

from datetime import datetime

from psycopg.types.json import Jsonb

from . import db
from .organizations import organization_id

RUN_STATUS = {'SUCCESS': 'success', 'DEGRADED': 'degraded', 'FAILED': 'failed'}
SIGNAL_FIELDS = ('remote_type', 'office_requirement', 'work_location_fit', 'employer_geo', 'career_level',
                 'salary_signal', 'salary_min', 'salary_max', 'salary_currency', 'commute_minutes', 'ai_route',
                 'mission_score', 'mission_route', 'mission_family', 'mission_reasons', 'mission_gaps', 'training')


def record_scan(run_id: str, started_at: str, finished_at: str, status: str, stats: dict, jobs: list, selected: list,
                errors: list[str], dsn: str | None = None) -> dict:
    selected_ids = {j.job_id for j in selected}
    with db.connect(dsn or db.app_dsn()) as conn, conn.transaction():
        conn.execute('''insert into cos.runs (id, job, started_at, finished_at, status, stats, error)
                        values (%s, 'radar_scan', %s, %s, %s, %s, %s)
                        on conflict (id) do update set finished_at = excluded.finished_at, status = excluded.status,
                          stats = excluded.stats, error = excluded.error''',
                     (run_id, started_at, finished_at, RUN_STATUS.get(status, 'failed'), Jsonb(_jsonable(stats)),
                      '; '.join(errors) or None))
        created = 0
        for j in jobs:
            signals = {k: getattr(j, k) for k in SIGNAL_FIELDS if getattr(j, k, None) is not None}
            signals['reasons'] = list(j.classification_reasons)
            raw = j.raw_metadata or {}
            if raw.get('salary_min_month') or raw.get('salary_max_month'):
                signals['salary_month'] = [raw.get('salary_min_month'), raw.get('salary_max_month')]
            if raw.get('hybrid') is not None or raw.get('remote') is not None:
                signals['work_mode'] = 'remote' if raw.get('remote') else 'hybrid' if raw.get('hybrid') else 'office'
            row = conn.execute('''
                insert into cos.opportunities (organization_id, title, company, location, url, apply_url, source, source_ref,
                  description, posted_at, closes_at, first_seen_at, last_seen_at, radar_result, radar_reason, radar_score, track,
                  signals, ranking, raw, selected_run, selected_at)
                values (%(org)s, %(title)s, %(company)s, %(location)s, %(url)s, %(apply_url)s, %(source)s, %(ref)s,
                  %(description)s, %(posted)s, %(closes)s, %(seen)s, %(seen)s, %(result)s, %(reason)s, %(score)s, %(track)s,
                  %(signals)s, %(ranking)s, %(raw)s, %(run)s, %(selected_at)s)
                on conflict (source, source_ref) do update set
                  title = excluded.title, company = excluded.company, location = excluded.location, url = excluded.url,
                  apply_url = excluded.apply_url, description = excluded.description, last_seen_at = excluded.last_seen_at,
                  closes_at = coalesce(excluded.closes_at, cos.opportunities.closes_at),
                  radar_result = excluded.radar_result, radar_reason = excluded.radar_reason,
                  radar_score = excluded.radar_score, track = excluded.track, signals = excluded.signals,
                  ranking = excluded.ranking,
                  selected_run = coalesce(excluded.selected_run, cos.opportunities.selected_run),
                  selected_at = coalesce(excluded.selected_at, cos.opportunities.selected_at)
                returning (xmax = 0) as inserted''', {
                'org': organization_id(conn, j.company), 'title': j.title, 'company': j.company, 'location': j.location_raw,
                'url': j.canonical_url or None, 'apply_url': j.apply_url, 'source': j.source, 'ref': j.job_id,
                'description': j.description, 'posted': _timestamp(j.published_at), 'seen': finished_at,
                'closes': _timestamp((j.raw_metadata or {}).get('valid_through')),
                'result': j.filter_result, 'reason': j.filter_reason, 'score': j.priority_score, 'track': j.career_track,
                'signals': Jsonb(_jsonable(signals)), 'ranking': Jsonb(_jsonable(j.ranking_components)),
                'raw': Jsonb({'ats_provider': j.ats_provider, 'source_job_id': j.source_job_id}),
                'run': run_id if j.job_id in selected_ids else None,
                'selected_at': finished_at if j.job_id in selected_ids else None}).fetchone()
            created += row['inserted']
        # First selection is the moment a job enters your attention; record it once.
        conn.execute('''insert into cos.events (opportunity_id, kind, actor, summary, data)
                        select o.id, 'discovered', 'system', 'Geselecteerd door de radar', %s from cos.opportunities o
                        where o.selected_run = %s and not exists (
                          select 1 from cos.events e where e.opportunity_id = o.id and e.kind = 'discovered')''',
                     (Jsonb({'run': run_id}), run_id))
        return {'jobs': len(jobs), 'created': created, 'selected': len(selected_ids)}


def _timestamp(value):
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')) if value else None
    except ValueError:
        return None


def _jsonable(value):
    import json
    return json.loads(json.dumps(value, default=str))
