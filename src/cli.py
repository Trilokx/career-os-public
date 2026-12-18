from __future__ import annotations

import argparse
import csv
import fcntl
import json
import logging
import os
import subprocess
import sys
import time
import uuid
from collections import Counter
from dataclasses import replace
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from src.ai import AISettings
from src.ai.benchmark import build_benchmark
from src.ai.evaluation import dataset_hash, evaluate_deepseek, evaluate_jev, load_labels
from src.ai.production import AIKeyRejected, run_production_layers, screen_with_jev
from src.ai.shadow import empty_ai_stats, run_shadow_layers
from src.config.loader import ConfigLoadResult, load_file, parse_and_validate
from src.config.provenance import loaded_criteria,summary as criteria_summary,engine_fingerprint
from src.pipeline.deduplicate import deduplicate
from src.pipeline.commute import PlaceGeocoder, annotate_commute
from src.pipeline.filters import apply_filters
from src.pipeline.normalize import normalize_row
from src.sources import AtsScrapersHostedSource
from src.sources.government import SOURCE_NAME as GOVERNMENT_SOURCE, GovernmentJobsSource
from src.sources.job_boards import JobBoardsSource
from src.sources.recruitee import RecruiteeSource
from src.sources.remote_boards import RemoteBoardsSource
from src.pipeline.models import DUTCH_SOURCES
from src.storage import JobStore

ROOT = Path(os.getenv("JOB_ENGINE_ROOT", Path(__file__).resolve().parents[1]))


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


@contextmanager
def run_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Another scan is already running") from exc
        handle.write(str(os.getpid()))
        handle.flush()
        yield


