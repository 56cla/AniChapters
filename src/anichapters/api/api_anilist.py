from __future__ import annotations

import json
import urllib.request
from typing import Optional


ANILIST_API = "https://graphql.anilist.co"
_REQ_TIMEOUT = 12


_SEARCH_QUERY = """
query ($search: String, $year: Int) {
  Media(search: $search, seasonYear: $year, type: ANIME, format_in: [TV, TV_SHORT]) {
    id
    title { romaji english native }
    seasonYear
    relations {
      edges {
        relationType(version: 2)
        node {
          id
          type
          format
          sequelOf: relations {
            edges {
              relationType(version: 2)
              node { id }
            }
          }
        }
      }
    }
  }
}
"""


_SEARCH_QUERY_NO_YEAR = """
query ($search: String) {
  Media(search: $search, type: ANIME, format_in: [TV, TV_SHORT]) {
    id
    title { romaji english native }
    seasonYear
    relations {
      edges {
        relationType(version: 2)
        node { id type format }
      }
    }
  }
}
"""


def _anilist_request(query: str, variables: dict) -> Optional[dict]:

    payload = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(
        ANILIST_API,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "AniChapters/9.2",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=_REQ_TIMEOUT) as resp:
            data = json.loads(resp.read().decode())
        return data.get("data", {}).get("Media")
    except Exception:
        return None


def _estimate_season_number(media: dict) -> int:

    relations = media.get("relations", {}).get("edges", [])
    prequel_count = sum(
        1
        for edge in relations
        if edge.get("relationType") == "PREQUEL"
        and edge.get("node", {}).get("type") == "ANIME"
        and edge.get("node", {}).get("format") in ("TV", "TV_SHORT", None)
    )
    return prequel_count + 1


def resolve_anime_ids(
    anime_title: str,
    year: Optional[int] = None,
) -> Optional[dict]:

    if not anime_title or not anime_title.strip():
        return None

    if year:
        media = _anilist_request(
            _SEARCH_QUERY,
            {"search": anime_title, "year": year},
        )
        if media:
            return _build_result(media)

    media = _anilist_request(
        _SEARCH_QUERY_NO_YEAR,
        {"search": anime_title},
    )
    if media:
        return _build_result(media)

    return None


def _build_result(media: dict) -> dict:

    titles = media.get("title", {})
    title = (
        titles.get("english")
        or titles.get("romaji")
        or titles.get("native")
        or "Unknown"
    )
    return {
        "anime_id": int(media["id"]),
        "season_number": _estimate_season_number(media),
        "anime_title": title,
    }
