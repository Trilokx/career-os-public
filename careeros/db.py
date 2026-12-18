from __future__ import annotations

import hashlib
import json
import os
import secrets
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = Path(__file__).parent / 'migrations'
# Private runtime file shared with the existing Postgres container (created by the v1 app, mode 0600).
RUNTIME = ROOT / 'state/career-os/runtime.json'
APP_ROLE = 'cos_app'


def _runtime() -> dict:
    return json.loads(RUNTIME.read_text())


def admin_dsn() -> str:
    if os.getenv('COS_ADMIN_DATABASE_URL'):
        return os.environ['COS_ADMIN_DATABASE_URL']
    c = _runtime()
    return f"postgresql://career_os:{c['password']}@127.0.0.1:{c['port']}/career_os"


def app_dsn() -> str:
    if os.getenv('COS_DATABASE_URL'):
        return os.environ['COS_DATABASE_URL']
    c = _runtime()
    if 'cos_app_password' not in c:
        c['cos_app_password'] = secrets.token_urlsafe(32)
        RUNTIME.write_text(json.dumps(c))
        RUNTIME.chmod(0o600)
    return f"postgresql://{APP_ROLE}:{c['cos_app_password']}@127.0.0.1:{c['port']}/career_os"


@contextmanager
def connect(dsn: str):
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        yield conn


def migrate(dsn: str) -> list[str]:
    """Apply pending migrations in order. A changed, already-applied migration is an error, never re-run."""
    applied = []
    with connect(dsn) as conn:
        conn.execute('create schema if not exists cos')
        conn.execute('''create table if not exists cos.schema_migrations (
                          version text primary key, checksum text not null, applied_at timestamptz not null default now())''')
        done = {r['version']: r['checksum'] for r in conn.execute('select version, checksum from cos.schema_migrations')}
        for path in sorted(MIGRATIONS.glob('*.sql')):
            body = path.read_text(encoding='utf-8')
            checksum = hashlib.sha256(body.encode()).hexdigest()
            if path.stem in done:
                if done[path.stem] != checksum:
                    raise RuntimeError(f'Migration {path.stem} changed after it was applied; add a new migration instead.')
                continue
            with conn.transaction():
                conn.execute(body)
                conn.execute('insert into cos.schema_migrations (version, checksum) values (%s, %s)', (path.stem, checksum))
            applied.append(path.stem)
    return applied


def grant_app_role(admin: str, password: str, role: str = APP_ROLE) -> None:
    """Least privilege: read/write data, append-only events, no DDL, no deletes."""
    with connect(admin) as conn:
        if not conn.execute('select 1 from pg_roles where rolname = %s', (role,)).fetchone():
            conn.execute(sql.SQL('create role {} login password {}').format(sql.Identifier(role), sql.Literal(password)))
        else:
            conn.execute(sql.SQL('alter role {} password {}').format(sql.Identifier(role), sql.Literal(password)))
        r = sql.Identifier(role)
        conn.execute(sql.SQL('grant usage on schema cos to {}').format(r))
        conn.execute(sql.SQL('grant select, insert, update on all tables in schema cos to {}').format(r))
        conn.execute(sql.SQL('grant usage on all sequences in schema cos to {}').format(r))
        conn.execute(sql.SQL('revoke insert, update on cos.schema_migrations from {}').format(r))
        conn.execute(sql.SQL('revoke update on cos.events from {}').format(r))
        conn.execute(sql.SQL('revoke update on cos.document_revisions from {}').format(r))


def setup() -> list[str]:
    from psycopg.conninfo import conninfo_to_dict
    applied = migrate(admin_dsn())
    if not os.getenv('COS_DATABASE_URL'):
        grant_app_role(admin_dsn(), conninfo_to_dict(app_dsn())['password'])
    return applied
