"""Jev as gatekeeper before 'Nieuw': rejects never reach the board, the shortlist goes first, repeats are free."""
from pathlib import Path

from src.ai import production
from src.ai.contracts import DecisionEnvelope, LayerRun
from src.ai.decisions import DecisionsCompletion
from src.ai.jev import JevClassifier
from src.storage.sqlite import JobStore

from tests.test_ai_shadow import answers_from, make_jev, make_job, settings


class GateJev:
    """Rejects 'Admin…', shortlists 'Implementation…', escalates the rest."""
    calls: list = []

    def __init__(self, *_args, **_kwargs):
        pass

    def classify(self, jobs, *_args, cache=None, **_kwargs):
        GateJev.calls.append(cache)
        out = []
        for job in jobs:
            route = 'HARD_REJECT' if job.title.startswith('Admin') else 'SHORTLIST' if job.title.startswith('Implementation') else 'ESCALATE'
            out.append(DecisionEnvelope(decision=make_jev(job.job_id, triage=route, confidence=0.99), input_hash=job.job_id,
                                        model_name='jev', model_provider='test'))
        return LayerRun(decisions=out, request_count=len(out))


def test_gate_drops_rejects_and_puts_the_shortlist_first(tmp_path: Path, config_v2, monkeypatch):
    jobs = [make_job('Customer Operations Analyst', 'esc'), make_job('Administratief Medewerker', 'bad'),
            make_job('Implementation Specialist', 'good')]
    monkeypatch.setattr(production, 'JevClassifier', GateJev)
    store = JobStore(tmp_path / 'jobs.db')
    gate = production.screen_with_jev(jobs, config_v2, store, 'run-1', settings(jev_shadow_mode=False))
    store.close()
    assert [j.job_id for j in gate.finalists] == [jobs[2].job_id, jobs[0].job_id]  # shortlist before escalate
    assert gate.updated_jobs[jobs[1].job_id].filter_result == 'jev_reject'
    assert gate.stats['jev_rejects'] == 1 and gate.stats['jev_shortlists'] == 1
    assert GateJev.calls[-1] is not None  # the store cache is offered to Jev


class CountingProvider:
    def __init__(self):
        self.calls = 0

    def decide(self, **_kwargs):
        self.calls += 1
        decision = make_jev('job-1', triage='SHORTLIST', confidence=0.95)
        return DecisionsCompletion(answers=answers_from(decision), model_name='typesafe/jev-1.13', model_version='1.13',
                                   provider='openrouter', usage={'prompt_tokens': 3000}, provider_cost_usd=0.0001,
                                   latency_ms=300, response_id='r1')


def test_a_job_seen_again_reuses_the_earlier_decision(tmp_path: Path, config_v2):
    job = make_job('Implementation Specialist', 'job-1')
    store = JobStore(tmp_path / 'jobs.db')
    provider = CountingProvider()
    s = settings(jev_shadow_mode=False)

    def cache(job_id, input_hash):
        return store.cached_ai_decision(layer='jev', job_id=job_id, model_name=s.jev_model,
                                        prompt_version=production.JEV_PROMPT_VERSION, input_hash=input_hash)

    first = JevClassifier(provider, s).classify([job], config_v2, run_id='day-1', cache=cache)
    production._record(store, 'day-1', 'jev', first, production.JEV_PROMPT_VERSION, production.JEV_SCHEMA_VERSION)
    second = JevClassifier(provider, s).classify([job], config_v2, run_id='day-2', cache=cache)
    store.close()
    assert provider.calls == 1
    assert second.decisions[0].usage == {'cached': True}
    assert second.decisions[0].decision.overall_triage == first.decisions[0].decision.overall_triage


def test_a_failed_decision_is_never_cached(tmp_path: Path):
    store = JobStore(tmp_path / 'jobs.db')
    store.record_ai_decision(run_id='r', job_id='j', layer='jev', model_provider='openrouter', model_name='m', model_version=None,
                             prompt_version='p', schema_version='s', input_hash='h', decision={'overall_triage': 'ESCALATE'},
                             confidence=0.0, latency_ms=None, usage=None, provider_cost_usd=None, shadow_mode=False, error='timeout')
    assert store.cached_ai_decision(layer='jev', job_id='j', model_name='m', prompt_version='p', input_hash='h') is None
    store.close()


