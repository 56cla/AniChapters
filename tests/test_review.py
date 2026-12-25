import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets as W
from anichapters.core.project import Episode
from anichapters.ui.dialogs import ReviewDialog, SettingsDialog
from anichapters.media.media import Track
from anichapters.utils.settings import PRESETS, load_settings
from anichapters.core.season import Hit


def test_review():
    app = W.QApplication.instance() or W.QApplication([])
    e = Episode(
        "missing.mkv",
        120000,
        [Track(1, "jpn", "Main", True)],
        op=Hit(0, 40000, 93),
        ed=Hit(80000, 120000, 94),
    )
    e.build(PRESETS["Default"])
    w = ReviewDialog(None, e, PRESETS["Default"])
    w.grid.selectRow(1)
    w.nudge(100)
    assert w.rows()[1][0] == 40100
    w.move_point(2, 81500)
    w.confirm(False)
    assert e.verified and e.ed.start == 81500 and e.ed.source == "manual"
    s = SettingsDialog(None, load_settings())
    s.preset.setCurrentText("Minimal")
    assert s.fields["opening"].text() == "OP"
    s.close()
    app.processEvents()
