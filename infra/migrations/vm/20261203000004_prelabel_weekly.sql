-- The learning loop: LLM pre-labels live in their own table (never mixed with human labels), and
-- the weekly human review is a fifth label split.

-- migrate:up
alter table label drop constraint label_split_check;
alter table label add constraint label_split_check
  check (split in ('dev', 'test', 'stratum', 'tune', 'weekly'));

create table prelabel (
  update_uid uuid not null references incident_update (uid),
  provider text not null,
  model text not null,
  prompt_version text not null,
  upstream_named text not null,
  stated_start_at text,
  batch uuid not null,
  labelled_at timestamptz not null default now(),
  primary key (update_uid, provider, model, prompt_version)
);
create index prelabel_day on prelabel (provider, model, labelled_at);

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'analysis') then
    grant select, insert, update, delete on prelabel to analysis;
  end if;
  if exists (select 1 from pg_roles where rolname = 'readonly') then
    grant select on prelabel to readonly;
  end if;
end $$;

-- migrate:down
drop table prelabel;
alter table label drop constraint label_split_check;
alter table label add constraint label_split_check
  check (split in ('dev', 'test', 'stratum', 'tune'));
