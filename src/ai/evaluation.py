from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .contracts import LayerRun


def load_labels(path: Path) -> dict[str, dict[str, Any]]:
    payload = json.loads(path.read_text())
    if isinstance(payload, dict) and "labels" in payload:
        payload = payload["labels"]
    if not isinstance(payload, list):
        raise ValueError("label dataset must be a list or contain a labels list")
    labels: dict[str, dict[str, Any]] = {}
    for row in payload:
        if not isinstance(row, dict) or not row.get("job_id"):
            raise ValueError("every label row must contain job_id")
        labels[str(row["job_id"])] = row
    return labels


def dataset_hash(labels: dict[str, dict[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(labels, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _decision_dict(item: dict[str, Any]) -> dict[str, Any]:
    value = item.get("decision_json", item.get("decision", {}))
    if isinstance(value, str):
        return json.loads(value)
    return value if isinstance(value, dict) else {}


def _cost(item: dict[str, Any]) -> float | None:
    value = item.get("provider_cost_usd")
    return float(value) if value is not None else None


def _latency(item: dict[str, Any]) -> int | None:
    value = item.get("latency_ms")
    return int(value) if value is not None else None


def _senior_plausible(label: dict[str, Any]) -> bool:
    if "downstream_plausible" in label:
        return bool(label["downstream_plausible"])
    if "plausible" in label:
        return bool(label["plausible"])
    route = str(label.get("senior_route", "")).upper()
    return route in {"SHORTLIST", "GPT_ESCALATION", "READY", "APPLICABLE", "INTERVIEW"}


def evaluate_jev(decisions: list[dict[str, Any]], labels: dict[str, dict[str, Any]]) -> dict[str, Any]:
    matched = [row for row in decisions if str(row.get("job_id")) in labels]
    counts = {"SHORTLIST": 0, "ESCALATE": 0, "HARD_REJECT": 0}
    false_negatives: list[str] = []
    costs: list[float] = []
    latencies: list[int] = []
    plausible_count = 0
    for row in matched:
        decision = _decision_dict(row)
        route = str(decision.get("overall_triage", "ESCALATE")).upper()
        counts[route if route in counts else "ESCALATE"] += 1
        plausible = _senior_plausible(labels[str(row["job_id"])])
        plausible_count += int(plausible)
        if route == "HARD_REJECT" and plausible:
            false_negatives.append(str(row["job_id"]))
        if _cost(row) is not None:
            costs.append(float(_cost(row)))
        if _latency(row) is not None:
            latencies.append(int(_latency(row)))
    total = len(matched)
    return {
        "layer": "jev",
        "labeled": total,
        "plausible_labeled": plausible_count,
        "shortlist": counts["SHORTLIST"],
        "escalate": counts["ESCALATE"],
        "hard_reject": counts["HARD_REJECT"],
        "false_negative_count": len(false_negatives),
        "false_negative_rate": (len(false_negatives) / plausible_count) if plausible_count else None,
        "false_negative_job_ids": false_negatives,
        "plausible_job_recall": ((plausible_count - len(false_negatives)) / plausible_count) if plausible_count else None,
        "downstream_workload_reduction": (counts["HARD_REJECT"] / total) if total else None,
        "provider_cost_usd": sum(costs) if costs else None,
        "average_latency_ms": (sum(latencies) / len(latencies)) if latencies else None,
    }


def evaluate_deepseek(decisions: list[dict[str, Any]], labels: dict[str, dict[str, Any]]) -> dict[str, Any]:
    matched = [row for row in decisions if str(row.get("job_id")) in labels]
    agreement = 0
    wrong_rejects: list[str] = []
    wrong_shortlists: list[str] = []
    gpt_escalations_avoided = 0
    costs: list[float] = []
    latencies: list[int] = []
    for row in matched:
        decision = _decision_dict(row)
        route = str(decision.get("recommended_route", "GPT_ESCALATION")).upper()
        label = labels[str(row["job_id"])]
        senior = str(label.get("senior_route", "")).upper()
        plausible = _senior_plausible(label)
        if route in {"REJECT", "SHORTLIST"}:
            gpt_escalations_avoided += 1
        if route == "REJECT" and plausible:
            wrong_rejects.append(str(row["job_id"]))
        if route == "SHORTLIST" and senior in {"REJECT", "SKIP", "NOT_APPLICABLE"}:
            wrong_shortlists.append(str(row["job_id"]))
        if route == senior or (route == "SHORTLIST" and plausible) or (route == "REJECT" and not plausible):
            agreement += 1
        if _cost(row) is not None:
            costs.append(float(_cost(row)))
        if _latency(row) is not None:
            latencies.append(int(_latency(row)))
    total = len(matched)
    return {
        "layer": "deepseek",
        "labeled": total,
        "agreement_count": agreement,
        "agreement_rate": (agreement / total) if total else None,
        "wrong_reject_count": len(wrong_rejects),
        "wrong_reject_job_ids": wrong_rejects,
        "wrong_shortlist_count": len(wrong_shortlists),
        "wrong_shortlist_job_ids": wrong_shortlists,
        "gpt_escalations_avoided": gpt_escalations_avoided,
        "provider_cost_usd": sum(costs) if costs else None,
        "average_latency_ms": (sum(latencies) / len(latencies)) if latencies else None,
    }


def distribution(layer: LayerRun, field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for envelope in layer.decisions:
        value = str(getattr(envelope.decision, field, "unknown"))
        counts[value] = counts.get(value, 0) + 1
    return counts
