from pathlib import Path
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W, QtMultimedia as M
from anichapters.ui.design import label, button, row, table, glyph
from anichapters.core.project import ROLES
from anichapters.utils.settings import PRESETS
from anichapters.core.timestamps import timestamp_to_ms, ms_to_mkv_timestamp


def timecode(ms):
    return ms_to_mkv_timestamp(ms)[:12]


def preview_icon(light):
    art = G.QPixmap(368, 188)
    art.setDevicePixelRatio(2)
    art.fill(C.Qt.transparent)
    p = G.QPainter(art)
    p.setRenderHint(G.QPainter.Antialiasing)
    p.setPen(C.Qt.NoPen)
    bg, panel, muted, ink = ("#ebeff6", "#ffffff", "#b8c6db", "#405477") if light else ("#0c111a", "#1a2434", "#40516b", "#aec3df")

    def rect(x, y, width, height, color, radius=2):
        p.setBrush(G.QColor(color))
        p.drawRoundedRect(x, y, width, height, radius, radius)

    rect(0, 0, 184, 94, bg, 6)
    rect(7, 7, 170, 18, panel)
    rect(13, 13, 6, 6, "#5687ee")
    rect(23, 14, 42, 4, ink)
    rect(146, 14, 24, 4, muted)
    rect(7, 31, 170, 39, panel)
    for i in range(3):
        y = 37 + i * 11
        rect(14, y, 70 - 9*i, 4, ink)
        rect(102, y, 26, 4, muted)
        rect(146, y, 23, 4, "#20ac86")
    rect(8, 79, 45, 4, muted)
    rect(131, 76, 46, 11, "#3766db")
    p.end()
    return G.QIcon(art)


