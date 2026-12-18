from pathlib import Path

import httpx
import pytest

from src.config.loader import parse_and_validate
from src.pipeline.deduplicate import deduplicate
from src.pipeline.filters import apply_filters, relevance_score
from src.pipeline.normalize import canonical_key, canonicalize_url, normalize_row
from src.pipeline.remote import classify_remote
from src.sources import ats_scrapers_source as source_module
from src.sources.ats_scrapers_source import AtsScrapersHostedSource
from src.storage.sqlite import JobStore, row_to_job


def test_profile_file_validates_and_old_notion_profiles_read_as_career_os(config, tmp_path):
    from src.config.loader import load_file
    path = tmp_path / "profile.json"
    path.write_text(config.model_dump_json(), encoding="utf-8")
    loaded = load_file(path)
    assert loaded.source == "file" and loaded.config.config_version == config.config_version
    old = config.model_dump(mode="json") | {"source_of_truth": "notion"}
    assert type(config).model_validate(old).source_of_truth == "career-os"


def test_validation_rejects_missing_fields():
    with pytest.raises(ValueError):
        parse_and_validate("config_version: 1")


def test_url_and_normalization():
    assert canonicalize_url("HTTPS://Example.com/job/1/?utm_source=x&b=2") == "https://example.com/job/1?b=2"
    job = normalize_row({"url": "https://x.test/1", "title": "Ops", "company": "X", "ats_type": "lever", "ats_id": "1", "location": "Remote worldwide", "is_remote": True})
    assert job.remote_type == "worldwide"
    assert job.source_job_id == "1"
    assert canonical_key("  Acme, Inc. ", "AI / Operations", "https://x.test/a?utm_source=z") == "acme inc|ai operations|https://x.test/a"


@pytest.mark.parametrize(("location", "description", "flag", "expected"), [
    ("Remote", "Work from anywhere", True, "worldwide"),
    ("Remote - US", "Must be based in the United States", True, "country_locked"),
    ("Hybrid", "Two days in office", False, "hybrid"),
    ("Remote, East Coast", "multiple countries", True, "country_locked"),
    ("Remote", "Technical Customer Success Manager - Americas", True, "region_locked"),
    ("Anywhere In South America", "remote", True, "region_locked"),
    ("London", "work from anywhere", None, "unknown"),
    ("", "", None, "unknown"),
])
def test_remote_classification(location, description, flag, expected):
    assert classify_remote(location, description, flag)[0] == expected


def test_filters_and_relevance(config):
    candidate = normalize_row({"url": "https://x.test/a", "title": "AI Implementation Specialist", "company": "X", "ats_type": "ashby", "ats_id": "a", "location": "Worldwide remote", "description": "workflow automation and customer onboarding"})
    assert relevance_score(candidate, config) > 1.5
    assert apply_filters(candidate, config).filter_result == "candidate"
    onsite = normalize_row({"url": "https://x.test/b", "title": "AI Operations", "company": "X", "ats_type": "ashby", "ats_id": "b", "location": "Hybrid", "description": "office"})
    assert apply_filters(onsite, config).filter_result == "structural_reject"
    no_official_url = normalize_row({"title": "AI Implementation Specialist", "company": "X", "ats_type": "ashby", "ats_id": "c", "location": "Worldwide remote", "description": "workflow automation and customer onboarding"})
    assert apply_filters(no_official_url, config).filter_result == "candidate"


def test_deduplication():
    one = normalize_row({"url": "https://x.test/a?utm_source=z", "title": "Ops", "company": "X", "ats_type": "lever", "ats_id": "7", "location": "Remote"})
    two = normalize_row({"url": "https://x.test/a", "title": "Ops", "company": "X", "ats_type": "lever", "ats_id": "7", "location": "Remote"})
    unique, aliases = deduplicate([one, two])
    assert len(unique) == 1 and aliases[0][2] == "source_job_id"


