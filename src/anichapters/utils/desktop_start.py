import hashlib
import sys
from pathlib import Path
from PySide6 import QtCore as C, QtNetwork as N, QtWidgets as W
from anichapters.utils.desktop_services import Presence, latest_update
from anichapters.core.project import HOME, VERSION


class Instance:
    def __init__(self, directory):
        self.name = (
            "AniChapters-"
            + hashlib.sha256(str(directory.resolve()).encode()).hexdigest()[:20]
        )
        self.lock = C.QLockFile(str(directory / "window.lock"))
        self.lock.setStaleLockTime(0)
        self.server = N.QLocalServer()
        self.server.setSocketOptions(N.QLocalServer.UserAccessOption)

    def claim(self):
        if self.lock.tryLock(0):
            N.QLocalServer.removeServer(self.name)
            self.server.listen(self.name)
            return True
        if self.lock.error() != C.QLockFile.LockFailedError:
            raise OSError("Cannot create the AniChapters instance lock.")
        socket = N.QLocalSocket()
        socket.connectToServer(self.name)
        if socket.waitForConnected(400):
            socket.disconnectFromServer()
        return False

    def focus(self, window):
        while self.server.hasPendingConnections():
            self.server.nextPendingConnection().deleteLater()
        if window.isMinimized() or not window.isVisible():
            window.showNormal()
        window.raise_()
        window.activateWindow()

    def close(self):
        self.server.close()
        if self.lock.isLocked():
            self.lock.unlock()


def show_update(window, result):
    if not isinstance(result, tuple) or not window.isVisible():
        return
    tag, page, download = result
    import webbrowser

    box = W.QMessageBox(window)
    box.setWindowTitle("Update AniChapters")
    box.setText(f"AniChapters {tag} is available")
    box.setInformativeText(f"You have {VERSION}. Please update to the latest release.")
    view = box.addButton("View release", W.QMessageBox.ActionRole)
    setup = (
        box.addButton("Download setup", W.QMessageBox.AcceptRole) if download else None
    )
    box.addButton("Later", W.QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is view:
        webbrowser.open(page)
    elif setup and box.clickedButton() is setup:
        webbrowser.open(download)


def launch():
    from anichapters.ui.app import Application, SESSION, logo, submit

    app = W.QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setLayoutDirection(C.Qt.LeftToRight)
    C.QThreadPool.globalInstance().setMaxThreadCount(4)
    app.setWindowIcon(logo())
    instance = Instance(HOME)
    if not instance.claim():
        return 0
    try:
        window = Application()
        instance.server.newConnection.connect(lambda: instance.focus(window))
        if sys.argv[1:] == ["--self-test"]:
            from anichapters.ui.dialogs import SettingsDialog

            settings = SettingsDialog(window, window.config)
            from anichapters.api.identify import similarity
            from anichapters.automation.watcher import Watch
            from tempfile import TemporaryDirectory
            with TemporaryDirectory() as temp:
                monitor = Watch(temp)
                monitor.start()
                monitor.stop()
            if similarity("onepiece", "onepiece") != 100:
                return 1
            return int(
                not (
                    window.windowTitle().endswith(VERSION)
                    and not app.windowIcon().isNull()
                    and hasattr(window, "auto_merge")
                    and hasattr(settings, "presence")
                )
            )
        window.live = Presence()
        window.live.enable(window.config.get("presence", True))
        app.aboutToQuit.connect(lambda: window.live.enable(False))
        window.init_automation()
        if "--background" not in sys.argv or not (window.tray.isVisible() and W.QSystemTrayIcon.isSystemTrayAvailable()):
            window.show()
        if (sys.argv[1:] == ["--resume"] or (sys.argv[1:] in ([], ["--background"]) and window.config.get("resume_last"))) and SESSION.exists():
            window.resume()
        elif len(sys.argv) > 1:
            window.add([p for p in sys.argv[1:] if Path(p).exists()])
        submit(
            0,
            "version",
            lambda: latest_update(VERSION),
            lambda _, key, result: show_update(window, result),
        )
        return app.exec()
    finally:
        instance.close()
