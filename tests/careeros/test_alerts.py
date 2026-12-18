from __future__ import annotations

from datetime import UTC, datetime

import httpx

from careeros import alerts, db


def test_alerts_name_the_cause_once_a_day_without_personal_data(database, monkeypatch, tmp_path):
    monkeypatch.setenv('COS_NTFY_TOPIC', 'careeros-test-topic')
    monkeypatch.setattr('careeros.worker.BACKUP_DIR', tmp_path)  # no back-up at all
    monkeypatch.setattr('careeros.offsite.recipient', lambda: None)  # never the machine's own off-site setup
    sent = []
    http = httpx.Client(transport=httpx.MockTransport(lambda r: sent.append(r) or httpx.Response(200)))
    morning = datetime(2026, 10, 5, 8, 0, tzinfo=UTC)  # 10:00 in Amsterdam, no scan today
    with db.connect(database['app']) as conn:
        for _ in range(3):
            conn.execute("insert into cos.runs (id, job, started_at, status) values (gen_random_uuid()::text, 'backup', now(), 'failed')")
        first = alerts.check(conn, http=http, now=morning)
        assert set(first['sent']) == {'scan', 'backup', 'job:backup'}
        assert alerts.check(conn, http=http, now=morning) == {'sent': []}  # once per cause per day
    assert all(r.url.path == '/careeros-test-topic' for r in sent) and len(sent) == 3
    body = b' '.join(r.content for r in sent).decode()
    assert 'radar-scan' in body and '@' not in body


def test_a_dead_ai_key_and_low_credit_alert_loudly(database, monkeypatch, tmp_path):
    from careeros import keys
    monkeypatch.setenv('COS_NTFY_TOPIC', 'careeros-test-topic')
    monkeypatch.setattr('careeros.worker.BACKUP_DIR', tmp_path)
    monkeypatch.setattr('careeros.offsite.recipient', lambda: None)
    early = datetime(2026, 10, 5, 6, 0, tzinfo=UTC)  # before the 09:30 scan check
    with db.connect(database['app']) as conn:
        conn.execute("insert into cos.ai_calls (purpose, model, status, error) values ('fit', 'm', 'auth_error', 'OpenRouter 401')")
        assert 'ai_key' in alerts.problems(conn, now=early)
        # A later successful call means the key works again (e.g. after a new key was put in place).
        conn.execute("insert into cos.ai_calls (purpose, model, status, created_at) values ('fit', 'm', 'ok', now() + interval '1 second')")
        monkeypatch.setattr(keys, 'key_status', lambda *a, **k: {'ok': True, 'remaining': 1.5})
        found = alerts.problems(conn, now=early)
        assert 'ai_key' not in found and '1.50' in found['ai_credit']
        monkeypatch.setattr(keys, 'key_status', lambda *a, **k: {'ok': False, 'detail': 'sleutel ongeldig'})
        assert 'ai_key' in alerts.problems(conn, now=early)


def test_two_degraded_scans_in_a_row_alert_and_an_ai_401_is_not_blamed_on_gmail(database, monkeypatch, tmp_path):
    monkeypatch.setattr('careeros.worker.BACKUP_DIR', tmp_path)
    monkeypatch.setattr('careeros.offsite.recipient', lambda: None)
    monkeypatch.setattr('careeros.gmail.connected', lambda: True)
    early = datetime(2026, 10, 5, 6, 0, tzinfo=UTC)
    with db.connect(database['app']) as conn:
        for day in (1, 2):
            conn.execute("insert into cos.runs (id, job, started_at, status) values (%s, 'radar_scan', now() - make_interval(days => %s), 'degraded')",
                         (f'scan-{day}', day))
        conn.execute("""insert into cos.runs (id, job, started_at, status, error)
                        values ('mail-1', 'scan_mail', now(), 'failed', 'RuntimeError: OpenRouter 401: User not found')""")
        found = alerts.problems(conn, now=early)
    assert 'scan_degraded' in found and 'gmail' not in found
