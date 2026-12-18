from __future__ import annotations

import json
import shutil
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from src.config.models import JobSearchConfig
from src.pipeline.filters import apply_filters
from src.pipeline.normalize import canonical_key, canonicalize_url
from src.storage.sqlite import JobStore, row_to_job

from .contracts import LayerRun


def _outcome_indexes(outcomes: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_key: dict[str, dict[str, Any]] = {}
    by_url: dict[str, dict[str, Any]] = {}
    for row in outcomes:
        key = row.get("canonical_key")
        if key:
            by_key[str(key)] = row
        for value in (row.get("discovery_url"), row.get("url")):
            url = canonicalize_url(value)
            if url:
                by_url[url] = row
    return by_key, by_url


def _historical_label(row: dict[str, Any] | None) -> tuple[bool | None, str, str]:
    if row is None:
        return None, "UNKNOWN", "no_historical_outcome"
    pipeline = str(row.get("pipeline") or "")
    official = str(row.get("official_status") or "")
    if pipeline in {"Gesolliciteerd", "Interview", "Offer", "Afgewezen"}:
        return True, "APPLIED", "historical_outcome"
    if pipeline in {"Ready to apply", "Goedgekeurd"}:
        return True, "SHORTLIST", "historical_outcome"
    if pipeline == "Gesloten" and official == "Closed":
        return False, "REJECT", "historical_outcome"
    return None, "UNKNOWN", "historical_ambiguous"


def build_benchmark(source_db: Path, outcomes_path: Path, output_dir: Path,
                    config: JobSearchConfig, limit: int = 200) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "data").mkdir(parents=True, exist_ok=True)
    copied_db = output_dir / "data" / "jobs.db"
    shutil.copy2(source_db, copied_db)
    outcomes = json.loads(outcomes_path.read_text(encoding="utf-8"))
    if not isinstance(outcomes, list):
        raise ValueError("Outcomes file must be a JSON list")
    by_key, by_url = _outcome_indexes(outcomes)
    store = JobStore(copied_db)
    try:
        rows = store.conn.execute("SELECT * FROM jobs ORDER BY relevance_score DESC, last_seen DESC").fetchall()
        selected: list[tuple[Any, dict[str, Any], dict[str, Any] | None]] = []
        for row in rows:
            try:
                job = apply_filters(row_to_job(row), config)
            except Exception:
                continue
            if job.filter_result != "candidate":
                continue
            key = canonical_key(job.company, job.title, job.canonical_url or job.apply_url)
            historical = by_key.get(key) or by_url.get(canonicalize_url(job.canonical_url or job.apply_url))
            selected.append((job, {"job_id": job.job_id, "company": job.company, "title": job.title}, historical))
            if len(selected) >= limit:
                break
        for job, _, _ in selected:
            store.upsert(job, config.config_version)
        store.conn.commit()
        labels: list[dict[str, Any]] = []
        for job, _, historical in selected:
            plausible, route, provenance = _historical_label(historical)
            if plausible is None:
                plausible = bool(job.career_level in {"target_hbo", "stretch_hbo"} and job.work_location_fit != "incompatible")
                route = "SHORTLIST" if plausible else "REJECT"
                provenance = "no_historical_outcome_re_evaluated_v2" if historical is None else "historical_ambiguous_re_evaluated_v2"
            labels.append({
                "job_id": job.job_id, "downstream_plausible": plausible, "senior_route": route,
                "label_source": provenance, "historical_pipeline": historical.get("pipeline") if historical else None,
                "historical_status": historical.get("status") if historical else None,
                "historical_official_status": historical.get("official_status") if historical else None,
                "historical_action": historical.get("action") if historical else None,
            })
        (output_dir / "labels.json").write_text(json.dumps({"labels": labels}, indent=2, ensure_ascii=False), encoding="utf-8")
        return {
            "selected": len(labels), "historical_matched": sum(row["label_source"] == "historical_outcome" for row in labels),
            "v2_re_evaluated": sum(row["label_source"] != "historical_outcome" for row in labels),
            "label_sources": dict(Counter(row["label_source"] for row in labels)),
            "output_dir": str(output_dir),
        }
    finally:
        store.close()


def layer_metrics(layer: str, run: LayerRun, labels: dict[str, dict[str, Any]]) -> dict[str, Any]:
    from .evaluation import evaluate_deepseek, evaluate_jev

    decisions = [{"job_id": str(getattr(item.decision, "job_id")), "decision_json": item.decision.model_dump(mode="json"),
                  "provider_cost_usd": item.provider_cost_usd, "latency_ms": item.latency_ms} for item in run.decisions]
    return evaluate_jev(decisions, labels) if layer == "jev" else evaluate_deepseek(decisions, labels)
