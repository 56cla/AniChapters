import time
from unittest.mock import Mock
import pytest
import requests
import numpy as np

from anichapters.core import analyzer
from anichapters.api import api_animethemes as api
from anichapters.ui import app
from anichapters.database import cloud
from anichapters.media import media
from anichapters.database.library import Library
from anichapters.core.models import Theme
from anichapters.core.project import Episode, stamp
from anichapters.core.season import Hit, Window
from anichapters.utils.settings import PRESETS
from tests.demo import make
from PySide6 import QtWidgets as W
import shutil


def theme(tag, entry):
    return Theme(tag + "1", tag, 1, 1, "Test", "example", episode_range=entry)


def test_explicit_exclusions_and_unknown_ranges():
    op = theme("OP", "2-")
    ed = theme("ED", "1-")
    assert api.excluded([op, ed], 1) == ["OP"]
    assert api.select_theme_for_episode([op], "OP", 1) is None
    assert api.select_theme_for_episode([op], "OP", 2) == op
    assert api.applies(op, 1234)
    assert api.excluded([op, ed], None) == []
    assert api.excluded([op, theme("OP", "")], 1) == []
    assert api.excluded([op, theme("OP", "1, 4–8, 13-")], 1) == []
    assert api.excluded([theme("ED", "1-4, 7, 12-")], 5) == ["ED"]
    assert api.excluded([theme("ED", "not specified")], 5) == []
    assert api.excluded([theme("OP", "1-4")], 1) == []


def test_schedule_beats_recording_repeated_scenes_and_old_automatic_cache(
    tmp_path, monkeypatch
):
    db = Library(tmp_path)
    op = theme("OP", "2-")
    ed = theme("ED", "1-")
    waves = Window(0, np.zeros((10, 96), dtype="f"))
    monkeypatch.setattr(
        analyzer, "probe", lambda p: (150000, [media.Track(1, "jpn", "Main", True)])
    )
    monkeypatch.setattr(analyzer, "stamp", lambda p: "example")
    monkeypatch.setattr(analyzer, "extract", lambda *args: (waves, waves))
    signatures = iter(["a" * 64, "b" * 64])
    monkeypatch.setattr(analyzer, "audio_id", lambda pair: next(signatures))
    monkeypatch.setattr(analyzer, "references", lambda *args: [(op, 1), (ed, 2)])

    def compare(x, y, reference=False):
        hit = (
            Hit(0, 40000, 99, "theme")
            if y == 1
            else Hit(80000, 130000, 99, "theme")
            if y == 2
            else Hit(0, 40000, 95)
        )
        return hit, hit

    monkeypatch.setattr(analyzer, "compare", compare)
    old = Episode(
        "1",
        number=1,
        duration=150000,
        tracks=[media.Track(1, "jpn", "Main", True)],
        series="test",
        signature="a" * 64,
        op=Hit(4000, 59000, 99),
        ed=Hit(80000, 130000, 95),
    )
    old.build(PRESETS["Default"])
    db.store(old)
    first, second = analyzer.analyze(
        [Episode("1", number=1), Episode("2", number=2)],
        PRESETS["Default"],
        slug="test",
        themes=[op, ed],
        db=db,
    )
    assert first.op is None and first.absent == ["OP"] and not first.reasons
    assert first.ed and first.rows[0][2] == "episode"
    assert second.op and second.ed and not second.absent
    old.confirm(old.rows)
    db.store(old)
    monkeypatch.setattr(analyzer, "audio_id", lambda pair: "a" * 64)
    confirmed = analyzer.analyze(
        [Episode("1", number=1)],
        PRESETS["Default"],
        slug="test",
        themes=[op, ed],
        db=db,
    )[0]
    assert confirmed.verified and confirmed.op.start == 4000


def test_catalog_exclusion_survives_failed_download_without_file_chapters(tmp_path, monkeypatch):
    db = Library(tmp_path)
    monkeypatch.setattr(
        analyzer, "probe", lambda p: (150000, [media.Track(1, "jpn", "Main", True)])
    )
    monkeypatch.setattr(analyzer, "stamp", lambda p: "example")
    waves = Window(0, np.zeros((10, 96), dtype="f"))
    monkeypatch.setattr(analyzer, "extract", lambda *args: (waves, waves))
    monkeypatch.setattr(analyzer, "references", Mock(side_effect=OSError("offline")))
    monkeypatch.setattr(media, "run", lambda *a, **kw: pytest.fail("Unexpected metadata fallback"))
    e = analyzer.analyze(
        [Episode("one", number=1)],
        PRESETS["Default"],
        slug="test",
        themes=[theme("OP", "2-"), theme("ED", "1-")],
        db=db,
    )[0]
    assert not e.op and e.absent == ["OP"] and e.reasons == ["ED missing"]


