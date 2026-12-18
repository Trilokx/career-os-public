from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from src.pipeline.models import NormalizedJob


class JobStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._schema()

    def _schema(self) -> None:
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
          job_id TEXT PRIMARY KEY, canonical_url TEXT, apply_url TEXT, source TEXT,
          ats_provider TEXT, company TEXT, title TEXT, description TEXT, location_raw TEXT,
          country TEXT, region TEXT, remote_type TEXT, remote_evidence_json TEXT,
          employment_type TEXT, salary_min REAL, salary_max REAL, salary_currency TEXT,
          published_at TEXT, updated_at TEXT, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
          source_job_id TEXT, raw_metadata_json TEXT, config_version TEXT NOT NULL,
          filter_result TEXT, filter_reason TEXT, relevance_score REAL, latest_status TEXT,
          pipeline_outcome TEXT, ai_route TEXT, priority_score REAL, ranking_json TEXT, career_track TEXT, career_level TEXT,
          office_requirement TEXT, work_location_fit TEXT, employer_geo TEXT,
          region_strategic_value TEXT, salary_signal TEXT, classification_json TEXT
        );
        CREATE INDEX IF NOT EXISTS jobs_source_id ON jobs(ats_provider, source_job_id);
        CREATE INDEX IF NOT EXISTS jobs_url ON jobs(canonical_url);
        CREATE TABLE IF NOT EXISTS occurrences (
          id INTEGER PRIMARY KEY, job_id TEXT NOT NULL, source TEXT NOT NULL,
          source_job_id TEXT, seen_at TEXT NOT NULL, raw_metadata_json TEXT,
          UNIQUE(job_id, source, source_job_id)
        );
        CREATE TABLE IF NOT EXISTS aliases (
          alias_job_id TEXT PRIMARY KEY, canonical_job_id TEXT NOT NULL, reason TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS runs (
          run_id TEXT PRIMARY KEY, run_date TEXT, status TEXT NOT NULL, started_at TEXT NOT NULL,
          completed_at TEXT, config_version TEXT, config_source TEXT, stats_json TEXT,
          warnings_json TEXT, errors_json TEXT, notion_run_page_id TEXT
        );
        CREATE TABLE IF NOT EXISTS ai_decisions (
          id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, job_id TEXT NOT NULL,
          layer TEXT NOT NULL, model_provider TEXT NOT NULL, model_name TEXT NOT NULL,
          model_version TEXT, prompt_version TEXT NOT NULL, schema_version TEXT NOT NULL,
          decided_at TEXT NOT NULL, input_hash TEXT NOT NULL, decision_json TEXT NOT NULL,
          confidence REAL, latency_ms INTEGER, usage_json TEXT, provider_cost_usd REAL,
          shadow_mode INTEGER NOT NULL DEFAULT 1, error TEXT,
          UNIQUE(layer, job_id, model_provider, model_name, prompt_version, schema_version, input_hash)
        );
        CREATE INDEX IF NOT EXISTS ai_decisions_job ON ai_decisions(job_id, layer, decided_at DESC);
        CREATE INDEX IF NOT EXISTS ai_decisions_run ON ai_decisions(run_id, layer);
        CREATE TABLE IF NOT EXISTS ai_calls (
          id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, job_id TEXT NOT NULL,
          layer TEXT NOT NULL, model_provider TEXT NOT NULL, model_name TEXT NOT NULL,
          model_version TEXT, prompt_version TEXT NOT NULL, schema_version TEXT NOT NULL,
          decided_at TEXT NOT NULL, input_hash TEXT NOT NULL, decision_json TEXT NOT NULL,
          confidence REAL, latency_ms INTEGER, usage_json TEXT, provider_cost_usd REAL,
          shadow_mode INTEGER NOT NULL DEFAULT 1, error TEXT
        );
        CREATE INDEX IF NOT EXISTS ai_calls_run ON ai_calls(run_id, layer);
        CREATE INDEX IF NOT EXISTS ai_calls_time ON ai_calls(decided_at DESC, layer);
        CREATE TABLE IF NOT EXISTS ai_evaluations (
          id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, layer TEXT NOT NULL,
          run_id TEXT, dataset_hash TEXT NOT NULL, metrics_json TEXT NOT NULL, notes TEXT
        );
        """)
        run_columns = {row[1] for row in self.conn.execute("PRAGMA table_info(runs)")}
        for name, definition in {
            "run_date": "TEXT",
            "status": "TEXT NOT NULL DEFAULT 'FAILED'",
            "errors_json": "TEXT",
            "notion_run_page_id": "TEXT",
        }.items():
            if name not in run_columns:
                self.conn.execute(f"ALTER TABLE runs ADD COLUMN {name} {definition}")
        job_columns = {row[1] for row in self.conn.execute("PRAGMA table_info(jobs)")}
        for name, definition in {
            "pipeline_outcome": "TEXT", "ai_route": "TEXT", "priority_score": "REAL",
            "ranking_json": "TEXT",
            "career_track": "TEXT",
            "career_level": "TEXT",
            "office_requirement": "TEXT",
            "work_location_fit": "TEXT",
            "employer_geo": "TEXT",
            "region_strategic_value": "TEXT",
            "salary_signal": "TEXT",
            "classification_json": "TEXT",
        }.items():
            if name not in job_columns:
                self.conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")
        self.conn.execute("CREATE INDEX IF NOT EXISTS jobs_priority ON jobs(filter_result, priority_score DESC)")
        call_count = self.conn.execute("SELECT COUNT(*) FROM ai_calls").fetchone()[0]
        decision_count = self.conn.execute("SELECT COUNT(*) FROM ai_decisions").fetchone()[0]
        if call_count == 0 and decision_count > 0:
            self.conn.execute("""
            INSERT INTO ai_calls(
              run_id,job_id,layer,model_provider,model_name,model_version,prompt_version,schema_version,
              decided_at,input_hash,decision_json,confidence,latency_ms,usage_json,provider_cost_usd,shadow_mode,error
            )
            SELECT run_id,job_id,layer,model_provider,model_name,model_version,prompt_version,schema_version,
                   decided_at,input_hash,decision_json,confidence,latency_ms,usage_json,provider_cost_usd,shadow_mode,error
            FROM ai_decisions
            """)
        self.conn.commit()

    def begin_run(self, run_id: str, run_date: str, started_at: str, config_version: str | None = None,
                  config_source: str | None = None) -> None:
        # A run that was killed never reaches a final status; after three hours it is abandoned, not still running.
        cutoff = (datetime.fromisoformat(started_at) - timedelta(hours=3)).isoformat()
        self.conn.execute("UPDATE runs SET status='ABANDONED' WHERE status='STARTED' AND completed_at IS NULL AND started_at < ?", (cutoff,))
        self.conn.execute(
            """INSERT INTO runs(run_id,run_date,status,started_at,config_version,config_source)
               VALUES(?,?,?,?,?,?)""",
            (run_id, run_date, "STARTED", started_at, config_version, config_source),
        )
        self.conn.commit()

    def set_run_config(self, run_id: str, config_version: str, config_source: str, *, criteria_snapshot: dict | None = None) -> None:
        row=self.conn.execute('select stats_json,status,completed_at from runs where run_id=?',(run_id,)).fetchone()
        if row is None:raise ValueError('Unknown discovery run')
        if row['status']!='STARTED' or row['completed_at']:raise ValueError('Completed run configuration cannot be backfilled')
        stats=json.loads(row['stats_json'] or '{}')
        previous=stats.get('criteria_snapshot')
        if previous and criteria_snapshot!=previous:raise ValueError('Loaded run criteria cannot be replaced')
        if criteria_snapshot:
            from src.config.provenance import valid_loaded_snapshot
            if not valid_loaded_snapshot(criteria_snapshot) or criteria_snapshot['configuration']['config_version']!=config_version or criteria_snapshot['source']!=config_source:
                raise ValueError('Run criteria do not match loaded configuration')
            stats['criteria_snapshot']=criteria_snapshot
        self.conn.execute("UPDATE runs SET config_version=?, config_source=?,stats_json=? WHERE run_id=?", (config_version, config_source,json.dumps(stats),run_id))
        self.conn.commit()

    def finish_run(self, run_id: str, status: str, completed_at: str, stats: dict, warnings: list[str],
                   errors: list[str], notion_run_page_id: str | None = None) -> None:
        row=self.conn.execute('select stats_json from runs where run_id=?',(run_id,)).fetchone()
        previous=json.loads(row['stats_json'] or '{}').get('criteria_snapshot') if row else None
        if not previous and stats.get('criteria_snapshot'):
            raise ValueError('Run criteria must be captured while loading, not backfilled at completion')
        if previous:
            if stats.get('criteria_snapshot',previous)!=previous:raise ValueError('Loaded run criteria cannot be replaced')
            stats={**stats,'criteria_snapshot':previous}
        self.conn.execute(
            """UPDATE runs SET status=?, completed_at=?, stats_json=?, warnings_json=?, errors_json=?,
               notion_run_page_id=COALESCE(?, notion_run_page_id) WHERE run_id=?""",
            (status, completed_at, json.dumps(stats), json.dumps(warnings), json.dumps(errors), notion_run_page_id, run_id),
        )
        self.conn.commit()

    def last_run(self) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM runs ORDER BY started_at DESC LIMIT 1").fetchone()

    def upsert(self, job: NormalizedJob, config_version: str) -> str:
        now = datetime.now(UTC).isoformat()
        existed = self.conn.execute("SELECT 1 FROM jobs WHERE job_id=?", (job.job_id,)).fetchone() is not None
        classification = {
            "commute_minutes": job.commute_minutes,
            "career_track": job.career_track,
            "career_level": job.career_level,
            "office_requirement": job.office_requirement,
            "work_location_fit": job.work_location_fit,
            "employer_geo": job.employer_geo,
            "region_strategic_value": job.region_strategic_value,
            "salary_signal": job.salary_signal,
            "classification_reasons": job.classification_reasons,
        }
        values = {
            "job_id": job.job_id, "canonical_url": job.canonical_url, "apply_url": job.apply_url,
            "source": job.source, "ats_provider": job.ats_provider, "company": job.company,
            "title": job.title, "description": job.description, "location_raw": job.location_raw,
            "country": job.country, "region": job.region, "remote_type": job.remote_type,
            "remote_evidence_json": json.dumps(job.remote_evidence), "employment_type": job.employment_type,
            "salary_min": job.salary_min, "salary_max": job.salary_max, "salary_currency": job.salary_currency,
            "published_at": job.published_at, "updated_at": job.updated_at, "first_seen": now, "last_seen": now,
            "source_job_id": job.source_job_id, "raw_metadata_json": json.dumps(job.raw_metadata, default=str),
            "config_version": config_version, "filter_result": job.filter_result, "filter_reason": job.filter_reason,
            "relevance_score": job.relevance_score, "latest_status": "active", "pipeline_outcome": job.pipeline_outcome,
            "ai_route": job.ai_route, "priority_score": job.priority_score,
            "ranking_json": json.dumps(job.ranking_components, sort_keys=True),
            "career_track": job.career_track, "career_level": job.career_level,
            "office_requirement": job.office_requirement, "work_location_fit": job.work_location_fit,
            "employer_geo": job.employer_geo, "region_strategic_value": job.region_strategic_value,
            "salary_signal": job.salary_signal, "classification_json": json.dumps(classification, sort_keys=True),
        }
        columns = list(values)
        placeholders = ",".join("?" for _ in columns)
        update = ", ".join(f"{name}=excluded.{name}" for name in columns if name not in {"job_id", "first_seen"})
        self.conn.execute(
            f"INSERT INTO jobs ({','.join(columns)}) VALUES ({placeholders}) ON CONFLICT(job_id) DO UPDATE SET {update}",
            tuple(values[name] for name in columns),
        )
        self.conn.execute("""
        INSERT INTO occurrences(job_id,source,source_job_id,seen_at,raw_metadata_json)
        VALUES(?,?,?,?,?) ON CONFLICT(job_id,source,source_job_id) DO UPDATE SET seen_at=excluded.seen_at
        """, (job.job_id, job.source, job.source_job_id or "", now, json.dumps(job.raw_metadata, default=str)))
        return "updated" if existed else "added"

    def add_aliases(self, aliases: list[tuple[str, str, str]]) -> None:
        self.conn.executemany("INSERT OR REPLACE INTO aliases(canonical_job_id,alias_job_id,reason) VALUES(?,?,?)", aliases)
        self.conn.commit()

    def record_ai_decision(self, *, run_id: str | None, job_id: str, layer: str, model_provider: str,
                           model_name: str, model_version: str | None, prompt_version: str, schema_version: str,
                           input_hash: str, decision: dict[str, Any], confidence: float | None,
                           latency_ms: int | None, usage: dict[str, Any] | None,
                           provider_cost_usd: float | None, shadow_mode: bool = True, error: str | None = None) -> str:
        decided_at = datetime.now(UTC).isoformat()
        values = (
            run_id, job_id, layer, model_provider, model_name, model_version, prompt_version, schema_version,
            decided_at, input_hash, json.dumps(decision, sort_keys=True, default=str), confidence, latency_ms,
            json.dumps(usage, sort_keys=True, default=str) if usage is not None else None,
            provider_cost_usd, int(shadow_mode), error,
        )
        self.conn.execute("""
        INSERT INTO ai_calls(
          run_id,job_id,layer,model_provider,model_name,model_version,prompt_version,schema_version,
          decided_at,input_hash,decision_json,confidence,latency_ms,usage_json,provider_cost_usd,shadow_mode,error
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, values)
        self.conn.execute("""
        INSERT INTO ai_decisions(
          run_id,job_id,layer,model_provider,model_name,model_version,prompt_version,schema_version,
          decided_at,input_hash,decision_json,confidence,latency_ms,usage_json,provider_cost_usd,shadow_mode,error
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(layer,job_id,model_provider,model_name,prompt_version,schema_version,input_hash)
        DO UPDATE SET run_id=excluded.run_id, model_version=excluded.model_version, decided_at=excluded.decided_at,
          decision_json=excluded.decision_json, confidence=excluded.confidence, latency_ms=excluded.latency_ms,
          usage_json=excluded.usage_json, provider_cost_usd=excluded.provider_cost_usd,
          shadow_mode=excluded.shadow_mode, error=excluded.error
        """, values)
        self.conn.commit()
        return "recorded"

    def cached_ai_decision(self, *, layer: str, job_id: str, model_name: str, prompt_version: str,
                           input_hash: str) -> dict[str, Any] | None:
        """A successful earlier decision on exactly the same input, so a vacancy seen again is not paid for twice."""
        row = self.conn.execute(
            "SELECT decision_json FROM ai_decisions WHERE layer=? AND job_id=? AND model_name=? AND prompt_version=? "
            "AND input_hash=? AND error IS NULL ORDER BY decided_at DESC LIMIT 1",
            (layer, job_id, model_name, prompt_version, input_hash),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def list_jobs_for_shadow(self, limit: int, candidate_only: bool = True) -> list[NormalizedJob]:
        where = "WHERE filter_result='candidate'" if candidate_only else ""
        rows = self.conn.execute(
            f"SELECT * FROM jobs {where} ORDER BY priority_score DESC, relevance_score DESC, last_seen DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [row_to_job(row) for row in rows]

    def list_ai_decisions(self, layer: str, limit: int = 10000, run_id: str | None = None) -> list[sqlite3.Row]:
        if run_id:
            return list(self.conn.execute(
                "SELECT * FROM ai_decisions WHERE layer=? AND run_id=? ORDER BY decided_at DESC LIMIT ?",
                (layer, run_id, limit),
            ))
        return list(self.conn.execute(
            "SELECT * FROM ai_decisions WHERE layer=? ORDER BY decided_at DESC LIMIT ?", (layer, limit)
        ))

    def ai_cost_summary(self, days: int = 7) -> list[dict[str, Any]]:
        cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat()
        rows = self.conn.execute("""
        SELECT layer, COUNT(*) AS decisions,
               COUNT(provider_cost_usd) AS priced_decisions,
               SUM(CASE WHEN provider_cost_usd IS NULL THEN 1 ELSE 0 END) AS unknown_cost_decisions,
               SUM(provider_cost_usd) AS provider_cost_usd,
               AVG(latency_ms) AS average_latency_ms
        FROM ai_calls WHERE decided_at >= ? GROUP BY layer ORDER BY layer
        """, (cutoff,)).fetchall()
        return [dict(row) for row in rows]

    def record_evaluation(self, layer: str, dataset_hash: str, metrics: dict[str, Any], run_id: str | None = None,
                          notes: str | None = None) -> None:
        self.conn.execute(
            "INSERT INTO ai_evaluations(created_at,layer,run_id,dataset_hash,metrics_json,notes) VALUES(?,?,?,?,?,?)",
            (datetime.now(UTC).isoformat(), layer, run_id, dataset_hash, json.dumps(metrics, sort_keys=True), notes),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()


def row_to_job(row: sqlite3.Row) -> NormalizedJob:
    data = dict(row)
    data["remote_evidence"] = json.loads(data.pop("remote_evidence_json") or "[]")
    data["raw_metadata"] = json.loads(data.pop("raw_metadata_json") or "{}")
    data["ranking_components"] = json.loads(data.pop("ranking_json") or "{}")
    classification = json.loads(data.pop("classification_json") or "{}")
    data["classification_reasons"] = classification.pop("classification_reasons", [])
    data.update(classification)
    defaults = {
        "description": "", "location_raw": "", "remote_type": "unknown",
        "career_track": "unknown", "career_level": "unknown", "office_requirement": "unknown",
        "work_location_fit": "unclear", "employer_geo": "unknown", "region_strategic_value": "none",
        "salary_signal": "unknown", "pipeline_outcome": "pending",
    }
    for key, default in defaults.items():
        if data.get(key) is None:
            data[key] = default
    for key in (
        "filter_result", "filter_reason", "relevance_score", "priority_score", "first_seen", "last_seen",
        "config_version", "latest_status", "published_at", "updated_at",
    ):
        data.pop(key, None)
    return NormalizedJob.model_validate(data)