class SettingsDialog(W.QDialog):
    def __init__(self, parent, config):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(706, 516)
        outer = W.QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.setSpacing(16)
        outer.addWidget(label("Settings", "title"))
        body = W.QHBoxLayout()
        outer.addLayout(body, 1)
        body.setSpacing(20)
        nav = W.QListWidget()
        nav.setObjectName("navigation")
        nav.setFixedWidth(150)
        nav.setAccessibleName("Settings categories")
        body.addWidget(nav)
        pages = W.QStackedWidget()
        body.addWidget(pages, 1)
        nav.currentRowChanged.connect(pages.setCurrentIndex)

        def page(name, description):
            nav.addItem(name)
            box = W.QWidget()
            pages.addWidget(box)
            layout = W.QVBoxLayout(box)
            layout.setContentsMargins(4, 6, 4, 0)
            layout.setSpacing(12)
            layout.addWidget(label(name, "heading"))
            note = label(description, "small")
            note.setWordWrap(True)
            layout.addWidget(note)
            return layout

        def check(layout, key, text, default=False):
            control = W.QCheckBox(text)
            control.setChecked(config.get(key, default))
            layout.addWidget(control)
            return control

        looks = page("Appearance", "Preview your workspace. Save to keep these changes.")
        self.mode = W.QButtonGroup(self)
        choices = W.QHBoxLayout()
        choices.setSpacing(14)
        looks.addLayout(choices)
        for light, name in enumerate(("Dark", "Light")):
            tile = W.QToolButton()
            tile.setObjectName("appearance")
            tile.setCursor(C.Qt.PointingHandCursor)
            tile.setToolButtonStyle(C.Qt.ToolButtonTextUnderIcon)
            tile.setText(name)
            tile.setCheckable(True)
            tile.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Fixed)
            tile.setIconSize(C.QSize(184, 94))
            tile.setIcon(preview_icon(light))
            self.mode.addButton(tile, light)
            tile.setChecked(bool(light) == config.get("light", False))
            choices.addWidget(tile)
        self.light = self.mode.button(1)
        self.mode.idClicked.connect(self.preview_theme)
        self.compact = check(looks, "compact", "Compact episode rows")
        self.compact.toggled.connect(lambda value: parent.grid.verticalHeader().setDefaultSectionSize(34 if value else 46))
        looks.addStretch()
        library = page("Library", "Imports and online services")
        self.recursive = check(library, "recursive", "Include subfolders when adding a folder")
        self.resume_last = check(library, "resume_last", "Restore the last session on startup")
        self.auto_title = check(library, "auto_title", "Identify anime on import with AnimeThemes", True)
        note = label("Only the cleaned title is searched. Turn off automatic identification for offline imports.", "small")
        note.setWordWrap(True)
        library.addWidget(note)
        self.presence = check(library, "presence", "Share a temporary ID for live usage counts", True)
        note = label("A random session ID is sent every minute. Videos and paths are excluded.", "small")
        note.setWordWrap(True)
        library.addWidget(note)
        library.addStretch()
        layout = page("Chapters", "Select a naming preset or choose Custom to edit chapter names.")

        self.preset = W.QComboBox()
        self.preset.addItems(PRESETS.keys())
        self.preset.setCurrentText(config["preset"])
        row(layout, label("Chapter names"), None, self.preset)
        form = W.QFormLayout()
        form.setVerticalSpacing(7)
        layout.addLayout(form)
        self.fields = {}
        for key in ROLES[:-1]:
            self.fields[key] = W.QLineEdit()
            form.addRow(key.replace("_", " ").title(), self.fields[key])

        def fill(preset):
            names = config["custom_names"] if preset == "Custom" else PRESETS[preset]
            for k, w in self.fields.items():
                w.setText(names.get(k, ""))
                w.setEnabled(preset == "Custom")

        self.preset.currentTextChanged.connect(fill)
        fill(self.preset.currentText())
        layout.addStretch()
        layout = page("Analysis", "Choose the release edition, CPU workload and playback duration around each chapter boundary.")
        self.release = W.QComboBox()
        self.release.addItems(["Unknown", "Blu-ray", "WEB", "TV", "DVD"])
        self.release.setCurrentText(config.get("release", "Unknown"))
        options = W.QFormLayout()
        layout.addLayout(options)
        options.setVerticalSpacing(7)
        options.addRow("Release edition", self.release)
        self.workers = W.QComboBox()
        for n in range(1, 5):
            self.workers.addItem(str(n), n)
        self.workers.setCurrentIndex(
            max(0, self.workers.findData(config.get("workers", 2)))
        )
        self.workers.setToolTip("Maximum parallel audio tasks. Use 1 for slower disks.")

        self.preview = W.QComboBox()
        for n in range(1, 16):
            self.preview.addItem(f"{n} s", n)
        self.preview.setCurrentIndex(
            max(0, self.preview.findData(config.get("preview", 5)))
        )
        self.preview.setMinimumWidth(80)
        self.workers.setMinimumWidth(65)
        row(
            layout,
            label("Parallel tasks"),
            self.workers,
            None,
            label("Preview each side"),
            self.preview,
        )
        layout.addStretch()
        from anichapters.automation.automation import controls
        controls(self, page, check, config)
        nav.setCurrentRow(0)
        row(outer, None, button("Cancel", self.reject), button("Save", self.accept, "primary"))

    def accept(self):
        if self.watch.isChecked() and (not self.folders or not all(Path(f).is_dir() for f in self.folders)):
            W.QMessageBox.warning(self, "Folder Watch", "Add a library folder and remove any unavailable folders first.")
            return
        if (self.watch.isChecked() and self.action.currentIndex() == 3 and self.watch_output.currentIndex()
                and not all((self.parent().config.get("watch"), self.parent().config.get("watch_action") == 3,
                             self.parent().config.get("watch_replace"), self.parent().config.get("watch_paths") == self.folders))):
            if W.QMessageBox.question(self, "Replace original videos automatically?",
                    "Trusted matches will update original MKV, MP4, MOV and M4V files in the watched folders without asking again. "
                    "MP4, MOV and M4V may lose format-specific metadata. XML backups contain chapters only. Continue?",
                    W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) != W.QMessageBox.Yes:
                return
        super().accept()

    def preview_theme(self, index):
        from anichapters.ui.design import apply_theme
        if self.parent():
            apply_theme(self.parent(), bool(index))
            self.parent().render()
            self.parent().grid.verticalHeader().setDefaultSectionSize(34 if self.compact.isChecked() else 46)

    def done(self, result):
        if self.parent():
            self.preview_theme(self.parent().config.get("light", False))
            self.parent().render()
        super().done(result)


