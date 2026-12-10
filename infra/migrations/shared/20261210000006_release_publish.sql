-- Step 4.7: the sync records each release in Neon too, so the Worker can report it.

-- migrate:up
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'collector') then
    grant insert on release to collector;
  end if;
end $$;

-- migrate:down
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'collector') then
    revoke insert on release from collector;
  end if;
end $$;
