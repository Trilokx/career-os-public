from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.storage.sqlite import JobStore


def test_runs_stuck_on_started_are_abandoned_when_the_next_run_begins(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    old = (datetime.now(UTC) - timedelta(hours=5)).isoformat()
    store.begin_run("killed", "2026-10-03", old)
    store.begin_run("recent", "2026-10-03", (datetime.now(UTC) - timedelta(minutes=30)).isoformat())
    store.begin_run("today", "2026-10-04", datetime.now(UTC).isoformat())
    status = {r["run_id"]: r["status"] for r in store.conn.execute("select run_id, status from runs")}
    assert status == {"killed": "ABANDONED", "recent": "STARTED", "today": "STARTED"}
