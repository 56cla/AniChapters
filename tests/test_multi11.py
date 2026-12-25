import time
from pathlib import Path
import pytest
from anichapters.ui import app
from anichapters.utils import settings
from anichapters.ui.library_tabs import identity, title, videos


@pytest.fixture
def window(tmp_path, monkeypatch):
    gui = app.W.QApplication.instance() or app.W.QApplication([])
    monkeypatch.setattr(app, "SESSION", tmp_path / "session.json")
    monkeypatch.setattr(settings, "_SETTINGS_PATH", tmp_path / "prefs.json")
    monkeypatch.setattr(app, "inspect_episode", lambda e: e)
    w = app.Application()
    w.config.update(auto_title=False, multi=True)
    w.warn = lambda text: pytest.fail(str(text))
    yield w
    w.close()
    gui.processEvents()


def wait(w):
    end = time.monotonic() + 8
    while w.worker and time.monotonic() < end:
        app.W.QApplication.processEvents()
        time.sleep(.01)
    assert not w.worker


def test_five_lists(window, tmp_path, monkeypatch):
    w = window
    for name in ("Black Clover", "Hunter x Hunter", "Kuroko no Basket", "One Piece", "Bleach", "Chaptered"):
        folder = tmp_path / name
        folder.mkdir()
        for n in (1, 2):
            (folder / f"{n:02}.mkv").touch()
    w.add([tmp_path], True)
    wait(w)
    assert len(w.groups()) == 5 and all(len(g["episodes"]) == 2 for g in w.groups())
    assert len(w.card_rows) == 5 and not hasattr(w, "multi")
    choices = [c.findChild(app.W.QPushButton) for c in w.card_rows if c != w.hero]
    assert len(choices) == 4 and "One Piece" in choices[-1].accessibleName()
    w.target_dir = tmp_path
    w.edited = {"test": "timings"}
    w.save_mode.setCurrentIndex(1)
    choices[-1].click()
    assert title(w.snapshot()) == "One Piece"
    assert w.target_dir is None and w.edited == {} and not w.replacing
    w.add([tmp_path], True)
    wait(w)
    assert len(w.episodes) == 2 and len(w.groups()) == 5
    w.resume()
    assert w.active == 4 and len(w.groups()) == 5
    w.switch(0)
    assert w.target_dir == tmp_path and w.edited["test"] == "timings"
    w.clear_list()
    assert len(w.groups()) == 4
    w.resume()
    assert len(w.groups()) == 4


def test_folder(window, monkeypatch):
    seen = []
    monkeypatch.setattr(app.W.QFileDialog, "getExistingDirectory", lambda *args: seen.append(args[2]))
    window.folder()
    assert videos() and seen == [videos()]


def test_seasons():
    assert identity("Anime/Bleach/Season 02/01.mp4") == identity("Bleach S02E05.mkv")
    assert identity("Bleach S02E05.mkv") != identity("Bleach S01E05.mkv")


def test_live_settings(window, monkeypatch):
    w = window
    assert not w.config["light"]
    d = app.SettingsDialog(w, w.config)
    before = w.ink
    d.light.click()
    assert w.ink != before
    d.reject()
    assert w.ink == before
    def accept(d):
        d.light.click()
        d.compact.setChecked(True)
        d.recursive.setChecked(True)
        d.resume_last.setChecked(True)
        d.presence.setChecked(False)
        d.accept()
        return 1
    monkeypatch.setattr(app.SettingsDialog, "exec", accept)
    w.settings()
    saved = settings.load_settings()
    assert all(saved[k] for k in ("light", "compact", "recursive", "resume_last"))
    assert not saved["auto_title"] and not saved["presence"]
    assert w.grid.verticalHeader().defaultSectionSize() == 34


def test_cards_lookup(window, tmp_path, monkeypatch):
    from anichapters.api import identify
    from anichapters.api import api_animethemes
    w = window
    w.config.update(auto_title=True, multi=False)
    monkeypatch.setattr(w, "auto_identify", lambda: None)
    monkeypatch.setattr(identify, "identify", lambda paths: ("Bleach", [{"name":"Bleach", "slug":"bleach"}], True))
    monkeypatch.setattr(api_animethemes, "get_anime_themes", lambda *a, **kw: ["OP1"])
    monkeypatch.setattr(api_animethemes, "range_summary", lambda themes: "OP1")
    for name in ["Black Clover", "Bleach"]:
        (tmp_path / (name + " - 01.mkv")).touch()
        w.add([tmp_path])
        wait(w)
        if name == "Black Clover":
            assert w.card_rows == [w.hero]
    end = time.monotonic() + 5
    while w.pending_card and time.monotonic() < end:
        app.W.QApplication.processEvents()
        time.sleep(.01)
    assert w.groups()[1]["series"]["slug"] == "bleach"
    assert not w.series
    w.switch(1)
    assert w.themes == ["OP1"]
    assert w.activity.text().strip() == "Log"


def test_upgrade_prompt(window, monkeypatch):
    from anichapters.utils import desktop_start
    from anichapters.utils.desktop_services import update_info
    shown = []
    monkeypatch.setattr(window, "isVisible", lambda: True)
    monkeypatch.setattr(app.W.QMessageBox, "exec", lambda b: shown.append([x.text() for x in b.buttons()]))
    desktop_start.show_update(window, update_info({"tag_name":"7.0"}, "7.0-beta.12"))
    assert "View release" in shown[0]
