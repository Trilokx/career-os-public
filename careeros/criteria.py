"""Search criteria live in Career OS (versioned rows in cos.criteria); the radar reads them from here."""
from __future__ import annotations

import json
from pathlib import Path

import yaml
from psycopg.types.json import Jsonb

from src.config.models import JobSearchConfig
from src.config.loader import ConfigLoadResult

from . import db


def latest(conn) -> dict | None:
    row = conn.execute('select version, config from cos.criteria order by version desc limit 1').fetchone()
    return row


def load_criteria(dsn: str | None = None) -> ConfigLoadResult:
    with db.connect(dsn or db.app_dsn()) as conn:
        row = latest(conn)
    if not row:
        raise RuntimeError('Geen criteria in Career OS.')
    return ConfigLoadResult(JobSearchConfig.model_validate(row['config']), 'career-os')


def adopt_profile_file(conn, cache: Path) -> dict:
    """Take a search profile from a YAML file as a new version when it differs from the latest (setup, demo)."""
    config = json.loads(json.dumps(yaml.safe_load(cache.read_text(encoding='utf-8')), default=str))
    JobSearchConfig.model_validate(config)
    current = latest(conn)
    if current and current['config'] == config:
        return {'criteria_version': current['version'], 'changed': False}
    row = conn.execute("insert into cos.criteria (actor, note, config) values ('import', %s, %s) returning version",
                       (f"Overgenomen uit bestand v{config.get('config_version')}", Jsonb(config))).fetchone()
    return {'criteria_version': row['version'], 'changed': True}


def reviewed(dsn: str | None = None) -> tuple[set[str], set[str]]:
    """Radar job ids and URLs you already decided on (triage or an application); they must not refill the daily review."""
    with db.connect(dsn or db.app_dsn()) as conn:
        rows = conn.execute('''select o.source_ref, o.url from cos.opportunities o
                               where o.triage <> 'new' or exists (select 1 from cos.applications a where a.opportunity_id = o.id)''').fetchall()
    return {r['source_ref'] for r in rows}, {r['url'] for r in rows if r['url']}
