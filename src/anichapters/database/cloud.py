import base64
import json
import re
from pathlib import Path

import requests

from anichapters.core.project import HOME, read, save
from anichapters.database.remote_db import _load_config

CONFIG = HOME / "supabase.json"


def connection():
    data = read(CONFIG, {})
    if isinstance(data, dict) and data.get("url") and data.get("key"):
        return data["url"], data["key"]
    return _load_config()


def public_headers(key):
    if (
        key.startswith("sb_publishable_")
        and len(key) > 18
        and not any(c.isspace() for c in key)
    ):
        return {"apikey": key}
    if key.startswith("eyJ"):
        try:
            payload = key.split(".")[1]
            info = json.loads(
                base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
            )
            if info.get("role") == "anon":
                return {"apikey": key, "Authorization": "Bearer " + key}
        except (ValueError, IndexError, AttributeError):
            pass
    raise ValueError(
        "Use a publishable key or a legacy anon key. Server keys are not supported."
    )


def project_url(value):
    value = value.strip().rstrip("/")
    link = re.fullmatch(
        r"https://supabase\.com/dashboard/project/([a-z0-9-]+)(?:[/?#].*)?", value
    )
    if link:
        return f"https://{link[1]}.supabase.co"
    if not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", value):
        raise ValueError("Paste your Supabase project URL or dashboard link.")
    return value


def client(table, credentials=None):
    url, key = credentials or connection()
    if not url or not key:
        raise ValueError("Supabase is not connected. Open Supabase to configure it.")
    return project_url(url) + "/rest/v1/" + table, public_headers(key.strip())


def store_connection(url, key, automatic, lookup):
    url, key = url.strip().rstrip("/"), key.strip()
    if url or key or automatic or lookup:
        client("shared_chapters", (url, key))
        url = project_url(url)
    save(CONFIG, {"url": url, "key": key, "auto": automatic, "lookup": lookup})


def options():
    config = read(CONFIG, {})
    return config if isinstance(config, dict) else {}


def check_response(response, table):
    status = response.status_code
    if 200 <= status < 300:
        return
    messages = {
        401: "Check the project URL and public key.",
        403: "Access denied. Open Supabase and copy the setup SQL to enable inserts.",
        404: "Table not found. Run the setup SQL in the project.",
        409: "A conflicting record already exists.",
        429: "Rate limit reached. Retry later.",
    }
    raise ValueError(
        f"{table} (HTTP {status}). "
        + messages.get(status, "Check the table schema and connection.")
    )


def inspect_project(credentials):

    url, headers = client("shared_chapters", credentials)
    try:
        res = requests.get(
            url,
            headers={**headers, "Prefer": "count=exact"},
            params={"select": "id", "limit": 0},
            timeout=(4, 7),
            allow_redirects=False,
        )
    except requests.RequestException as ex:
        raise ValueError("Check your internet connection and project link.") from ex
    if res.status_code == 404:
        raise FileNotFoundError("This project needs the shared_chapters table.")
    check_response(res, "shared_chapters")
    total = res.headers.get("Content-Range", "").partition("/")[2]
    return {"shared_chapters": int(total) if total.isdecimal() else None}


def eligible(e):
    return bool(
        not e.reasons
        and not e.verified
        and e.origin != "Community"
        and e.number
        and e.series
        and e.signature
        and (e.op or e.ed)
        and all(
            h is None or h.source in ("theme", "season", "credits")
            for h in (e.op, e.ed)
        )
    )


def detection(e):
    if not eligible(e) or not Path(e.path).is_file() or not e.unchanged():
        return None
    return submission(e)


def submission(e, reviewed=False):
    from anichapters.api.api_animethemes import catalog_identity
    from anichapters.database.chapter_lookup import season_number
    from anichapters.core.project import validate

    identity = (
        (e.anime_id, e.anime_title)
        if e.anime_id and e.anime_title
        else catalog_identity(e.series)
    )
    if not identity:
        raise ValueError("Choose the anime again to retrieve its AniList ID.")
    number, title = identity
    season = e.season_number or season_number(e, [title])
    if not e.number or not season or not number or not title:
        raise ValueError("Choose an anime, season and episode before sharing.")
    validate(e.rows, e.duration)
    labels = {
        "cold_open": "Prologue",
        "opening": "Opening",
        "episode": "Episode",
        "ending": "Ending",
        "after_credits": "Epilogue",
    }
    chapters = []
    for ms, name, role in e.rows:
        if role not in labels:
            raise ValueError("Custom chapter names stay on this device.")
        chapters.append(
            {
                "name": labels[role],
                "source": "none" if reviewed else "audio",
                "timestamp_ms": ms,
            }
        )
    return {
        "anime_id": number,
        "anime_title": title,
        "season_number": season,
        "episode_number": e.number,
        "chapters_json": chapters,
        "confidence": "high"
        if reviewed or all(not hit or hit.score >= 90 for hit in (e.op, e.ed))
        else "medium",
        "video_duration_ms": e.duration,
    }


def insert_rows(rows, credentials=None):
    if not rows:
        return
    endpoint, headers = client("shared_chapters", credentials)
    response = requests.post(
        endpoint,
        headers={
            **headers,
            "Prefer": "resolution=ignore-duplicates,return=minimal,missing=default",
        },
        params={"on_conflict": "anime_id,season_number,episode_number"},
        json=rows,
        timeout=(5, 15),
        allow_redirects=False,
    )
    check_response(response, "shared_chapters")


def ensure_queue(conn):

    conn.execute("""CREATE TABLE IF NOT EXISTS shared_queue(
        project TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(project,id))""")


def pending(db, url=None):
    if url is None:
        url, _ = connection()
    with db.connect() as conn:
        ensure_queue(conn)
        return conn.execute(
            "SELECT COUNT(*) FROM shared_queue WHERE project=?", (url,)
        ).fetchone()[0]


def sync(db, episodes, check=lambda: None):
    credentials = connection()
    project = credentials[0]
    client("shared_chapters", credentials)
    payloads = []
    missing = 0
    for e in episodes:
        check()
        try:
            data = detection(e)
        except (ValueError, OSError):
            missing += 1
            continue
        if data:
            key = json.dumps(
                [data["anime_id"], data["season_number"], data["episode_number"]]
            )
            payloads.append((project, key, json.dumps(data)))
    with db.connect() as conn:
        ensure_queue(conn)
        conn.executemany("INSERT OR IGNORE INTO shared_queue VALUES(?,?,?)", payloads)
    count = 0
    while True:
        check()
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT id,payload FROM shared_queue WHERE project=? ORDER BY rowid LIMIT 50",
                (project,),
            ).fetchall()
        if not rows:
            break
        try:
            insert_rows([json.loads(row[1]) for row in rows], credentials)
        except (requests.RequestException, ValueError) as ex:
            reason = str(ex) if isinstance(ex, ValueError) else "Connection failed."
            return (
                f"Saved locally · {pending(db, project)} waiting for Supabase. "
                f"{reason} Open Supabase and choose Save results now to retry."
            )
        with db.connect() as conn:
            conn.executemany(
                "DELETE FROM shared_queue WHERE project=? AND id=?",
                [(project, row[0]) for row in rows],
            )
        count += len(rows)
    note = (
        f" {missing} kept locally. Check episode details and the AniList link."
        if missing
        else ""
    )
    if count:
        noun = "result" if count == 1 else "results"
        return f"Supabase · {count} ready {noun} saved or already on file." + note
    return "Saved locally · No automatic results were ready for Supabase." + note
