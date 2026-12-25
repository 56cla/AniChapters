from unittest.mock import Mock

import pytest
import requests

from anichapters.core import analyzer
from anichapters.database import chapter_lookup
from anichapters.database import cloud
from anichapters.database import library
from anichapters.database.library import Library
from anichapters.media.media import Track
from anichapters.core.models import Theme
from anichapters.core.project import Episode, stamp
from anichapters.core.season import Hit
from anichapters.utils.settings import PRESETS

NAMES = PRESETS["Default"]


def video(root, number):
    path = root / f"Series S01E{number:02}.mkv"
    path.write_bytes(bytes([number]))
    return Episode(
        str(path),
        160000,
        [Track(1, "jpn", "", True)],
        number=number,
        file_stamp=stamp(path),
    )


def match(e):
    e.series = "series"
    e.signature = "a" * 64
    e.op = Hit(0, 45000, 97, "theme")
    e.ed = Hit(80000, 145000, 97, "theme")
    e.build(NAMES)
    return dict(library.remote_fields(e), verified=True, timing=e.timing())


def run(db, eps, **kwargs):
    return analyzer.analyze(
        eps,
        NAMES,
        db=db,
        slug="series",
        titles=("Series", "English"),
        community=True,
        themes=kwargs.pop("themes", []),
        **kwargs,
    )


def test_batch_hits_and_local_review_skip_audio_even_on_first_visit(
    tmp_path, monkeypatch
):
    db = Library(tmp_path)
    videos = [video(tmp_path, i) for i in (1, 2)]
    rows = [match(e) for e in videos]
    fetch = Mock(return_value=rows)
    monkeypatch.setattr(chapter_lookup, "fetch", fetch)
    extract = Mock()
    refs = Mock()
    monkeypatch.setattr(analyzer, "extract", extract)
    monkeypatch.setattr(analyzer, "references", refs)
    items = run(db, videos)
    assert all(e.origin == "Community" and not e.signature and e.reasons for e in items)
    assert not extract.called and not refs.called and fetch.call_count == 2
    assert fetch.call_args.args[1]["episode"] == "in.(1,2)"
    assert not cloud.eligible(items[0])
    items[0].confirm(items[0].rows)
    db.store(items[0])
    saved = run(db, items[:1])[0]
    assert saved.verified and saved.origin == "Local" and not saved.signature
    assert fetch.call_count == 2 and not extract.called


def test_partial_legacy_match_skips_hit_and_decodes_only_missing_episode(
    tmp_path, monkeypatch
):
    db = Library(tmp_path)
    a, b = video(tmp_path, 1), video(tmp_path, 2)
    legacy = dict(
        anime_title="English",
        season_number=1,
        episode_number=1,
        confidence="high",
        chapters_json=[
            dict(name=n, timestamp_ms=t)
            for n, t in (("Episode", 0), ("Ending", 71000), ("Epilogue", 140000))
        ],
    )
    events = []

    def fetch(table, filters):
        events.append(table)
        return [] if table == "season_chapters" else [legacy]

    def extract(path, *args):
        events.append(path)
        return None

    monkeypatch.setattr(chapter_lookup, "fetch", fetch)
    monkeypatch.setattr(analyzer, "extract", extract)
    themes = [Theme("OP1", "OP", 1, 1, "Test", "", episode_range="2-")]
    first, second = run(db, [a, b], themes=themes)
    assert events == ["shared_chapters", "season_chapters", b.path]
    assert first.absent == ["OP"] and not first.op and first.ed.start == 71000
    assert first.origin == "Community" and first.rows[-1][1] == "After Credits"
    assert not second.ed
    assert not chapter_lookup.legacy(
        a, [dict(legacy, season_number=2)], ["English"], ["OP"]
    )


@pytest.mark.parametrize(
    "reason",
    [
        "force",
        "ambiguous",
        "duration",
        "track",
        "edition",
        "invalid",
        "offline",
        "known_fingerprint",
        "catalog",
    ],
)
def test_fallback_conditions(tmp_path, monkeypatch, reason):
    db = Library(tmp_path)
    e = video(tmp_path, 1)
    row = match(e)
    rows = [row]
    if reason == "ambiguous":
        rows.append(dict(row, fingerprint="b" * 64, timing={"op": None}))
    if reason == "known_fingerprint":
        db.indexed(analyzer.index_key(e), "b" * 64)
    if reason == "duration":
        row["duration_ms"] += 1
    if reason == "track":
        row["track"] = 0
    if reason == "edition":
        row["release_type"] = "WEB"
    if reason == "invalid":
        row["timing"]["ed"]["end"] = e.duration + 1
    fetch = Mock(
        side_effect=requests.Timeout() if reason == "offline" else None,
        return_value=rows,
    )
    monkeypatch.setattr(chapter_lookup, "fetch", fetch)
    extract = Mock(return_value=None)
    monkeypatch.setattr(analyzer, "extract", extract)
    themes = (
        [Theme("OP1", "OP", 1, 1, "Test", "", episode_range="2-")]
        if reason == "catalog"
        else []
    )
    item = run(db, [e], force=e.path if reason == "force" else None, themes=themes)[0]
    assert not item.rows and item.origin != "Community"
    assert extract.call_count == 1
    assert fetch.called == (reason != "force")


def test_desktop_share_is_an_insert_only_archive_row(tmp_path, monkeypatch):
    e = video(tmp_path, 1)
    match(e)
    e.confirm(e.rows)
    post = Mock(return_value=Mock(status_code=201))
    monkeypatch.setattr(cloud.requests, "post", post)
    monkeypatch.setattr(cloud, "client", lambda table, *args: (table, {}))
    e.anime_id, e.anime_title = 111, "Series"
    library.publish(e)
    assert post.call_args.args[0] == "shared_chapters"
    data = post.call_args.kwargs["json"][0]
    assert "ignore-duplicates" in post.call_args.kwargs["headers"]["Prefer"]
    assert "verified" not in data and data["chapters_json"][0]["name"] == "Opening"
    assert e.path not in str(data)