def test_deduplication_is_order_independent():
    one = normalize_row({"url": "https://x.test/a", "title": "AI Operations", "company": "Acme", "ats_type": "lever", "ats_id": "1", "location": "Remote"})
    two = normalize_row({"url": "https://x.test/b", "title": "AI Operations Manager", "company": "Acme", "ats_type": "lever", "ats_id": "2", "location": "Remote"})
    forward = deduplicate([one, two])
    reverse = deduplicate([two, one])
    assert [job.job_id for job in forward[0]] == [job.job_id for job in reverse[0]]
    assert forward[1] == reverse[1]


def test_sqlite_upsert_is_idempotent(tmp_path: Path, config):
    job = normalize_row({"url": "https://x.test/a", "title": "AI Operations", "company": "X", "ats_type": "ashby", "ats_id": "a", "location": "Worldwide"})
    store = JobStore(tmp_path / "jobs.db")
    assert store.upsert(job, config.config_version) == "added"
    assert store.upsert(job, config.config_version) == "updated"
    assert store.conn.execute("select count(*) from jobs").fetchone()[0] == 1
    assert store.conn.execute("select count(*) from occurrences").fetchone()[0] == 1
    store.close()


def test_run_has_durable_terminal_state(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.begin_run("mac-test", "2026-08-26", "2026-08-26T08:00:00+00:00", "1.1", "career-os")
    store.finish_run("mac-test", "DEGRADED", "2026-08-26T08:01:00+00:00", {"raw_candidates": 1}, ["source issue"], [])
    row = store.last_run()
    assert row is not None and row["status"] == "DEGRADED" and row["completed_at"] is not None
    store.close()


def test_one_source_failure_degrades_without_discarding_other_source(monkeypatch, config):
    class FakeHttpClient:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def get(self, url):
            return httpx.Response(200, request=httpx.Request("GET", url), json={
                "by_ats": {"ashby": {"parquet": "bad"}, "greenhouse": {"parquet": "good"}}
            })

    class FakeDuckConnection:
        description = [("title",), ("company",)]

        def execute(self, _query, params=None):
            if params and params[0] == "bad":
                raise RuntimeError("simulated provider outage")
            return self

        def fetchall(self):
            return [("AI Operations", "Acme")]

    monkeypatch.setattr(source_module.httpx, "Client", lambda **_: FakeHttpClient())
    monkeypatch.setattr(source_module.duckdb, "connect", lambda **_: FakeDuckConnection())
    monkeypatch.setattr(source_module.time, "sleep", lambda _: None)
    result = AtsScrapersHostedSource().fetch(config, limit=1)
    assert result.rows == [{"title": "AI Operations", "company": "Acme"}]
    assert len(result.errors) == 1 and result.errors[0].startswith("ashby:")


def test_jobstore_additively_migrates_old_jobs_table(tmp_path: Path):
    import sqlite3
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE jobs (
      job_id TEXT PRIMARY KEY, canonical_url TEXT, apply_url TEXT, source TEXT,
      ats_provider TEXT, company TEXT, title TEXT, description TEXT, location_raw TEXT,
      country TEXT, region TEXT, remote_type TEXT, remote_evidence_json TEXT,
      employment_type TEXT, salary_min REAL, salary_max REAL, salary_currency TEXT,
      published_at TEXT, updated_at TEXT, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
      source_job_id TEXT, raw_metadata_json TEXT, config_version TEXT NOT NULL,
      filter_result TEXT, filter_reason TEXT, relevance_score REAL, latest_status TEXT
    );
    """)
    conn.execute("""
    INSERT INTO jobs(job_id,canonical_url,source,ats_provider,company,title,first_seen,last_seen,config_version,filter_result)
    VALUES('old-job','https://example.test/old','test','test','Example','Old Role','2026-01-01','2026-01-01','1.9','candidate')
    """)
    conn.commit()
    conn.close()
    store = JobStore(path)
    columns = {row[1] for row in store.conn.execute("PRAGMA table_info(jobs)")}
    row = store.conn.execute("SELECT * FROM jobs WHERE job_id='old-job'").fetchone()
    job = row_to_job(row)
    store.close()
    assert {"career_track", "career_level", "priority_score", "classification_json"} <= columns
    assert job.career_track == "unknown" and job.pipeline_outcome == "pending"
