from hashlib import sha256
import requests
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from anichapters.api.api_animethemes import search_anime
from anichapters.ui.design import label, button, row
from anichapters.core.project import HOME
from anichapters.media.media import atomic


def cover_path(url):
    return HOME / "covers" / (sha256(url.encode()).hexdigest() + ".img")


def load_cover(url):
    if not url.startswith("https://"):
        return None
    path = cover_path(url)
    if path.exists():
        img = G.QImage(str(path))
        if not img.isNull():
            return img
    with requests.get(url, timeout=(4, 10), stream=True) as r:
        r.raise_for_status()
        data = bytearray()
        for part in r.iter_content(65536):
            data.extend(part)
            if len(data) > 6 * 1024 * 1024:
                return None
    img = G.QImage.fromData(bytes(data))
    if img.isNull():
        return None
    try:
        path.parent.mkdir(exist_ok=True, parents=True)
        atomic(path, data)
    except OSError:
        pass
    return img


class Events(C.QObject):
    ready = C.Signal(int, str, object)


class Request(C.QRunnable):
    def __init__(self, generation, key, fn):
        super().__init__()
        self.events = Events()
        self.generation = generation
        self.key = key
        self.fn = fn

    def run(self):
        try:
            result = self.fn()
        except Exception as ex:
            result = ex
        try:
            self.events.ready.emit(self.generation, self.key, result)
        except RuntimeError:
            from shiboken6 import isValid
            if isValid(self.events):
                raise


def submit(generation, key, fn, callback):
    job = Request(generation, key, fn)
    job.events.ready.connect(callback, C.Qt.QueuedConnection)
    C.QThreadPool.globalInstance().start(job, 1 if key == "search" else 0)


