import copy
import sys
from pathlib import Path
from PySide6 import QtWidgets as W, QtCore as C
from anichapters.ui.design import label, row, button, logo
from anichapters.ui.library_tabs import title, videos
from anichapters.automation.watcher import ACTIONS, roots, LibraryWatch, trusted_name, trusted_result
from anichapters.core.analyzer import analyze, output
from anichapters.api.api_animethemes import get_anime_themes, range_summary
from anichapters.api.identify import identify
from anichapters.media.delivery import receipt
from anichapters.media.containers import can_replace
from anichapters.core.project import stamp
from anichapters.utils.settings import get_chapter_names


def controls(dialog, page, check, config):
    box = page("Automation", "Select your anime libraries. Every anime and season subfolder is watched automatically, including folders added later.")
    dialog.watch = check(box, "watch", "Watch for new episodes")
    dialog.folders = [str(p) for p in roots(config)]
    summary = label("", "small")
    summary.setMinimumWidth(0)
    summary.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)

    def refresh():
        paths = dialog.folders
        summary.setText("No folders selected" if not paths else
                        summary.fontMetrics().elidedText(paths[0], C.Qt.ElideMiddle, 235) if len(paths) == 1 else
                        f"{len(paths)} libraries and all subfolders")
        summary.setToolTip("\\n".join(paths))

    def manage():
        editor = W.QDialog(dialog)
        editor.setWindowTitle("Anime libraries")
        editor.resize(540, 325)
        layout = W.QVBoxLayout(editor)
        layout.addWidget(label("Add a parent folder to include all anime and seasons inside it.", "small"))
        items = W.QListWidget()
        items.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAsNeeded)
        layout.addWidget(items)
        items.addItems(dialog.folders)

        def selected():
            return [items.item(i).text() for i in range(items.count())]

        def add():
            path = W.QFileDialog.getExistingDirectory(editor, "Add library", videos())
            if path:
                paths = roots({"watch_paths": selected() + [path]})
                items.clear()
                items.addItems([str(p) for p in paths])

        def remove():
            if items.currentRow() >= 0:
                items.takeItem(items.currentRow())

        row(layout, button("Add folder", add), button("Remove", remove), None,
            button("Cancel", editor.reject), button("Done", editor.accept, "primary"))
        if editor.exec():
            changed = dialog.folders != selected()
            dialog.folders = selected()
            if changed:
                dialog.watch.setChecked(bool(dialog.folders))
            refresh()
        editor.deleteLater()

    refresh()
    row(box, summary, button("Manage folders", manage)).setStretch(0, 1)
    dialog.action = W.QComboBox()
    dialog.action.addItems(ACTIONS)
    dialog.action.setCurrentIndex(config.get("watch_action", 0))
    row(box, label("New episodes"), None, dialog.action)
    output_label = label("After detection")
    dialog.watch_output = W.QComboBox()
    dialog.watch_output.addItems(["Save a copy beside the video", "Replace original"])
    dialog.watch_output.setCurrentIndex(int(config.get("watch_replace", False)))
    row(box, output_label, None, dialog.watch_output)
    note = label("", "small")
    note.setWordWrap(True)
    def describe(index):
        output_label.setVisible(index == 3)
        dialog.watch_output.setVisible(index == 3)
        if index == 3 and dialog.watch_output.currentIndex() and dialog.auto_title.isChecked():
            note.setText("Trusted matches update MKV, MP4, MOV and M4V originals. XML backs up chapters only. Other files stay for review.")
            return
        if index == 3 and not dialog.auto_title.isChecked():
            note.setText("Automatic copies require AnimeThemes. Enable Identify anime on import under Library. Until then, new episodes stay for review.")
            return
        note.setText([
            "One notification per batch after files stay unchanged for 30 seconds. No videos are imported.",
            "Notify and add new episodes to their lists. Analysis stays manual.",
            "Import and analyze. One notification at the start and one summary. No files are merged.",
            "Import, analyze and save trusted matches as new MKVs beside each original. Two notifications per batch."
        ][index])
    dialog.watch_output.currentIndexChanged.connect(lambda: describe(dialog.action.currentIndex()))
    dialog.action.currentIndexChanged.connect(describe)
    dialog.auto_title.toggled.connect(lambda: describe(dialog.action.currentIndex()))
    describe(dialog.action.currentIndex())
    box.addWidget(note)
    dialog.background = check(box, "background", "Keep running in the tray when I close the window")
    dialog.startup = check(box, "startup", "Start at login" if sys.platform.startswith("linux") else "Start with Windows")
    dialog.startup.setEnabled(sys.platform.startswith("linux") or (sys.platform == "win32" and getattr(sys, "frozen", False)))
    box.addStretch()