class Timeline(W.QWidget):
    seek = C.Signal(int)
    moved = C.Signal(int, int)

    def __init__(self, duration):
        super().__init__()
        self.duration = duration
        self.points = []
        self.position = 0
        self.drag = None
        self.readonly = False
        self.setMinimumHeight(70)
        self.setMouseTracking(True)
        self.setLayoutDirection(C.Qt.LeftToRight)

    def x(self, t):
        return 8 + round(t * (self.width() - 16) / self.duration)

    def at(self, x):
        return max(
            0,
            min(
                self.duration - 1, round((x - 8) * self.duration / (self.width() - 16))
            ),
        )

    def handle(self, x):
        return next(
            (i for i, p in enumerate(self.points) if i and abs(self.x(p[0]) - x) < 7),
            None,
        )

    def mousePressEvent(self, event):
        x = event.position().x()
        if self.readonly:
            self.seek.emit(self.at(x))
            return
        self.drag = self.handle(x)
        if self.drag is None:
            self.seek.emit(self.at(x))

    def mouseMoveEvent(self, event):
        x = event.position().x()
        if self.readonly:
            t = self.at(x)
            for start, name, _ in reversed(self.points):
                if start <= t:
                    self.setToolTip(f"{name}   ·   {timecode(start)}\nClick to review")
                    break
            return
        self.setCursor(
            C.Qt.SizeHorCursor
            if self.handle(x) is not None
            else C.Qt.PointingHandCursor
        )
        if self.drag is not None:
            self.moved.emit(self.drag, self.at(x))
        elif event.buttons() & C.Qt.LeftButton:
            self.seek.emit(self.at(x))

    def mouseReleaseEvent(self, event):
        if self.drag is not None:
            self.seek.emit(self.points[self.drag][0])
        self.drag = None

    def paintEvent(self, event):
        q = G.QPainter(self)
        q.setRenderHint(G.QPainter.Antialiasing)
        colors = {
            "opening": "#365fb9",
            "ending": "#137f78",
            "episode": "#374b70",
            "after_credits": "#985b38",
        }
        for i, (t, name, kind) in enumerate(self.points):
            x = self.x(t)
            stop = self.points[i + 1][0] if i + 1 < len(self.points) else self.duration
            width = max(2, self.x(stop) - x - 2)
            q.setPen(C.Qt.NoPen)
            q.setBrush(G.QColor(colors.get(kind, "#565a75")))
            q.drawRoundedRect(x, 13, width, 34, 5, 5)
            q.setPen(G.QColor("#ffffff"))
            if width > 32:
                q.drawText(
                    C.QRect(x + 3, 13, width - 6, 34),
                    C.Qt.AlignCenter,
                    (
                        {"opening": "OP", "ending": "ED"}[kind]
                        if kind in ("opening", "ending")
                        and q.fontMetrics().horizontalAdvance(name) > width - 6
                        else q.fontMetrics().elidedText(
                            name, C.Qt.ElideRight, width - 6
                        )
                    ),
                )
            if i:
                q.drawLine(x, 10, x, 49)
        q.setPen(G.QPen(G.QColor("#f6bb60"), 2))
        x = self.x(self.position)
        if not self.readonly:
            q.drawLine(x, 5, x, 53)
        q.setPen(self.palette().windowText().color())
        q.drawText(8, 67, "00:00")
        q.drawText(self.width() - 73, 67, timecode(self.duration)[:8])
        q.end()


