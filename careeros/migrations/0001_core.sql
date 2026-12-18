-- Career OS v2 core schema. Single user; access is controlled at the app edge (Tailscale identity).
create extension if not exists pgcrypto;
create schema if not exists cos;

create or replace function cos.touch_updated_at() returns trigger language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end $$;

create table cos.organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  name_key text not null unique,
  website text,
  notes text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table cos.opportunities (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid references cos.organizations(id),
  title text not null,
  company text not null default '',
  location text not null default '',
  url text,
  apply_url text,
  source text not null,
  source_ref text not null,
  description text not null default '',
  posted_at timestamptz,
  closes_at timestamptz,
  first_seen_at timestamptz,
  last_seen_at timestamptz,
  radar_result text,
  radar_reason text,
  radar_score numeric,
  track text,
  signals jsonb not null default '{}',
  ranking jsonb not null default '{}',
  triage text not null default 'new' check (triage in ('new', 'saved', 'skipped', 'dismissed')),
  triage_reason text,
  raw jsonb not null default '{}',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (source, source_ref)
);
create index opportunities_last_seen on cos.opportunities (last_seen_at desc);
create index opportunities_result_score on cos.opportunities (radar_result, radar_score desc);
create index opportunities_url on cos.opportunities (url);
create index opportunities_search on cos.opportunities
  using gin (to_tsvector('dutch', title || ' ' || company || ' ' || location));

create table cos.applications (
  id uuid primary key default gen_random_uuid(),
  opportunity_id uuid not null unique references cos.opportunities(id),
  stage text not null check (stage in ('interested', 'preparing', 'ready', 'submitted', 'in_process',
                                       'offer', 'accepted', 'rejected', 'withdrawn', 'closed')),
  submitted_at timestamptz,
  closed_reason text,
  next_action text,
  next_action_at date,
  follow_up_at date,
  cv_variant text,
  notes text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index applications_stage on cos.applications (stage);

-- Append-only timeline: corrections are new events, never edits.
create table cos.events (
  id bigserial primary key,
  occurred_at timestamptz not null default now(),
  opportunity_id uuid references cos.opportunities(id),
  application_id uuid references cos.applications(id),
  kind text not null,
  actor text not null default 'system' check (actor in ('system', 'user', 'ai', 'import')),
  summary text not null,
  data jsonb not null default '{}'
);
create index events_opportunity on cos.events (opportunity_id, occurred_at desc);
create index events_recent on cos.events (occurred_at desc);

create table cos.assessments (
  id uuid primary key default gen_random_uuid(),
  opportunity_id uuid not null references cos.opportunities(id),
  created_at timestamptz not null default now(),
  model text not null,
  prompt_version text not null,
  verdict text check (verdict in ('apply', 'stretch', 'skip')),
  fit_score numeric,
  summary text not null default '',
  report jsonb not null default '{}',
  cost_usd numeric
);
create index assessments_opportunity on cos.assessments (opportunity_id, created_at desc);

create table cos.evidence (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('paid_experience', 'project', 'qualification', 'result', 'education')),
  title text not null,
  organization text not null default '',
  period_start date,
  period_end date,
  summary text not null default '',
  result text not null default '',
  skills text[] not null default '{}',
  url text,
  verified boolean not null default false,
  source text not null default 'manual',
  source_ref text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (source, source_ref)
);

create table cos.documents (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('cv', 'letter', 'answers', 'other')),
  title text not null,
  language text not null default 'nl' check (language in ('nl', 'en')),
  application_id uuid references cos.applications(id),
  content text not null default '',
  version integer not null default 1,
  status text not null default 'draft' check (status in ('draft', 'approved', 'sent', 'archived')),
  external_url text,
  drive_file_id text,
  source text not null default 'manual',
  source_ref text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (source, source_ref)
);

create table cos.messages (
  id uuid primary key default gen_random_uuid(),
  provider_id text not null unique,
  thread_id text,
  application_id uuid references cos.applications(id),
  received_at timestamptz not null,
  sender text not null default '',
  subject text not null default '',
  snippet text not null default '',
  classification text check (classification in ('receipt', 'rejection', 'invitation', 'offer', 'question', 'alert', 'other')),
  confidence numeric,
  processed_at timestamptz
);

create table cos.contacts (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid references cos.organizations(id),
  name text not null,
  role text not null default '',
  email text,
  phone text,
  notes text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table cos.development_goals (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  skill text not null default '',
  status text not null default 'planned' check (status in ('planned', 'active', 'done', 'paused')),
  target text not null default '',
  due_date date,
  progress integer check (progress between 0 and 100),
  evidence_id uuid references cos.evidence(id),
  source text not null default 'manual',
  source_ref text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (source, source_ref)
);

-- Search criteria are versioned data; the engine reads the latest row.
create table cos.criteria (
  version serial primary key,
  created_at timestamptz not null default now(),
  actor text not null default 'user',
  note text not null default '',
  config jsonb not null
);

-- Job ledger for scans and background work.
create table cos.runs (
  id text primary key,
  job text not null,
  started_at timestamptz not null,
  finished_at timestamptz,
  status text not null check (status in ('running', 'success', 'degraded', 'failed')),
  stats jsonb not null default '{}',
  error text
);
create index runs_job_recent on cos.runs (job, started_at desc);

create table cos.reviews (
  id uuid primary key default gen_random_uuid(),
  period_start date not null,
  period_end date not null,
  metrics jsonb not null default '{}',
  summary text not null default '',
  created_at timestamptz not null default now()
);

create table cos.decisions (
  id uuid primary key default gen_random_uuid(),
  decided_at timestamptz not null default now(),
  title text not null,
  decision text not null,
  rationale text not null default '',
  direction text,
  review_id uuid references cos.reviews(id)
);

create table cos.settings (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);

do $$
declare t text;
begin
  foreach t in array array['organizations', 'opportunities', 'applications', 'evidence', 'documents',
                           'contacts', 'development_goals'] loop
    execute format('create trigger %I before update on cos.%I for each row execute function cos.touch_updated_at()',
                   t || '_touch', t);
  end loop;
end $$;
