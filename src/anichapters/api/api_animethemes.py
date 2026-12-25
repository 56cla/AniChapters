from __future__ import annotations

import re
from typing import Callable, Optional

import requests

from anichapters.utils.constants import API_BASE, API_HEADERS
from anichapters.core.models import Theme


_ENDPOINTS = (API_BASE, "https://graphql.animethemes.moe/")
_SEARCH = """query Series($search:String!){
 search(search:$search) { anime { data { slug year imagesV2 { facet link } title { romaji english } } } }
}"""
_DETAILS = """query Songs($slug:String!){
 anime(slug:$slug) { slug title { romaji english } resources { nodes { site link } } themes {
   type sequence song { title { romaji } }
   entries { version episodes videos { nodes { link overlap audio { link } } } }
 } }
}"""
_ALT_SEARCH = """query Series($search:String!){
 search(search:$search) { anime { slug year images { nodes { facet link } } title { romaji english } } }
}"""
_ALT_DETAILS = (
    _DETAILS.replace(" resources { nodes { site link } }", "")
    .replace("themes {", "themes: animethemes {")
    .replace("entries {", "entries: animethemeentries {")
)


class ThemeServiceError(RuntimeError):
    pass


def request_data(queries, variables):
    problems = []
    for endpoint, query in zip(_ENDPOINTS, queries, strict=True):
        try:
            response = requests.post(
                endpoint,
                headers=API_HEADERS,
                json={"query": query, "variables": variables},
                timeout=(5, 12),
            )
            if response.status_code == 429:
                seconds = response.headers.get("Retry-After", "60")
                raise ThemeServiceError(
                    f"AnimeThemes rate limit. Retry after {seconds} s."
                )
            response.raise_for_status()
            result = response.json()
            if (
                not isinstance(result, dict)
                or result.get("errors")
                or not isinstance(result.get("data"), dict)
            ):
                raise ValueError("Invalid GraphQL response")
            return result["data"]
        except (requests.RequestException, ValueError) as ex:
            problems.append(str(ex))
    raise ThemeServiceError(
        "AnimeThemes unavailable. Retry later or use offline analysis. "
        + " / ".join(problems)
    )


_RELEASE = re.compile(
    r"(?ix)(?:^|[\s\-–—|:]+)(?:"
    r"s\d{1,2}(?:\s*[-.]?\s*e(?:p)?\s*\d+)?|season\s*\d+|\d+(?:st|nd|rd|th)\s+season|"
    r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|final)\s+season|"
    r"part\s*\d+|cour\s*\d+|(?:the\s+)?final\s+season|\d{1,2}x\d{2,4}|e(?:p(?:isode)?)?\s*\d+(?:v\d+)?|"
    r"\d{3,4}[pi]|\d{3,4}x\d{3,4}|[48]k|x26[45]|h\s*26[45]|hevc|av1|avc|"
    r"web(?:[ -]?(?:dl|rip))?|blu[ -]?ray|bd(?:rip|remux)?|hdr10?|remux|"
    r"aac\d*|flac|opus|dual[ -]?audio|multi[ -]?subs?|\d{1,2}[ -]?bit|"
    r"(?:19|20)\d{2}(?=\s*$)"
    r")(?=$|[\s\-–—|:+])"
)


def _base_title(name):
    name = re.sub(r"\[[^]]*]|\([^)]*\)|\{[^}]*}", " ", name)
    name = re.sub(r"[._\s]+", " ", name).strip(" -_–—")
    marker = _RELEASE.search(name)
    if marker:
        name = name[: marker.start()].strip(" -_:–—")

    if marker and re.match(
        r"(?i)(?:s\d|season|e\d|ep|\d+(?:nd|rd|th|st)\s+season|part|cour)",
        marker[0].strip(" -_:–—"),
    ):
        return name
    name = re.sub(
        r"(?i)(?:\s*[-–—]\s*\d{1,4}(?:v\d+)?(?:\s.*)?|\s+\d{1,4}(?:v\d+)?)$", "", name
    )
    return name.strip(" -_:–—")


