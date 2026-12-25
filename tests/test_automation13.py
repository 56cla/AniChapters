from types import SimpleNamespace
import time
from pathlib import Path
import pytest
from anichapters.ui import app
from anichapters.automation import automation
from anichapters.automation.watcher import Watch, trusted_name, trusted_result
from anichapters.core.project import Episode, stamp
from anichapters.core.season import Hit
from tests.test_multi11 import window, wait


def test_events(tmp_path):
    watcher = Watch(tmp_path)
    watcher.start()
    try:
        f = tmp_path / "Bleach - 03.mkv"
        f.write_bytes(b"part")
        deadline = time.monotonic() + 4
        while watcher.events.empty() and time.monotonic() < deadline:
            time.sleep(.02)
        assert not watcher.events.empty()
        time.sleep(.12)
    finally:
        watcher.stop()
    assert not watcher.ready(0)
    f.write_bytes(b"complete")
    assert not watcher.ready(31)
    assert not watcher.ready(60)
    assert watcher.ready(61) == [str(f)]
    assert not watcher.ready(101)
    for name in ["Chaptered/test.mkv", "a.mkv.part", "a.part.mkv", ".work.mkv", "a chapters.mkv"]:
        watcher.offer(tmp_path / name)
    assert watcher.events.empty()


def test_trust(tmp_path):
    assert not trusted_name(tmp_path/"One Piece"/"Bleach - 01.mkv", tmp_path)
    assert not trusted_name(tmp_path/"One Piece"/"01.mkv", tmp_path)
    assert trusted_name(tmp_path/"Bleach"/"Bleach - 02.mkv", tmp_path)
    p = tmp_path/"Bleach - 02.mkv"
    p.touch()
    e = Episode(str(p), duration=1440000, file_stamp=stamp(p), origin="AnimeThemes", number=2,
                rows=[(0,"Episode","episode")], op=Hit(12000,102000,99,"theme"), ed=Hit(1340000,1430000,96,"theme"))
    assert trusted_result(e)
    e.ed = Hit(1340000,1430000,91,"theme")
    assert not trusted_result(e)
    e.ed = Hit(1340000,1430000,99,"season")
    assert not trusted_result(e)


def test_batch_order(window, tmp_path, monkeypatch):
    w = window
    seen = []
    def analyze(es, *args, **kwargs):
        seen.append(Path(es[0].path).name)
        return es
    monkeypatch.setattr(automation, "analyze", analyze)
    for name in ["Bleach", "One Piece"]:
        (tmp_path / (name+" - 01.mkv")).touch()
    w.add([tmp_path])
    wait(w)
    w.queue_lists([1,0])
    wait(w)
    assert seen == ["One Piece - 01.mkv","Bleach - 01.mkv"]
    assert not w.batch_running
    for i in (1,0,1):
        w.card_rows[i].findChild(app.W.QPushButton).click()
        app.W.QApplication.processEvents()
        assert w.active == i and not w.worker and w.grid.rowCount() == 1


def test_watch_mismatch(window, tmp_path, monkeypatch):
    w = window
    folder = tmp_path/"One Piece"
    folder.mkdir()
    f = folder/"Bleach - 01.mkv"
    f.touch()
    seen = []
    monkeypatch.setattr(automation, "analyze", lambda *a, **k:seen.append(1))
    w.config.update(watch_action=3, watch_path=str(tmp_path))
    w.watcher = SimpleNamespace(ready=lambda:[str(f)])
    w.scan()
    wait(w)
    assert w.episodes and not seen and not (folder/"Chaptered").exists()

