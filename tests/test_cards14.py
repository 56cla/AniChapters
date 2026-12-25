from pathlib import Path
from tests.test_multi11 import window, wait
from anichapters.ui import app
from anichapters.ui import workspace


def test_no_poster_windows(window, tmp_path, monkeypatch):
    w = window
    for n in ["Bleach", "Black Clover", "One Piece", "Hunter x Hunter"]:
        (tmp_path / (n + " - 01.mkv")).touch()
    w.add([tmp_path])
    wait(w)
    monkeypatch.setattr(workspace, "cover_path", lambda url: Path(workspace.__file__).resolve().parents[3]/"assets"/"icons"/"app_icon_256.png")
    for i, g in enumerate(w.groups()):
        g["series"].update(name=str(i), cover=str(i))
    opened = []
    class Trace(app.C.QObject):
        def eventFilter(self, obj, event):
            if event.type() == app.C.QEvent.Show and isinstance(obj, app.W.QWidget) and obj.isWindow():
                opened.append(type(obj).__name__)
            return False
    trace = Trace()
    gui = app.W.QApplication.instance()
    gui.installEventFilter(trace)
    try:
        w.render()
        for i in (1, 2, 0, 3, 2, 1):
            w.card_rows[i].findChild(app.W.QPushButton).click()
            gui.processEvents()
            assert w.active == i
            assert all(c.findChild(app.W.QLabel).pixmap() for c in w.card_rows if c != w.hero)
    finally:
        gui.removeEventFilter(trace)
    assert not opened, (len(opened), set(opened))
