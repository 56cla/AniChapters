
begin;

do $create_reviewed$
begin
if to_regclass('public.season_chapters') is null then
create table public.season_chapters (
  id bigint generated always as identity primary key,
  series text not null,
  episode integer not null check (episode >= 0),
  duration_ms bigint not null check (duration_ms > 0),
  fingerprint text not null check (length(fingerprint) = 64),
  track integer not null,
  release_type text not null,
  engine text not null,
  verified boolean not null check (verified),
  timing jsonb not null check (jsonb_typeof(timing)='object' and timing ?& array['op','ed','absent']),
  created_at timestamptz not null default now()
);
create index if not exists season_lookup on public.season_chapters
 (fingerprint,series,episode,track,duration_ms,release_type,engine,created_at desc);
alter table public.season_chapters enable row level security;
revoke all on public.season_chapters from public, anon, authenticated;
grant select on public.season_chapters to anon,authenticated;
create policy read_submissions on public.season_chapters for select to anon,authenticated using(verified);
end if;
end $create_reviewed$;


do $create_pending$
begin
if to_regclass('public.season_detections') is null then
create table public.season_detections (
  id text primary key check (id ~ '^[0-9a-f]{64}$'),
  series text not null check (length(series) between 1 and 250),
  episode integer not null check (episode>0),
  duration_ms bigint not null check (duration_ms>0),
  fingerprint text not null check (fingerprint ~ '^[0-9a-f]{64}$'),
  track integer not null check (track>=0),
  release_type text not null check (length(release_type)<=50),
  engine text not null check (length(engine) between 1 and 40),
  timing jsonb not null check (jsonb_typeof(timing)='object' and
    timing ?& array['op','ed','absent'] and
    jsonb_typeof(timing->'absent')='array' and
    jsonb_typeof(timing->'op') in ('object','null') and
    jsonb_typeof(timing->'ed') in ('object','null') and
    octet_length(timing::text)<8192),
  created_at timestamptz not null default now()
);
create index if not exists season_detections_series_episode
 on public.season_detections(series,episode,created_at desc);
alter table public.season_detections enable row level security;
revoke all on public.season_detections from anon,authenticated;
grant select(id),insert(id,series,episode,duration_ms,fingerprint,track,release_type,engine,timing)
 on public.season_detections to anon,authenticated;
create policy read_detection_ids on public.season_detections for select to anon,authenticated using(true);
create policy append_detections on public.season_detections for insert to anon,authenticated with check(true);
end if;
end $create_pending$;
commit;
