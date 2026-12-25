


begin;
do $protect$
begin
  if to_regclass('public.shared_chapters') is not null then
    alter table public.shared_chapters enable row level security;
    drop policy if exists allow_public_insert on public.shared_chapters;
    drop policy if exists allow_public_update on public.shared_chapters;
    revoke all on public.shared_chapters from public, anon, authenticated;
    grant select on public.shared_chapters to anon, authenticated;
  end if;
  if to_regprocedure('public.increment_use_count(integer,integer,integer)') is not null then
    revoke execute on function public.increment_use_count(integer,integer,integer)
      from public, anon, authenticated;
  end if;
  if to_regclass('public.season_chapters') is not null then
    alter table public.season_chapters enable row level security;
    drop policy if exists append_submissions on public.season_chapters;
    revoke all on public.season_chapters from public, anon, authenticated;
    grant select on public.season_chapters to anon, authenticated;
  end if;
  if to_regclass('public.season_detections') is not null then
    alter table public.season_detections enable row level security;
    revoke all on public.season_detections from public, anon, authenticated;
    grant select(id), insert(id,series,episode,duration_ms,fingerprint,track,release_type,engine,timing)
      on public.season_detections to anon, authenticated;
  end if;
end $protect$;
commit;