def sample(tmp_path):
    path = tmp_path / "personal.mkv"
    path.write_bytes(b"test")
    e = Episode(
        str(path),
        number=1,
        duration=160000,
        tracks=[media.Track(1, "jpn", "Main", True)],
        file_stamp=stamp(path),
        signature="1" * 64,
        series="example",
        anime_id=123,
        anime_title="Example",
        absent=["OP"],
        ed=Hit(68000, 150000, 98, "theme"),
    )
    e.build(PRESETS["Default"])
    return e


def test_retry_without_uploading_paths_or_crossing_projects(tmp_path, monkeypatch):
    db = Library(tmp_path)
    monkeypatch.setattr(cloud, "CONFIG", tmp_path / "public.json")
    key = "sb_publishable_example"
    cloud.store_connection("https://example.supabase.co", key, True, False)
    post = Mock(side_effect=[requests.Timeout(), Mock(status_code=201)])
    monkeypatch.setattr(cloud.requests, "post", post)
    e = sample(tmp_path)
    assert "waiting for Supabase" in cloud.sync(db, [e, e])
    assert cloud.pending(db) == 1
    record = post.call_args.kwargs["json"]
    assert (
        len(record) == 1
        and "personal" not in str(record)
        and [c["name"] for c in record[0]["chapters_json"]]
        == ["Episode", "Ending", "Epilogue"]
    )
    assert "Authorization" not in post.call_args.kwargs["headers"]
    cloud.store_connection("https://different.supabase.co", key, True, False)
    assert not cloud.pending(db)
    cloud.store_connection("https://example.supabase.co", key, True, False)
    assert "1 ready" in cloud.sync(db, [])
    assert record == post.call_args.kwargs["json"] and cloud.pending(db) == 0
    e.verified = True
    assert not cloud.detection(e)
    e.verified = False
    e.absent = []
    assert not cloud.detection(e)
    with pytest.raises(ValueError):
        cloud.public_headers("unsupported")


def test_read_only_diagnostics(monkeypatch):
    get = Mock(
        side_effect=[
            Mock(status_code=206, headers={"Content-Range": "*/1059"}),
            Mock(status_code=404),
        ]
    )
    monkeypatch.setattr(requests, "get", get)
    creds = (
        "https://supabase.com/dashboard/project/example/editor/55?schema=public",
        "sb_publishable_example",
    )
    assert cloud.inspect_project(creds) == {
        "shared_chapters": 1059,
    }
    assert (
        get.call_args.args[0] == "https://example.supabase.co/rest/v1/shared_chapters"
    )
    with pytest.raises(FileNotFoundError):
        cloud.inspect_project(creds)
    assert all(
        call.kwargs["params"] == {"select": "id", "limit": 0}
        for call in get.call_args_list
    )
    with pytest.raises(ValueError):
        cloud.project_url("https://other.example.com/dashboard/project/example")


def test_saved_project_opens_without_setup_or_upload(tmp_path, monkeypatch):
    gui = W.QApplication.instance() or W.QApplication([])
    monkeypatch.setattr(cloud, "CONFIG", tmp_path / "connection.json")
    monkeypatch.setattr(app, "SESSION", tmp_path / "session.json")
    monkeypatch.setattr(app, "Library", lambda: Library(tmp_path))
    cloud.store_connection(
        "https://example.supabase.co", "sb_publishable_example", True, False
    )
    post = Mock()
    monkeypatch.setattr(cloud.requests, "post", post)
    monkeypatch.setattr(cloud, "inspect_project", lambda _: {"shared_chapters": 10})
    win = app.Application()
    win.episodes = [sample(tmp_path)]
    d = app.DatabaseDialog(win)
    d.show()
    end = time.monotonic() + 3
    while d.checked is None and time.monotonic() < end:
        gui.processEvents()
        time.sleep(0.01)
    assert d.state.text() == "Connected" and "10 saved" in d.details.text()
    assert d.form.isHidden() and not d.setup.isHidden() and d.send.isEnabled()
    assert d.upload.isChecked()
    d.upload.setChecked(False)
    d.save_button.click()
    assert d.result() == W.QDialog.Accepted
    assert not cloud.options()["auto"] and not d.sync_now and not post.called
    win.close()


