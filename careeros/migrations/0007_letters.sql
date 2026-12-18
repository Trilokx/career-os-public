-- AI letters keep what to verify before sending and which model wrote them; AI calls may now serve letters too.
alter table cos.documents add column notes jsonb not null default '[]';
alter table cos.documents add column model text;
