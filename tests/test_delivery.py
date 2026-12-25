from pathlib import Path
import shutil
import time
from unittest.mock import Mock
import pytest
from PySide6 import QtWidgets as W

from anichapters.ui import app
from anichapters.media import delivery
from anichapters.media import media
from anichapters.core.chapters import write_chapters_xml
from anichapters.core.models import Chapter
from anichapters.core.project import Episode, stamp
from anichapters.core.season import Hit
from anichapters.utils.settings import PRESETS
from tests.demo import make


def item(tmp_path):
    src = tmp_path / "test.mkv"
    src.write_bytes(b"original")
    e = Episode(
        str(src),
        duration=120000,
        op=Hit(0, 40000, 95),
        ed=Hit(80000, 120000, 95),
        file_stamp=stamp(src),
    )
    e.build(PRESETS["Default"])
    return e


def test_saved_video_tracks_actual_chapters_and_file(tmp_path):
    e = item(tmp_path)
    output = tmp_path / "copy.mkv"
    output.write_bytes(b"example")
    record = delivery.receipt(e, output)
    assert delivery.current_copy(e, tmp_path, record) == output
    assert not delivery.current_copy(e, tmp_path / "elsewhere", record)
    e.rows[0] = (0, "Another name", "opening")
    assert not delivery.current_copy(e, tmp_path, record)
    e.build(PRESETS["Default"])
    output.write_bytes(b"replacement")
    assert not delivery.current_copy(e, tmp_path, record)
    output.unlink()
    assert not delivery.current_copy(e, tmp_path, record)


def test_insufficient_space(tmp_path, monkeypatch):
    episode = item(tmp_path)
    monkeypatch.setattr(shutil, "disk_usage", lambda p: Mock(free=0))
    with pytest.raises(OSError, match="Not enough space"):
        delivery.preflight([episode], tmp_path)


def test_cancel_copy_leaves_no_partial_file(tmp_path, monkeypatch):
    episode = item(tmp_path)
    src = Path(episode.path)
    xml = tmp_path / "a.xml"
    assert write_chapters_xml([Chapter(0, "Start")], str(xml))
    folder = tmp_path / "out"
    folder.mkdir()
    monkeypatch.setattr(media, "tool", lambda name: True)
    progress = []

    def cancel():
        if progress:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        media.merge(src, xml, folder, check=cancel, progress=progress.append)
    assert not list(folder.iterdir()) and src.read_bytes() == b"original"


def test_bad_timing_does_not_publish(tmp_path, monkeypatch):
    episode = item(tmp_path)
    xml = tmp_path / "a.xml"
    assert write_chapters_xml([Chapter(0, "Start")], str(xml))
    folder = tmp_path / "out"
    folder.mkdir()
    monkeypatch.setattr(media, "tool", lambda name: True)
    monkeypatch.setattr(media, "run", lambda *args: None)
    monkeypatch.setattr(
        media,
        "chapter_xml",
        lambda file: xml.read_bytes().replace(b"00:00:00.", b"00:00:01."),
    )
    with pytest.raises(RuntimeError, match="verification"):
        media.merge(episode.path, xml, folder)
    assert list(folder.iterdir()) == []


@pytest.mark.skipif(
    not all(
        shutil.which(t) for t in ["ffmpeg", "ffprobe", "mkvpropedit", "mkvextract"]
    ),
    reason="external tools missing",
)
def test_auto_merge_review_and_resume(tmp_path, monkeypatch):
    gui = W.QApplication.instance() or W.QApplication([])
    monkeypatch.setattr(app, "SESSION", tmp_path / "session.json")
    monkeypatch.setattr(app, "Library", lambda: __import__("anichapters.database.library",fromlist=["*"]).Library(tmp_path))
    monkeypatch.setattr(
        W.QFileDialog,
        "getExistingDirectory",
        lambda *a: pytest.fail("Unexpected folder prompt"),
    )
    win = app.Application()
    errors = []
    win.warn = errors.append

    def wait():
        stop = time.monotonic() + 40
        while win.worker and time.monotonic() < stop:
            gui.processEvents()
            time.sleep(0.015)
        gui.processEvents()
        assert not errors and not win.worker

    win.config["auto_title"] = False
    win.add([make(tmp_path, n, op=n != 3) for n in [1, 2, 3]])
    wait()
    folder = tmp_path / "Chaptered"
    assert not folder.exists()
    win.auto_merge.setChecked(True)
    assert "merge" in win.start.text()
    win.start.click()
    wait()
    assert len(win.merged) == 2 and not win.merge_queue
    assert not win.auto_merge.isChecked()
    assert [win.grid.item(i, 4).text() for i in range(3)] == [
        "Merged",
        "Merged",
        "Review",
    ]
    assert len(list(tmp_path.glob("* chapters.mkv"))) == 2
    win.filter.setChecked(True)
    assert win.selected() == [2] and not win.merge.isEnabled()
    win.filter.setChecked(False)
    win.close()
    win = app.Application()
    win.resume()
    assert len(win.merged) == 2
    opened = []
    win.open_output = lambda: opened.append(True)
    win.merge.click()
    assert opened == [True] and not win.worker
    third = win.episodes[2]
    third.confirm(third.rows)
    win.render()
    assert win.merge_queue == [third]
    win.merge.click()
    wait()
    assert len(win.merged) == 3 and len(list(tmp_path.glob("* chapters.mkv"))) == 3
    assert all(not media.chapter_xml(e.path) for e in win.episodes)
    win.close()


def test_declining_edit_never_writes(tmp_path, monkeypatch):
    gui = W.QApplication.instance() or W.QApplication([])
    monkeypatch.setattr(app, "SESSION", tmp_path / "session.json")
    win = app.Application()
    win.warn = lambda msg: None
    win.ask = lambda msg: False
    e = item(tmp_path)
    win.export_items([e], "inplace")
    assert not win.worker
    e.confirm(e.rows)
    win.export_items([e], "inplace")
    assert not win.worker and Path(e.path).read_bytes() == b"original"
    win.close()
    gui.processEvents()