def export_candidates(candidates: list[dict], data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "latest_candidates.json").write_text(json.dumps(candidates, indent=2, ensure_ascii=False, default=str))
    fields = [
        "job_id", "company", "title", "location_raw", "remote_type", "remote_evidence",
        "ats_provider", "apply_url", "published_at", "employment_type", "relevance_score", "priority_score",
        "career_track", "career_level", "office_requirement", "work_location_fit", "employer_geo",
        "region_strategic_value", "salary_signal", "classification_reasons",
    ]
    with (data_dir / "latest_candidates.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in candidates:
            row = dict(row)
            row["remote_evidence"] = "; ".join(row.get("remote_evidence", []))
            row["classification_reasons"] = "; ".join(row.get("classification_reasons", []))
            writer.writerow(row)


def export_manifest(jobs: list, data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for job in jobs:
        row = job.model_dump()
        manifest.append({
            "job_id": row.get("job_id"), "company": row.get("company"), "title": row.get("title"),
            "filter_result": row.get("filter_result"), "filter_reason": row.get("filter_reason"),
            "pipeline_outcome": row.get("pipeline_outcome"), "ai_route": row.get("ai_route"),
            "career_track": row.get("career_track"), "career_level": row.get("career_level"),
            "work_location_fit": row.get("work_location_fit"), "employer_geo": row.get("employer_geo"),
            "region_strategic_value": row.get("region_strategic_value"),
        })
    (data_dir / "latest_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=str))


def report(run_id: str, status: str, stats: dict, candidates: list[dict], warnings: list[str], errors: list[str],
           started: float, source: str | None, version: str | None) -> Path:
    ROOT.joinpath("logs").mkdir(parents=True, exist_ok=True)
    path = ROOT / "logs" / f"{run_id}-run.md"
    daily_path = ROOT / "logs" / f"{datetime.now().date().isoformat()}-run.md"
    lines = [
        f"# Job discovery run — {datetime.now().isoformat(timespec='seconds')}", "",
        f"- Run ID: `{run_id}`", f"- Terminal status: `{status}`",
        f"- Config version: `{version or 'unknown'}`", f"- Config source: `{source or 'unknown'}`",
        f"- Total jobs examined: {stats['examined']}", f"- Jobs added: {stats['added']}",
        f"- Jobs updated: {stats['updated']}", f"- Duplicates: {stats['duplicates']}",
        f"- Structural rejects: {stats['structural_rejects']}",
        f"- Relevance rejects: {stats['relevance_rejects']}",
        f"- Remaining candidates: {len(candidates)}", f"- Runtime: {time.monotonic()-started:.2f}s",
        f"- Jev records/shortlist/escalate/reject: {stats.get('jev_records', 0)}/"
        f"{stats.get('jev_shortlists', 0)}/{stats.get('jev_escalations', 0)}/{stats.get('jev_rejects', 0)}",
        f"- DeepSeek candidates/reject/shortlist/GPT escalation: {stats.get('deepseek_candidates', 0)}/"
        f"{stats.get('deepseek_rejects', 0)}/{stats.get('deepseek_shortlists', 0)}/"
        f"{stats.get('deepseek_gpt_escalations', 0)}",
        f"- AI provider cost (Jev/DeepSeek): {stats.get('jev_provider_cost', 'unknown')}/"
        f"{stats.get('deepseek_cost', 'unknown')}", "",
        "## Source distribution", "",
    ]
    lines.extend(f"- {k}: {v}" for k, v in sorted(stats["sources"].items()))
    lines += ["", "## ATS-provider distribution", ""]
    lines.extend(f"- {k}: {v}" for k, v in sorted(stats["providers"].items()))
    lines += ["", "## Warnings", ""]
    lines.extend(f"- {w}" for w in warnings or ["None"])
    lines += ["", "## Errors", ""]
    lines.extend(f"- {e}" for e in errors or ["None"])
    content = "\n".join(lines) + "\n"
    path.write_text(content)
    daily_path.write_text(content)
    return path


def _env_flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes"}


def is_longshot(job) -> bool:
    return job.source not in DUTCH_SOURCES and job.employer_geo != "netherlands" and str(job.country or "").upper() not in {"NL", "NLD"}


def cap_longshots(pending: list, cap: int | None) -> list:
    """Keep rank order but admit at most `cap` jobs outside the Netherlands; the rest stay for later runs."""
    if cap is None:
        return pending
    kept, out = 0, []
    for job in pending:
        if is_longshot(job):
            if kept >= cap:
                continue
            kept += 1
        out.append(job)
    return out


def select_for_review(pending: list, limit: int, reserved_source: str | set[str], reserved_slots: int) -> list:
    """Top jobs by rank, but reserve slots for a source whose jobs rank structurally lower (e.g. on-site public sector)."""
    sources = {reserved_source} if isinstance(reserved_source, str) else set(reserved_source)
    reserved = [j.job_id for j in pending if j.source in sources][:max(0, min(reserved_slots, limit))]
    chosen = set(reserved)
    chosen.update([j.job_id for j in pending if j.job_id not in chosen][:limit - len(reserved)])
    return [j for j in pending if j.job_id in chosen]


def check_ai_key(stats: dict) -> None:
    """Free preflight before 20 minutes of work: a rejected key stops the scan now, low credit is recorded."""
    try:
        from careeros.keys import key_status
    except ImportError:
        return
    status = key_status(max_age=0)
    if status.get("ok") is False:
        raise AIKeyRejected(f"OpenRouter key rejected before the scan ({status.get('status') or status.get('detail')}): "
                            "fix ~/.config/careeros/openrouter.env")
    if status.get("remaining") is not None:
        stats["ai_credit_remaining_usd"] = status["remaining"]


def notify_failure(errors: list[str]) -> None:
    """Push a phone alert right away; the worker's 09:30 check is a second line, not the only one."""
    try:
        from careeros import alerts
        key_problem = any("OpenRouter" in e or "AIKeyRejected" in e for e in errors)
        reason = ("De AI-sleutel werkt niet (ongeldig of tegoed op)." if key_problem
                  else "De ochtendscan is mislukt. Kijk in Systeem of in de logs.")
        alerts.send("Career OS: scan mislukt", reason, "high")
    except Exception:  # an alert must never hide the original failure
        logging.exception("failure alert could not be sent")


def load_config() -> ConfigLoadResult:
    """The search profile. Career OS is the only source; COS_CRITERIA_FILE points at a file for demos and development."""
    path = os.getenv("COS_CRITERIA_FILE")
    if path:
        return load_file(Path(path))
    from careeros.criteria import load_criteria
    return load_criteria()


def reviewed_jobs(loaded: ConfigLoadResult) -> tuple[set[str], set[str]]:
    """Radar job ids and URLs already decided on in Career OS; they must not refill the daily review."""
    if loaded.source != "career-os":
        return set(), set()
    from careeros.criteria import reviewed
    return reviewed()


def scan(args: argparse.Namespace) -> int:
    started = time.monotonic()
    engine_at_start=engine_fingerprint()
    load_dotenv(ROOT / ".env")
    now = datetime.now(ZoneInfo("Europe/Amsterdam"))
    run_id = f"mac-{now.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    run_date, started_at = now.date().isoformat(), now.isoformat()
    warnings: list[str] = []
    errors: list[str] = []
    stats: dict = {"examined": 0, "raw_candidates": 0, "normalized_candidates": 0, "duplicates": 0,
                   "added": 0, "updated": 0,
                   "structural_rejects": 0, "relevance_rejects": 0, "sources": {}, "providers": {},
                   **empty_ai_stats(), "ready_to_apply": 0, "submitted": 0}
    loaded = None
    candidates = []
    unique = []
    status = "FAILED"
    store = None if args.dry_run else JobStore(ROOT / "data/jobs.db")
    try:
        if store:
            store.begin_run(run_id, run_date, started_at)
        logging.info("RUN START run_id=%s dry_run=%s", run_id, args.dry_run)
        loaded = load_config()
        stats['criteria_snapshot']=loaded_criteria(loaded.config,loaded.source,datetime.now(UTC).isoformat(),engine_identity=engine_at_start)
        if loaded.warning:
            warnings.append(loaded.warning)
        if store:
            store.set_run_config(run_id, loaded.config.config_version, loaded.source,criteria_snapshot=stats['criteria_snapshot'])
        logging.info("CONFIG LOADED source=%s version=%s", loaded.source, loaded.config.config_version)

        logging.info("SOURCE START provider=%s", args.source or "all")
        source_result = AtsScrapersHostedSource().fetch(loaded.config, args.limit, args.source)
        rows, source_errors = list(source_result.rows), list(source_result.errors)
        from src.pipeline.filters import work_areas
        # Dutch government portals and Dutch employers only when the profile includes working in the Netherlands.
        if _env_flag("GOV_SOURCES_ENABLED") and not args.source and "nl" in work_areas(loaded.config):
            government = GovernmentJobsSource().fetch(loaded.config)
            rows.extend(government.rows)
            source_errors.extend(government.errors)
            stats["government_raw"] = len(government.rows)
            employers = RecruiteeSource().fetch(loaded.config)
            rows.extend(employers.rows)
            source_errors.extend(employers.errors)
            stats["employer_raw"] = len(employers.rows)
        if _env_flag("JOB_BOARDS_ENABLED") and not args.source:
            boards = JobBoardsSource().fetch(loaded.config)
            rows.extend(boards.rows)
            # Board hiccups are expected now and then; they are logged but do not degrade the run.
            stats["job_board_raw"], stats["job_board_errors"] = len(boards.rows), len(boards.errors)
            for message in boards.errors:
                logging.warning("JOB BOARD %s", message)
        if _env_flag("REMOTE_BOARDS_ENABLED") and not args.source:
            remote_boards = RemoteBoardsSource().fetch(loaded.config)
            rows.extend(remote_boards.rows)
            # Like the other boards: a hiccup is logged and counted, the health check watches the volume per board.
            stats["remote_board_raw"], stats["remote_board_errors"] = len(remote_boards.rows), len(remote_boards.errors)
            for message in remote_boards.errors:
                logging.warning("REMOTE BOARD %s", message)
        warnings.extend(source_errors)
        stats["raw_candidates"] = len(rows)
        if source_errors and not rows:
            raise RuntimeError("All discovery sources failed: " + "; ".join(source_errors))
        logging.info("SOURCE RESULT raw=%s source_errors=%s", len(rows), len(source_errors))
        normalized = [normalize_row(row, row.get("_discovery_source") or "ats-scrapers-hosted") for row in rows]
        if loaded.config.location.home_base:
            normalized = annotate_commute(normalized, loaded.config, PlaceGeocoder(ROOT / "data/geocode_cache.json"))
        filtered = [apply_filters(job, loaded.config) for job in normalized]
        unique, aliases = deduplicate(filtered)
        stats.update({
            "examined": len(filtered), "normalized_candidates": len(unique), "duplicates": len(aliases),
            "structural_rejects": sum(j.filter_result == "structural_reject" for j in unique),
            "relevance_rejects": sum(j.filter_result == "relevance_reject" for j in unique),
            "sources": dict(Counter(j.source for j in unique)), "providers": dict(Counter(j.ats_provider for j in unique)),
        })
        ranked = sorted((j for j in unique if j.filter_result == "candidate"),
                        key=lambda j: (j.priority_score, j.remote_type == "worldwide", j.remote_type == "multi_country", j.relevance_score),
                        reverse=True)
        # Jobs you already decided on must not occupy the bounded daily review.
        ids, urls = reviewed_jobs(loaded)
        pending = [j for j in ranked if j.job_id not in ids and (j.canonical_url or "") not in urls]
        stats["already_reviewed_skipped"] = len(ranked) - len(pending)
        settings = AISettings.from_env()
        screened = False
        jev_on = settings.jev_enabled and not settings.jev_shadow_mode
        if jev_on and not settings.openrouter_api_key:
            # Switched on but no key yet: run as before and say so, instead of failing every morning.
            stats["jev"] = "waiting for OPENROUTER_API_KEY"
            jev_on = False
        if jev_on and not args.dry_run:
            check_ai_key(stats)
        if not args.dry_run and store and jev_on:
            # Jev is the gatekeeper: every new candidate is screened before selection, and what it rejects never reaches 'Nieuw'.
            try:
                gate = screen_with_jev(pending, loaded.config, store, run_id, settings)
                stats.update(gate.stats)
                warnings.extend(gate.warnings)
                unique = [gate.updated_jobs.get(job.job_id, job) for job in unique]
                pending = gate.finalists
                screened = True
            except AIKeyRejected:
                raise  # a dead key fails the run loudly; it must never pass as a quiet DEGRADED
            except Exception as exc:
                # Fail safe: a Jev failure must never drop candidates.
                warnings.append(f"JEV_SCREEN_FAILURE: {type(exc).__name__}: {exc}")
        if loaded.config.mission_matching.enabled:
            # Abroad is the goal, not a long shot: no cap on non-Dutch jobs and no slots reserved for Dutch portals.
            candidates = select_for_review(pending, args.limit, DUTCH_SOURCES, 0)
        else:
            pending = cap_longshots(pending, loaded.config.application.max_longshots_per_run)
            candidates = select_for_review(pending, args.limit, DUTCH_SOURCES, int(os.getenv("GOV_RESERVED_SLOTS", "0")))
        logging.info("NORMALIZATION normalized=%s candidates=%s", len(unique), len(candidates))
        logging.info("DEDUPE duplicates=%s", len(aliases))

        if not args.dry_run and store:
            active_jev = jev_on and not screened
            active_deepseek = settings.deepseek_matching_enabled and not settings.deepseek_shadow_mode
            if active_jev or active_deepseek:
                try:
                    production = run_production_layers(candidates, loaded.config, store, run_id, settings, include_jev=active_jev)
                    stats.update(production.stats)
                    warnings.extend(production.warnings)
                    unique = [production.updated_jobs.get(job.job_id, job) for job in unique]
                    candidates = production.finalists
                except Exception as exc:
                    # Fail safe: a production AI failure must never drop candidates.
                    warnings.append(f"AI_PRODUCTION_FAILURE: {type(exc).__name__}: {exc}")
            for job in unique:
                stats[store.upsert(job, loaded.config.config_version)] += 1
            store.add_aliases(aliases)
            export_candidates([j.model_dump() for j in candidates], ROOT / "data")
            export_manifest(unique, ROOT / "data")
            stats["pipeline_outcomes"] = dict(Counter(j.pipeline_outcome for j in unique))
            shadow_settings = replace(
                settings,
                jev_enabled=settings.jev_enabled and settings.jev_shadow_mode,
                deepseek_matching_enabled=settings.deepseek_matching_enabled and settings.deepseek_shadow_mode,
            )
            if shadow_settings.jev_enabled or shadow_settings.deepseek_matching_enabled:
                try:
                    ai_stats, ai_warnings = run_shadow_layers(candidates, loaded.config, store, run_id, shadow_settings)
                    stats.update(ai_stats)
                    warnings.extend(ai_warnings)
                except Exception as exc:
                    warnings.append(f"AI_SHADOW_FAILURE: {type(exc).__name__}: {exc}")
        status = "DEGRADED" if warnings else "SUCCESS"
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
        status = "FAILED"
        logging.exception("RUN FAILURE run_id=%s", run_id)
    finally:
        completed_at = datetime.now(UTC).isoformat()
        if not args.dry_run and _env_flag("CAREER_OS_SINK"):
            # Career OS is the one destination for every scan.
            try:
                from careeros.sink import record_scan
                stats["career_os"] = record_scan(run_id, started_at, completed_at, status, stats, unique, candidates, errors)
            except Exception as exc:
                warnings.append(f"CAREER_OS_SINK_FAILED: {type(exc).__name__}: {str(exc)[:200]}")
                status = "DEGRADED" if status == "SUCCESS" else status
                logging.exception("Career OS sink failed run_id=%s", run_id)
        if store:
            store.finish_run(run_id, status, completed_at, stats, warnings, errors)
            store.close()
        source = loaded.source if loaded else None
        version = loaded.config.config_version if loaded else None
        path = report(run_id, status, stats, [j.model_dump() for j in candidates], warnings, errors, started, source, version)
        logging.info("RUN SUMMARY run_id=%s raw=%s normalized=%s added=%s updated=%s candidates=%s", run_id,
                     stats["raw_candidates"], stats["normalized_candidates"], stats["added"], stats["updated"], len(candidates))
        logging.info("RUN TERMINAL STATUS run_id=%s status=%s", run_id, status)
        if status == "FAILED" and not args.dry_run:
            notify_failure(errors)
    public_stats={**stats}
    if public_stats.get('criteria_snapshot'):
        public_stats['criteria_snapshot']=criteria_summary(public_stats['criteria_snapshot'])
    print(json.dumps({"run_id": run_id, "status": status, "config_version": version, "config_source": source,
                      "dry_run": args.dry_run, "stats": public_stats, "candidates": len(candidates), "report": str(path),
                      "warnings": warnings, "errors": errors}, indent=2))
    if args.show_rejections:
        for job in unique:
            if job.filter_result != "candidate":
                print(f"REJECT {job.company} | {job.title} | {job.filter_reason}")
    return 0 if status == "SUCCESS" else 1


def status() -> int:
    plist = Path.home() / "Library/LaunchAgents/com.careeros.job-discovery.plist"
    label = f"gui/{os.getuid()}/com.careeros.job-discovery"
    enabled = plist.exists() and subprocess.run(["launchctl", "print", label], capture_output=True).returncode == 0
    store = JobStore(ROOT / "data/jobs.db")
    try:
        row = store.last_run()
    finally:
        store.close()
    now = datetime.now().astimezone()
    next_run = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if next_run <= now:
        next_run += timedelta(days=1)
    last = dict(row) if row else None
    if last:
        last["stats"] = json.loads(last.pop("stats_json") or "{}")
        last["warnings"] = json.loads(last.pop("warnings_json") or "[]")
        last["errors"] = json.loads(last.pop("errors_json") or "[]")
    print(json.dumps({"scheduler_installed": plist.exists(), "scheduler_enabled": enabled,
                      "next_expected_run_local": next_run.isoformat(), "last_run": last,
                      "logs": str(ROOT / "logs")}, indent=2, default=str))
    return 0


def _load_ai_config():
    load_dotenv(ROOT / ".env")
    return load_config().config


def _settings_for_layer(layer: str, settings: AISettings) -> AISettings:
    if layer == "jev":
        return replace(settings, jev_enabled=True, deepseek_matching_enabled=False)
    if layer == "deepseek":
        return replace(settings, jev_enabled=False, deepseek_matching_enabled=True)
    return replace(settings, jev_enabled=True, deepseek_matching_enabled=True)


def ai_shadow(args: argparse.Namespace) -> int:
    settings = _settings_for_layer(args.layer, AISettings.from_env())
    settings.assert_activation_safe()
    if not settings.jev_enabled and not settings.deepseek_matching_enabled:
        raise RuntimeError("Enable JEV_ENABLED=true and/or DEEPSEEK_MATCHING_ENABLED=true for shadow mode")
    config = _load_ai_config()
    store = JobStore(ROOT / "data/jobs.db")
    try:
        candidates = store.list_jobs_for_shadow(args.limit, candidate_only=not args.all_jobs)
        if args.layer == "deepseek" and args.upstream_run_id:
            upstream = store.list_ai_decisions("jev", run_id=args.upstream_run_id)
            allowed = {
                str(row["job_id"]) for row in upstream
                if json.loads(row["decision_json"]).get("overall_triage") in {"SHORTLIST", "ESCALATE"}
            }
            candidates = [job for job in candidates if job.job_id in allowed]
        run_id = args.run_id or f"shadow-{datetime.now(ZoneInfo('Europe/Amsterdam')).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
        stats, warnings = run_shadow_layers(candidates, config, store, run_id, settings)
        print(json.dumps({"run_id": run_id, "layer": args.layer, "candidates": len(candidates),
                          "shadow_mode": True, "stats": stats, "warnings": warnings}, indent=2))
        return 0
    finally:
        store.close()


def ai_build_benchmark(args: argparse.Namespace) -> int:
    config = parse_and_validate(Path(args.config).read_text())
    result = build_benchmark(Path(args.source_db), Path(args.outcomes), Path(args.output_dir), config, args.limit)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def ai_benchmark(args: argparse.Namespace) -> int:
    labels = load_labels(Path(args.labels))
    store = JobStore(ROOT / "data/jobs.db")
    try:
        output = []
        if args.layer in {"jev", "all"}:
            rows = [dict(row) for row in store.list_ai_decisions("jev", run_id=args.run_id)]
            metrics = evaluate_jev(rows, labels)
            store.record_evaluation("jev", dataset_hash(labels), metrics, run_id=args.run_id, notes=args.notes)
            output.append(metrics)
        if args.layer in {"deepseek", "all"}:
            rows = [dict(row) for row in store.list_ai_decisions("deepseek", run_id=args.run_id)]
            metrics = evaluate_deepseek(rows, labels)
            store.record_evaluation("deepseek", dataset_hash(labels), metrics, run_id=args.run_id, notes=args.notes)
            output.append(metrics)
        print(json.dumps({"run_id": args.run_id, "labels": len(labels), "results": output}, indent=2))
        return 0
    finally:
        store.close()


def ai_cost(args: argparse.Namespace) -> int:
    store = JobStore(ROOT / "data/jobs.db")
    try:
        summaries = {}
        for days in sorted({7, 30, args.days}):
            rows = store.ai_cost_summary(days=days)
            for row in rows:
                decisions = int(row.get("decisions") or 0)
                cost = row.get("provider_cost_usd")
                row["cost_per_100_screened_jobs"] = (float(cost) * 100 / decisions) if cost is not None and decisions else "unknown"
                if row["layer"] == "deepseek":
                    row["cost_per_deepseek_assessment"] = (float(cost) / decisions) if cost is not None and decisions else "unknown"
                else:
                    row["cost_per_deepseek_assessment"] = "unknown"
                row["cost_per_gpt_finalist"] = "unknown"
                row["cost_per_ready_to_apply"] = "unknown"
                row["cost_per_submitted_application"] = "unknown"
            summaries[f"{days}_day"] = rows
        print(json.dumps(summaries, indent=2, default=str))
        return 0
    finally:
        store.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("scan", help="Discover, normalize, filter, and persist jobs")
    command.add_argument("--dry-run", action="store_true")
    command.add_argument("--days", type=int, default=14, help="Operational freshness window (reserved for sources with reliable dates)")
    command.add_argument("--limit", type=int, default=100)
    command.add_argument("--source", help="Restrict to one hosted ATS provider")
    command.add_argument("--show-rejections", action="store_true")
    sub.add_parser("status", help="Report scheduler and last durable Mac run")
    shadow = sub.add_parser("ai-shadow", help="Run enabled AI layers in shadow mode without changing routing")
    shadow.add_argument("--layer", choices=["jev", "deepseek", "all"], default="all")
    shadow.add_argument("--limit", type=int, default=200)
    shadow.add_argument("--run-id")
    shadow.add_argument("--upstream-run-id", help="For DeepSeek, only assess jobs shortlisted/escalated by this Jev run")
    shadow.add_argument("--all-jobs", action="store_true", help="Classify non-candidate jobs too; default is deterministic candidates only")
    build_benchmark_parser = sub.add_parser("ai-build-benchmark", help="Build a replayable benchmark DB and labels from historical Job Radar data")
    build_benchmark_parser.add_argument("--source-db", required=True)
    build_benchmark_parser.add_argument("--outcomes", required=True)
    build_benchmark_parser.add_argument("--output-dir", required=True)
    build_benchmark_parser.add_argument("--config", default=str(ROOT / "docs/config-v2-proposal.yaml"))
    build_benchmark_parser.add_argument("--limit", type=int, default=200)
    benchmark = sub.add_parser("ai-benchmark", help="Evaluate persisted shadow decisions against labeled outcomes")
    benchmark.add_argument("--layer", choices=["jev", "deepseek", "all"], default="all")
    benchmark.add_argument("--labels", required=True)
    benchmark.add_argument("--run-id")
    benchmark.add_argument("--notes")
    cost = sub.add_parser("ai-cost", help="Report rolling AI decision cost/latency metrics")
    cost.add_argument("--days", type=int, default=7)
    args = parser.parse_args(argv)
    from careeros.logs import setup as setup_logging
    setup_logging()
    try:
        if args.command == "status":
            return status()
        if args.command == "ai-build-benchmark":
            return ai_build_benchmark(args)
        if args.command == "ai-benchmark":
            return ai_benchmark(args)
        if args.command == "ai-cost":
            return ai_cost(args)
        if args.command == "ai-shadow":
            with run_lock(ROOT / "state/scan.lock"):
                return ai_shadow(args)
        with run_lock(ROOT / "state/scan.lock"):
            return scan(args)
    except Exception as exc:
        logging.getLogger(__name__).error("Scan failed safely: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
