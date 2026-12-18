-- Every version of a CV, letter or answer sheet is kept: a rewrite or an edit can never change what was sent.
create table cos.document_revisions (
  id bigserial primary key,
  document_id uuid not null references cos.documents(id),
  version integer not null,
  status text not null,
  content text not null,
  created_at timestamptz not null default now()
);
create index document_revisions_document on cos.document_revisions (document_id, id desc);

create function cos.record_document_revision() returns trigger language plpgsql as $$
begin
  if tg_op = 'INSERT' or new.content is distinct from old.content or new.status is distinct from old.status then
    insert into cos.document_revisions (document_id, version, status, content) values (new.id, new.version, new.status, new.content);
  end if;
  return new;
end $$;

create trigger documents_revision after insert or update on cos.documents
  for each row execute function cos.record_document_revision();

-- Snapshot of earlier documents, so history starts complete.
insert into cos.document_revisions (document_id, version, status, content)
  select id, version, status, content from cos.documents;
