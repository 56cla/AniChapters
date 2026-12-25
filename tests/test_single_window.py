from PySide6 import QtWidgets as W
from anichapters.utils.desktop_start import Instance


def test_single_session_lock(tmp_path):
    app = W.QApplication.instance() or W.QApplication([])
    first = Instance(tmp_path)
    second = Instance(tmp_path)
    assert first.claim()
    try:
        assert not second.claim()
        app.processEvents()
    finally:
        first.close()
    assert second.claim()
    second.close()
