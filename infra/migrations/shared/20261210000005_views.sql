-- Step 4.7: real definitions for the two stub views. service_stats mirrors
-- analysis/service_stats.py (tests/test_views_db.py compares them); change both together.

-- migrate:up
drop materialized view service_stats;
drop materialized view edge_summary;

create materialized view service_stats as
with posted as (
  select service_slug, created_at from incident
  where not backfilled and impact <> 'none' and created_at <= now()
),
-- window 0 is the last 30 days, windows 1..12 are the baseline
windows as (
  select s.service_slug, s.first_at, k, count(p.created_at) as n
  from (select service_slug, min(created_at) as first_at from posted group by service_slug) s
  cross join generate_series(0, 12) as k
  left join posted p on p.service_slug = s.service_slug
    and p.created_at > now() - (k + 1) * interval '720 hours'
    and p.created_at <= now() - k * interval '720 hours'
  group by s.service_slug, s.first_at, k
),
agg as (
  select service_slug,
    first_at <= now() - 12 * interval '720 hours' as complete,
    sum(n) filter (where k = 0) as current_30d,
    (avg(n) filter (where k > 0))::double precision as mean_30d,
    (stddev_samp(n) filter (where k > 0))::double precision as sd_30d
  from windows group by service_slug, first_at
)
select service_slug,
  current_30d::integer as current_30d,
  case when complete then mean_30d end as mean_30d,
  case when complete then sd_30d end as sd_30d,
  coalesce(
    complete and current_30d >= 3
      and current_30d > mean_30d + 2 * greatest(sd_30d, sqrt(mean_30d)),
    false
  ) as unusual
from agg;
create unique index service_stats_key on service_stats (service_slug);

-- dependency_edge holds only edges that passed the FDR cut
create materialized view edge_summary as
select release_id, upstream_slug,
  count(*)::integer as edges,
  (count(*) filter (where stated_support > 0))::integer as stated_edges,
  min(q_value) as best_q
from dependency_edge where scope = 'all' group by release_id, upstream_slug;
create unique index edge_summary_key on edge_summary (release_id, upstream_slug);

do $$
declare r text;
begin
  foreach r in array array['analysis', 'readonly'] loop
    if exists (select 1 from pg_roles where rolname = r) then
      execute format('grant select on service_stats, edge_summary to %I', r);
    end if;
  end loop;
end $$;

-- migrate:down
drop materialized view service_stats;
drop materialized view edge_summary;
create materialized view service_stats as
  select service_slug, count(*) as incidents from incident group by service_slug;
create unique index service_stats_key on service_stats (service_slug);
create materialized view edge_summary as
  select release_id, upstream_slug, count(*) as edges
  from dependency_edge where scope = 'all' group by release_id, upstream_slug;
create unique index edge_summary_key on edge_summary (release_id, upstream_slug);