class Automation:
    def init_automation(self):
        self.watcher = None
        self.waiting = []
        self.batch_running = False
        self.exiting = False
        self.tray = W.QSystemTrayIcon(logo(), self)
        self.tray.setToolTip("AniChapters")
        menu = W.QMenu(self)
        menu.addAction("Open AniChapters", self.reopen)
        menu.addAction("Exit", self.exit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.reopen() if r in (W.QSystemTrayIcon.Trigger, W.QSystemTrayIcon.DoubleClick) else None)
        self.tray.messageClicked.connect(self.reopen)
        self.poll = C.QTimer(self)
        self.poll.timeout.connect(self.scan)
        self.configure()
        W.QApplication.instance().aboutToQuit.connect(self.stop_watch)

    def reopen(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def exit_app(self):
        self.exiting = True
        self.close()

    def stop_watch(self):
        self.poll.stop()
        if self.watcher:
            self.watcher.stop()
            self.watcher = None

    def configure(self):
        cfg = self.config
        self.tray.setVisible(bool(cfg.get("watch") or cfg.get("background") or cfg.get("startup")))
        folders = roots(cfg)
        if self.watcher and (not cfg.get("watch") or self.watcher.folders != folders or len(self.watcher.monitors) != len(folders)):
            self.stop_watch()
        if cfg.get("watch") and not self.watcher:
            self.watcher = LibraryWatch(folders)
            errors = self.watcher.start()
            if errors:
                self.notify("Unavailable watch folders • " + " / ".join(errors))
            if self.watcher.monitors:
                self.poll.start(3000)

    def notify(self, text):
        self.log(text)
        if hasattr(self, 'tray') and self.tray.isVisible():
            self.tray.showMessage("AniChapters", text)

    def scan(self):
        if self.worker or self.batch_running or W.QApplication.activeModalWidget() or not self.watcher:
            return
        known = {e.path for g in self.groups() for e in g["episodes"]}
        paths = [p for p in self.watcher.ready() if p not in known]
        if not paths:
            return
        action = self.config["watch_action"]
        found = Path(paths[0]).name if len(paths) == 1 else f"{len(paths)} new episodes"
        stage = ["New episode" if len(paths) == 1 else "Folder Watch", "Importing", "Starting analysis", "Starting automatic analysis"][action]
        self.notify(f"{stage} • {found}")
        if action:
            self.add(paths, watched=action)

    def batch_dialog(self):
        if self.worker:
            return
        d = W.QDialog(self)
        d.setWindowTitle("Batch queue")
        d.resize(490, 380)
        box = W.QVBoxLayout(d)
        box.addWidget(label("Analyze in order", "heading"))
        box.addWidget(label("Drag to reorder. Uncheck lists to skip them. No files are merged.", "small"))
        lists = W.QListWidget()
        lists.setDragDropMode(W.QAbstractItemView.InternalMove)
        for i, g in enumerate(self.groups()):
            item = W.QListWidgetItem(title(g) + f"   ·   {len(g['episodes'])}", lists)
            item.setData(C.Qt.UserRole, i)
            item.setFlags(item.flags() & ~C.Qt.ItemIsDropEnabled)
            item.setCheckState(C.Qt.Checked)
        box.addWidget(lists)
        row(box, None, button("Cancel", d.reject), button("Start queue", d.accept, "primary"))
        if d.exec():
            self.queue_lists([lists.item(i).data(C.Qt.UserRole) for i in range(lists.count()) if lists.item(i).checkState() == C.Qt.Checked])
        d.deleteLater()

    def queue_lists(self, indices, paths=(), action=0):
        if self.worker or not indices:
            return
        self.waiting = list(indices)
        self.queue_size = len(indices)
        self.batch_running = True
        self.queue_action = action
        self.queue_saved = 0
        self.queue_review = 0
        self.queue_paths = set(paths)
        self.run_next()

    def run_next(self):
        if not self.waiting:
            self.batch_running = False
            if self.queue_action == 1:
                return
            if self.queue_action:
                total = len(self.queue_paths)
                kind = "originals updated" if self.config.get("watch_replace") else "MKV copies saved"
                saved = f" • {self.queue_saved} {kind}" if self.queue_action == 3 else ""
                self.notify(f"Finished • {total} processed{saved} • {self.queue_review} for review")
            else:
                self.notify("Queue finished • Check the log and review flagged episodes.")
                self.prepare_cards()
            return
        index = self.waiting.pop(0)
        g = self.groups()[index]
        source = copy.deepcopy(g["episodes"])
        series = dict(g["series"])
        themes = copy.deepcopy(g["themes"])
        cfg = self.config.copy()
        watched = self.queue_paths.intersection(e.path for e in source)
        prefix = f"{self.queue_size-len(self.waiting)}/{self.queue_size}  {title(g)}"
        self.log(prefix)

        copies = {}
        manual = None

        def job(worker):
            nonlocal series, themes
            def progress(p, msg):
                worker.progress.emit(p, prefix + "   ·   " + msg)
            try:
                progress(0, "Checking title")
                incoming = [e for e in source if e.path in watched]
                if watched and any(e.error for e in incoming):
                    return None, {}, "Could not read new video."
                consistent = all(any(Path(e.path).is_relative_to(root) and trusted_name(e.path, root)
                                     for root in roots(cfg)) for e in incoming)
                exact = False
                if manual:
                    if series and manual["slug"] != series.get("slug"):
                        return None, {}, "Different title in this list. Review the file and folder names."
                    series = dict(manual)
                    exact = consistent
                elif cfg.get("auto_title", True) and (watched or (not series and not g["visited"])):
                    try:
                        query, hits, sure = identify([e.path for e in incoming or source])
                    except Exception:
                        if watched and (series or not consistent):
                            return None, {}, "AnimeThemes unavailable. Check the title manually."
                    else:
                        if sure and (not series or hits[0]["slug"] == series.get("slug")):
                            if not series and not any(e.rows for e in source):
                                series = dict(hits[0])
                            exact = bool(series) and consistent
                        elif watched:
                            return None, {}, (query, hits)
                if watched and not consistent and not series:
                    return None, {}, "Check the filename and folder before analyzing."
                if watched and series and not exact:
                    return source, {}, "Review the filename or folder before analyzing."
                if series and not themes:
                    try:
                        themes = get_anime_themes(series["slug"], reuse_recent=True)
                    except Exception:
                        themes = []
                    if themes:
                        series["ranges"] = range_summary(themes)
                if self.queue_action == 1:
                    return source, {}, "Imported • " + series.get("name", "Unmatched")
                worker.check()
                results = analyze(incoming if watched else source, get_chapter_names(cfg), slug=series.get("slug", ""), themes=themes,
                                  titles=(series.get("name"), series.get("english")), release=cfg["release"],
                                  workers=cfg["workers"], db=self.db, check=worker.check, progress=progress,
                                  community=cfg.get("cloud", False) and not watched)
                if watched:
                    for e in results:
                        if e.path in watched and not e.verified and not trusted_result(e):
                            e.origin = "Watch review"
                if self.queue_action == 3 and exact:
                    for e in results:
                        worker.check()
                        if e.path in watched and trusted_result(e) and e.series == series["slug"]:
                            try:
                                if cfg.get("watch_replace"):
                                    if not can_replace(e.path):
                                        e.origin = "Watch review"
                                        continue
                                    backup = output(e, None, "inplace", check=worker.check, approved=True)
                                    e.file_stamp = stamp(e.path)
                                    copies[e.path] = {**receipt(e, e.path), "backup": str(backup)}
                                else:
                                    target = output(e, Path(e.path).parent, "copy", check=worker.check)
                                    copies[e.path] = receipt(e, target)
                            except InterruptedError:
                                raise
                            except (ValueError, RuntimeError, OSError) as ex:
                                e.error = f"Could not save copy: {ex}"
                return results, copies, f"{sum(bool(e.reasons) for e in results)} for review • {len(copies)} saved"
            except InterruptedError:
                raise
            except Exception as ex:
                return None, {}, str(ex)

        def done(report):
            nonlocal manual
            results, copies, message = report
            if isinstance(message, tuple):
                manual = self.ask_title(*message)
                if manual:
                    self.launch(job, done)
                    return
                message = "No title selected. Kept for review."
            if watched:
                self.queue_saved += len(copies)
                self.queue_review += (len(watched) - len(copies) if self.queue_action == 3 or results is None
                                      else sum(bool(e.reasons) for e in results if e.path in watched))
            if results:
                by_path = {e.path: e for e in results}
                for i, episode in enumerate(g["episodes"]):
                    if episode.path in by_path and (not watched or episode.path in watched):
                        g["episodes"][i] = by_path[episode.path]
                g["edited" if cfg.get("watch_replace") else "saved_copies"].update(copies)
                g.update(series=series, themes=themes, visited=True)
                if index == self.active:
                    self.series, self.themes, self.visited = series, themes, True
                else:
                    self.shelves[index] = g
                self.persist()
                self.render()
            self.log(prefix + "   ·   " + message)
            self.run_next()

        self.launch(job, done)
