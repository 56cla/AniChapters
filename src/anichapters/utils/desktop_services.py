import json
import os
import sys
import re
import threading
import uuid
from pathlib import Path

import requests

REPO = "56cla/AniChapters"
ROOT = f"https://github.com/{REPO}/releases"
API = f"https://api.github.com/repos/{REPO}/releases/latest"


def version(tag):
    if not isinstance(tag, str) or not re.fullmatch(
        r"v?\d{1,5}(?:\.\d{1,5}){1,2}", tag
    ):
        return None
    values = tuple(map(int, tag.removeprefix("v").split(".")))
    return values + (0,) * (3 - len(values))


def update_info(data, current, package=None):
    tag = data.get("tag_name")
    latest = version(tag)
    if (
        data.get("draft")
        or data.get("prerelease")
        or not latest
        or latest + (1,) <= version(current.split("-")[0]) + (int("-" not in current),)
    ):
        return None
    return release_links(data, tag, package)


def release_links(data, tag, package=None):
    page = f"{ROOT}/tag/{tag}"
    if package is None:
        package = "windows" if sys.platform == "win32" else os.environ.get("ANICHAPTERS_FORMAT")
    number = tag.removeprefix("v")
    asset = {
        "windows": f"AniChapters-Setup-{number}-x64.exe",
        "deb": f"AniChapters-{number}-amd64.deb",
        "appimage": f"AniChapters-{number}-x86_64.AppImage",
    }.get(package)
    if not asset:
        return tag, page, None
    link = f"{ROOT}/download/{tag}/{asset}"
    download = next(
        (
            link
            for a in data.get("assets", [])
            if a.get("name") == asset and a.get("browser_download_url") == link
        ),
        None,
    )
    return tag, page, download


def latest_update(current):
    if "-beta." in current:
        response = requests.get(API.removesuffix("/latest"), timeout=7, allow_redirects=False)
        response.raise_for_status()
        releases = response.json()
        def rank(tag):
            match = re.fullmatch(r"(v?\d{1,5}(?:\.\d{1,5}){1,2})(?:-beta\.(\d{1,6}))?", tag or "")
            if not match:
                return ()
            return version(match[1]) + (int(match[2] or 1000000),)
        for row in sorted(releases, key=lambda x: rank(x.get("tag_name")), reverse=True):
            tag = row.get("tag_name")
            if row.get("draft") or rank(tag) <= rank(current):
                continue
            if "-beta." in tag and row.get("prerelease"):
                return release_links(row, tag)
            result = update_info(row, current)
            if result:
                return result
        return None
    response = requests.get(API, timeout=7, allow_redirects=False)
    response.raise_for_status()
    return update_info(response.json(), current)


class Presence:
    def __init__(self):
        self.stop = threading.Event()
        self.token = str(uuid.uuid4())

    def enable(self, enabled):
        self.stop.set()
        if enabled:
            self.stop = threading.Event()
            threading.Thread(target=self.run, args=(self.stop,), daemon=True).start()

    def run(self, stop):
        try:
            config = json.loads(
                (Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3])) / "presence.json").read_text(encoding="utf8")
            )
            project, key = config["project"], config["publishable"]
            if not re.fullmatch("[a-z]{20}", project) or not key.startswith(
                "sb_publishable_"
            ):
                return
        except (ValueError, OSError, KeyError, TypeError, AttributeError):
            return
        url = f"https://{project}.supabase.co/rest/v1/rpc/ani_ping"
        delay = 60
        while not stop.is_set():
            try:
                response = requests.post(
                    url,
                    headers={"apikey": key},
                    json={"session_token": self.token},
                    timeout=5,
                    allow_redirects=False,
                )
                if response.status_code in (401, 403, 404):
                    return
                delay = 60 if response.ok else min(delay * 2, 900)
            except requests.RequestException:
                delay = min(delay * 2, 900)
            stop.wait(delay)
