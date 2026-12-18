from src.ai.evaluation import evaluate_deepseek, evaluate_jev


def decision_row(job_id, layer, payload, cost=0.01, latency=100):
    return {"job_id": job_id, "layer": layer, "decision_json": payload, "provider_cost_usd": cost, "latency_ms": latency}


def test_jev_false_negative_is_heavily_visible():
    decisions = [
        decision_row("good", "jev", {"overall_triage": "HARD_REJECT"}),
        decision_row("bad", "jev", {"overall_triage": "SHORTLIST"}),
    ]
    metrics = evaluate_jev(decisions, {"good": {"downstream_plausible": True}, "bad": {"downstream_plausible": False}})
    assert metrics["hard_reject"] == 1
    assert metrics["false_negative_count"] == 1
    assert metrics["false_negative_rate"] == 1.0
    assert metrics["provider_cost_usd"] == 0.02


def test_deepseek_reports_wrong_rejects_and_agreement():
    decisions = [
        decision_row("good", "deepseek", {"recommended_route": "SHORTLIST"}),
        decision_row("bad", "deepseek", {"recommended_route": "REJECT"}),
    ]
    metrics = evaluate_deepseek(decisions, {
        "good": {"senior_route": "SHORTLIST", "downstream_plausible": True},
        "bad": {"senior_route": "REJECT", "downstream_plausible": False},
    })
    assert metrics["agreement_count"] == 2
    assert metrics["wrong_reject_count"] == 0
    assert metrics["wrong_shortlist_count"] == 0
    assert metrics["gpt_escalations_avoided"] == 2