def fit(pix, w, h):
    scaled = pix.scaled(
        w, h, C.Qt.KeepAspectRatioByExpanding, C.Qt.SmoothTransformation
    )
    return scaled.copy((scaled.width() - w) // 2, (scaled.height() - h) // 2, w, h)


class Poster(W.QStyledItemDelegate):
    def paint(self, painter, opt, index):
        p = painter
        p.save()
        r = opt.rect.adjusted(5, 5, -5, -5)
        p.setRenderHint(G.QPainter.Antialiasing)
        active = opt.state & W.QStyle.State_Selected
        hover = opt.state & W.QStyle.State_MouseOver
        light = self.parent().window().light
        ink, muted, bg, border, accent, selected = (
            ("#142138", "#53627b", "#ffffff", "#d6dfec", "#275cca", "#e1ecff")
            if light
            else ("#f2f5ff", "#adbbce", "#151d2b", "#2a3649", "#83b0ff", "#1c3257")
        )
        p.setPen(
            G.QPen(G.QColor(accent if active or hover else border), 2 if active else 1)
        )
        p.setBrush(G.QColor(selected if active else bg))
        p.drawRoundedRect(r, 10, 10)
        item = index.data(C.Qt.UserRole)
        cover = index.data(C.Qt.DecorationRole)
        zone = r.adjusted(9, 9, -9, 0)
        zone.setHeight(202)
        if isinstance(cover, G.QPixmap):
            p.drawPixmap(zone, cover)
        else:
            p.setPen(G.QColor(muted))
            p.drawText(
                zone,
                C.Qt.AlignCenter,
                "No artwork" if index.data(C.Qt.UserRole + 1) else "Loading…",
            )
        zone.translate(0, 212)
        zone.setHeight(40)
        p.setPen(G.QColor(ink))
        font = opt.font
        font.setPixelSize(14)
        font.setWeight(G.QFont.DemiBold)
        p.setFont(font)
        p.setClipRect(zone)
        p.drawText(
            zone,
            C.Qt.AlignTop | C.Qt.TextWrapAnywhere | C.Qt.TextWordWrap,
            item["name"],
        )
        p.setClipping(False)
        zone.translate(0, 42)
        zone.setHeight(19)
        p.setPen(G.QColor(accent if active else muted))
        font.setPixelSize(13)
        p.setFont(font)
        p.drawText(zone, C.Qt.AlignVCenter, str(item.get("year") or "Year unknown"))
        if active:
            p.drawText(zone, C.Qt.AlignVCenter | C.Qt.AlignRight, "Selected")
        p.restore()


class AnimePickerDialog(W.QDialog):
    def __init__(self, parent, query, matches=None, *, standalone=False):
        super().__init__(None if standalone else parent)
        self.standalone = standalone
        self.setAttribute(C.Qt.WA_QuitOnClose, False)
        self.generation = 0
        self.chosen = None
        self.light = parent.config.get("light", False)
        self.setWindowTitle("Choose anime")
        self.setMinimumSize(485, 475)
        self.resize(min(self.screen().availableGeometry().width() - 36, 640), 508)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        row(layout, label("Choose anime", "title"), None, label("AnimeThemes", "small"))
        self.query = W.QLineEdit(query)
        self.query.setPlaceholderText("Anime title")
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(self.find)
        self.go = button("Search", self.find)
        row(layout, self.query, self.go).setStretch(0, 1)
        self.info = label("", "small")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.results = W.QListWidget()
        self.results.setObjectName("covers")
        self.results.setViewMode(W.QListView.IconMode)
        self.results.setResizeMode(W.QListView.Adjust)
        self.results.setMovement(W.QListView.Static)
        self.results.setVerticalScrollMode(W.QAbstractItemView.ScrollPerPixel)
        self.results.setMouseTracking(True)
        self.results.setGridSize(C.QSize(190, 305))
        self.results.setItemDelegate(Poster(self.results))
        self.results.itemActivated.connect(self.choose)
        self.results.itemDoubleClicked.connect(self.choose)
        self.results.itemSelectionChanged.connect(self.selection)
        self.results.setCursor(C.Qt.PointingHandCursor)
        layout.addWidget(self.results, 1)
        self.use = button("Use this anime", self.choose, "primary")
        self.use.setEnabled(False)
        self.detail = label("", "small")
        self.detail.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        row(layout, self.detail, button("Cancel", self.reject), self.use).setStretch(
            0, 1
        )
        if standalone:
            self.resize(500, 508)
        if matches is not None:
            self.ready(0, "search", matches)
        elif query:
            self.find()

    def find(self):
        text = self.query.text().strip()
        self.generation += 1
        self.results.clear()
        self.selection()
        if not text:
            self.info.setText("Enter an anime title to search.")
            return
        self.info.setText("Searching AnimeThemes…")
        from anichapters.api.identify import candidates

        submit(
            self.generation,
            "search",
            lambda: candidates(text, search_anime(text), partial=True)[0],
            self.ready,
        )

    @C.Slot(int, str, object)
    def ready(self, version, key, data):
        if version != self.generation:
            return
        if key == "search":
            if isinstance(data, Exception):
                self.info.setText(str(data)[:155])
                return
            if not data:
                self.info.setText(
                    "No matches found. Check your spelling or try another title."
                )
                return
            self.info.setText(
                f"{len(data)} {'match' if len(data) == 1 else 'matches'}   ·   Select the correct title and season."
            )
            if not self.standalone and len(data) > 3 and self.screen().availableGeometry().width() >= 870:
                self.resize(
                    835, min(720, self.screen().availableGeometry().height() - 70)
                )
            for anime in data:
                item = W.QListWidgetItem()
                item.setSizeHint(C.QSize(190, 305))
                item.setData(C.Qt.UserRole, anime)
                title = anime["name"] + "  (" + str(anime.get("year") or "?") + ")"
                item.setData(C.Qt.AccessibleTextRole, title)
                item.setToolTip(title + "\n" + (anime.get("english") or anime["slug"]))
                self.results.addItem(item)
                url = anime.get("cover")
                if url:
                    submit(
                        version, anime["slug"], lambda u=url: load_cover(u), self.ready
                    )
                else:
                    item.setData(C.Qt.UserRole + 1, True)
        else:
            for i in range(self.results.count()):
                item = self.results.item(i)
                if item.data(C.Qt.UserRole)["slug"] == key:
                    if isinstance(data, G.QImage):
                        item.setData(
                            C.Qt.DecorationRole,
                            fit(G.QPixmap.fromImage(data), 162, 202),
                        )
                    item.setData(C.Qt.UserRole + 1, True)
                    break

    def selection(self):
        selected = self.results.selectedItems()
        self.use.setEnabled(bool(selected))
        title = selected[0].data(C.Qt.UserRole)["name"] if selected else ""
        self.detail.setToolTip(title)
        self.detail.setText(
            self.detail.fontMetrics().elidedText(
                title, C.Qt.ElideRight, max(100, self.width() - 340)
            )
        )

    def choose(self, *args):
        selected = self.results.selectedItems()
        if selected and not self.chosen:
            self.chosen = selected[0].data(C.Qt.UserRole)
            self.accept()
