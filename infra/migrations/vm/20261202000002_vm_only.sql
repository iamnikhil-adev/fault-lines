-- Tables that exist only in the VM (PLAN 6.1): versions, labels, RAG, job queue, sync cursor.

-- migrate:up
create extension if not exists vector;

create table incident_version (
  incident_uid uuid not null references incident (uid) on delete cascade,
  fetched_at timestamptz not null,
  content_hash text not null,
  raw_jsonb jsonb not null,
  primary key (incident_uid, content_hash)
);

create table label (
  update_uid uuid not null references incident_update (uid),
  labeller text not null,
  round integer not null,
  split text not null check (split in ('dev', 'test', 'stratum')),
  fields_jsonb jsonb not null,
  created_at timestamptz not null default now(),
  unique (update_uid, labeller, round)
);

create table chunk (
  uid uuid primary key,
  update_uid uuid not null references incident_update (uid) on delete cascade,
  body text not null,
  content_hash text not null,
  tsv tsvector generated always as (to_tsvector('english', body)) stored
);
create index chunk_tsv on chunk using gin (tsv);

create table embedding (
  chunk_uid uuid not null references chunk (uid) on delete cascade,
  model_revision text not null,
  vector halfvec(384) not null,
  primary key (chunk_uid, model_revision)
);
create index embedding_hnsw on embedding using hnsw (vector halfvec_cosine_ops);

create table job (
  id bigint generated always as identity primary key,
  kind text not null,
  payload_jsonb jsonb not null,
  status text not null default 'queued' check (status in ('queued', 'running', 'done', 'failed')),
  attempts integer not null default 0,
  run_after timestamptz not null default now(), -- retry backoff
  lease_until timestamptz,
  last_error text,
  created_at timestamptz not null default now()
);
create index job_claim on job (kind, run_after, id) where status in ('queued', 'running');

-- Highest Neon change_seq already pulled, per table.
create table sync_cursor (
  table_name text primary key,
  last_change_seq bigint not null
);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'collector') then
    grant select, insert on incident_version to collector;
  end if;
  if exists (select 1 from pg_roles where rolname = 'analysis') then
    grant select on incident_version to analysis;
    grant select, insert, update, delete on label, chunk, embedding, job, sync_cursor to analysis;
  end if;
  if exists (select 1 from pg_roles where rolname = 'readonly') then
    grant select on incident_version, chunk, embedding, job, sync_cursor to readonly;
    -- not label: sealed test labels stay out of exports until step 7.1. The VM's default
    -- privileges grant new tables to readonly, so take it back explicitly.
    revoke select on label from readonly;
  end if;
end $$;

-- migrate:down
drop table sync_cursor, job, embedding, chunk, label, incident_version;
