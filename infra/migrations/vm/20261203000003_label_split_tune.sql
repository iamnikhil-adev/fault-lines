-- The tune set (decisions.md: stratum-only tuning protocol) is a fourth label split.

-- migrate:up
alter table label drop constraint label_split_check;
alter table label add constraint label_split_check
  check (split in ('dev', 'test', 'stratum', 'tune'));

-- migrate:down
alter table label drop constraint label_split_check;
alter table label add constraint label_split_check
  check (split in ('dev', 'test', 'stratum'));
