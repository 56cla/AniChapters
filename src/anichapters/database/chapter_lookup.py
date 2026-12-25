import re
from collections import defaultdict
from dataclasses import asdict, replace
from pathlib import Path

import requests

from anichapters.database import cloud
from anichapters.api.api_animethemes import excluded
from anichapters.core.project import ENGINE, validate
from anichapters.core.season import Hit
from anichapters.utils.settings import PRESETS


def fetch(table, filters):
    url, headers = cloud.client(table)
    response = requests.get(
        url, headers=headers, params=filters, timeout=(4, 8), allow_redirects=False
    )
    if response.status_code == 404 and table == "shared_chapters":
        return []
    cloud.check_response(response, table)
    rows = response.json()
    if not isinstance(rows, list):
        raise TypeError("Unexpected chapter response")
    return [row for row in rows if isinstance(row, dict)]


def reviewed(e, rows):

    required = dict(
        series=e.series,
        episode=e.number,
        duration_ms=e.duration,
        track=e.track.index,
        release_type=e.release,
        engine=ENGINE,
    )
    if e.signature:
        required["fingerprint"] = e.signature
    matches = [
        r
        for r in rows
        if r.get("verified") is True
        and all(r.get(k) == v for k, v in required.items())
        and re.fullmatch("[a-f0-9]{64}", str(r.get("fingerprint", "")))
    ]
    if not matches:
        return None
    if not e.signature and any(
        r.get("timing") != matches[0].get("timing") for r in matches[1:]
    ):
        return None
    return matches[0].get("timing")


LABELS = {
    v.casefold().strip("♪ "): k
    for preset in PRESETS.values()
    for k, v in preset.items()
    if k != "end"
}


def season_number(e, titles):
    for text in (Path(e.path).stem, *titles, Path(e.path).parent.name):
        match = re.search(
            r"(?i)(?<![a-z0-9])(?:s(?:eason)?[ ._-]*(\d{1,2})(?=e\d|\b|_)|(\d{1,2})(?:st|nd|rd|th) season\b)",
            text,
        )
        if match:
            return int(match[1] or match[2])
    return 1


def legacy(e, rows, titles, absent):
    season = e.season_number or season_number(e, titles)
    matches = [
        r
        for r in rows
        if r.get("episode_number") == e.number
        and (
            r.get("anime_id") == e.anime_id
            if e.anime_id
            else r.get("anime_title") in titles
        )
        and r.get("video_duration_ms") in (None, 0, e.duration)
        and r.get("season_number") == season
        and r.get("confidence") in ("high", "medium")
    ]
    if len(matches) != 1:
        return None
    items = matches[0].get("chapters_json")
    if not isinstance(items, list) or not 1 <= len(items) <= 5:
        return None
    chapters = [
        (v["timestamp_ms"], v["name"], LABELS[v["name"].casefold().strip("♪ ")])
        for v in items
    ]
    validate(chapters, e.duration)
    if any(role == "cold_open" for _, _, role in chapters) and not any(
        role == "opening" for _, _, role in chapters
    ):
        return None
    result = dict(op=None, ed=None, absent=absent)
    for i, (start, _, role) in enumerate(chapters):
        if role not in ("opening", "ending"):
            continue
        end = chapters[i + 1][0] if i + 1 < len(chapters) else e.duration
        if not 10000 <= end - start <= 240000:
            return None
        if (
            role == "ending"
            and e.duration >= 1200000
            and e.duration - end > min(240000, e.duration * 0.18)
        ):
            return None

        result["op" if role == "opening" else "ed"] = asdict(
            Hit(start, end, 0, "manual")
        )

    if (
        matches[0].get("video_duration_ms") == e.duration
        and matches[0].get("confidence") == "high"
        and result["op"] is None
        and result["ed"]
        and "OP" not in absent
    ):
        result["absent"] = [*absent, "OP"]
        result["omitted"] = ["OP"]
    return result


def apply(e, timing, names, catalog):
    if not timing:
        return False
    try:
        trial = replace(e)
        trial.load_timing(timing, names)
        if catalog and set(trial.absent) != (
            set(excluded(catalog, e.number)) | set(trial.omitted)
        ):
            return False
        if any(
            hit is None and tag not in trial.absent
            for tag, hit in (("OP", trial.op), ("ED", trial.ed))
        ):
            return False
        if not (trial.op or trial.ed):
            return False
    except (KeyError, ValueError, TypeError, AttributeError, IndexError):
        return False
    e.op, e.ed, e.absent, e.rows = trial.op, trial.ed, trial.absent, trial.rows
    e.omitted = list(trial.omitted)
    e.origin = "Community"
    return True


def lookup(episodes, names, catalog, titles, check, progress):

    titles = tuple(dict.fromkeys(t for t in titles if isinstance(t, str) and t.strip()))
    by_number = defaultdict(list)
    for e in episodes:
        if e.number and e.series:
            by_number[e.number].append(e)
    numbers = sorted(by_number)
    if not numbers:
        return
    first = by_number[numbers[0]][0]
    slug = first.series
    progress(4, "Supabase   ·   Looking for saved chapters before audio analysis…")
    for offset in range(0, len(numbers), 50):
        batch = numbers[offset : offset + 50]
        for table in (
            ("shared_chapters",)
            if first.anime_id
            else ("shared_chapters", "season_chapters")
        ):
            check()
            modern = table == "season_chapters"
            remaining = [
                n for n in batch if any(e.origin != "Community" for e in by_number[n])
            ]
            if not remaining or (not modern and not titles and not first.anime_id):
                continue
            ids = "in.(" + ",".join(map(str, remaining)) + ")"
            if modern:
                filters = dict(
                    series="eq." + slug,
                    episode=ids,
                    verified="eq.true",
                    engine="eq." + ENGINE,
                    order="created_at.desc",
                    select="series,episode,duration_ms,track,release_type,engine,fingerprint,verified,timing",
                )
            else:
                quoted = ",".join(
                    '"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"'
                    for t in titles
                )
                filters = dict(
                    anime_title="in.(" + quoted + ")",
                    episode_number=ids,
                    select="anime_title,season_number,episode_number,confidence,chapters_json",
                )
            try:
                rows = fetch(table, filters)
            except (requests.RequestException, ValueError, TypeError) as ex:
                progress(5, f"Supabase unavailable • {ex}")
                if isinstance(ex, requests.RequestException):
                    return
                continue
            for number in remaining:
                check()
                for e in by_number[number]:
                    if e.origin == "Community":
                        continue
                    try:
                        timing = (
                            reviewed(e, rows)
                            if modern
                            else legacy(e, rows, titles, excluded(catalog, number))
                        )
                        apply(e, timing, names, catalog)
                    except (
                        KeyError,
                        TypeError,
                        AttributeError,
                        IndexError,
                        ValueError,
                    ):
                        continue
