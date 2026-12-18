-- Mail scan: what happened with each message, what it suggests, and where an automatic step can be undone to.
-- Only metadata, the snippet and a one-line summary are kept; message bodies are never stored.
alter table cos.messages add column status text not null default 'review'
  check (status in ('applied', 'noted', 'review', 'ignored', 'skipped'));
alter table cos.messages add column suggested_stage text;
alter table cos.messages add column from_stage text;
alter table cos.messages add column summary text not null default '';
create index messages_received on cos.messages (received_at desc);
create index messages_status on cos.messages (status) where status = 'review';
