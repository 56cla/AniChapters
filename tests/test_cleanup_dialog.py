from pathlib import Path
from anichapters.utils import maintenance as m
from anichapters.ui.app import W, Application
from anichapters.database.library import Library


def test_cleanup_dialog(tmp_path, monkeypatch):
    gui = W.QApplication.instance() or W.QApplication([])
    win = Application()
    win.db = Library(tmp_path)
    monkeypatch.setattr(m, "HOME", tmp_path)
    cache = tmp_path / "references" / "sample.webm"
    cache.parent.mkdir()
    cache.write_bytes(b"test")
    xml = tmp_path / "Sample_chapters.xml"
    backup = tmp_path / "Sample.mkv.before.xml"
    for path, kind in ((xml, "exports"), (backup, "backups")):
        path.write_bytes(b"test")
        m.register(path, kind)
    monkeypatch.setattr(W.QMessageBox, "information", lambda *args: None)
    def choose(dialog):
        boxes = dialog.findChildren(W.QCheckBox)
        assert [x.isChecked() for x in boxes] == [True, False, False, False]
        for box in boxes[1:3]:
            box.setChecked(True)
        assert str(backup) in dialog.findChild(W.QPlainTextEdit).toPlainText()
        return 1
    monkeypatch.setattr(W.QDialog, "exec", choose)
    win.ask = lambda prompt: False
    win.clear_cache()
    assert cache.exists() and xml.exists() and backup.exists()
    win.ask = lambda prompt: True
    win.clear_cache()
    assert not any(p.exists() for p in (cache, xml, backup))
    win.close()
    gui.processEvents()
