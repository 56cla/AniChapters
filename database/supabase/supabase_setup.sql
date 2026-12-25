

begin;

create table if not exists public.shared_chapters (
    id bigserial primary key,
    anime_id integer not null,
    anime_title text not null default '',
    season_number integer not null default 1,
    episode_number integer not null,
    chapters_json jsonb not null default '[]',
    confidence text not null default 'medium'
        check (confidence in ('high','medium','low','fallback')),
    use_count integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    video_duration_ms bigint,
    constraint uq_shared_chapters unique (anime_id,season_number,episode_number)
);

alter table public.shared_chapters add column if not exists video_duration_ms bigint;
create unique index if not exists uq_shared_chapters
    on public.shared_chapters (anime_id,season_number,episode_number);

alter table public.shared_chapters enable row level security;
revoke all on public.shared_chapters from public, anon, authenticated;
grant select on public.shared_chapters to anon, authenticated;
grant insert (anime_id,anime_title,season_number,episode_number,chapters_json,confidence,video_duration_ms)
    on public.shared_chapters to anon, authenticated;

drop policy if exists allow_public_update on public.shared_chapters;
drop policy if exists allow_public_read on public.shared_chapters;
drop policy if exists allow_public_insert on public.shared_chapters;
drop policy if exists archive_no_updates on public.shared_chapters;
drop policy if exists archive_no_deletes on public.shared_chapters;
create policy allow_public_read on public.shared_chapters for select
    to anon,authenticated using (true);
create policy allow_public_insert on public.shared_chapters for insert
    to anon,authenticated with check (
      anime_id>0 and char_length(trim(anime_title)) between 1 and 250
      and season_number>0 and episode_number>0 and video_duration_ms>0
      and confidence in ('high','medium') and use_count=0
      and jsonb_typeof(chapters_json)='array' and jsonb_array_length(chapters_json) between 1 and 5
      and octet_length(chapters_json::text)<8192
      and chapters_json->0->>'timestamp_ms'='0'
      and chapters_json @> '[{"name":"Episode"}]'::jsonb
    );
create policy archive_no_updates on public.shared_chapters as restrictive for update
    to anon, authenticated using(false) with check(false);
create policy archive_no_deletes on public.shared_chapters as restrictive for delete
    to anon, authenticated using(false);

do $permissions$
declare
    sequence_name regclass := pg_get_serial_sequence('public.shared_chapters','id')::regclass;
begin
    if sequence_name is not null then
        execute format('revoke all on sequence %s from public, anon, authenticated',sequence_name);
        execute format('grant usage on sequence %s to anon, authenticated',sequence_name);
    end if;
    if to_regprocedure('public.increment_use_count(integer,integer,integer)') is not null then
        revoke execute on function public.increment_use_count(integer,integer,integer)
          from public,anon,authenticated;
    end if;
end $permissions$;

notify pgrst, 'reload schema';
commit;
