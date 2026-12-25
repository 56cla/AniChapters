import pytest
from unittest.mock import Mock
from anichapters.core.models import Theme
from anichapters.media.media import Track
from anichapters.core.analyzer import analyze
from anichapters.database.library import Library
from anichapters.utils.settings import PRESETS
from anichapters.core.project import Episode
from anichapters.core.season import Window, fingerprint
from tests.test_season import noise, clip


def test_selected_slug_and_fallback(monkeypatch, tmp_path):
    from anichapters.core import analyzer

    track = Track(2, "jpn", "", True)
    theme = noise(38, 5)

    def media(path, *args):
        i = int(path)
        return (clip(i + 5, i, theme), Window(69000, fingerprint(noise(40, 17 + i))))

    monkeypatch.setattr(analyzer, "extract", media)
    monkeypatch.setattr(analyzer, "probe", lambda _: (160000, [track]))
    monkeypatch.setattr(analyzer, "stamp", lambda _: "file")
    song = Theme("OP2", "OP", 2, 1, "Exact series", "local", episode_set={2})
    monkeypatch.setattr(analyzer, "get_anime_themes", lambda *args: [song])
    refs = Mock(return_value=[(song, Window(0, fingerprint(theme)))])
    monkeypatch.setattr(analyzer, "references", refs)
    db = Library(tmp_path)
    a = analyze([Episode("2", number=2)], PRESETS["Default"], slug="exact-slug", db=db)[
        0
    ]
    assert refs.call_count == 1 and refs.call_args.args[0] == "exact-slug"
    assert a.op.title == "Exact series" and a.op.start == 7000
    refs.side_effect = OSError("503")
    items = analyze(
        [Episode("1"), Episode("2")], PRESETS["Default"], slug="different", db=db
    )
    assert refs.call_count == 2
    assert all(e.op and e.op.source == "season" for e in items)


def test_cancel():
    def stop():
        raise InterruptedError()

    with pytest.raises(InterruptedError):
        analyze([Episode("a")], {}, check=stop, db=Mock())
