-- Tables that exist in both the VM and Neon (PLAN 6.1). All times are UTC.

-- migrate:up
create sequence change_seq;

-- change_seq moves on insert and whenever the content hash changes, so a pull sees edits.
create function bump_change_seq() returns trigger language plpgsql as $$
begin
  if tg_op = 'INSERT' then
    new.change_seq := nextval('change_seq');
  elsif new.content_hash is distinct from old.content_hash then
    new.change_seq := nextval('change_seq');
  else
    new.change_seq := old.change_seq;
  end if;
  return new;
end $$;

create table service (
  slug text primary key,
  name text not null,
  category text not null,
  role text not null check (role in ('upstream', 'downstream')),
  platform text not null,
  status_url text not null,
  included_at timestamptz not null,
  source_status text not null default 'active'
);

create table provider_alias (
  alias text primary key,
  service_slug text not null references service (slug)
);

create table incident (
  uid uuid primary key,
  service_slug text not null references service (slug),
  external_id text not null,
  title text not null,
  impact_raw text,
  impact text not null check (impact in ('none', 'minor', 'major', 'critical')),
  created_at timestamptz not null,
  resolved_at timestamptz,
  backfilled boolean not null default false,
  ingest_mode text not null check (ingest_mode in ('backfill', 'live')),
  first_seen_at timestamptz not null,
  available_at timestamptz not null,
  content_hash text not null,
  change_seq bigint not null,
  unique (service_slug, external_id)
);
create index incident_change_seq on incident (change_seq);
create index incident_service_created on incident (service_slug, created_at);
create trigger incident_change before insert or update on incident
  for each row execute function bump_change_seq();

create table incident_update (
  uid uuid primary key,
  incident_uid uuid not null references incident (uid) on delete cascade,
  external_id text not null,
  status text not null,
  body text not null,
  created_at timestamptz not null,
  first_seen_at timestamptz not null,
  available_at timestamptz not null,
  content_hash text not null,
  change_seq bigint not null,
  unique (incident_uid, external_id)
);
create index incident_update_change_seq on incident_update (change_seq);
create trigger incident_update_change before insert or update on incident_update
  for each row execute function bump_change_seq();

create table incident_component (
  incident_uid uuid not null references incident (uid) on delete cascade,
  name text not null,
  primary key (incident_uid, name)
);

create table event_cluster (
  uid uuid primary key,
  service_slug text not null references service (slug),
  start_at timestamptz not null,
  end_at timestamptz,
  method_version text not null
);

create table event_cluster_member (
  cluster_uid uuid not null references event_cluster (uid) on delete cascade,
  incident_uid uuid not null references incident (uid) on delete cascade,
  primary key (cluster_uid, incident_uid)
);

create table extraction (
  update_uid uuid not null references incident_update (uid) on delete cascade,
  model text not null,
  model_revision text not null,
  prompt_version text not null,
  upstream_named text not null,
  stated_start_at timestamptz,
  created_at timestamptz not null default now(),
  primary key (update_uid, model_revision, prompt_version)
);

create table dependency_edge (
  upstream_slug text not null references service (slug),
  downstream_slug text not null references service (slug),
  window_min integer not null,
  method_version text not null,
  release_id text not null,
  scope text not null check (scope in ('all', 'period')),
  period text not null default '',
  n_u integer not null,
  n_d integer not null,
  n_hits integer not null,
  p_null double precision not null,
  p_value double precision not null,
  q_value double precision not null,
  lag_median_min double precision,
  stated_support integer not null default 0,
  primary key (upstream_slug, downstream_slug, window_min, method_version, release_id, scope, period)
);

create table duration_prediction (
  incident_uid uuid not null references incident (uid) on delete cascade,
  model_version text not null,
  p10_min double precision not null,
  p50_min double precision not null,
  p90_min double precision not null,
  predicted_at timestamptz not null,
  primary key (incident_uid, model_version)
);

create table ingest_run (
  id bigint generated always as identity primary key,
  shard integer not null,
  started_at timestamptz not null,
  finished_at timestamptz,
  hosts_ok integer not null default 0,
  hosts_failed integer not null default 0,
  hosts_skipped_breaker integer not null default 0,
  rows_new integer not null default 0,
  cpu_ms double precision -- from platform analytics; a Worker cannot measure its own CPU time
);
create index ingest_run_started on ingest_run (started_at);

create table quarantine (
  id bigint generated always as identity primary key,
  source text not null,
  service_slug text,
  reason text not null,
  payload text not null,
  created_at timestamptz not null default now()
);

create table release (
  release_id text primary key,
  created_at timestamptz not null default now(),
  data_cutoff timestamptz not null,
  git_commit text not null
);

-- Stubs; real definitions arrive in step 4.7. Unique indexes allow REFRESH ... CONCURRENTLY.
create materialized view service_stats as
  select service_slug, count(*) as incidents from incident group by service_slug;
create unique index service_stats_key on service_stats (service_slug);

create materialized view edge_summary as
  select release_id, upstream_slug, count(*) as edges
  from dependency_edge where scope = 'all' group by release_id, upstream_slug;
create unique index edge_summary_key on edge_summary (release_id, upstream_slug);

-- Least privilege (PLAN 11.6). Roles are created outside migrations; absent ones are skipped.
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'collector') then
    grant usage on schema public to collector;
    grant usage on sequence change_seq to collector;
    grant select on release, dependency_edge to collector;
    grant select, insert, update on service to collector;
    grant select, insert, update, delete on incident, incident_update, incident_component
      to collector;
    grant select, insert, delete on ingest_run, quarantine to collector;
  end if;
  if exists (select 1 from pg_roles where rolname = 'analysis') then
    grant usage on schema public to analysis;
    grant usage on sequence change_seq to analysis;
    grant select on all tables in schema public to analysis;
    grant insert, update, delete on provider_alias, event_cluster, event_cluster_member,
      extraction, dependency_edge, duration_prediction, release to analysis;
  end if;
  if exists (select 1 from pg_roles where rolname = 'readonly') then
    grant usage on schema public to readonly;
    grant select on all tables in schema public to readonly;
  end if;
end $$;

-- migrate:down
drop materialized view edge_summary;
drop materialized view service_stats;
drop table release, quarantine, ingest_run, duration_prediction, dependency_edge, extraction,
  event_cluster_member, event_cluster, incident_component, incident_update, incident,
  provider_alias, service;
drop function bump_change_seq();
drop sequence change_seq;
