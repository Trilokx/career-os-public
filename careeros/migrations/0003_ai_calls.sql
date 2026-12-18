-- Every model call is recorded with its cost; the monthly budget is enforced against this ledger.
create table cos.ai_calls (
  id bigserial primary key,
  created_at timestamptz not null default now(),
  purpose text not null,
  model text not null,
  opportunity_id uuid references cos.opportunities(id),
  input_tokens integer not null default 0,
  output_tokens integer not null default 0,
  cache_read_tokens integer not null default 0,
  cache_write_tokens integer not null default 0,
  cost_usd numeric not null default 0,
  status text not null check (status in ('ok', 'refused', 'invalid', 'error', 'over_budget')),
  error text
);
create index ai_calls_month on cos.ai_calls (created_at);
