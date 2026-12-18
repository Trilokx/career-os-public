import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from src import cli
from src.config.loader import ConfigLoadResult
from src.storage.sqlite import JobStore


@pytest.fixture
def runtime(tmp_path, config, monkeypatch):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.delenv("CAREER_OS_SINK", raising=False)
    loaded = SimpleNamespace(result=ConfigLoadResult(config, "career-os"))
    source = SimpleNamespace(rows=[], errors=[])
    reviewed = SimpleNamespace(ids=set(), urls=set())
    monkeypatch.setattr(cli, "load_config", lambda: loaded.result)
    monkeypatch.setattr(cli, "reviewed_jobs", lambda _loaded: (reviewed.ids, reviewed.urls))
    monkeypatch.setattr(cli.AtsScrapersHostedSource, "fetch", lambda *args: source)

    def unexpected_request(*args, **kwargs):
        pytest.fail("Lifecycle tests must not contact external services")

    monkeypatch.setattr(httpx.Client, "request", unexpected_request)
    return SimpleNamespace(root=tmp_path, loaded=loaded, source=source, reviewed=reviewed)


def invoke(capsys):
    code = cli.main(["scan", "--limit", "20"])
    return code, json.loads(capsys.readouterr().out)


def last_run(root):
    store = JobStore(root / "data/jobs.db")
    try:
        return dict(store.last_run())
    finally:
        store.close()


def selected(root):
    return [row["title"] for row in json.loads((root / "data/latest_candidates.json").read_text())]


def candidate():
    return {"url": "https://example.test/jobs/implementation", "title": "AI Implementation Specialist",
            "company": "Example", "ats_type": "ashby", "ats_id": "example-job",
            "location": "Remote worldwide", "description": "workflow automation and customer onboarding"}


def test_zero_candidates_is_honest_success(runtime, capsys):
    code, result = invoke(capsys)
    assert code == 0 and result["status"] == "SUCCESS"
    assert result["candidates"] == 0 and selected(runtime.root) == []
    assert last_run(runtime.root)["status"] == "SUCCESS"
    assert "Remaining candidates: 0" in Path(result["report"]).read_text()
    snapshot = json.loads(last_run(runtime.root)["stats_json"])["criteria_snapshot"]
    assert snapshot["configuration"]["config_version"] == result["config_version"]
    assert snapshot["source"] == "career-os" and result["config_source"] == "career-os"
    assert "configuration" not in result["stats"]["criteria_snapshot"]
    assert result["stats"]["criteria_snapshot"]["sha256"] == snapshot["sha256"]


def test_source_outage_remains_visible_after_success(runtime, capsys):
    runtime.source.errors = ["simulated provider outage"]
    code, failed = invoke(capsys)
    assert code != 0 and failed["status"] == "FAILED"
    assert "All discovery sources failed" in failed["errors"][0]
    assert last_run(runtime.root)["status"] == "FAILED"
    failed_report = Path(failed["report"]).read_text()
    runtime.source.errors = []
    recovered_code, recovered = invoke(capsys)
    assert recovered_code == 0 and recovered["status"] == "SUCCESS"
    assert Path(failed["report"]).read_text() == failed_report
    assert failed["report"] != recovered["report"]
    store = JobStore(runtime.root / "data/jobs.db")
    try:
        states = dict(store.conn.execute("SELECT run_id,status FROM runs"))
        assert states == {failed["run_id"]: "FAILED", recovered["run_id"]: "SUCCESS"}
    finally:
        store.close()


def test_partial_source_failure_is_not_a_success_exit(runtime, capsys):
    runtime.source.rows = [candidate()]
    runtime.source.errors = ["simulated second provider outage"]
    code, result = invoke(capsys)
    assert result["status"] == "DEGRADED" and result["candidates"] == 1
    assert result["warnings"] == runtime.source.errors
    assert last_run(runtime.root)["status"] == "DEGRADED"
    assert code != 0


def test_career_os_unreachable_fails_loudly(runtime, capsys, monkeypatch):
    def unreachable():
        raise RuntimeError("Career OS database unavailable")
    monkeypatch.setattr(cli, "load_config", unreachable)
    code, result = invoke(capsys)
    assert code != 0 and result["status"] == "FAILED"
    assert "Career OS database unavailable" in result["errors"][0]
    assert last_run(runtime.root)["status"] == "FAILED"


def test_active_scan_lock_prevents_overlapping_run(runtime):
    with cli.run_lock(runtime.root / "state/scan.lock"):
        assert cli.main(["scan"]) == 1
    assert not (runtime.root / "data/jobs.db").exists()


def test_reviewed_jobs_do_not_starve_new_candidates(runtime, capsys):
    from src.pipeline.normalize import normalize_row

    reviewed_row = candidate()
    fresh_row = {**candidate(), "url": "https://example.test/jobs/onboarding", "ats_id": "fresh-job",
                 "title": "Customer Onboarding Specialist"}
    runtime.source.rows = [reviewed_row, fresh_row]
    runtime.reviewed.ids = {normalize_row(reviewed_row).job_id}

    code, result = invoke(capsys)

    assert code == 0 and result["stats"]["already_reviewed_skipped"] == 1
    assert selected(runtime.root) == ["Customer Onboarding Specialist"]


def test_a_profile_file_runs_without_career_os(tmp_path, config, monkeypatch):
    path = tmp_path / "profile.json"
    path.write_text(config.model_dump_json(), encoding="utf-8")
    monkeypatch.setenv("COS_CRITERIA_FILE", str(path))
    loaded = cli.load_config()
    assert loaded.source == "file" and cli.reviewed_jobs(loaded) == (set(), set())
