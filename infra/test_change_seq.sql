-- Fails (ON_ERROR_STOP) unless change_seq moves exactly when it should. Rolled back at the end.
begin;
insert into service values ('s', 'S', 'c', 'upstream', 'statuspage', 'https://s.test', now());
insert into incident
  (uid, service_slug, external_id, title, impact, created_at, ingest_mode, first_seen_at,
   available_at, content_hash)
  values (gen_random_uuid(), 's', 'x', 't', 'minor', now(), 'backfill', now(), now(), 'h1');

do $$
declare
  first bigint;
  same bigint;
  edited bigint;
begin
  select change_seq into first from incident where external_id = 'x';
  update incident set title = 'ignored', change_seq = 0 where external_id = 'x';
  select change_seq into same from incident where external_id = 'x';
  assert same = first, 'unchanged hash must keep change_seq';

  insert into incident
    (uid, service_slug, external_id, title, impact, created_at, ingest_mode, first_seen_at,
     available_at, content_hash)
    values (gen_random_uuid(), 's', 'x', 't2', 'minor', now(), 'live', now(), now(), 'h2')
    on conflict (service_slug, external_id)
    do update set title = excluded.title, content_hash = excluded.content_hash;
  select change_seq into edited from incident where external_id = 'x';
  assert edited > first, 'an edit must increase change_seq';
end $$;
rollback;
