from unittest.mock import Mock
import numpy as np
import pytest

from anichapters.core import analyzer
from anichapters.database import chapter_lookup
from anichapters.database import cloud
from anichapters.core import specials
from anichapters.api.api_animethemes import catalog_identity
from anichapters.database.library import Library
from anichapters.core.models import Theme
from anichapters.core.season import Window, Hit
from anichapters.utils.settings import PRESETS
from tests.test_special_episodes import episode


def test_only_verified_credit_boundaries_replace_a_missing_song(tmp_path, monkeypatch):
    e = episode(tmp_path)
    features = np.zeros((3000, 96), dtype="f")
    features[:, 0] = 1
    features[1900:1915] = 0
    tail = Window(1230000, features)
    monkeypatch.setattr(specials, "credit_frames", lambda *a: False)
    assert specials.credit_hit(e, tail, 1340000, 91000) is None
    monkeypatch.setattr(specials, "credit_frames", lambda *a: True)
    hit = specials.credit_hit(e, tail, 1340000, 91000)
    assert hit.start == 1340000 and hit.end == 1420000
    assert specials.credit_hit(e, tail, 1340000, 45000) is None
    assert specials.credit_hit(e, tail, 1100000, 91000) is None
    features[:, 0] = 1
    assert specials.credit_hit(e, tail, 1340000, 91000) is None


def test_absence_needs_associated_evidence(tmp_path, monkeypatch):
    e = episode(tmp_path)
    e.ed = Hit(1350000, 1440000, 99, "theme")
    monkeypatch.setattr(specials, "run", lambda *a, **kw: pytest.fail("Unexpected marker read"))
    monkeypatch.setattr(specials, "continuous_dialogue", lambda *args: False)
    opts = {"OP": [90000], "ED": [91000]}
    specials.special_checks(e, None, 910000, opts, lambda: None)
    assert not e.absent
    monkeypatch.setattr(specials, "continuous_dialogue", lambda *args: True)
    specials.special_checks(e, None, 185000, opts, lambda: None)
    assert not e.absent
    specials.special_checks(e, None, 910000, opts, lambda: None)
    assert e.omitted == e.absent == ["OP"]
    assert not specials.dialogue_times(b"", 900000, 90000)


def test_second_pass_joins_a_theme_across_the_cut(tmp_path, monkeypatch):
    e = episode(tmp_path)
    rng = np.random.default_rng(58)
    feats = rng.normal(size=(9600, 96)).astype("f")
    feats /= np.linalg.norm(feats, axis=1, keepdims=True)
    op = Theme("OP1", "OP", 1, 1, "Track", "local", duration_ms=90000)
    ref = Window(0, feats[1660:2560])
    monkeypatch.setattr(analyzer, "references", lambda *a: [(op, ref)])
    monkeypatch.setattr(
        analyzer,
        "extract",
        lambda *a: (Window(0, feats[:1850]), Window(e.duration - 310000, feats[:3100])),
    )
    extra = Mock(return_value=Window(185000, feats[1850:]))
    monkeypatch.setattr(analyzer, "window", extra)
    saved = analyzer.analyze(
        [e], PRESETS["Default"], slug="test", themes=[op], db=Library(tmp_path)
    )[0]
    assert saved.op and saved.op.start == 166000 and saved.op.end == 256000
    assert extra.call_count == 1 and extra.call_args.args[2] == 185000


def test_shared_chapters_fields_roundtrip_and_no_upsert(tmp_path, monkeypatch):
    e = episode(tmp_path)
    e.anime_id = 222
    e.anime_title = "Example"
    e.series = "example"
    e.signature = "c" * 64
    e.ed = Hit(1352000, 1431400, 90, "credits")
    e.absent = ["OP"]
    e.omitted = ["OP"]
    e.build(PRESETS["Anime Style"])
    payload = cloud.detection(e)
    assert set(payload) == {
        "anime_id",
        "anime_title",
        "episode_number",
        "season_number",
        "chapters_json",
        "confidence",
        "video_duration_ms",
    }
    assert [v["name"] for v in payload["chapters_json"]] == [
        "Episode",
        "Ending",
        "Epilogue",
    ]
    assert all(
        set(v) == {"timestamp_ms", "name", "source"} for v in payload["chapters_json"]
    )
    assert e.signature not in str(payload) and e.path not in str(payload)
    copy = episode(tmp_path)
    copy.anime_id = e.anime_id
    a = chapter_lookup.legacy(copy, [payload], ["Example"], [])
    assert (
        chapter_lookup.apply(copy, a, PRESETS["Anime Style"], [])
        and copy.rows == e.rows
    )
    assert not chapter_lookup.legacy(
        copy, [dict(payload, video_duration_ms=99999)], ["Example"], []
    )
    post = Mock(return_value=Mock(status_code=201))
    monkeypatch.setattr(cloud.requests, "post", post)
    cloud.insert_rows(
        [payload], ("https://example.supabase.co", "sb_publishable_example")
    )
    assert post.call_args.args[0].endswith("/shared_chapters")
    assert "ignore-duplicates" in post.call_args.kwargs["headers"]["Prefer"]
    assert (
        post.call_args.kwargs["params"]["on_conflict"]
        == "anime_id,season_number,episode_number"
    )


def test_no_guessed_anime_id(tmp_path):
    e = episode(tmp_path)
    e.series = "unresolved"
    assert catalog_identity(e.series) is None
    with pytest.raises(ValueError, match="AniList"):
        cloud.submission(e)


def test_selected_anilist_id_and_cached_catalog(monkeypatch, tmp_path):
    from anichapters.api import api_animethemes as api
    from anichapters.core import project

    monkeypatch.setattr(project, "HOME", tmp_path)
    data = {
        "slug": "example",
        "title": {"english": "Example"},
        "resources": {
            "nodes": [{"site": "ANILIST", "link": "https://anilist.co/anime/222"}]
        },
        "themes": [{"type": "OP", "entries": [{"episodes": "2-"}]}],
    }
    request = Mock(return_value={"anime": data})
    monkeypatch.setattr(api, "request_data", request)
    assert api.get_anime_themes("example")[0].episode_range == "2-"
    assert catalog_identity("example") == (222, "Example")
    assert api.get_anime_themes("example", reuse_recent=True)
    assert request.call_count == 1
    assert api.get_anime_themes("example")
    assert request.call_count == 2
