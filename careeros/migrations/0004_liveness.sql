-- Verified at the source before a vacancy is shown: open, closed or unknown.
alter table cos.opportunities add column liveness text check (liveness in ('open', 'closed', 'unknown'));
alter table cos.opportunities add column verified_at timestamptz;

-- Backfill structured salary and closing date for portal vacancies imported before the sink stored them.
update cos.opportunities
set signals = signals || jsonb_build_object('salary_month', jsonb_build_array(
      (regexp_match(description, 'Salaris: EUR (\d+) - (\d+) per maand'))[1]::numeric,
      (regexp_match(description, 'Salaris: EUR (\d+) - (\d+) per maand'))[2]::numeric))
where description ~ 'Salaris: EUR \d+ - \d+ per maand' and not signals ? 'salary_month';

update cos.opportunities
set closes_at = ((regexp_match(description, 'Sluitingsdatum: (\d{4}-\d{2}-\d{2})'))[1] || 'T23:59:59+02:00')::timestamptz
where closes_at is null and description ~ 'Sluitingsdatum: \d{4}-\d{2}-\d{2}';
