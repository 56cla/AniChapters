import copy
from pathlib import Path
import re
import sys
import threading
import time
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from anichapters.ui.design import logo, apply_theme
from anichapters.ui.workspace import build, refresh, selection
from anichapters.ui.picker import AnimePickerDialog, submit, load_cover
from anichapters.api.api_animethemes import suggest_title, get_anime_themes, range_summary, excluded
from anichapters.ui.dialogs import SettingsDialog, ReviewDialog, timecode
from anichapters.database import cloud
from anichapters.ui.database_dialog import DatabaseDialog
from anichapters.core.analyzer import analyze, inspect_episode
from anichapters.media.delivery import write_batch
from anichapters.core.project import HOME, VERSION, Episode, new_episode, read, save, stamp
from anichapters.database.library import Library, publish
from anichapters.media.media import restore, choose as choose_track
from anichapters.utils.settings import load_settings, save_settings, get_chapter_names

SESSION = HOME / "last-season.json"
from anichapters.media.containers import INPUTS as EXTENSIONS, can_replace


class Worker(C.QThread):
    progress = C.Signal(int, str)
    item = C.Signal(object)
    saved = C.Signal(str, object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.paused = threading.Event()
        self.value = None
        self.problem = ""

    def check(self):
        while self.paused.is_set() and not self.isInterruptionRequested():
            time.sleep(0.1)
        if self.isInterruptionRequested():
            raise InterruptedError()

    def run(self):
        try:
            self.value = self.fn(self)
        except InterruptedError:
            self.problem = "Cancelled"
        except Exception as ex:
            self.problem = str(ex) or type(ex).__name__


def paths(items):
    found = []
    for item in items:
        p = Path(item)
        folder = p.is_dir()
        videos = [
            f
            for f in (p.iterdir() if folder else [p])
            if f.suffix.lower() in EXTENSIONS and f.is_file()
        ]
        stems = {f.stem.casefold() for f in videos}
        for f in videos:
            match = re.fullmatch(r"(.+) chapters(?: \(\d+\))?\.mkv", f.name, re.I)
            if folder and match and match[1].casefold() in stems:
                continue
            found.append(str(f.resolve()))
    return sorted(
        set(found),
        key=lambda p: [
            int(k) if k.isdigit() else k.lower() for k in re.split(r"(\d+)", p)
        ],
    )


from anichapters.ui.library_tabs import Lists, videos


from anichapters.automation.automation import Automation


class Application(W.QMainWindow, Lists, Automation):
    def __init__(self):
        super().__init__()
        self.config = load_settings()
        self.db = Library()
        self.config["cloud"] = cloud.options().get(
            "lookup", self.config.get("cloud", False)
        )
        self.shelves = [None]
        self.active = 0
        self.visited = False
        self.importing = False
        self.episodes = []
        self.target_dir = None
        self.saved_copies = {}
        self.edited = {}
        self.series = {}
        self.worker = None
        self.notice = ""
        self.stage = {}
        self.setWindowTitle("AniChapters   •   v" + VERSION)
        self.setAcceptDrops(True)
        self.themes = None
        self.setMinimumSize(784, 550)
        area = self.screen().availableGeometry()
        self.resize(min(1050, area.width() - 40), min(725, area.height() - 65))
        self.card_attempts = set()
        self.poster_id = 0
        self.cover_key = None
        self.batch_running = False
        self.exiting = False
        self.ui()

    def ui(self):
        build(self)
        for keys, fn in [
            ("Ctrl+O", self.files),
            ("Ctrl+Shift+O", self.folder),
            ("Ctrl+F", self.search),
            ("Ctrl+Return", self.start_analysis),
            ("Ctrl+E", self.export.click),
            ("Ctrl+M", self.merge_ready),
            ("Ctrl+R", self.review_btn.click),
            ("Ctrl+,", self.settings),
        ]:
            command = G.QShortcut(G.QKeySequence(keys), self)
            command.activated.connect(lambda f=fn: f() if not self.worker else None)

    def render(self):
        refresh(self, SESSION)

    def selection(self):
        selection(self)

    def track_changed(self, e, index):
        if self.worker or index == e.selected:
            return
        if e.verified and not self.ask(
            "Clear the reviewed timings for this file and switch tracks?"
        ):
            return
        e.selected = index
        e.rows = []
        e.op = e.ed = None
        e.verified = False
        e.signature = e.origin = ""
        e.absent = []
        e.omitted = []
        self.persist()
        self.render()

    def choose_audio(self, e):
        items = ["Automatic  ·  " + choose_track(e.tracks).language.upper()] + [
            t.label for t in e.tracks
        ]
        values = [None] + [t.index for t in e.tracks]
        value, ok = W.QInputDialog.getItem(
            self,
            "Audio track",
            "Analyze and preview with",
            items,
            values.index(e.selected),
            False,
        )
        if ok:
            self.track_changed(e, values[items.index(value)])

    def ask_title(self, query, hits):
        picker = AnimePickerDialog(self, query, hits, standalone=True)
        try:
            return picker.chosen if picker.exec() else None
        finally:
            picker.deleteLater()

    def auto_identify(self):
        from anichapters.api.identify import identify, season

        inputs = [e.path for e in self.episodes if not e.error]
        if (
            not inputs
            or self.series
            or any(e.rows for e in self.episodes)
            or not self.config.get("auto_title", True)
        ):
            return

        def lookup(worker):
            worker.progress.emit(8, "Identifying anime…")
            try:
                return identify(inputs)
            except Exception:
                return None

        def choose(result):
            if not result:
                self.log(
                    "No clear match. Use AnimeThemes to search manually or analyze offline."
                )
                return
            query, hits, sure = result
            if not hits:
                chosen = self.ask_title(query, [])
                if chosen:
                    self.load_match(chosen)
                return
            if sure:
                self.load_match(hits[0])
                return
            seasons = [
                season(h["name"]) or season(h.get("english", "")) or 1 for h in hits
            ]
            if len(set(seasons)) > 1 and len(set(seasons)) == len(hits):
                options = [
                    f"Season {n}   ·   {h.get('year') or 'Unknown year'}"
                    for n, h in zip(seasons, hits)
                ]
                choice, ok = W.QInputDialog.getItem(
                    self, "Choose season", query, options, 0, False
                )
                if ok:
                    self.load_match(hits[options.index(choice)])
                return
            chosen = self.ask_title(query, hits[:2])
            if chosen:
                self.load_match(chosen)

        self.launch(lookup, choose)

    def search(self):
        if not self.episodes:
            self.log("Add episodes before searching.")
            return
        query = suggest_title(self.episodes[0].path)
        picker = AnimePickerDialog(self, query)
        accepted = picker.exec()
        chosen = picker.chosen
        picker.deleteLater()
        if not accepted or not chosen:
            return
        self.load_match(chosen)

    def load_match(self, chosen):
        self.log("Fetching themes for " + chosen["name"] + "…")

        def finish(themes):
            if not self.set_series(chosen, themes):
                return
            if not themes:
                self.log("Title identified. No reference tracks are available on AnimeThemes.")
                return
            for t in themes:
                self.log(
                    f"♪ {t.label}   {t.title}    ·    Episodes {t.episode_range or 'unspecified'}"
                )
            self.log(f"{chosen['name']}   ·   {len(themes)} themes loaded")

        self.launch(
            lambda task: get_anime_themes(chosen["slug"], reuse_recent=True), finish
        )

    @C.Slot(int, str, object)
    def artwork(self, version, key, data):
        if version == self.poster_id and isinstance(data, G.QImage):
            self.render()

    @C.Slot(int, str, object)
    def card_ready(self, generation, key, result):
        from anichapters.api.api_animethemes import range_summary
        if self.worker or W.QApplication.activeModalWidget():
            C.QTimer.singleShot(300, lambda: self.card_ready(generation, key, result))
            return
        files = self.pending_card
        self.pending_card = None
        if not self.config.get("auto_title", True):
            return
        if self.batch_running:
            return
        if isinstance(result, dict):
            for group in self.groups():
                if not group["visited"] and not group["series"] and tuple(e.path for e in group["episodes"] if not e.error) == files:
                    hit = self.ask_title(result["query"], result["hits"])
                    if hit:
                        self.pending_card = files
                        from anichapters.ui.library_tabs import card_details
                        submit(0, "card", lambda: card_details(hit), self.card_ready)
                        return
                    break
        if isinstance(result, tuple):
            for i, group in enumerate(self.groups()):
                if group["visited"] or group["series"]:
                    continue
                if tuple(e.path for e in group["episodes"] if not e.error) == files:
                    hit, themes = result
                    hit["ranges"] = range_summary(themes)
                    group.update(series=hit, themes=themes, visited=True)
                    if i == self.active:
                        self.series, self.themes, self.visited = hit, themes, True
                    self.persist()
                    self.render()
                    break
        self.prepare_cards()

    def clear_all(self):
        if self.worker or not self.ask("Remove all anime lists and the saved session? Videos and saved chapters will stay on disk."):
            return
        try:
            SESSION.unlink(missing_ok=True)
        except OSError as ex:
            return self.warn(ex)
        self.shelves = [None]
        self.active = 0
        self.clear_list()

    def clear_list(self):
        if len(self.shelves) > 1:
            self.shelves.pop(self.active)
            self.switch(min(self.active, len(self.shelves)-1), True)
            return
        if self.config.get("resume_last"):
            try:
                SESSION.unlink(missing_ok=True)
            except OSError as ex:
                self.log(str(ex))
        self.shelves = [None]
        self.card_attempts.clear()
        self.visited = False
        self.episodes = []
        self.target_dir = None
        self.saved_copies = {}
        self.edited = {}
        self.series = {}
        self.themes = None
        self.filter.setChecked(False)
        self.auto_merge.setChecked(False)
        self.save_mode.setCurrentIndex(0)
        self.progress.setValue(0)
        self.render()
        self.log("Video list cleared.")

    def clear_log(self):
        self.console.clear()

    def clear_cache(self):
        from anichapters.utils.maintenance import clear_dialog
        clear_dialog(self)

    def set_series(self, series, themes=None):
        if self.series.get("slug") != series.get("slug") and any(
            e.rows for e in self.episodes
        ):
            if not self.ask(
                "Change the matching source and clear the current results? Reviewed timings remain in the local library."
            ):
                return False
            for e in self.episodes:
                e.rows = []
                e.op = e.ed = None
                e.origin = e.signature = e.series = ""
                e.anime_id = e.season_number = None
                e.anime_title = ""
                e.absent = []
                e.omitted = []
                e.verified = False
            self.filter.setChecked(False)
        self.series = dict(series)
        if themes:
            self.series["ranges"] = range_summary(themes)
            for e in self.episodes:
                if (
                    e.verified
                    or not e.rows
                    or e.error
                    or e.series != series.get("slug")
                ):
                    continue
                absent = list(dict.fromkeys(excluded(themes, e.number) + e.omitted))
                if absent != e.absent:
                    e.absent = absent
                    if "OP" in absent:
                        e.op = None
                    if "ED" in absent:
                        e.ed = None
                    e.build(get_chapter_names(self.config))
        self.themes = themes
        self.poster_id += 1
        cover = series.get("cover")
        if cover:
            submit(self.poster_id, "poster", lambda: load_cover(cover), self.artwork)
        self.persist()
        self.render()
        return True

    def database(self):
        dlg = DatabaseDialog(self)
        accepted = dlg.exec()
        dlg.deleteLater()
        if not accepted:
            return
        self.config["cloud"] = dlg.lookup.isChecked()
        save_settings(self.config)
        self.render()
        if dlg.sync_now:
            items = copy.deepcopy(self.episodes)
            self.launch(
                lambda worker: cloud.sync(self.db, items, worker.check), self.log
            )
        else:
            self.log(
                "Supabase preferences saved. "
                + (
                    "Ready results will be saved to Supabase after analysis."
                    if cloud.options().get("auto")
                    else "Automatic saves are off."
                )
            )

    def settings(self):
        d = SettingsDialog(self, self.config)
        accepted = d.exec()
        d.deleteLater()
        if accepted:
            preset = d.preset.currentText()
            if preset == "Custom":
                custom = {k: w.text().strip() for k, w in d.fields.items()}
                if not all(custom.values()):
                    return self.warn("Fill in every chapter name")
                self.config["custom_names"] = custom
            if self.config.get("startup", False) != d.startup.isChecked():
                from anichapters.automation.watcher import startup
                try:
                    startup(d.startup.isChecked())
                except (OSError, ValueError) as ex:
                    return self.warn(ex)
            self.config.update(
                startup=d.startup.isChecked(),
                background=d.background.isChecked(),
                watch=d.watch.isChecked(),
                watch_action=d.action.currentIndex(),
                watch_replace=bool(d.watch_output.currentIndex()),
                watch_path=d.folders[0] if d.folders else "",
                watch_paths=d.folders,
                preset=preset,
                light=d.light.isChecked(),
                compact=d.compact.isChecked(),
                recursive=d.recursive.isChecked(),
                resume_last=d.resume_last.isChecked(),
                release=d.release.currentText(),
                workers=d.workers.currentData(),
                preview=d.preview.currentData(),
                presence=d.presence.isChecked(),
                auto_title=d.auto_title.isChecked(),
            )
            save_settings(self.config)
            if hasattr(self, "tray"):
                self.configure()
            if hasattr(self, "live"):
                self.live.enable(self.config["presence"])
            names = get_chapter_names(self.config)
            for e in (item for group in self.groups() for item in group["episodes"]):
                if e.rows and not e.verified:
                    e.build(names)
            apply_theme(self)
            self.render()
            self.persist()

    def print_line(self, text):
        red, green, blue, gold = self.tones
        text = str(text)
        c = (
            red
            if any(
                k in text.lower() for k in ("error", "unavailable", "missing", "failed")
            )
            else green
            if text.startswith(("✔", "Ready", "Done"))
            else gold
            if "AnimeThemes" in text or "♪" in text
            else blue
            if text.startswith(("▶", "    ", "→"))
            else None
        )
        cursor = self.console.textCursor()
        cursor.movePosition(G.QTextCursor.End)
        fmt = G.QTextCharFormat()
        if c:
            fmt.setForeground(G.QColor(c))
        cursor.insertText(text + "\n", fmt)
        self.console.setTextCursor(cursor)
        self.console.ensureCursorVisible()

    def log(self, text):
        self.print_line(text)
        self.status.setText(str(text).splitlines()[0] if text else "")
        self.status.setToolTip(str(text))

    def describe(self, e):
        self.log("▶ " + Path(e.path).name + "    [" + e.track.label + "]")
        if e.absent:
            self.log(
                "    No "
                + " or ".join(e.absent)
                + (
                    " · Confirmed"
                    if e.verified
                    else " · Checked audio and captions"
                    if e.omitted
                    else " · Episode schedule"
                )
            )
        if e.error:
            self.log(e.error)
            return
        for key, hit in (("OP", e.op), ("ED", e.ed)):
            if hit:
                confidence = "Manual" if hit.source == "manual" else f"{hit.score}%"
                if e.origin == "Community":
                    confidence = "Supabase"
                self.log(
                    f"♪ {key}  {timecode(hit.start)} → {timecode(hit.end)}   {confidence}   {hit.title}"
                )
        for ms, name, _role in e.rows:
            self.log(f"    {timecode(ms)}   {name}")
        self.log(
            e.origin + "   •   " + (" / ".join(e.reasons) if e.reasons else "✔ Ready")
        )

    def log_view(self):
        total, confirmed = self.db.stats()
        self.stats.setText(f"     {total} cached    ·    {confirmed} confirmed")
        self.stats.setToolTip(str(HOME))
        self.log_dialog.show()
        self.log_dialog.raise_()

    def warn(self, msg):
        self.log(msg)
        if not self.isVisible() and hasattr(self, "tray"):
            return self.tray.showMessage("AniChapters", str(msg))
        W.QMessageBox.warning(self, "AniChapters", str(msg))

    def ask(self, msg):
        return (
            W.QMessageBox.question(
                self,
                "AniChapters",
                msg,
                W.QMessageBox.Yes | W.QMessageBox.No,
                W.QMessageBox.No,
            )
            == W.QMessageBox.Yes
        )

    def busy(self, value):
        for w in self.locked:
            w.setEnabled(not value)
        self.progress.setVisible(value)
        self.pause.setVisible(value)
        self.cancel.setVisible(value)
        if value:
            self.status.setText("Working…")
        self.update_inspector()
        self.pause.setText("Pause")
        if not value:
            self.selection()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "inspector"):
            self.update_inspector()
            if hasattr(self, "card_scroll"):
                self.fit_cards()

    def update_inspector(self):
        self.inspector.setVisible(
            bool(self.inspector.property("available"))
            and self.height() >= (705 if self.cancel.isVisibleTo(self) else 650)
        )

    def pause_resume(self):
        if self.worker.paused.is_set():
            self.worker.paused.clear()
            self.pause.setText("Pause")
        else:
            self.worker.paused.set()
            self.pause.setText("Resume")
            self.log("Pausing after current step")

    def cancel_task(self):
        self.worker.requestInterruption()
        self.log("Stopping after current step…")

    def update_progress(self, p, msg):
        self.progress.setValue(p)
        if msg.startswith("Audio  "):
            pos = int(msg.split()[1].split("/")[0]) - 1
            if pos < self.grid.rowCount():
                self.grid.item(pos, 4).setText("Decoding…")
        if "unavailable" in msg or "HTTP Error" in msg:
            self.notice = msg
        if msg.startswith("Audio  "):
            pos = int(msg.split()[1].split("/")[0]) - 1
            if pos < self.grid.rowCount():
                self.grid.item(pos, 4).setText("Decoding…")
        eta = ""
        if 5 <= p < 100:
            eta = (
                f"   ·   ~{round((time.monotonic() - self.started) * (100 - p) / p)} s"
            )
        if "unavailable" in msg or "HTTP Error" in msg:
            self.stage["notice"] = msg
        text = (f"{p}%   ·   " if 0 < p < 100 else "") + msg + eta
        if msg.startswith("Merging ") and msg == self.last_message:
            self.status.setText(text)
            self.status.setToolTip(text)
        else:
            self.log(text)
        self.last_message = msg

    def launch(self, fn, callback=None):
        if self.worker:
            return
        self.notice = ""
        self.last_message = ""
        self.started = time.monotonic()
        self.progress.setValue(0)
        self.busy(True)
        self.task_callback = callback
        self.worker = Worker(fn)
        self.worker.progress.connect(self.update_progress)
        self.worker.item.connect(self.received)
        self.worker.saved.connect(self.record_copy)
        self.worker.finished.connect(self.completed)
        self.worker.start()

    def completed(self):
        task = self.worker
        self.importing = False
        self.worker = None
        notice = self.stage.pop("notice", "")
        self.busy(False)
        self.persist()
        self.render()
        task.deleteLater()
        if self.exiting:
            self.batch_running = False
            C.QTimer.singleShot(0, self.close)
            return
        if task.problem:
            self.batch_running = False
            if task.problem == "Cancelled":
                self.log(task.problem)
            else:
                self.warn(task.problem)
        else:
            self.progress.setValue(100)
            if self.task_callback:
                self.task_callback(task.value)
            else:
                self.log("Completed")
            if self.notice and not self.worker:
                self.log("Offline fallback • " + self.notice)
            if notice:
                self.log("Offline fallback • " + notice)

    def received(self, e):
        if self.importing and self.route(e):
            return
        for i, old in enumerate(self.episodes):
            if old.path == e.path:
                self.episodes[i] = e
                break
        else:
            self.episodes.append(e)
        if e.error:
            self.log(e.error)
        elif e.rows:
            self.describe(e)
        elif e.tracks:
            self.log("    " + e.track.label + "   •   " + timecode(e.duration))

        now = time.monotonic()
        if now - getattr(self, "last_paint", 0) > 0.3:
            self.persist()
            self.render()
            self.last_paint = now

    def persist(self):
        if self.episodes:
            try:
                save(SESSION, self.session_data())
            except OSError as ex:
                self.log(str(ex))

    def resume(self):
        data = read(SESSION, {})
        try:
            missing = self.restore_groups(data, Episode)
            for item in self.episodes:
                if item.rows and item.tracks:
                    self.describe(item)
            self.log(self.summary.text())
            if missing:
                self.warn("Missing videos skipped")
        except Exception as ex:
            self.warn(ex)

    def closeEvent(self, event):
        if (not self.exiting and self.config.get("background") and hasattr(self, "tray")
                and self.tray.isVisible() and W.QSystemTrayIcon.isSystemTrayAvailable()):
            event.ignore()
            self.hide()
            return
        if self.worker:
            self.cancel_task()
            event.ignore()
            return
        self.persist()
        event.accept()
        if self.exiting:
            W.QApplication.quit()

    def files(self):
        self.add(
            W.QFileDialog.getOpenFileNames(
                self,
                "Videos",
                videos(),
                "Videos (" + " ".join("*" + s for s in sorted(EXTENSIONS)) + ")",
            )[0]
        )

    def folder(self, nested=False):
        f = W.QFileDialog.getExistingDirectory(self, "Select folder", videos())
        if f:
            self.add([f], nested)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and not self.worker:
            self.highlight(True)
            event.acceptProposedAction()

    def highlight(self, value):
        self.drop.setProperty("active", value)
        self.drop.style().unpolish(self.drop)
        self.drop.style().polish(self.drop)
        self.drop.update()

    def dragLeaveEvent(self, event):
        self.highlight(False)

    def dropEvent(self, event):
        self.highlight(False)
        if not self.worker:
            self.add(
                [
                    url.toLocalFile()
                    for url in event.mimeData().urls()
                    if url.isLocalFile()
                ]
            )

    def add(self, values, nested=False, watched=0):
        if self.worker or not values:
            return
        recursive = nested or self.config.get("recursive", False)
        known = {e.path for g in self.groups() for e in g["episodes"]}
        self.filter.setChecked(False)

        def job(worker):
            import os
            expanded = []
            worker.progress.emit(0, "Finding videos…")
            for value in values:
                if recursive and Path(value).is_dir():
                    for root, folders, files in os.walk(value):
                        worker.check()
                        folders[:] = [
                            f for f in folders if f.casefold() != "chaptered"
                            and not f.startswith(".") and not getattr(os.path, "isjunction", os.path.islink)(Path(root)/f)
                        ]
                        if any(Path(f).suffix.lower() in EXTENSIONS for f in files):
                            expanded.append(root)
                else:
                    expanded.append(value)
            todo = [new_episode(p) for p in paths(expanded) if p not in known]
            for i, e in enumerate(todo):
                worker.check()
                worker.progress.emit(100 * i // len(todo), Path(e.path).name)
                worker.item.emit(inspect_episode(e))

            return len(todo)

        def added(count):
            if not count:
                self.log("No new video files found.")
                return
            self.log(f"Added {count} {'episode' if count == 1 else 'episodes'}")
            if watched:
                incoming = set(values) - known
                if watched >= 2 or self.config.get("auto_title", True):
                    indices = [i for i, g in enumerate(self.groups()) if any(e.path in incoming for e in g["episodes"])]
                    self.queue_lists(indices, incoming, watched)
                return
            if not self.visited:
                self.visited = True
                self.auto_identify()
            self.prepare_cards()

        self.importing = True
        self.launch(job, added)

    def start_analysis(self, force=None):
        if not self.episodes:
            return self.warn("Add videos first.")
        if not isinstance(force, str):
            force = None
        if not self.series and len(self.episodes) < 2:
            self.log(
                "One file • choose AnimeThemes or add more files for automatic matching"
            )
        source = copy.deepcopy(self.episodes)
        args = dict(
            slug=self.series.get("slug", ""),
            themes=copy.deepcopy(self.themes),
            community=self.config.get("cloud", False),
            titles=(self.series.get("name"), self.series.get("english")),
            release=self.config["release"],
            workers=self.config["workers"],
            force=force,
        )
        names = get_chapter_names(self.config)
        automatic = (
            self.auto_merge.isChecked()
            and not self.auto_merge.isHidden()
            and force is None
        )
        if automatic:
            self.auto_merge.setChecked(False)
            self.filter.setChecked(False)

        auto_sync = bool(self.series and cloud.options().get("auto"))

        def after_analysis(report):
            duration, sync_status = report
            self.log(f"Analysis complete   ·   {duration:.2f} s   ·   {sync_status}")
            if automatic:
                if self.merge_queue:
                    self.merge_ready()
                elif self.merged:
                    self.log(
                        "All ready videos are already saved. Review any remaining episodes."
                    )
                else:
                    self.log("Nothing merged. Review the flagged episodes first.")

        def run_analysis(w):
            results = analyze(
                source,
                names,
                progress=w.progress.emit,
                emit=w.item.emit,
                check=w.check,
                db=self.db,
                **args,
            )
            duration = time.monotonic() - self.started
            status = "Saved locally"
            if auto_sync:
                w.check()
                w.progress.emit(100, "Supabase   ·   Saving ready results…")
                try:
                    status = cloud.sync(
                        self.db,
                        [e for e in results if not force or e.path == force],
                        w.check,
                    )
                except InterruptedError:
                    raise
                except (ValueError, OSError) as ex:
                    status = f"Saved locally. Supabase unavailable · {ex}"
            return duration, status

        self.launch(run_analysis, after_analysis)

    def selected(self):
        return [
            i.row()
            for i in self.grid.selectionModel().selectedRows()
            if not self.grid.isRowHidden(i.row())
        ]

    def review(self, i, at=None):
        if i < 0 or i >= len(self.episodes) or self.grid.isRowHidden(i):
            return self.warn("Select an episode first.")
        if self.worker:
            return
        while 0 <= i < len(self.episodes):
            e = self.episodes[i]
            if e.error or not e.duration:
                return self.warn(e.error or "Analyze again")
            if not Path(e.path).exists() or not e.unchanged():
                return self.warn("File changed. Analyze again.")
            dlg = ReviewDialog(self, e, get_chapter_names(self.config))
            has_next = any(
                not self.grid.isRowHidden(n) for n in range(i + 1, len(self.episodes))
            )
            dlg.continue_btn.setVisible(has_next)
            dlg.merge_btn.setVisible(not has_next and e.path not in self.merged)
            if self.replacing and not can_replace(e.path):
                dlg.merge_btn.setVisible(False)
            if self.replacing:
                dlg.merge_btn.setText("Confirm && replace…")
                dlg.merge_btn.setToolTip("Confirm before changing the original file.")
            dlg.requested_position = at
            at = None
            ok = dlg.exec()
            merge_requested = dlg.merge_requested
            next_requested = dlg.next
            dlg.deleteLater()
            if not ok:
                break
            try:
                self.db.store(e)
            except Exception as exc:
                self.warn(exc)
            self.persist()
            self.render()
            if merge_requested:
                if self.replacing:
                    self.export_items([e], "inplace")
                else:
                    self.export_items([e], "copy", self.destination)
                return
            if not next_requested:
                break
            i = next(
                (
                    n
                    for n in range(i + 1, len(self.episodes))
                    if not self.grid.isRowHidden(n)
                ),
                -1,
            )
            if i >= 0:
                self.grid.setCurrentCell(i, 0)

    def menu(self, widget, items, point=None):
        menu = W.QMenu(self)
        for title, fn, enabled in items:
            action = menu.addAction(title)
            action.setEnabled(bool(enabled))
            action.triggered.connect(lambda _, f=fn: f())
        menu.exec(
            point
            if isinstance(point, C.QPoint)
            else widget.mapToGlobal(C.QPoint(0, widget.height()))
        )
        menu.deleteLater()

    def actions(self, point=None):
        selected = self.selected()
        e = self.episodes[selected[0]] if selected else None

        def retry():
            if not e.verified or self.ask("Replace reviewed timings for this episode?"):
                self.start_analysis(e.path)

        def remove():
            self.episodes = [
                ep for i, ep in enumerate(self.episodes) if i not in selected
            ]
            if not self.episodes:
                self.clear_list()
                return
            self.persist()
            self.render()

        def undo():
            p, _ = W.QFileDialog.getOpenFileName(
                self, "Restore", str(Path(e.path).parent), "Backups (*.before*.xml)"
            )
            if p and self.ask("Replace chapters in " + e.path + "?"):

                def job(w):
                    restore(e.path, p)
                    return stamp(e.path)

                def done(value):
                    e.file_stamp = value
                    self.persist()
                    self.log("Chapters restored")

                self.launch(job, done)

        def share():
            if self.ask(
                "Add these chapters to shared_chapters with the anime, season, episode and duration? Existing rows will stay unchanged."
            ):
                self.launch(lambda w: publish(e))

        audio = (
            [("Audio track…", lambda: self.choose_audio(e), True)]
            if len(selected) == 1 and len(e.tracks) > 1
            else []
        )
        self.menu(
            self.more,
            [
                *audio,
                (
                    "Analyze this episode again",
                    retry,
                    len(selected) == 1,
                ),
                (
                    "Share reviewed timing",
                    share,
                    len(selected) == 1
                    and e.verified
                    and e.series
                    and e.number is not None,
                ),
                (
                    "Restore original chapters",
                    undo,
                    len(selected) == 1 and can_replace(e.path),
                ),
                ("Remove selection", remove, selected),
                *([("Clear all", self.clear_all, True)] if len(self.shelves) > 1 else []),
                ("Clear this anime" if len(self.shelves) > 1 else "Clear list", self.clear_list, self.episodes),
                ("Clear cache and XML files", self.clear_cache, True),
            ],
            point,
        )

    @property
    def replacing(self):
        return self.save_mode.currentData() == "inplace"

    @property
    def destination(self):
        if self.target_dir is not None:
            return self.target_dir
        if self.episodes:
            return Path(self.episodes[0].path).parent
        return None

    def change_folder(self):
        folder = self.destination
        if folder is None:
            return
        selected = W.QFileDialog.getExistingDirectory(
            self,
            "Save new MKV videos in",
            str(folder if folder.exists() else folder.parent),
        )
        if selected:
            self.target_dir = Path(selected)
            self.persist()
            self.render()

    def open_output(self):
        folder = (
            Path(next(iter(self.merged))).parent
            if self.replacing and self.merged
            else self.destination
        )
        if not folder or not folder.is_dir():
            self.render()
            self.log("Output folder unavailable. Choose a folder and merge again.")
        elif not G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(folder))):
            self.warn(f"Could not open {folder}")

    @C.Slot(str, object)
    def record_copy(self, source, record):
        if record.get("backup"):
            self.edited[source] = record
        else:
            self.saved_copies[source] = record
        self.persist()
        self.render()

    def merge_ready(self):
        if self.worker or not self.episodes:
            return
        was_open = not self.merge_queue and bool(self.merged)
        self.render()
        if self.filter.isChecked():
            self.log("Clear the review filter to merge ready episodes.")
            return
        if was_open and self.merge_queue:
            self.log("A saved video has changed or moved. Merge to create a new copy.")
            return
        if self.merge_queue:
            if self.replacing:
                self.export_items(
                    [e for e in self.merge_queue if can_replace(e.path)], "inplace"
                )
            else:
                self.export_items(self.merge_queue, "copy", self.destination)
        elif self.merged:
            self.open_output()
        else:
            self.log("Analyze or confirm an episode before merging.")

    def export_menu(self):
        selected = [
            self.episodes[i]
            for i in self.selected()
            if self.episodes[i].rows and not self.episodes[i].error
        ]
        ready = [e for e in self.episodes if not e.reasons]
        confirmed = bool(selected) and all(
            (e.verified or (self.replacing and not e.reasons)) and can_replace(e.path)
            for e in selected
        )

        entries = []
        if selected:
            entries.append(
                (
                    f"Save selected as new MKV…   ({len(selected)})",
                    lambda: self.export_items(selected, "copy"),
                    True,
                )
            )
        if ready and ready != selected and not self.filter.isChecked():
            entries.append(
                (
                    f"Save all ready as XML…   ({len(ready)})",
                    lambda: self.export_items(ready, "xml"),
                    True,
                )
            )
        if selected:
            entries.append(
                (
                    f"Save selected as XML…   ({len(selected)})",
                    lambda: self.export_items(selected, "xml"),
                    True,
                )
            )
            entries.append(
                (
                    "Edit original video…   (confirm in Review first)"
                    if not confirmed
                    else f"Replace chapters in selected originals…   ({len(selected)})",
                    lambda: self.export_items(selected, "inplace"),
                    confirmed,
                )
            )
        if self.target_dir and not self.replacing:
            entries.append(("Save beside each video", self.reset_folder, True))
        if self.merged:
            entries.append(("Open output folder", self.open_output, True))
        if entries:
            self.menu(self.export, entries)

    def reset_folder(self):
        self.target_dir = None
        self.persist()
        self.render()

    def export_items(self, items, mode, folder=None):
        if not items or self.worker:
            return
        if mode == "inplace":
            if any(not can_replace(e.path) for e in items):
                return self.warn(
                    "Use Keep both to create an MKV for this format. Replace supports MKV, MP4, MOV and M4V."
                )
            if not all(
                (e.verified or (self.replacing and not e.reasons))
                and can_replace(e.path)
                for e in items
            ):
                return self.warn(
                    "Resolve flagged episodes in Review before replacing original video chapters."
                )
            if not self.ask(
                f"Replace chapters in {len(items)} original video file(s)?\n\nVideo and audio are not re-encoded. MP4, MOV and M4V are remuxed and may lose container-specific metadata. A .before.xml backup saves the previous chapters only.\n\n"
                + "\n".join(e.path for e in items[:6])
                + (f"\n… and {len(items) - 6} more" if len(items) > 6 else "")
            ):
                return
        else:
            if any(e.reasons for e in items) and not self.ask(
                "Include episodes that still need review?"
            ):
                return
            if mode == "copy" and self.target_dir is None and folder == self.destination:
                folder = None
            elif folder is None:
                chosen = W.QFileDialog.getExistingDirectory(
                    self,
                    "Save new MKV videos in" if mode == "copy" else "Save XML files in",
                )
                if not chosen:
                    return
                folder = Path(chosen)
        batch = copy.deepcopy(items)

        def done(report):
            completed, errors = report
            if completed:
                seconds = time.monotonic() - self.started
                action = {
                    "copy": "Merged",
                    "xml": "Exported XML for",
                    "inplace": "Updated",
                }[mode]
                text = f"{action} {len(completed)} {'video' if len(completed) == 1 else 'videos'}   ·   {seconds:.1f} s"
                self.log(text + "   ·   " + str(folder or ("Beside original videos" if mode == "copy" else "Chapter backups saved")))
            if errors:
                self.warn(
                    f"{len(completed)} saved, {len(errors)} failed.\n"
                    + "\n".join(errors[:8])
                )

        self.launch(
            lambda worker: write_batch(
                worker, batch, folder, mode, approved=mode == "inplace"
            ),
            done,
        )


def run_app():
    from anichapters.utils.desktop_start import launch

    return launch()
