from anichapters.database.library import Library
from anichapters.database.chapter_lookup import lookup
from anichapters.core.project import Episode
from anichapters.media.media import Track
from anichapters.core.season import Hit
from anichapters.utils.settings import PRESETS
from anichapters.core.timestamps import timestamp_to_ms
from anichapters.core.episode import extract_episode_number
import pytest

names = PRESETS["Default"]


def example():
    return Episode(
        "S01E02.mkv",
        120000,
        [Track(1, "jpn", "", True)],
        signature="1" * 64,
        series="slug",
        number=2,
    )


def test_ed_only_and_manual(tmp_path):
    db = Library(tmp_path)
    e = example()
    e.ed = Hit(80000, 120000, 93)
    e.build(names)
    assert e.reasons == ["OP missing"]
    db.store(e)
    b = example()
    assert db.load(b, names) and b.ed == e.ed and not b.op
    b.confirm([(0, "Episode", "episode"), (79990, "ED", "ending")])
    db.store(b)
    db.store(e)
    c = example()
    assert db.load(c, names) and c.verified and not c.reasons and c.rows[1][0] == 79990
    c.duration += 1
    assert not db.load(c, names)
    assert db.stats() == (1, 1)


def test_invalid():
    e = example()
    e.op = Hit(0, 120000, 96)
    with pytest.raises(ValueError):
        example().load_timing(e.timing(), names)
    e.ed = Hit(130000, 200000, 94)
    with pytest.raises(ValueError):
        example().load_timing(e.timing(), names)
    assert timestamp_to_ms("00:00:01.001") == 1001
    assert timestamp_to_ms("00:60:01.000") is None
    assert extract_episode_number("01.mkv") == 1
    assert extract_episode_number("Show - 12.5 [1080p].mkv") is None


def test_community(monkeypatch):
    from unittest.mock import Mock
    from anichapters.database import library

    e = example()
    e.ed = Hit(92000, 121000, 99)
    row = dict(library.remote_fields(e), verified=True, timing=e.timing())
    monkeypatch.setattr(library.cloud, "client", lambda table: ("test", {}))
    response = Mock(status_code=200)
    monkeypatch.setattr(library.cloud.requests, "get", lambda *a, **k: response)
    response.json.return_value = [row]
    b = example()
    lookup([b], names, [], (), lambda: None, lambda *a: None)
    assert not b.rows
    row["timing"]["ed"]["end"] = 120000
    row["timing"]["absent"] = ["OP"]
    lookup([b], names, [], (), lambda: None, lambda *a: None)
    assert "Community timing" in b.reasons
    with pytest.raises(ValueError):
        library.publish(b)
