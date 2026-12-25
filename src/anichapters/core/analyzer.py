from collections import defaultdict
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import requests
from anichapters.api.api_animethemes import (
    get_anime_themes,
    select_theme_for_episode,
    applies,
    catalog_identity,
    excluded,
)
from anichapters.core.chapters import write_chapters_xml
from anichapters.core.models import Chapter
from anichapters.core.project import HOME, Episode, stamp, validate
from anichapters.media.media import probe, extract, window, audio_id, atomic, unique, merge
from anichapters.core.season import Window, compare
from anichapters.core.specials import special_checks
import numpy as np
from anichapters.database.chapter_lookup import lookup, season_number
from anichapters.database.library import Library, index_key


def inspect_episode(e):
    fresh = Episode(e.path, selected=e.selected, number=e.number)
    try:
        fresh.file_stamp = stamp(e.path)
        if e.file_stamp == fresh.file_stamp and e.tracks and e.duration and not e.error:
            fresh.duration, fresh.tracks = e.duration, list(e.tracks)
        else:
            fresh.duration, fresh.tracks = probe(e.path)
        if fresh.selected not in [t.index for t in fresh.tracks]:
            fresh.selected = None
    except Exception as ex:
        fresh.error = str(ex)
    return fresh


@lru_cache(maxsize=48)
def reference_features(path, version):
    duration, tracks = probe(path)
    return duration, window(path, tracks[0].index, 0, duration)


def references(slug, tick, themes=None, workers=2):
    refs = []
    root = HOME / "references"
    root.mkdir(exist_ok=True)
    songs = get_anime_themes(slug) if themes is None else themes

    def load(theme):
        error = ""
        for url in dict.fromkeys((theme.audio_url, theme.video_url)):
            if not url:
                continue
            extension = ".ogg" if url == theme.audio_url else ".webm"
            path = root / (hashlib.sha256(url.encode()).hexdigest() + extension)
            try:
                if not path.exists():
                    response = requests.get(url, timeout=(8, 45))
                    response.raise_for_status()
                    atomic(path, response.content)
                theme.duration_ms, sample = reference_features(path, path.stat().st_mtime_ns)
                return theme, sample
            except Exception as exc:
                path.unlink(missing_ok=True)
                error = str(exc)
        return error

    for theme, result in parallel(
        load,
        [s for s in songs if s.type in ("OP", "ED")],
        workers,
        lambda song: tick(f"{song.label}   {song.title}"),
    ):
        if isinstance(result, tuple):
            refs.append(result)
        elif result:
            tick(result)
    if not refs:
        raise ValueError("No usable opening or ending references")
    return refs


def consensus(hits):
    hits = [h for h in hits if h.source == "theme" or h.score >= 80]
    if not hits:
        return None

    def group(h):
        return [
            k
            for k in hits
            if abs(k.start - h.start) <= 1800 and abs(k.end - h.end) <= 2400
        ]

    ranked = max(
        hits,
        key=lambda h: (
            h.score + min(16, len(group(h)) * 4) + (6 if h.source == "theme" else 0)
        ),
    )
    votes = group(ranked)
    if ranked.source == "theme":
        return ranked
    start, end = (int(median(getattr(h, f) for h in votes)) for f in ("start", "end"))
    return replace(
        ranked,
        start=start,
        end=end,
        score=min(99, ranked.score + min(6, 2 * (len(votes) - 1))),
        support=len(votes),
    )


def parallel(fn, jobs, workers, before):

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for k in range(0, len(jobs), workers):
            batch = jobs[k : k + workers]
            tasks = []
            for job in batch:
                before(job)
                tasks.append(pool.submit(fn, job))
            for job, task in zip(batch, tasks, strict=True):
                yield job, task.result()


