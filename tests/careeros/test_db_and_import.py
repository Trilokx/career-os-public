from __future__ import annotations

import psycopg
import pytest

from careeros import db


def test_migrations_are_idempotent_and_tamper_evident(database, tmp_path, monkeypatch):
    assert db.migrate(database['admin']) == []
    changed = tmp_path / 'migrations'
    changed.mkdir()
    for path in db.MIGRATIONS.glob('*.sql'):
        (changed / path.name).write_text(path.read_text(encoding='utf-8') + '\n-- edited', encoding='utf-8')
    monkeypatch.setattr(db, 'MIGRATIONS', changed)
    with pytest.raises(RuntimeError, match='changed after it was applied'):
        db.migrate(database['admin'])


def test_app_role_cannot_rewrite_history_or_schema(database):
    with db.connect(database['app']) as conn:
        conn.execute("insert into cos.events (kind, summary) values ('note', 'synthetic')")
        conn.commit()
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("update cos.events set summary = 'rewritten'")
        conn.rollback()
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute('create table cos.intruder (id int)')