def suggest_title(path):
    from pathlib import PurePosixPath

    file = PurePosixPath(str(path).replace("\\", "/"))
    stem = re.sub(
        r"(?i)\.(mkv|mp4|avi|m4v|webm|mov|m2ts|ts|mts|mpg|mpeg|flv|wmv)$", "", file.name
    )
    stem = re.sub(r"(?i)(?<=[a-z])(?=S\d{1,2}E\d+)", " ", stem)
    stem = re.sub(r"(?i)\s+-\s+\d{1,4}(?:v\d+)?\s*[-–—]\s+.*$", "", stem)
    clean = re.sub(r"\[[^]]*]|\([^)]*\)|\{[^}]*}", " ", stem).strip()
    if re.match(r"^\d+\s+(?:-|S\d|E\d|Ep\b)", clean, re.I):
        return clean.split()[0]
    guess = _base_title(stem)
    if guess and not re.fullmatch(r"(?i)\d+(?:v\d+)?", guess):
        return guess
    for folder in list(file.parents)[:2]:
        parent = _base_title(folder.name)
        if (
            parent
            and parent.casefold()
            not in {"anime", "videos", "downloads", "tv", "episodes"}
            and not parent.isdigit()
        ):
            return parent
    return ""


def cover_url(hit):
    covers = hit.get("imagesV2") or (hit.get("images") or {}).get("nodes") or []
    for facet in ("LARGE_COVER", "SMALL_COVER"):
        for image in covers:
            if (
                image
                and image.get("facet") == facet
                and (image.get("link") or "").startswith("https://")
            ):
                return image["link"]
    return ""


def search_anime(query: str) -> list[dict]:
    query = query.strip()
    if not query:
        return []
    hits = request_data((_SEARCH, _ALT_SEARCH), {"search": query})["search"]["anime"]
    if isinstance(hits, dict):
        hits = hits.get("data", [])
    results = []
    for hit in hits or []:
        title = hit.get("title") or {}
        if hit.get("slug"):
            results.append(
                {
                    "name": title.get("romaji") or title.get("english") or hit["slug"],
                    "slug": hit["slug"],
                    "year": hit.get("year"),
                    "cover": cover_url(hit),
                    "english": title.get("english") or "",
                }
            )
    return sorted(results, key=lambda x: x["name"].casefold() != query.casefold())


def parse_episode_set(episodes_str: str) -> set[int]:

    if not episodes_str or not episodes_str.strip():
        return set()

    episodes: set[int] = set()

    for part in episodes_str.split(","):
        part = part.strip()

        range_match = re.match(r"^(\d+)\s*[-–]\s*(\d+)$", part)
        if range_match:
            start, end = int(range_match.group(1)), int(range_match.group(2))
            if end - start <= 10000:
                episodes.update(range(start, end + 1))
            continue

        open_match = re.match(r"^(\d+)\s*[-–]$", part)
        if open_match:
            start = int(open_match.group(1))

            episodes.update(range(start, start + 1000))
            continue

        single_match = re.match(r"^(\d+)$", part)
        if single_match:
            episodes.add(int(single_match.group(1)))

    return episodes


def catalog_identity(slug):

    import hashlib
    from anichapters.core.project import HOME, read

    path = HOME / "catalog" / (hashlib.sha256(slug.encode()).hexdigest() + ".json")
    record = read(path, {})
    if not isinstance(record, dict) or record.get("slug") != slug:
        return None
    title = record.get("title") or {}
    name = title.get("english") or title.get("romaji")
    for site in (record.get("resources") or {}).get("nodes", []) or []:
        if not site or site.get("site") != "ANILIST":
            continue
        match = re.fullmatch(
            r"https://(?:www\.)?anilist\.co/anime/([1-9][0-9]*)(?:/[^?#]*)?",
            site.get("link") or "",
        )
        if match and name:
            return int(match[1]), name
    return None


import time


