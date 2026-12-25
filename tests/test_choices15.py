from tests.test_multi11 import window, wait
from pathlib import Path
from anichapters.ui import app
from anichapters.automation import automation
import pytest
from types import SimpleNamespace


def test_clear_all(window, tmp_path, monkeypatch):
    for name in ("Bleach", "One Piece"):
        (tmp_path / (name + " - 01.mkv")).touch()
    window.add([tmp_path])
    wait(window)
    window.switch(1)
    monkeypatch.setattr(window, "ask", lambda _: False)
    window.clear_all()
    assert len(window.groups()) == 2
    monkeypatch.setattr(window, "ask", lambda _: True)
    window.clear_all()
    assert not window.groups() and not app.SESSION.exists()
    assert len(list(tmp_path.glob("*.mkv"))) == 2
    window.add([tmp_path])
    wait(window)
    assert len(window.groups()) == 2


@pytest.mark.parametrize("exact", [False, True])
def test_import_only_picker(window, tmp_path, monkeypatch, exact):
    w = window
    f = tmp_path/"Bleach - 01.mp4"
    f.touch()
    hit = {"name": "Bleach", "slug": "bleach"}
    dialogs = []
    monkeypatch.setattr(automation, "identify", lambda files: ("Bleach", [hit] if exact else [], exact))
    monkeypatch.setattr(automation, "get_anime_themes", lambda *a, **k: [])
    monkeypatch.setattr(automation, "analyze", lambda *a, **k: pytest.fail("Unexpected analysis"))
    def run(d):
        assert not w.isVisible() and d.parent() is None and d.width() <= 510
        dialogs.append(d.query.text())
        d.chosen = hit
        return 1
    monkeypatch.setattr(app.AnimePickerDialog, "exec", run)
    w.config.update(auto_title=True, watch_path=str(tmp_path), watch_action=1)
    w.watcher = SimpleNamespace(ready=lambda: [str(f)])
    w.scan()
    wait(w)
    assert dialogs == ([] if exact else ["Bleach"])
    assert w.series["slug"] == "bleach" and not w.isVisible()
    assert not w.batch_running



@pytest.mark.parametrize("replace", [False, True])
def test_watch_output_real_video(window, tmp_path, monkeypatch, replace):
    from tests.test_formats10 import sample
    from anichapters.media.containers import inspect
    from anichapters.core.project import stamp
    from anichapters.core.season import Hit
    import shutil
    if not all(shutil.which(x) for x in ["mkvmerge", "mkvpropedit", "ffmpeg", "ffprobe"]):
        pytest.skip("Media tools needed")
    path = sample(tmp_path, ".mkv").rename(tmp_path / "Bleach - 01.mkv")
    original = path.read_bytes()
    window.config.update(auto_title=True, watch_action=3, watch_path=str(tmp_path), watch_replace=replace)
    window.watcher = SimpleNamespace(ready=lambda: [str(path)])
    monkeypatch.setattr(automation, "identify", lambda paths: ("Bleach", [{"name":"Bleach","slug":"bleach"}], True))
    monkeypatch.setattr(automation, "get_anime_themes", lambda *a, **k: [])
    def simulated_match(items, *args, **kwargs):
        e = items[0]
        e.series = "bleach"
        e.origin = "AnimeThemes"
        e.duration = 1440000
        e.op = Hit(12000,102000,99,"theme")
        e.ed = Hit(1340000,1430000,96,"theme")
        e.rows = [(0, "Episode", "episode"), (1500, "Ending", "ending")]
        e.file_stamp = stamp(e.path)
        return items
    monkeypatch.setattr(automation, "analyze", simulated_match)
    window.scan()
    wait(window)
    sibling = tmp_path / "Bleach - 01 chapters.mkv"
    assert not (tmp_path / "Chaptered").exists()
    assert sibling.exists() != replace
    if replace:
        assert Path(window.edited[str(path)]["backup"]).exists()
    else:
        assert path.read_bytes() == original
    assert inspect(path if replace else sibling)[1] == [(0, "Episode"), (1500, "Ending")]
