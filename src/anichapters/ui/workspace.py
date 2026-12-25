from pathlib import Path
import sys
from PySide6 import QtCore as C, QtWidgets as W, QtGui as G
from anichapters.media.delivery import current_copy
from anichapters.media.containers import can_replace


class SaveChoice(W.QWidget):
    currentIndexChanged = C.Signal()

    def __init__(self):
        super().__init__()
        self.keep = W.QPushButton("Keep both")
        self.replace = W.QPushButton("Replace original")
        self.group = W.QButtonGroup(self)
        buttons = W.QHBoxLayout(self)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(3)
        for i, b in enumerate((self.keep, self.replace)):
            b.setCheckable(True)
            b.setObjectName("saveChoice")
            b.setCursor(C.Qt.PointingHandCursor)
            self.group.addButton(b, i)
            buttons.addWidget(b)
        self.keep.setChecked(True)
        self.group.idClicked.connect(lambda _: self.currentIndexChanged.emit())
        self.keep.setToolTip(
            "Save a new MKV in the folder shown. The source stays untouched."
        )

    def setCurrentIndex(self, i):
        if self.group.checkedId() != i and (i == 0 or self.group.button(i).isEnabled()):
            self.group.button(i).setChecked(True)
            self.currentIndexChanged.emit()

    def currentData(self):
        return "inplace" if self.replace.isChecked() else "copy"


from anichapters.ui.design import (
    PathButton,
    StatusDelegate,
    emphasize,
    apply_theme,
    button,
    label,
    row,
    table,
    logo,
    flexible,
)
from anichapters.ui.dialogs import timecode, Timeline
from anichapters.media.media import tool
from anichapters.core.project import THRESHOLD
from anichapters.api.api_animethemes import suggest_title
from anichapters.ui.picker import cover_path, fit


