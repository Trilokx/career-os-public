-- Is this employer a real, established company? Judged once per organisation and cached, so daily picks
-- only offer vacancies at employers that inspire trust.
alter table cos.organizations
  add column trust text check (trust in ('established', 'unknown', 'avoid')),
  add column trust_reason text,
  add column trust_employees text,
  add column trust_checked_at timestamptz;