def analyze(
    episodes,
    names,
    *,
    slug="",
    themes=None,
    release="Unknown",
    community=False,
    titles=(),
    force=None,
    progress=lambda *a: None,
    emit=lambda e: None,
    check=lambda: None,
    db=None,
    workers=2,
):

    db = db or Library()
    waves = {}
    results = []
    votes = defaultdict(list)
    frozen = set()
    total = len(episodes)
    workers = max(1, min(4, int(workers)))
    keys = {}
    check()
    if slug and themes is None:
        try:
            themes = get_anime_themes(slug, lambda msg, *_: progress(1, msg), True)
        except (RuntimeError, ValueError, requests.RequestException, OSError) as ex:
            progress(1, f"AnimeThemes unavailable • {ex}")
            themes = []
    catalog = themes if slug and themes else []

    identity = catalog_identity(slug) if slug else None

    def identify(e):
        e.series, e.release = slug, release
        if identity:
            e.anime_id, e.anime_title = identity
            e.season_number = season_number(e, [e.anime_title])

    compact = bool(catalog)

    def use_cached(e, file_key):
        if not db.load(e, names, file_key):
            return False
        if e.verified:
            return True

        long_tail = (
            e.ed
            and e.duration >= 1200000
            and e.duration - e.ed.end > min(240000, e.duration * 0.18)
        )
        if (
            e.reasons
            or long_tail
            or (
                catalog
                and set(e.absent) != set(excluded(catalog, e.number)) | set(e.omitted)
            )
        ):
            e.op = e.ed = None
            e.omitted = []
            e.absent = []
            e.rows = []
            e.origin = ""
            return False
        return not e.reasons

    for i, previous in enumerate(episodes):
        check()
        e = inspect_episode(previous)
        identify(e)
        results.append(e)
        if e.error:
            continue
        keys[i] = index_key(e)
        if keys[i] and e.path != force:
            e.signature = db.indexed(keys[i])
            if use_cached(e, keys[i]):
                frozen.add(i)
    if frozen:
        progress(3, f"Reused local timings for {len(frozen)} of {total} files")
    if community and slug:
        candidates = [i for i in keys if i not in frozen and results[i].path != force]
        lookup(
            [results[i] for i in candidates], names, catalog, titles, check, progress
        )
        shared = {i for i in candidates if results[i].origin == "Community"}
        frozen.update(shared)
        jobs = [i for i in keys if i not in frozen]
        if candidates:
            progress(
                6,
                f"Supabase   ·   Matches for review: {len(shared)}   ·   Files needing audio: {len(jobs)}",
            )
    else:
        jobs = list(keys) if set(keys) - frozen else []

    def start(i):
        check()
        progress(
            7 + int(36 * i / total),
            f"Audio  {i + 1}/{total}    {Path(results[i].path).name}",
        )

    def read_pair(i):
        e = results[i]
        try:
            return extract(
                e.path,
                e.track.index,
                e.duration,
                2 if workers > 1 and len(jobs) <= 2 else 1,
                compact and e.duration >= 1200000,
            )
        except Exception as ex:
            e.error = str(ex)
            return None

    lengths = defaultdict(lambda: {"OP": [], "ED": []})
    scanned = {}
    refs = []
    prefetch = {}
    if slug and jobs:

        def tick(msg):
            check()
            progress(6, "AnimeThemes   " + msg)

        try:
            needed = [
                t
                for t in catalog
                if any(applies(t, results[k].number) is not False for k in jobs)
            ]
            if needed and workers > 1:
                with ThreadPoolExecutor(max_workers=min(workers, 2)) as early:
                    prefetch = {i: early.submit(read_pair, i) for i in jobs[:2]}
                    refs = references(slug, tick, needed, workers)
            elif needed:
                refs = references(slug, tick, needed, workers)
        except InterruptedError:
            raise
        except Exception as ex:
            refs = []
            progress(6, "AnimeThemes unavailable • " + str(ex))

        def find_themes(i):
            e = results[i]
            for kind, tag in enumerate(("OP", "ED")):
                if tag in e.absent:
                    continue
                preferred = select_theme_for_episode(
                    [t for t, _ in refs], tag, e.number
                )
                choices = [
                    (song, sample)
                    for song, sample in refs
                    if song.type == tag and applies(song, e.number) is not False
                ]
                choices.sort(key=lambda item: item[0] != preferred)
                lengths[i][tag] = sorted(
                    {song.duration_ms for song, _ in choices if song.duration_ms}
                )

                def match(region, choices=choices, kind=kind):
                    for theme, ref in choices:
                        check()
                        pair = compare(region, ref, True)
                        if not pair:
                            continue
                        hit = pair[0]
                        if theme.duration_ms:
                            if abs((hit.end - hit.start) - theme.duration_ms) > max(
                                1200, theme.duration_ms * 0.05
                            ):
                                continue
                            hit = replace(
                                hit, end=min(e.duration, hit.start + theme.duration_ms)
                            )
                        if hit.score < 80 or (
                            kind == 1
                            and e.duration >= 1200000
                            and (
                                hit.start < e.duration * 0.53
                                or e.duration - hit.end > min(240000, e.duration * 0.18)
                            )
                        ):
                            continue
                        votes[i, kind].append(replace(hit, title=theme.title))
                        if hit.score >= 90:
                            return True
                    return False

                region = waves[i][kind]
                if (
                    not choices
                    or match(region)
                    or not lengths[i][tag]
                    or e.duration < 1200000
                ):
                    continue

                check()
                split = min(900000, int(e.duration * 0.60) // 100 * 100)
                try:
                    if kind == 0:
                        split = min(
                            e.duration, split + min(max(lengths[i][tag]), 180000)
                        )
                        start = len(region.features) * 100
                        if start >= split:
                            continue
                        extra = window(e.path, e.track.index, start, split - start)
                        full = Window(0, np.vstack((region.features, extra.features)))
                        scanned[i] = len(full.features) * 100
                    else:
                        start = region.origin - ((region.origin - split) // 100) * 100
                        if start >= region.origin:
                            continue
                        extra = window(
                            e.path, e.track.index, start, region.origin - start
                        )
                        full = Window(
                            start, np.vstack((extra.features, region.features))
                        )
                    match(full)
                except InterruptedError:
                    raise
                except (ValueError, RuntimeError, OSError):
                    continue

            check()
            e.op = consensus(votes[i, 0])
            e.ed = consensus(votes[i, 1])
            if i in scanned or (not e.ed and lengths[i]["ED"]):
                special_checks(e, waves[i][1], scanned.get(i, 0), lengths[i], check)
                if e.ed and e.ed.source == "credits":
                    votes[i, 1].append(e.ed)

    def process(i):

        start(i)
        pair = prefetch[i].result() if i in prefetch else read_pair(i)
        check()
        e = results[i]
        if pair is None:
            return
        try:
            signature = audio_id(pair)
            if e.signature and signature != e.signature:
                frozen.discard(i)
                e = results[i] = inspect_episode(e)
                identify(e)
            e.signature = signature
            waves[i] = pair
            if keys[i]:
                db.indexed(keys[i], signature)
            if i in frozen:
                return
            if e.path != force and use_cached(e, keys[i]):
                frozen.add(i)
                return
        except Exception as ex:
            waves.pop(i, None)
            e.error = str(ex)
            return
        e.absent = excluded(catalog, e.number)
        if refs:
            find_themes(i)

    if jobs:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for _ in pool.map(process, jobs):
                check()
    pending = set(waves) - frozen

    waves = dict(sorted(waves.items()))
    for i in sorted(pending):
        e = results[i]
        if e.absent and not e.omitted:
            progress(
                44,
                f"AnimeThemes   Episode {e.number}   ·   No {' or '.join(e.absent)} in the listed ranges",
            )

    def needs(i, kind):
        return (
            i in pending
            and ("OP", "ED")[kind] not in results[i].absent
            and not any(
                h.score >= 85 and h.source in ("theme", "credits")
                for h in votes[i, kind]
            )
        )

    pairs = []
    for i in waves:
        candidates = (
            waves.keys()
            if i == 0
            else sorted({total - 1, *(i + d for d in (1, 2, 3, 4, 5, 8, 13, 21))})
        )
        for j in candidates:
            if i < j and j in waves and any(needs(i, k) or needs(j, k) for k in (0, 1)):
                pairs.append((i, j))
    for ix, (i, j) in enumerate(pairs):
        check()
        progress(48 + int(46 * ix / len(pairs)), f"Season   {i + 1} × {j + 1}")
        if results[i].signature == results[j].signature:
            continue
        for kind in (0, 1):
            if not (needs(i, kind) or needs(j, kind)):
                continue
            tag = ("OP", "ED")[kind]
            entries = [t for t in catalog if t.type == tag]
            if tag in results[i].absent or tag in results[j].absent:
                continue
            if entries and not any(
                applies(t, results[i].number) is not False
                and applies(t, results[j].number) is not False
                for t in entries
            ):
                continue
            pair = compare(waves[i][kind], waves[j][kind])
            if pair:
                for idx, h in ((i, pair[0]), (j, pair[1])):
                    if not needs(idx, kind) or h.score < 80:
                        continue
                    expected = lengths[idx][tag]
                    if expected and not any(
                        abs(h.end - h.start - ms) <= max(3500, ms * 0.10)
                        for ms in expected
                    ):
                        continue
                    if kind == 1 and results[idx].duration - h.end > min(
                        240000, results[idx].duration * 0.25
                    ):
                        continue
                    votes[idx, kind].append(h)
    for i, e in enumerate(results):
        check()
        if i in pending and not e.error:
            try:
                e.op = consensus(votes[i, 0]) or e.op
                e.ed = consensus(votes[i, 1]) or e.ed
                e.origin = (
                    "Rolling credits"
                    if e.ed and e.ed.source == "credits"
                    else "AnimeThemes"
                    if e.absent or any(h and h.source == "theme" for h in (e.op, e.ed))
                    else "Season"
                )
                if not e.op and not e.ed and len(e.absent) < 2:
                    e.origin = "No match"
                if "OP" in e.absent:
                    e.op = None
                if "ED" in e.absent:
                    e.ed = None
                e.build(names)
                db.store(e)
            except Exception as ex:
                e.error = str(ex)
        if not force or force == e.path:
            emit(e)
    progress(100, "Done")
    return results


def output(
    e,
    folder,
    mode="xml",
    *,
    check=lambda: None,
    progress=lambda value: None,
    approved=False,
):
    if not e.unchanged():
        raise ValueError("Video changed. Analyze again.")
    validate(e.rows, e.duration)
    chapters = [Chapter(t, n) for t, n, _ in e.rows]
    with TemporaryDirectory() as work:
        xml = Path(work) / "chapters.xml"
        if not write_chapters_xml(chapters, str(xml)):
            raise OSError("Cannot write XML")
        if mode == "xml":
            target = unique(Path(folder) / (Path(e.path).stem + "_chapters.xml"))
            atomic(target, xml.read_bytes())
            from anichapters.utils.maintenance import register
            register(target, "exports")
            return target
        if mode == "copy":
            from anichapters.automation.watch_history import remember_output
            target = merge(e.path, xml, folder, check=check, progress=progress)
            remember_output(e.path, target)
            return target
        if mode != "inplace" or not (e.verified or (approved and not e.reasons)):
            raise ValueError("Review before editing originals")
        from anichapters.automation.watch_history import remember_output
        backup = merge(e.path, xml, check=check, progress=progress)
        remember_output(e.path)
        from anichapters.utils.maintenance import register
        register(backup, "backups")
        return backup
