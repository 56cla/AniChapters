import numpy as np
from anichapters.core.season import Hit, Window
from anichapters.core.project import Episode, stamp
from anichapters.media.media import Track
from anichapters.database.library import Library
from anichapters.utils.settings import PRESETS
from anichapters.core import analyzer


def episode(tmp_path):
    path = tmp_path / "Example S01E04.mkv"
    path.write_bytes(b"movie")
    return Episode(
        str(path),
        1538144,
        [Track(1, "jpn", "Main", True)],
        number=4,
        file_stamp=stamp(path),
    )


def test_repeated_dialogue_is_not_a_theme(tmp_path, monkeypatch):
    e = episode(tmp_path)
    another = episode(tmp_path)
    other = tmp_path / "other.mkv"
    other.write_bytes(b"second")
    another.path = str(other)
    another.file_stamp = stamp(other)
    another.number = 7
    a = Window(0, np.zeros((3600, 96), "f"))
    b = Window(1118144, np.zeros((4200, 96), "f"))
    monkeypatch.setattr(analyzer, "extract", lambda *args, **kw: (a, b))
    ids = iter(["a" * 64, "b" * 64])
    monkeypatch.setattr(analyzer, "audio_id", lambda pair: next(ids))

    def weak(first, second, reference=False):
        if reference:
            return None
        h = Hit(236600, 312300, 72) if first is a else Hit(1119544, 1163844, 72)
        return h, h

    monkeypatch.setattr(analyzer, "compare", weak)
    results = analyzer.analyze([e, another], PRESETS["Default"], db=Library(tmp_path))
    for item in results:
        assert item.op is None and item.ed is None
        assert all(r[2] != "after_credits" for r in item.rows)
        assert item.reasons


def test_bad_old_hits_cannot_reappear_from_cache(tmp_path, monkeypatch):
    e = episode(tmp_path)
    e.op = Hit(236600, 312300, 72)
    e.ed = Hit(1119544, 1163844, 72)
    e.build(PRESETS["Default"])
    e.signature = "a" * 64
    db = Library(tmp_path)
    db.store(e)
    db.indexed(analyzer.index_key(e), e.signature)
    wave = Window(0, np.zeros((50, 96), "f"))
    monkeypatch.setattr(analyzer, "extract", lambda *args, **kw: (wave, wave))
    monkeypatch.setattr(analyzer, "audio_id", lambda pair: e.signature)
    item = analyzer.analyze([e], PRESETS["Default"], db=db)[0]
    assert not item.op and not item.ed and item.reasons
