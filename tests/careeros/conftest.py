"""Career OS v2 tests run against a disposable PostgreSQL database.

Set COS_TEST_ADMIN_DSN to a superuser connection (CI provides one). Without it the tests are skipped
locally, but in CI a missing database is a failure: a green run must never mean "skipped".
"""
from __future__ import annotations

import os
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from careeros import db

ADMIN = os.getenv('COS_TEST_ADMIN_DSN')


def pytest_collection_modifyitems(config, items):
    if ADMIN:
        return
    if os.getenv('CI'):
        raise pytest.UsageError('COS_TEST_ADMIN_DSN is required in CI; Career OS tests must not be skipped.')
    skip = pytest.mark.skip(reason='Set COS_TEST_ADMIN_DSN to run Career OS database tests')
    for item in items:
        if 'tests/careeros' in str(item.fspath).replace('\\', '/'):
            item.add_marker(skip)


@pytest.fixture
def database():
    """A fresh database per test: migrated schema plus a least-privilege app role."""
    name, role, password = 'cos_test_' + uuid4().hex[:10], 'cos_test_app_' + uuid4().hex[:10], uuid4().hex
    with psycopg.connect(ADMIN, autocommit=True) as conn:
        conn.execute(sql.SQL('create database {}').format(sql.Identifier(name)))
    admin = make_conninfo(**{**conninfo_to_dict(ADMIN), 'dbname': name})
    db.migrate(admin)
    db.grant_app_role(admin, password, role=role)
    app = make_conninfo(**{**conninfo_to_dict(admin), 'user': role, 'password': password})
    try:
        yield {'admin': admin, 'app': app}
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as conn:
            conn.execute(sql.SQL('drop database {} with (force)').format(sql.Identifier(name)))
            conn.execute(sql.SQL('drop owned by {}').format(sql.Identifier(role)))
            conn.execute(sql.SQL('drop role {}').format(sql.Identifier(role)))


@pytest.fixture(autouse=True)
def isolated_ai_key(monkeypatch, tmp_path):
    """Never the machine's own OpenRouter key or a network call to check it; tests opt in to a key explicitly."""
    from careeros import alerts, keys
    monkeypatch.setattr(alerts, 'TOPIC_FILE', tmp_path / 'no-ntfy.env')  # tests that want alerts set COS_NTFY_TOPIC
    monkeypatch.setattr(keys, 'KEY_FILE', tmp_path / 'no-openrouter.env')
    monkeypatch.delenv('OPENROUTER_API_KEY', raising=False)
    monkeypatch.setattr(keys, 'key_status', lambda *a, **k: {'ok': True, 'status': 200, 'remaining': 40.0})
