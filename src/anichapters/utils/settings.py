from pathlib import Path
import json
import os
from typing import Optional


def _get_settings_path() -> Path:
    if os.environ.get("ANICHAPTERS_HOME"):
        folder = Path(os.environ["ANICHAPTERS_HOME"])
        folder.mkdir(parents=True, exist_ok=True)
        return folder / "settings.json"
    appdata = os.environ.get("APPDATA")
    if appdata:
        settings_dir = Path(appdata) / "AniChapters"
    else:
        settings_dir = Path.home() / ".anichapters"

    settings_dir.mkdir(parents=True, exist_ok=True)
    return settings_dir / "settings.json"


_SETTINGS_PATH = _get_settings_path()

PRESETS: dict[str, dict[str, str]] = {
    "Default": {
        "cold_open": "Cold Open",
        "opening": "Opening",
        "episode": "Episode",
        "ending": "Ending",
        "after_credits": "After Credits",
        "end": "End",
    },
    "Anime Style": {
        "cold_open": "Prologue",
        "opening": "♪ OP",
        "episode": "Episode",
        "ending": "♪ ED",
        "after_credits": "Epilogue",
        "end": "End",
    },
    "Minimal": {
        "cold_open": "Intro",
        "opening": "OP",
        "episode": "EP",
        "ending": "ED",
        "after_credits": "Post",
        "end": "End",
    },
    "Descriptive": {
        "cold_open": "Pre-Opening",
        "opening": "Opening Theme",
        "episode": "Main Episode",
        "ending": "Ending Theme",
        "after_credits": "Post-Credits",
        "end": "End",
    },
    "Japanese": {
        "cold_open": "前口上",
        "opening": "オープニング",
        "episode": "本編",
        "ending": "エンディング",
        "after_credits": "エピローグ",
        "end": "エンド",
    },
    "Custom": {
        "cold_open": "Cold Open",
        "opening": "Opening",
        "episode": "Episode",
        "ending": "Ending",
        "after_credits": "After Credits",
        "end": "End",
    },
}

_DEFAULT_SETTINGS = {
    "preset": "Default",
    "custom_names": dict(PRESETS["Default"]),
    "release": "Unknown",
    "light": False,
    "recursive": False,
    "watch": False,
    "watch_path": "",
    "watch_paths": [],
    "watch_action": 0,
    "watch_replace": False,
    "background": False,
    "startup": False,
    "compact": False,
    "auto_title": True,
    "presence": True,
    "resume_last": False,
    "cloud": False,
    "workers": 4,
    "preview": 5,
    "ui_state": {
        "inplace": False,
    },
}


def load_settings() -> dict:

    try:
        with open(_SETTINGS_PATH, encoding="utf-8") as f:
            data = json.load(f)

        merged = dict(_DEFAULT_SETTINGS)
        merged.update({k: v for k, v in data.items() if k in merged})
        if merged["preset"] not in PRESETS:
            merged["preset"] = "Default"
        return merged
    except Exception:
        return dict(_DEFAULT_SETTINGS)


def save_settings(settings: dict) -> None:

    try:
        with open(_SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=4, ensure_ascii=False)
    except Exception:
        pass


def get_chapter_names(settings: Optional[dict] = None) -> dict[str, str]:

    if settings is None:
        settings = load_settings()

    preset = settings.get("preset", "Default")

    if preset == "Custom":
        return dict(PRESETS["Default"]) | settings.get("custom_names", {})

    return dict(PRESETS.get(preset, PRESETS["Default"]))