def get_anime_themes(
    slug: str, log_func: Optional[Callable] = None, reuse_recent=False
) -> list[Theme]:
    from anichapters.core.project import HOME, read, save
    import hashlib

    folder = HOME / "catalog"
    cache = folder / (hashlib.sha256(slug.encode()).hexdigest() + ".json")
    anime = None
    if reuse_recent and cache.is_file():
        try:
            if 0 <= time.time() - cache.stat().st_mtime < 6 * 3600:
                recent = read(cache, None)
                if (
                    isinstance(recent, dict)
                    and recent.get("slug") == slug
                    and recent.get("themes")
                    and recent.get("resources")
                ):
                    anime = recent
        except OSError:
            pass
    if not anime:
        try:
            anime = request_data((_DETAILS, _ALT_DETAILS), {"slug": slug}).get("anime")
        except ThemeServiceError:
            anime = read(cache, None)
            if not anime:
                raise
            if log_func:
                log_func("Using the last downloaded episode ranges.", "dim")
        else:
            if anime and anime.get("slug") == slug and anime.get("themes"):
                try:
                    folder.mkdir(exist_ok=True)
                    save(cache, anime)
                except OSError:
                    pass
    if not anime or anime.get("slug") != slug:
        raise ThemeServiceError("Selected series unavailable")
    results = []
    for item in anime.get("themes") or []:
        kind = item.get("type")
        if kind not in ("OP", "ED"):
            continue
        seq = item.get("sequence") or 1
        title = ((item.get("song") or {}).get("title") or {}).get("romaji") or ""
        for entry in item.get("entries") or []:
            videos = (entry.get("videos") or {}).get("nodes") or []
            candidates = [v for v in videos if v and v.get("link")]
            preferred = min(
                candidates,
                default={},
                key=lambda v: (
                    str(v.get("overlap")).upper() != "NONE",
                    not v.get("audio"),
                ),
            )
            version = entry.get("version") or 1
            label = f"{kind}{seq}" + (f"v{version}" if version > 1 else "")
            results.append(
                Theme(
                    label,
                    kind,
                    seq,
                    version,
                    title,
                    preferred.get("link", ""),
                    episode_range=(entry.get("episodes") or "").strip(),
                    episode_set=parse_episode_set(entry.get("episodes") or ""),
                    audio_url=(preferred.get("audio") or {}).get("link", ""),
                )
            )
    return results


def applies(theme: Theme, episode: int | None) -> bool | None:

    if episode is None:
        return None
    raw = theme.episode_range
    if not raw:
        return episode in theme.episode_set if theme.episode_set else None
    uncertain = False
    for field in re.split(r"[,;]", raw):
        match = re.fullmatch(r"(\d+)(?:\s*[-–—]\s*(\d*))?", field.strip())
        if not match:
            uncertain = True
            continue
        lo = int(match[1])
        hi = lo if match[2] is None else int(match[2]) if match[2] else None
        if hi is not None and hi < lo:
            uncertain = True
        elif lo <= episode and (hi is None or episode <= hi):
            return True
    return None if uncertain else False


def range_summary(themes):
    def describe(t):
        token = t.episode_range
        if re.fullmatch(r"\d+\s*[-–—]", token):
            return f"{t.label} from ep. {int(token[:-1])}"
        return f"{t.label} · ep. {token}" if token else t.label

    return "   ·   ".join(dict.fromkeys(describe(t) for t in themes))


def excluded(themes, episode):

    result = []
    for kind in ("OP", "ED"):
        entries = [t for t in themes if t.type == kind]
        if entries and all(applies(t, episode) is False for t in entries):
            result.append(kind)
    return result


def select_theme_for_episode(
    themes: list[Theme],
    theme_type: str,
    episode: int | None,
    log_func: Callable | None = None,
) -> Theme | None:
    candidates = [
        t for t in themes if t.type == theme_type and applies(t, episode) is not False
    ]
    if not candidates:
        return None
    selected = min(candidates, key=lambda t: applies(t, episode) is not True)
    if log_func:
        log_func(f"[{theme_type}] {selected.label} for episode {episode}\n", "dim")
    return selected