def test_connection_change_cannot_use_old_key_or_stale_check(tmp_path, monkeypatch):
    _gui = W.QApplication.instance() or W.QApplication([])
    from anichapters.ui import database_dialog

    monkeypatch.setattr(cloud, "CONFIG", tmp_path / "connection.json")
    monkeypatch.setattr(app, "SESSION", tmp_path / "session.json")
    monkeypatch.setattr(app, "Library", lambda: Library(tmp_path))
    cloud.store_connection(
        "https://example.supabase.co", "sb_publishable_example", True, True
    )
    monkeypatch.setattr(database_dialog, "submit", Mock())
    win = app.Application()
    d = app.DatabaseDialog(win)
    old = d.generation
    d.edit_project()
    d.url.setText("https://supabase.com/dashboard/project/new")
    assert not d.key.text()
    d.tested(old, "project", {"shared_chapters": 10})
    assert not d.checked and not d.form.isHidden()
    d.key.setText("sb_publishable_example2")
    d.check_project()
    d.tested(d.generation, "project", FileNotFoundError())
    assert not d.setup.isHidden()
    d.check_project()
    d.tested(d.generation, "project", {"shared_chapters": 0})
    assert not d.upload.isChecked() and not d.lookup.isChecked()
    d.save_button.click()
    assert cloud.connection()[0] == "https://new.supabase.co"
    win.close()


@pytest.mark.skipif(
    not all(
        shutil.which(t) for t in ["ffmpeg", "ffprobe", "mkvpropedit", "mkvextract"]
    ),
    reason="media tools missing",
)
def test_replace_visible_with_confirmation_and_recovery(tmp_path, monkeypatch):
    gui = W.QApplication.instance() or W.QApplication([])
    monkeypatch.setattr(app, "SESSION", tmp_path / "session.json")
    win = app.Application()
    e = analyzer.inspect_episode(Episode(str(make(tmp_path, 1)), number=1))
    e.op = Hit(4000, 45000, 98, "theme")
    e.ed = Hit(68000, 105000, 94, "theme")
    e.build(PRESETS["Default"])
    win.episodes = [e]
    win.render()
    assert not win.replacing
    win.save_mode.setCurrentIndex(1)
    assert win.replacing and win.auto_merge.isHidden()
    win.ask = Mock(return_value=False)
    win.merge.click()
    assert not win.worker and not media.chapter_xml(e.path) and win.ask.called
    win.ask.return_value = True
    errors = []
    win.warn = errors.append
    win.merge.click()
    limit = time.time() + 15
    while win.worker and time.time() < limit:
        gui.processEvents()
        time.sleep(0.02)
    assert not win.worker and not errors and not (tmp_path / "Chaptered").exists()
    assert media.chapter_count(media.chapter_xml(e.path)) == len(e.rows)
    assert win.grid.item(0, 4).text() == "Updated"
    media.restore(e.path, next(tmp_path.glob("*.before.xml")))
    assert not media.chapter_xml(e.path)
    win.close()


def test_desktop_analyze_sync_opt_in_and_failed_write(monkeypatch, tmp_path):
    gui = W.QApplication.instance() or W.QApplication([])
    monkeypatch.setattr(app, "SESSION", tmp_path / "session.json")
    monkeypatch.setattr(cloud, "CONFIG", tmp_path / "connection.json")
    monkeypatch.setattr(app, "Library", lambda: Library(tmp_path))
    monkeypatch.setattr(app, "analyze", lambda episodes, *args, **kwargs: episodes)
    win = app.Application()
    errors = []
    win.warn = errors.append
    e = sample(tmp_path)
    win.episodes = [e]
    win.series = {"slug": e.series, "name": "Example"}
    win.render()
    post = Mock(side_effect=[Mock(status_code=403), Mock(status_code=201)])
    monkeypatch.setattr(cloud.requests, "post", post)

    def analyze_now():
        win.start.click()
        end = time.monotonic() + 4
        while win.worker and time.monotonic() < end:
            gui.processEvents()
            time.sleep(0.01)
        gui.processEvents()
        assert not win.worker and not errors

    analyze_now()
    assert not post.called and "Saved locally" in win.status.text()
    cloud.store_connection(
        "https://example.supabase.co", "sb_publishable_example", True, False
    )
    analyze_now()
    assert "403" in win.status.text() and cloud.pending(win.db) == 1 and not e.verified
    analyze_now()
    assert (
        post.call_count == 2
        and cloud.pending(win.db) == 0
        and "saved or already on file" in win.status.text()
    )
    assert post.call_args.args[0].endswith("/shared_chapters")
    win.close()