class ReviewDialog(W.QDialog):
    def __init__(self, parent, e, names):
        super().__init__(parent)
        self.e, self.names = e, names
        self.setWindowTitle(Path(e.path).name)
        area = self.screen().availableGeometry()
        self.resize(min(1110, area.width() - 30), min(675, area.height() - 60))
        self.setMinimumSize(780, 535)
        self.span = getattr(parent, "config", {}).get("preview", 5) * 1000
        self.requested_position = None
        self.next = False
        self.merge_requested = False
        self.stop_at = None
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(21, 19, 21, 19)
        layout.setSpacing(12)
        row(
            layout,
            label("Chapter review", "title"),
            None,
            label(e.track.label[:45], "accent"),
        )
        info = label(Path(e.path).name, "small")
        info.setToolTip(e.path)
        info.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        layout.addWidget(info)
        info = label(Path(e.path).name, "small")
        info.setToolTip(e.path)
        info.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        layout.addWidget(info)
        body = W.QHBoxLayout()
        layout.addLayout(body, 1)
        self.screen = label("Loading video…")
        self.screen.setStyleSheet("background:#06070b;color:#f0f0ff;border-radius:9px")
        self.screen.setAlignment(C.Qt.AlignCenter)
        self.screen.setMinimumSize(240, 138)
        self.screen.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Ignored)
        body.addWidget(self.screen, 6)
        self.grid = table(["Start", "Chapter", "Role"])
        self.grid.setLayoutDirection(C.Qt.LeftToRight)
        self.grid.setMinimumWidth(441)
        self.grid.setColumnWidth(0, 130)
        self.grid.setColumnWidth(2, 152)
        self.grid.horizontalHeader().setSectionResizeMode(1, W.QHeaderView.Stretch)
        self.grid.setSelectionMode(W.QAbstractItemView.SingleSelection)
        body.addWidget(self.grid, 5)
        self.timeline = Timeline(e.duration)
        self.timeline.seek.connect(self.seek)
        self.timeline.moved.connect(self.move_point)
        self.clock = label("00:00:00.000", "accent")
        self.playbtn = button("Play", self.toggle)
        row(
            layout,
            self.playbtn,
            self.clock,
            button("Preview start", lambda: self.preview(False)),
            button("Preview end", lambda: self.preview(True)),
            None,
            button("+ Chapter", self.add),
            button("Remove", self.remove),
        )
        layout.addWidget(self.timeline)
        buttons = [
            button(f"{d / 1000:+g} s", lambda _, v=d: self.nudge(v))
            for d in (-1000, -100, 100, 1000)
        ]
        row(
            layout,
            label(
                "Drag a boundary or adjust the selected start",
                "small",
            ),
            None,
            *buttons,
        )
        self.hint = label("", "warning")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.continue_btn = button("Confirm && next", lambda: self.confirm(True))
        self.merge_btn = button(
            "Confirm && merge",
            lambda: self.confirm(False, merge=True),
            "primary",
            "merge",
        )
        self.merge_btn.setIcon(G.QIcon(glyph("merge", "#ffffff")))
        self.merge_btn.setToolTip(
            "Save this episode as a new MKV in "
            + str(getattr(parent, "destination", "the output folder"))
        )
        self.merge_btn.hide()
        row(
            layout,
            button("Cancel", self.reject),
            None,
            button("Confirm", lambda: self.confirm(False)),
            self.continue_btn,
            self.merge_btn,
        )
        self.player = M.QMediaPlayer(self)
        self.sink = M.QVideoSink(self)
        self.player.setVideoSink(self.sink)
        self.audio = M.QAudioOutput(self)
        self.audio.setVolume(0.55)
        self.player.setAudioOutput(self.audio)
        self.sink.videoFrameChanged.connect(self.frame)
        self.player.positionChanged.connect(self.position)
        self.player.playbackStateChanged.connect(
            lambda state: self.playbtn.setText(
                "Pause" if self.player.isPlaying() else "Play"
            )
        )
        self.player.errorOccurred.connect(
            lambda *_: self.screen.setText(self.player.errorString())
        )
        self.initialized = False
        self.player.mediaStatusChanged.connect(self.loaded)
        self.grid.itemChanged.connect(self.changed)
        self.grid.cellClicked.connect(self.select)
        self.populate(e.rows or [(0, names["episode"], "episode")])
        self.player.setSource(C.QUrl.fromLocalFile(e.path))
        self.finished.connect(self.unload)

    def frame(self, video):
        if video.isValid():
            self.screen.setPixmap(
                G.QPixmap.fromImage(video.toImage()).scaled(
                    self.screen.size(), C.Qt.KeepAspectRatio, C.Qt.SmoothTransformation
                )
            )

    def loaded(self, status):
        if status == M.QMediaPlayer.LoadedMedia and not self.initialized:
            self.initialized = True
            index = self.e.tracks.index(self.e.track)
            self.player.setActiveAudioTrack(index)
            self.player.setActiveSubtitleTrack(-1)
            pos = self.e.op.start if self.e.op else self.e.ed.start if self.e.ed else 0
            if self.requested_position is not None:
                pos = max(
                    t
                    for t, _, _ in self.timeline.points
                    if t <= self.requested_position
                )
            self.player.setPosition(pos)
            for i, (t, _, _) in enumerate(self.timeline.points):
                if t == pos:
                    self.grid.selectRow(i)
            for i, (t, _, _) in enumerate(self.timeline.points):
                if t == pos:
                    self.grid.selectRow(i)
            self.player.pause()

    def unload(self):
        self.player.stop()
        self.player.setSource(C.QUrl())

    def populate(self, rows, idx=0):
        self.grid.blockSignals(True)
        self.grid.setRowCount(0)
        for i, (t, name, key) in enumerate(rows):
            self.grid.insertRow(i)
            self.grid.setItem(i, 0, W.QTableWidgetItem(timecode(t)))
            self.grid.setItem(i, 1, W.QTableWidgetItem(name))
            box = W.QComboBox()
            for role in ROLES:
                box.addItem(role.replace("_", " ").title(), role)
            box.setCurrentIndex(ROLES.index(key))
            box.currentIndexChanged.connect(lambda _, b=box, r=i: self.role(r, b))
            self.grid.setCellWidget(i, 2, box)
        self.grid.selectRow(idx)
        self.grid.blockSignals(False)
        self.changed()

    def role(self, r, b):
        if b.currentData() in self.names:
            self.grid.item(r, 1).setText(self.names[b.currentData()])
        self.changed()

    def rows(self):
        return [
            (
                timestamp_to_ms(self.grid.item(i, 0).text()),
                self.grid.item(i, 1).text().strip(),
                self.grid.cellWidget(i, 2).currentData(),
            )
            for i in range(self.grid.rowCount())
        ]

    def changed(self):
        points = self.rows()
        if any(
            t is None or t >= self.e.duration or (i and t <= points[i - 1][0])
            for i, (t, _, _) in enumerate(points)
        ):
            self.hint.setText("Check time order and range.")
            return
        self.hint.setText("Confirming marks any missing OP or ED as absent.")
        self.timeline.points = points
        self.timeline.update()

    def select(self, i, col):
        t = self.rows()[i][0]
        if t is not None:
            self.seek(t)

    def position(self, ms):
        self.clock.setText(timecode(ms))
        self.timeline.position = ms
        self.timeline.update()
        if self.stop_at is not None and ms >= self.stop_at:
            self.stop_at = None
            self.player.pause()

    def seek(self, ms):
        self.stop_at = None
        self.player.setPosition(ms)

    def toggle(self):
        self.stop_at = None
        if self.player.isPlaying():
            self.player.pause()
        else:
            self.player.play()

    def preview(self, end):
        i = self.grid.currentRow() + int(end)
        t = self.rows()[i][0] if i < len(self.rows()) else self.e.duration
        if t is None:
            return
        self.player.pause()
        self.seek(max(0, t - self.span))
        self.stop_at = min(self.e.duration, t + self.span)
        self.player.play()

    def move_point(self, i, t):
        points = self.timeline.points
        if not 0 < i < len(points):
            return
        lo = points[i - 1][0] + 1
        hi = (points[i + 1][0] if i + 1 < len(points) else self.e.duration) - 1
        self.grid.item(i, 0).setText(timecode(max(lo, min(hi, t))))
        self.grid.selectRow(i)

    def nudge(self, delta):
        i = self.grid.currentRow()
        if 0 < i < len(self.timeline.points):
            self.move_point(i, self.timeline.points[i][0] + delta)
            self.select(i, 0)

    def add(self):
        points = self.rows()
        t = self.player.position()
        if any(v[0] is None for v in points):
            return
        while t in [v[0] for v in points]:
            t += 100
        if t >= self.e.duration:
            return
        item = (t, "Chapter", "custom")
        points.append(item)
        points.sort()
        self.populate(points, points.index(item))

    def remove(self):
        points = self.rows()
        if len(points) > 1 and all(p[0] is not None for p in points):
            points.pop(self.grid.currentRow())
            points[0] = (0, *points[0][1:])
            self.populate(points)

    def confirm(self, next_item, merge=False):
        try:
            self.e.confirm(self.rows())
        except ValueError as exc:
            self.hint.setText(str(exc))
            return
        self.next = next_item
        self.merge_requested = merge
        self.accept()
