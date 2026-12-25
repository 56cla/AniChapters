import sys
from pathlib import Path

from PySide6 import QtCore as C
from PySide6 import QtWidgets as W

from anichapters.database import cloud
from anichapters.ui.design import button, label, row
from anichapters.ui.picker import submit
from anichapters.ui.workspace import panel


class DatabaseDialog(W.QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Supabase")
        self.setMinimumWidth(530)
        self.sync_now = False
        self.generation = 0
        self.checked = None
        self.saved = cloud.connection()
        self.db = parent.db
        self.has_results = any(cloud.eligible(e) for e in parent.episodes)

        body = W.QVBoxLayout(self)
        body.setContentsMargins(22, 20, 22, 20)
        body.setSpacing(15)
        self.change = button("Change project", self.edit_project, "change")
        row(body, label("Supabase", "title"), None, self.change)
        _, card = panel(body)
        self.state = label("Connect your project", "heading")
        self.retry = button("Try again", self.check_project, "change")
        self.retry.hide()
        row(card, self.state, None, self.retry)
        self.details = label(
            "Paste the project link from your browser and your public key.", "small"
        )
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        card.addWidget(self.details)
        self.form = W.QWidget()
        form = W.QFormLayout(self.form)
        form.setContentsMargins(0, 4, 0, 2)
        form.setSpacing(10)
        self.url = W.QLineEdit()
        self.url.setPlaceholderText("Project URL or dashboard link")
        self.key = W.QLineEdit()
        self.key.setEchoMode(W.QLineEdit.Password)
        self.key.setPlaceholderText("sb_publishable_…")
        form.addRow("Project link", self.url)
        form.addRow("Publishable key", self.key)
        card.addWidget(self.form)
        self.setup = button("Copy setup SQL", self.copy_sql, "change")
        self.setup.hide()
        self.connect_btn = button("Connect", self.check_project, "primary")
        row(card, self.setup, None, self.connect_btn)

        self.preferences = W.QWidget()
        prefs = W.QVBoxLayout(self.preferences)
        prefs.setContentsMargins(0, 0, 0, 0)
        prefs.setSpacing(10)
        self.upload = W.QCheckBox("Save ready results after each analysis")
        self.upload.setChecked(bool(cloud.options().get("auto")))
        self.lookup = W.QCheckBox("Check saved chapters before analyzing audio")
        self.lookup.setChecked(parent.config.get("cloud", False))
        prefs.addWidget(self.upload)
        prefs.addWidget(self.lookup)
        info = label(
            "Matching chapters skip audio analysis. New episodes go directly to shared_chapters. "
            "Existing rows stay unchanged. Only the anime, season, episode, video duration, chapter times, names and confidence are shared.",
            "small",
        )
        info.setWordWrap(True)
        prefs.addWidget(info)
        self.waiting = label("", "warning")
        prefs.addWidget(self.waiting)
        body.addWidget(self.preferences)
        self.send = button("Save results now", lambda: self.finish(True))
        self.send.setToolTip(
            "Save these ready results and retry any waiting for this project."
        )
        self.save_button = button(
            "Save settings", lambda: self.finish(False), "primary"
        )
        row(body, button("Cancel", self.reject), None, self.send, self.save_button)

        self.url.setText(self.saved[0])
        if self.saved[1]:
            try:
                cloud.public_headers(self.saved[1])
                self.key.setText(self.saved[1])
            except ValueError:
                pass
        self.url.textChanged.connect(self.edited)
        self.key.textChanged.connect(self.edited)
        if self.url.text() and self.key.text():
            self.show_preferences(True)
            self.check_project()
        else:
            self.show_preferences(False)

    def show_preferences(self, visible):
        self.form.setVisible(not visible)
        self.connect_btn.setVisible(not visible)
        self.change.setVisible(visible)
        self.preferences.setVisible(visible)
        self.save_button.setVisible(visible)
        self.send.hide()
        if visible:
            waiting = cloud.pending(self.db, (self.checked or self.saved)[0])
            self.waiting.setText(f"Waiting to be saved    ·    {waiting}")
            self.waiting.setVisible(bool(waiting))
            self.send.setVisible(bool(self.has_results or waiting))
            self.send.setEnabled(bool(self.checked))
        self.adjustSize()

    def edit_project(self):
        self.show_preferences(False)
        self.edited()
        self.url.setFocus()
        self.url.selectAll()

    def edited(self):
        self.generation += 1
        self.checked = None
        self.connect_btn.setEnabled(True)
        self.setup.hide()
        self.retry.hide()
        self.state.setText("Connect your project")
        self.details.setText(
            "Paste the project link from your browser and your public key."
        )
        if self.sender() is self.url and self.key.text() == self.saved[1]:
            self.key.clear()

    def credentials(self):
        return cloud.project_url(self.url.text()), self.key.text().strip()

    def check_project(self):
        try:
            credentials = self.credentials()
            cloud.client("shared_chapters", credentials)
        except ValueError as ex:
            self.show_preferences(False)
            self.details.setText(str(ex))
            return
        self.generation += 1
        self.connect_btn.setEnabled(False)
        self.retry.hide()
        self.setup.hide()
        self.state.setText("Checking connection…")
        self.details.setText("Checking the project without sending any episodes.")
        submit(
            self.generation,
            "project",
            lambda: cloud.inspect_project(credentials),
            self.tested,
        )

    @C.Slot(int, str, object)
    def tested(self, generation, key, result):
        if generation != self.generation:
            return
        self.connect_btn.setEnabled(True)
        if isinstance(result, Exception):
            self.state.setText("Could not connect")
            self.retry.setVisible(self.form.isHidden())
            if isinstance(result, FileNotFoundError):
                self.state.setText("One-time setup needed")
                self.setup.show()
                self.details.setText(
                    "Copy the setup SQL and run it in your project's SQL Editor."
                )
            else:
                self.details.setText(str(result))
            self.adjustSize()
            return
        self.checked = self.credentials()
        if self.checked[0] != self.saved[0]:
            self.upload.setChecked(False)
            self.lookup.setChecked(False)
        self.state.setText("Connected")
        self.setup.show()
        count = result.get("shared_chapters")
        self.details.setText(
            f"shared_chapters    ·    {count:,} saved episodes"
            if count is not None
            else "shared_chapters is available."
        )
        self.show_preferences(True)

    def copy_sql(self):
        try:
            sql = (Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3])) / "database" / "supabase" / "supabase_setup.sql").read_text("utf8")
        except OSError:
            self.details.setText("Open supabase_setup.sql in the application folder.")
            return
        W.QApplication.clipboard().setText(sql)
        self.details.setText(
            "Copied. Run once in the Supabase SQL Editor to allow new episodes only."
        )

    def finish(self, sync):
        try:
            credentials = self.credentials()
            if credentials != self.checked and (sync or credentials != self.saved):
                return
            cloud.store_connection(
                *credentials, self.upload.isChecked(), self.lookup.isChecked()
            )
        except (OSError, ValueError) as ex:
            self.details.setText(str(ex))
            return
        self.sync_now = sync
        self.accept()
