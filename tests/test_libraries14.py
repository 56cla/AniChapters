from pathlib import Path
from types import SimpleNamespace
from tests.test_multi11 import window, wait
from anichapters.automation.watcher import roots
from anichapters.automation import automation
from anichapters.core.project import stamp
from anichapters.core.season import Hit


def test_old_folder_and_nested_roots(tmp_path):
    a = tmp_path/"Anime"
    b = tmp_path/"Other"
    assert roots(dict(watch_path=str(a))) == (a,)
    assert roots(dict(watch_paths=[a/"Bleach", a, b, a])) == (a, b)


def test_full_batch(window, tmp_path, monkeypatch):
    w = window
    folders = [tmp_path/"A", tmp_path/"B"]
    paths = []
    notes = []
    for root, name in zip(folders, ["Bleach", "One Piece"]):
        root.mkdir()
        path = root/(name+" - 01.mkv")
        path.write_bytes(b"original")
        paths.append(str(path))
    w.config.update(watch_paths=list(map(str, folders)), watch_action=3, auto_title=True)
    w.watcher = SimpleNamespace(ready=lambda: paths)
    w.notify = notes.append
    def identify(files):
        name = Path(files[0]).stem.split(" - ")[0]
        return name, [{"slug": name, "name": name}], True
    def analyze(es, *args, **kwargs):
        e = es[0]
        e.duration = 1440000
        e.series = kwargs["slug"]
        e.file_stamp = stamp(e.path)
        e.op = Hit(12000,102000,99,"theme")
        e.ed = Hit(1340000,1430000,96 if e.series == "Bleach" else 80,"theme")
        e.rows = [(0, "Episode", "episode")]
        e.origin = "AnimeThemes"
        return es
    def output(e, folder, mode, **kwargs):
        assert mode == "copy"
        result = folder/(Path(e.path).stem + " chapters.mkv")
        result.write_bytes(b"copy")
        return result
    monkeypatch.setattr(automation, "identify", identify)
    monkeypatch.setattr(automation, "get_anime_themes", lambda *args, **kw: [])
    monkeypatch.setattr(automation, "analyze", analyze)
    monkeypatch.setattr(automation, "output", output)
    w.scan()
    wait(w)
    assert len(notes) == 2
    assert "1 MKV" in notes[-1] and "1 for review" in notes[-1]
    assert all(Path(p).read_bytes() == b"original" for p in paths)
    assert len(list(tmp_path.glob("*/* chapters.mkv"))) == 1
