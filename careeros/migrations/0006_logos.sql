-- Employer logos, fetched by the worker from the employer's own site and served by Career OS.
alter table cos.organizations add column logo bytea;
alter table cos.organizations add column logo_type text;
alter table cos.organizations add column logo_checked_at timestamptz;