def test_worth_reviewing_routes_with_calibrated_thresholds():
    from src.ai.jev import route_from_evidence
    s = settings(jev_shadow_mode=False, jev_shortlist_min_probability=0.5, jev_reject_below=0.10)

    def route(worth, fit):
        decision = make_jev('j', triage='ESCALATE', confidence=0.5, evidence_probabilities={'worth_reviewing': worth, 'overall_fit': fit})
        return route_from_evidence(decision, s).overall_triage

    assert route(0.05, 0.5) == 'HARD_REJECT'   # e.g. an affiliate sales role abroad
    assert route(0.12, 1.1) == 'ESCALATE'      # GPT called these a stretch: never rejected
    assert route(0.25, 2.1) == 'ESCALATE'      # in between: no shortlist from the old positive-count rule
    assert route(0.55, 2.3) == 'SHORTLIST'     # e.g. functioneel beheer at a municipality
    assert route(0.55, 1.5) == 'ESCALATE'      # worth a look, but fit too low to jump the queue


def test_blocker_questions_reject_on_a_clear_hard_requirement():
    from src.ai.jev import route_from_evidence
    s = settings(jev_shadow_mode=False, jev_shortlist_min_probability=0.5, jev_reject_below=0.25)

    def route(**p):
        decision = make_jev('j', triage='ESCALATE', confidence=0.5, evidence_probabilities={'worth_reviewing': 0.6, 'overall_fit': 2.5, **p})
        return route_from_evidence(decision, s)

    assert route(block_language=0.96).overall_triage == 'HARD_REJECT'          # "fluent in English and Russian"
    assert route(block_experience=0.92).overall_triage == 'HARD_REJECT'        # "3-5 years as a CSM"
    assert route(block_seniority=0.93).overall_triage == 'SHORTLIST'           # a "lead" role GPT still called a stretch
    assert route(block_seniority=0.97).overall_triage == 'HARD_REJECT'
    assert route(block_qualification=0.62).overall_triage == 'SHORTLIST'       # Den Haag scored 0.62 here and is an apply
    assert 'block_language' in route(block_language=0.96).rationale


class DeadKeyProvider:
    def __init__(self):
        self.calls = 0

    def decide(self, **_kwargs):
        from src.ai.provider import AIProviderError
        self.calls += 1
        raise AIProviderError('OpenRouter Decisions HTTP 401', status_code=401, retryable=False)


def test_a_dead_key_stops_jev_and_fails_the_gate_loudly(tmp_path: Path, config_v2, monkeypatch):
    import pytest
    jobs = [make_job(f'Implementation Specialist {i}', f'job-{i}') for i in range(40)]
    s = settings(jev_shadow_mode=False, jev_batch_size=1)
    provider = DeadKeyProvider()
    run = JevClassifier(provider, s).classify(jobs, config_v2, run_id='r')
    assert provider.calls == 1  # not 40 identical 401s
    assert run.fatal and '401' in run.fatal

    monkeypatch.setattr(production, 'JevClassifier', lambda *_a, **_k: JevClassifier(DeadKeyProvider(), s))
    store = JobStore(tmp_path / 'jobs.db')
    try:
        with pytest.raises(production.AIKeyRejected):
            production.screen_with_jev(jobs, config_v2, store, 'run-1', s)
    finally:
        store.close()


def test_the_scan_preflight_fails_on_a_rejected_key(monkeypatch):
    import pytest
    from careeros import keys
    from src import cli
    monkeypatch.setattr(keys, 'key_status', lambda *a, **k: {'ok': False, 'status': 401, 'detail': 'sleutel ongeldig'})
    with pytest.raises(production.AIKeyRejected):
        cli.check_ai_key({})
    monkeypatch.setattr(keys, 'key_status', lambda *a, **k: {'ok': True, 'remaining': 12.5})
    stats = {}
    cli.check_ai_key(stats)
    assert stats['ai_credit_remaining_usd'] == 12.5
