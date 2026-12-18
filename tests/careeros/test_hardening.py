"""Self-healing morning scan and secret-free logs."""
from __future__ import annotations

from datetime import UTC, datetime

from careeros import db, worker
from careeros.logs import redact

FAKE_KEY = 'sk-or-v1-' + 'x' * 40  # a made-up key: tests never contain real secrets


def test_a_missed_morning_scan_is_started_by_the_worker(database):
    morning, late = datetime(2026, 11, 17, 7, 0, tzinfo=UTC), datetime(2026, 11, 17, 9, 0, tzinfo=UTC)  # 08:00 and 10:00 Amsterdam
    kicked = []
    with db.connect(database['app']) as conn:
        assert not worker.radar_catchup_pending(conn, now=morning, running=lambda: False)  # too early: launchd's turn
        assert not worker.radar_catchup_pending(conn, now=late, running=lambda: True)  # a scan is running
        assert worker.radar_catchup_pending(conn, now=late, running=lambda: False)
        assert worker.radar_catchup(conn, kick=lambda: kicked.append(1)) == {'started': worker.RADAR_LABEL} and kicked == [1]
        conn.execute("insert into cos.runs (id, job, started_at, status) values ('scan-today', 'radar_scan', %s, 'success')", (late,))
        assert not worker.radar_catchup_pending(conn, now=late, running=lambda: False)


def test_logs_never_carry_secrets():
    clean = redact(f'POST failed Authorization: Bearer {FAKE_KEY} key=abcdefghijklmnopqrstu')
    assert FAKE_KEY not in clean and 'abcdefghijklmnop' not in clean and 'Bearer ***' in clean
