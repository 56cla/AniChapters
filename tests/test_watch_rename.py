from pathlib import Path
from tests.test_multi11 import window, wait

import pytest
from watchdog.events import FileCreatedEvent, FileMovedEvent, DirMovedEvent
from anichapters.core import analyzer
from anichapters.automation import automation
from anichapters.automation import watch_history
from anichapters.core.project import Episode, stamp
from anichapters.automation.watcher import Watch
from anichapters.automation.watch_history import History


@pytest.fixture
def monitor(tmp_path, monkeypatch):
    records = History(tmp_path)
    monkeypatch.setattr(watch_history, "history", records)
    return Watch(tmp_path, records)


def collect(watch, event):
    watch.on_any_event(event)
    assert not watch.ready(0)
    return watch.ready(31)


def test_filebot_after_restart(monitor, tmp_path):
    video = tmp_path / "raw release.mkv"
    video.write_bytes(b"episode 1")
    assert collect(monitor, FileCreatedEvent(str(video))) == [str(video)]
    dest = video.rename(tmp_path / "Example - S01E01.mkv")
    assert not collect(monitor, FileMovedEvent(str(video), str(dest)))
    new = Watch(tmp_path, History(tmp_path))
    assert not collect(new, FileCreatedEvent(str(dest)))
    fresh = tmp_path / "Example - S01E02.mkv"
    fresh.write_bytes(b"episode 2")
    assert collect(new, FileCreatedEvent(str(fresh))) == [str(fresh)]


def test_rename_before_ready(monitor, tmp_path):
    src = tmp_path / "release.mkv"
    src.write_bytes(b"downloading")
    monitor.on_any_event(FileCreatedEvent(str(src)))
    assert not monitor.ready(0)
    dest = src.rename(tmp_path / "Final.mkv")
    monitor.on_any_event(FileMovedEvent(str(src), str(dest)))
    assert not monitor.ready(18)
    dest.write_bytes(b"finished")
    assert not monitor.ready(49)
    assert monitor.ready(80) == [str(dest)]
    assert not monitor.ready(200)


@pytest.mark.parametrize("name", ["video.part.mkv", "video.tmp", "video.mkv.part", ".download.mkv"])
def test_new_download_finishes(monitor, tmp_path, name):
    src = tmp_path / name
    src.write_bytes(b"download")
    dest = src.rename(tmp_path / "Final.mkv")
    assert collect(monitor, FileMovedEvent(str(src), str(dest))) == [str(dest)]


def test_old_folder_rename_and_new_external_import(monitor, tmp_path):
    old = tmp_path / "Release"
    old.mkdir()
    (old / "Episode.mkv").write_bytes(b"existing")
    dest = old.rename(tmp_path / "Season 1")
    assert not collect(monitor, DirMovedEvent(str(old), str(dest)))
    outside = tmp_path.parent / "External"
    new = dest / "New.mkv"
    new.write_bytes(b"new")
    assert collect(monitor, FileMovedEvent(str(outside / new.name), str(new))) == [str(new)]


@pytest.mark.parametrize("mode", ["copy", "inplace"])
def test_output_survives_new_file_id(monitor, tmp_path, monkeypatch, mode):
    path = tmp_path / "Episode.mkv"
    path.write_bytes(b"source")
    original = Episode(str(path), duration=120000, file_stamp=stamp(path), verified=True)
    original.rows = [(0, "Part A", "episode")]
    target = tmp_path / "Episode Chapters.mkv" if mode == "copy" else path
    def merge(*args, **kwargs):
        temp = tmp_path / "output.tmp"
        temp.write_bytes(b"with chapters")
        temp.replace(target)
        return target if mode == "copy" else tmp_path / "original.backup"
    monkeypatch.setattr(analyzer, "merge", merge)
    analyzer.output(original, tmp_path, mode)
    renamed = target.rename(tmp_path / "Show - 01.mkv")
    assert not collect(Watch(tmp_path, History(tmp_path)), FileCreatedEvent(str(renamed)))
    if mode == "copy":
        assert not collect(monitor, FileCreatedEvent(str(path)))
    renamed.write_bytes(b"new content!!")
    assert collect(monitor, FileCreatedEvent(str(renamed))) == [str(renamed)]



def test_watched_queue_only_analyzes_new_episode(window, tmp_path, monkeypatch):
    folder = tmp_path / "Bleach"
    folder.mkdir()
    first = folder / "Bleach - 01.mkv"
    second = folder / "Bleach - 02.mkv"
    for p in (first, second):
        p.touch()
    window.config.update(watch_path=str(tmp_path), auto_title=False)
    window.add([folder])
    wait(window)
    calls = []
    def analyze(items, *args, **kwargs):
        calls.append([e.path for e in items])
        items[0].origin = "new"
        return items
    monkeypatch.setattr(automation, "analyze", analyze)
    monkeypatch.setattr(automation, "trusted_result", lambda e: True)
    window.queue_lists([0], [str(second)], 2)
    wait(window)
    assert calls == [[str(second)]]
    assert [(e.path, e.origin) for e in window.episodes] == [(str(first), ""), (str(second), "new")]
