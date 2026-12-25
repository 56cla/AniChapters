import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import time
import shutil
import pytest
from anichapters.ui.app import Application, W
from tests.demo import make


@pytest.mark.skipif(
    not (shutil.which("ffprobe") and shutil.which("ffmpeg")),
    reason="FFmpeg unavailable",
)
def test_desktop_flow(tmp_path, monkeypatch):
    from anichapters.ui import app

    monkeypatch.setattr(app, "SESSION", tmp_path / "session.json")
    monkeypatch.setattr(app, "save_settings", lambda config: None)
    monkeypatch.setattr(app, "Library", lambda: __import__("anichapters.database.library",fromlist=["*"]).Library(tmp_path))
    gui = W.QApplication.instance() or W.QApplication([])
    w = Application()
    errors = []
    w.warn = errors.append

    def wait():
        limit = time.time() + 30
        while w.worker and time.time() < limit:
            gui.processEvents()
            time.sleep(0.01)
        assert not w.worker and not errors

    w.config["auto_title"] = False
    w.add([make(tmp_path, n, n != 3) for n in range(1, 4)])
    wait()
    assert w.grid.rowCount() == 3
    w.start.click()
    wait()
    assert [bool(e.reasons) for e in w.episodes] == [False, False, True]
    w.filter.setChecked(True)
    assert w.selected() == [2] and w.grid.currentRow() == 2
    gui.processEvents()
    assert w.review_btn.isEnabled()
    assert w.grid.cellWidget(0, 1) is None
    w.track_changed(w.episodes[0], 1)
    gui.processEvents()
    assert not w.episodes[0].rows and w.episodes[0].selected == 1
    w.close()
    b = Application()
    b.resume()
    assert b.episodes[1].rows and b.episodes[0].selected == 1
    b.close()
