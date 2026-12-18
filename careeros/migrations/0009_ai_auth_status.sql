-- A key or credit failure is its own status, so health, alerts and the ledger can tell it apart from a model hiccup.
alter table cos.ai_calls drop constraint if exists ai_calls_status_check;
alter table cos.ai_calls add constraint ai_calls_status_check
  check (status in ('ok', 'refused', 'invalid', 'error', 'over_budget', 'auth_error'));