class Details(W.QLabel):
    def __init__(self, text):
        super().__init__()
        self.setObjectName("small")
        self.setTextFormat(C.Qt.PlainText)
        self.setText(text)

    def setText(self, text):
        self.full = text
        self.elide()

    def elide(self):
        super().setText(self.fontMetrics().elidedText(self.full, C.Qt.ElideRight, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.elide()


def panel(parent, name="card", margins=(18, 14, 18, 14)):
    frame = W.QFrame()
    frame.setObjectName(name)
    box = W.QVBoxLayout(frame)
    box.setContentsMargins(*margins)
    box.setSpacing(10)
    parent.addWidget(frame)
    return frame, box


def build(w):
    root = W.QWidget()
    root.setObjectName("base")
    w.setCentralWidget(root)
    layout = W.QVBoxLayout(root)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    _top, bar = panel(layout, "top", (24, 12, 24, 12))
    mark = label("")
    mark.setPixmap(logo().pixmap(42, 42))
    w.batch = button("Queue", w.batch_dialog, "ghost")
    w.batch.setToolTip("Select lists and drag to reorder analysis")
    w.activity = button("Log", w.log_view, "ghost", "log")
    w.preferences = button("Settings", w.settings, "ghost", "settings")
    w.database_btn = button("Supabase", w.database, "ghost")
    w.database_btn.setToolTip("Save ready results to your Supabase project")
    row(
        bar,
        mark,
        label("AniChapters", "brand"),
        None,
        w.batch,
        w.activity,
        w.database_btn,
        w.preferences,
    )
    body = W.QVBoxLayout()
    body.setContentsMargins(24, 19, 24, 18)
    body.setSpacing(16)
    layout.addLayout(body, 1)
    w.pages = W.QStackedWidget()
    body.addWidget(w.pages, 1)
    w.examples = (
        Path(sys.executable if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3] / "main.py")
        .resolve()
        .parent
        / "demo"
    )
    w.empty = W.QWidget()
    empty = W.QVBoxLayout(w.empty)
    empty.setContentsMargins(0, 0, 0, 0)
    empty.setSpacing(14)
    w.pages.addWidget(w.empty)
    w.drop, center = panel(empty, "drop")
    center.addStretch()
    w.drop_icon = label("")
    center.addWidget(w.drop_icon, 0, C.Qt.AlignHCenter)
    center.addSpacing(4)
    center.addWidget(label("Add episodes", "title"), 0, C.Qt.AlignHCenter)
    center.addWidget(
        label("Drop video files or a season folder here.", "small"),
        0,
        C.Qt.AlignHCenter,
    )
    center.addSpacing(12)
    row(
        center,
        None,
        button("Add files", w.files, "primary", "add"),
        button("Add folder", w.folder, "", "folder"),
        None,
    )
    center.addStretch()
    w.last = button("Resume session", w.resume, "", "restore")
    w.sample = button("Open sample episodes", lambda: w.add([w.examples]), "ghost")
    w.previous = flexible(label("", "small"))
    row(empty, w.last, w.previous, w.sample).setStretch(1, 1)
    w.workspace = W.QWidget()
    w.pages.addWidget(w.workspace)
    page = W.QVBoxLayout(w.workspace)
    page.setContentsMargins(0, 0, 0, 0)
    page.setSpacing(13)
    w.card_scroll = W.QScrollArea()
    w.card_scroll.setWidgetResizable(True)
    w.card_scroll.setFrameShape(W.QFrame.NoFrame)
    w.card_scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
    w.card_scroll.setStyleSheet("QScrollArea {background:transparent;}")
    container = W.QWidget()
    w.cards = W.QVBoxLayout(container)
    w.cards.setContentsMargins(0, 0, 0, 0)
    w.cards.setSpacing(6)
    w.cards.setSizeConstraint(W.QLayout.SetMinAndMaxSize)
    w.card_scroll.setWidget(container)
    page.addWidget(w.card_scroll)
    w.hero, info = panel(w.cards, margins=(16, 8, 16, 8))
    w.card_key = None
    w.card_rows = []
    w.focus_card = None
    w.art = label("")
    w.art.setFixedSize(49, 66)
    w.art.hide()
    w.series_label = flexible(label("", "heading"))
    w.source_note = flexible(Details(""))
    w.local = button("Use offline", lambda: w.set_series({}), "ghost")
    w.fetch = button("Search AnimeThemes", w.search, "", "search")
    context = W.QVBoxLayout()
    context.setSpacing(4)
    context.addWidget(w.series_label)
    context.addWidget(w.source_note)
    h = row(info, w.art, w.local, w.fetch)
    h.insertLayout(1, context, 1)
    h.setSpacing(14)
    w.filter = W.QCheckBox("Needs review")
    w.filter.toggled.connect(w.render)
    w.more = button("More", w.actions, "", "more")
    w.add_btn = button("Add files", w.files, "", "add")
    w.folder_btn = button("Add folder", w.folder, "", "folder")
    w.title = label("Episodes", "heading")
    heading = row(page, w.title, None, w.filter, w.add_btn, w.folder_btn, w.more)
    w.grid = table(["File", "Duration", "Opening", "Ending", "Status"])
    w.grid.setItemDelegateForColumn(4, StatusDelegate(w))
    w.grid.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
    w.grid.setSelectionMode(W.QAbstractItemView.ExtendedSelection)
    w.grid.horizontalHeader().setSectionResizeMode(0, W.QHeaderView.Stretch)
    w.grid.verticalHeader().setDefaultSectionSize(46)
    w.grid.setWordWrap(False)
    w.grid.setTextElideMode(C.Qt.ElideMiddle)
    w.grid.setMinimumHeight(103)
    for col, width in enumerate([102, 135, 135, 119], 1):
        w.grid.setColumnWidth(col, width)
    w.grid.cellDoubleClicked.connect(lambda r, c: w.review(r))
    w.grid.itemSelectionChanged.connect(w.selection)
    w.grid.setContextMenuPolicy(C.Qt.CustomContextMenu)
    w.grid.customContextMenuRequested.connect(
        lambda point: w.actions(w.grid.viewport().mapToGlobal(point))
    )
    page.addWidget(w.grid, 1)
    w.inspector, details = panel(page, margins=(15, 10, 15, 7))
    w.song_info = flexible(label("", "small"))
    w.timeline = Timeline(1)
    w.timeline.setAccessibleName("Chapter map")
    w.timeline.setCursor(C.Qt.PointingHandCursor)
    w.timeline.setToolTip("Click any chapter to review it.")
    w.timeline.seek.connect(lambda t: w.review(w.grid.currentRow(), t))
    w.timeline.readonly = True
    details.setSpacing(0)
    details.addWidget(w.song_info)
    details.addWidget(w.timeline)
    w.delivery, footer = panel(page, "delivery", (15, 10, 15, 13))
    footer.setSpacing(9)
    w.summary = flexible(label("", "small"))
    heading.takeAt(1)
    heading.insertWidget(1, w.summary, 1)
    w.path = PathButton(w.change_folder)
    w.change = button("Change…", w.change_folder, "change")
    w.change.setToolTip("Choose where to save the new MKV videos")
    w.save_mode = SaveChoice()
    w.save_mode.currentIndexChanged.connect(w.render)
    w.replace_note = flexible(
        label("Chapters only   ·   XML backups beside each video", "small")
    )
    w.replace_note.setToolTip(
        "Only the chapter list changes. Use More to restore the backup."
    )
    dest = row(footer, w.save_mode, w.path, w.replace_note, w.change)
    dest.setStretch(1, 1)
    dest.setStretch(2, 1)
    w.summary.setToolTip("Episodes in this batch")
    w.auto_merge = W.QCheckBox("Merge after analysis")
    w.auto_merge.setObjectName("automatic")
    w.auto_merge.setToolTip(
        "Save new MKVs for ready episodes after the next analysis. Originals stay untouched."
    )
    w.auto_merge.toggled.connect(w.selection)
    w.hint = flexible(label("", "small"))
    w.start = button("Analyze all", w.start_analysis, "primary", "analyze")
    w.review_btn = button("Review", lambda: w.review(w.grid.currentRow()), "", "review")
    w.merge = button("Merge chapters", w.merge_ready, "", "merge")
    w.merge.setProperty("part", "left")
    w.export = button("", w.export_menu, "", "down")
    w.export.setProperty("part", "right")
    w.export.setFixedWidth(36)
    w.export.setAccessibleName("More save options")
    w.export.setToolTip(
        "Save options for the selection, XML and original files   ·   Ctrl+E"
    )
    w.more.setToolTip("Episode actions and cache options")
    w.review_btn.setToolTip("Check timings and preview each chapter   ·   Ctrl+R")
    w.start.setToolTip("Analyze every episode   ·   Ctrl+Enter")
    actions = row(footer, w.auto_merge, w.hint, w.start, w.review_btn)
    actions.setStretch(1, 1)
    split = W.QHBoxLayout()
    split.setSpacing(0)
    split.addWidget(w.merge)
    split.addWidget(w.export)
    actions.addLayout(split)
    w.merged = {}
    w.merge_queue = []
    w.progress = W.QProgressBar()
    w.progress.setTextVisible(False)
    w.progress.setFixedHeight(4)
    w.progress.setValue(0)
    body.addWidget(w.progress)
    w.pause = button("Pause", w.pause_resume)
    w.cancel = button("Cancel", w.cancel_task, "stop")
    w.status = flexible(label("Ready", "small"))
    deps = ["ffmpeg", "ffprobe", "mkvmerge", "mkvextract", "mkvpropedit"]
    missing = [name for name in deps if not tool(name)]
    w.tools = label(
        "●   Tools ready" if not missing else "●   Missing tools",
        "warning" if missing else "good",
    )
    w.tools.setToolTip("\n".join(f"{n}  ·  {tool(n) or 'Missing'}" for n in deps))
    row(body, w.status, w.pause, w.cancel, w.tools).setStretch(0, 1)
    w.log_dialog = W.QDialog(w)
    w.log_dialog.setWindowTitle("Log")
    w.log_dialog.resize(730, 470)
    log = W.QVBoxLayout(w.log_dialog)
    log.setContentsMargins(18, 18, 18, 18)
    w.stats = flexible(label("", "small"))
    row(log, label("Log", "heading"), w.stats).setStretch(1, 1)
    w.console = W.QTextEdit()
    w.console.setReadOnly(True)
    w.console.setAcceptDrops(False)
    w.console.document().setMaximumBlockCount(1600)
    log.addWidget(w.console)
    row(
        log,
        button("Clear log", w.clear_log),
        button(
            "Copy log",
            lambda: W.QApplication.clipboard().setText(w.console.toPlainText()),
        ),
        None,
        button("Close", w.log_dialog.accept),
    )
    w.locked = [w.batch, w.pages, w.preferences, w.database_btn]
    apply_theme(w)
    w.busy(False)
    w.render()
    if missing:
        w.log("Missing tools • " + ", ".join(missing))
    else:
        w.log("Ready")


def refresh(w, session):
    w.grid.verticalHeader().setDefaultSectionSize(34 if w.config.get("compact") else 46)
    w.batch.setVisible(len(w.shelves) > 1)
    w.pages.setCurrentWidget(w.workspace if w.episodes else w.empty)
    w.last.setVisible(session.exists())
    if not w.episodes and session.exists():
        from anichapters.core.project import read

        last = read(session, {})
        if isinstance(last, dict) and last.get("episodes"):
            episodes = last["episodes"]
            first = (
                episodes[0]
                if isinstance(episodes, list) and isinstance(episodes[0], dict)
                else {}
            )
            series = last.get("series") or {}
            title = series.get("name") if isinstance(series, dict) else ""
            if last.get("others"):
                title = f"{1+len(last['others'])} anime lists"
                episodes = episodes + [e for group in last["others"] for e in group.get("episodes", [])]
            w.previous.setText(
                f"   {title or suggest_title(first.get('path', '')) or 'Last session'}    ·    {len(episodes)} {'file' if len(episodes) == 1 else 'files'}"
            )

    w.sample.setVisible(w.examples.is_dir())
    series = w.series
    title = series.get("name") or (
        suggest_title(w.episodes[0].path) if w.episodes else ""
    )
    w.series_label.setText(title or "Offline analysis")
    w.series_label.setToolTip(w.series_label.text())
    w.local.setVisible(bool(series))
    action = "Change anime" if series else "Search AnimeThemes"
    w.fetch.setText(" " + action)
    w.fetch.setAccessibleName(action)
    w.fetch.setToolTip("Choose a season by cover and year   ·   Ctrl+F")
    url = series.get("cover")
    if w.cover_key != url:
        w.art.hide()
        w.cover_key = None
    if url and w.cover_key != url and cover_path(url).exists():
        pix = G.QPixmap.fromImage(G.QImage(str(cover_path(url))))
        if not pix.isNull():
            w.art.setPixmap(fit(pix, 49, 66))
            w.cover_key = url
            w.art.show()
    if series:
        info = [str(series.get("year") or ""), "AnimeThemes"]
        if series.get("ranges"):
            info.append(series["ranges"].replace("   ·   ", "    ·    "))
        elif w.themes:
            info.extend(
                [f"{sum(t.type == k for t in w.themes)} {k}" for k in ("OP", "ED")]
            )
        note = "   ·   ".join(filter(None, info))
    elif len(w.episodes) == 1:
        note = "Search for theme audio or analyze existing MKV chapters offline."
    else:
        note = "Offline   ·   Compare episodes or search for theme audio."
    if len(w.shelves) > 1:
        note = f"{len(w.episodes)} " + ("episode" if len(w.episodes) == 1 else "episodes") + "   ·   " + note
    w.source_note.setText(note)
    render_cards(w)
    w.source_note.setToolTip(note)
    prev = w.grid.currentRow()
    selected = w.selected()
    w.grid.blockSignals(True)
    w.grid.setUpdatesEnabled(False)
    w.grid.setRowCount(len(w.episodes))
    folder = w.destination
    supported = sum(can_replace(e.path) for e in w.episodes)
    skipped = len(w.episodes) - supported
    w.save_mode.blockSignals(True)
    if not supported:
        w.save_mode.setCurrentIndex(0)
    w.save_mode.replace.setEnabled(bool(supported))
    w.save_mode.replace.setText(
        "Replace original"
        if supported or not w.episodes
        else "Replace · MKV / MP4 / MOV / M4V only"
    )
    w.save_mode.replace.setToolTip(
        "Replace chapters in MKV, MP4, MOV or M4V. Other formats require Keep both."
    )
    w.save_mode.blockSignals(False)
    w.replace_note.setText(
        f"{skipped} skipped   ·   Switch to Keep both for these files"
        if skipped
        else "XML chapter backup"
    )
    w.replace_note.setVisible(w.replacing)
    w.path.setVisible(not w.replacing)
    w.change.setVisible(not w.replacing)
    w.merged = {}
    w.merge_queue = []
    count = issues = pending = 0
    visible = []
    red, green, _, amber = w.tones
    for i, e in enumerate(w.episodes):
        problem = bool((e.rows or e.error) and e.reasons)
        issues += int(problem)
        saved = (
            current_copy(e, Path(e.path).parent, w.edited.get(e.path))
            if w.replacing
            else current_copy(e, w.target_dir or Path(e.path).parent, w.saved_copies.get(e.path))
        )
        if saved:
            w.merged[e.path] = saved
        elif not e.reasons and (not w.replacing or can_replace(e.path)):
            w.merge_queue.append(e)
            count += 1
        elif not problem and (not w.replacing or can_replace(e.path)):
            pending += 1
        hidden = w.filter.isChecked() and not problem
        w.grid.setRowHidden(i, hidden)
        if not hidden:
            visible.append(i)

        def put(col, text, tip="", color=None, index=i):
            item = W.QTableWidgetItem(text)
            item.setToolTip(tip)
            if color:
                item.setForeground(G.QColor(color))
            w.grid.setItem(index, col, item)

        name = Path(e.path).name
        put(0, name, e.path + ("\n" + e.track.label if e.tracks else ""))
        put(1, timecode(e.duration)[:8] if e.duration else "—")
        for col, hit in [(2, e.op), (3, e.ed)]:
            tag = "OP" if col == 2 else "ED"
            if not hit and tag in e.absent:
                put(
                    col,
                    "No " + tag,
                    "Confirmed absent"
                    if e.verified
                    else "No matching opening found after checking the theme, captions and detected ending."
                    if tag in e.omitted
                    else f"Not used in episode {e.number} according to the episode schedule.",
                    w.muted,
                )
            elif not hit:
                put(col, "—")
            else:
                score = "Edit" if hit.source == "manual" else f"{hit.score}%"
                if e.origin == "Community":
                    score = "DB"
                start = (
                    timecode(hit.start)[:8]
                    if hit.start >= 3600000
                    else timecode(hit.start)[3:8]
                )
                put(
                    col,
                    f"{start}   {score}",
                    f"{timecode(hit.start)} – {timecode(hit.end)}\n"
                    + (
                        "Supabase · Review this timing"
                        if e.origin == "Community"
                        else f"{hit.source}  {hit.title}  ×{hit.support}"
                    ),
                    green
                    if e.origin != "Community"
                    and (hit.score >= THRESHOLD or hit.source == "manual")
                    else amber,
                )
        status = (
            "Error"
            if e.error
            else "Pending"
            if not e.rows
            else "Confirmed"
            if e.verified
            else "Review"
            if problem
            else "Ready"
        )
        if w.replacing and not can_replace(e.path):
            status = "Copy only"
        if saved:
            status = "Updated" if w.replacing else "Merged"
        put(
            4,
            status,
            str(saved) if saved else e.origin + "  " + " • ".join(e.reasons),
            red if e.error else amber if problem else green if e.rows else None,
        )
    w.grid.clearSelection()
    if visible:
        pick = prev if prev in visible else visible[0]
        sm = w.grid.selectionModel()
        sm.setCurrentIndex(
            w.grid.model().index(pick, 0),
            C.QItemSelectionModel.ClearAndSelect | C.QItemSelectionModel.Rows,
        )
        if prev == pick:
            for i in selected:
                if i in visible:
                    sm.select(
                        w.grid.model().index(i, 0),
                        C.QItemSelectionModel.Select | C.QItemSelectionModel.Rows,
                    )
    w.grid.blockSignals(False)
    w.grid.setUpdatesEnabled(True)
    w.title.setText(f"Episodes  ({len(visible)})")
    pieces = [
        f"{n} {text}"
        for n, text in [
            (skipped if w.replacing else 0, "copy only"),
            (pending, "pending"),
            (count, "ready"),
            (issues, "to review"),
            (len(w.merged), "updated" if w.replacing else "merged"),
        ]
        if n
    ]
    if not visible and w.episodes and w.filter.isChecked():
        w.filter.setChecked(False)
        return
    w.summary.setText("   ·   ".join(pieces) if visible else "No episodes need review")
    w.path.show_path(str(w.target_dir) if w.target_dir else "Beside each original video")
    w.summary.setToolTip(w.summary.text())
    offer_auto = bool(pending) and not w.filter.isChecked() and not w.replacing
    if not offer_auto:
        w.auto_merge.setChecked(False)
    w.auto_merge.setVisible(offer_auto)
    w.filter.setText(f"Needs review ({issues})" if issues else "Needs review")
    w.filter.setEnabled(bool(issues))
    w.selection()


def selection(w):
    ids = w.selected()
    i = w.grid.currentRow()
    e = w.episodes[i] if i in ids and i < len(w.episodes) else None
    w.start.setEnabled(bool(w.episodes))
    w.review_btn.setEnabled(bool(e and e.duration and not e.error))
    ready = len(w.merge_queue)
    filtered = w.filter.isChecked()
    automatic = w.auto_merge.isChecked() and not w.auto_merge.isHidden()
    can_merge = bool(ready and not filtered)
    can_open = bool(w.merged and not ready and not filtered)
    w.export.setEnabled(
        bool(
            w.target_dir
            or w.merged
            or any(ep.rows and not ep.error for ep in w.episodes)
        )
    )
    w.merge.setEnabled(can_merge or can_open)
    merge_label = (
        f"Save MKV ({ready})" if len(w.episodes) > 1 and ready else "Save new MKV"
    )
    if w.replacing:
        merge_label = f"Replace chapters ({ready})…" if ready else "Replace chapters…"
    if can_open:
        merge_label = "Open folder"
    emphasize(
        w,
        w.start,
        automatic or not (can_merge or can_open) and not (e and e.rows),
        "analyze",
        "Analyze && merge" if automatic else ("Analyze list" if len(w.shelves) > 1 else "Analyze all"),
    )
    emphasize(
        w,
        w.review_btn,
        bool(e and e.rows and e.reasons and not can_merge and not can_open),
        "review",
        "Review",
    )
    emphasize(
        w,
        w.merge,
        (can_merge or can_open) and not automatic,
        "folder" if can_open else "merge",
        merge_label,
    )
    emphasize(w, w.export, (can_merge or can_open) and not automatic, "down", "")
    w.merge.setToolTip(
        "Open saved videos   ·   Ctrl+M"
        if can_open
        else f"Save {ready} ready {'episode' if ready == 1 else 'episodes'} as new MKV files   ·   Ctrl+M"
        if can_merge
        else "Clear the review filter to merge ready episodes."
        if filtered
        else "Analyze or confirm timings in Review first."
    )
    hint = (
        "Show all to merge ready episodes"
        if filtered
        else ("MKV copy saved" if len(w.merged) == 1 else "MKV copies saved")
        if can_open
        else ("New MKV · Original kept" if ready == 1 else "New MKVs · Originals kept")
        if can_merge
        else "Check the flagged episodes first"
    )
    if not any(can_replace(x.path) for x in w.episodes) and w.episodes:
        hint = "This format needs a new MKV"
        w.auto_merge.setToolTip("Replace is available for MKV, MP4, MOV and M4V only.")
    if w.replacing:
        hint = "Confirm first" if not can_open else "Chapters updated"
        if can_merge:
            w.merge.setToolTip(
                "Review the list of ready videos and confirm before replacing chapters."
            )
    w.hint.setText("" if not w.auto_merge.isHidden() else hint)
    w.hint.setToolTip(hint)

    w.inspector.setProperty("available", bool(e and e.rows and not e.error))
    w.update_inspector()
    if e and e.rows and not e.error:
        w.timeline.duration = e.duration
        w.timeline.points = e.rows
        w.timeline.update()
        songs = [
            f"{kind}  {hit.title}"
            for kind, hit in (("OP", e.op), ("ED", e.ed))
            if hit and hit.title
        ]
        text = "    ·    ".join(
            [
                f"{len(e.rows)} chapters",
                e.origin,
                *["No " + kind for kind in e.absent],
                *songs,
                *e.reasons,
            ]
        )
        w.song_info.setText(text)
        w.song_info.setToolTip(text)

def render_cards(w):
    from anichapters.ui.library_tabs import title
    groups = w.groups()
    key = (w.active, tuple((g["episodes"][0].path, len(g["episodes"]), g["series"].get("name"), g["series"].get("ranges"), g["series"].get("cover")) for g in groups))
    if key == w.card_key:
        return
    focus = id(w.episodes)
    changed = w.focus_card != focus
    w.focus_card = focus
    w.card_key = key
    for card in w.card_rows:
        if card is not w.hero:
            w.cards.removeWidget(card)
            card.hide()
            card.deleteLater()
    w.cards.removeWidget(w.hero)
    w.card_rows = []
    multiple = len(groups) > 1
    w.hero.setObjectName("selectedAnime" if multiple else "card")
    w.hero.style().unpolish(w.hero)
    w.hero.style().polish(w.hero)
    w.hero.setFixedHeight(84 if multiple or w.series.get("cover") else 66)
    for i, g in enumerate(groups or [None]):
        if i == w.active:
            w.cards.addWidget(w.hero)
            w.card_rows.append(w.hero)
            continue
        card, layout = panel(w.cards, margins=(16, 8, 16, 8))
        card.setFixedHeight(84)
        w.card_rows.append(card)
        series = g["series"]
        url = series.get("cover")
        cover = W.QLabel(card)
        cover.hide()
        if url and cover_path(url).exists():
            pix = G.QPixmap(str(cover_path(url)))
            if not pix.isNull():
                cover.setPixmap(fit(pix, 49, 66))
                cover.show()
        context = W.QVBoxLayout()
        name = flexible(label(title(g), "heading"))
        name.setToolTip(title(g))
        context.addWidget(name)
        n = len(g["episodes"])
        details = [f"{n} episode" + ("s" if n != 1 else "")]
        if series:
            details.extend([str(series.get("year") or ""), "AnimeThemes", series.get("ranges")])
        text = "   ·   ".join(filter(None, details))
        note = flexible(Details(text))
        note.setToolTip(text)
        context.addWidget(note)
        choose = button("Show episodes", lambda checked=False, index=i: w.switch(index))
        choose.setAccessibleName("Show episodes for " + title(g))
        line = row(layout, cover, choose)
        line.insertLayout(1, context, 1)
        line.setSpacing(14)
    w.fit_cards()
    if changed:
        C.QTimer.singleShot(0, w.reveal_card)
