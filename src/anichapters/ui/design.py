import sys
from pathlib import Path
from PySide6 import QtWidgets as W, QtCore as C, QtGui as G


def logo():
    return G.QIcon(str(Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3])) / "assets" / "icons" / "app_icon_256.png"))


def button(text, fn, kind="", symbol=""):
    b = W.QPushButton((" " + text) if symbol else text)
    b.setAccessibleName(text.replace("&&", "&"))
    b.setObjectName(kind)
    b.setCursor(C.Qt.PointingHandCursor)
    b.clicked.connect(fn)
    b.setAutoDefault(False)
    if symbol:
        b.setProperty("symbol", symbol)
        b.setIconSize(C.QSize(17, 17))
    return b


def label(text, style=""):
    l = W.QLabel(text)
    l.setTextFormat(C.Qt.PlainText)
    l.setObjectName(style)
    return l


def flexible(obj):
    obj.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
    return obj


def row(parent, *items):
    h = W.QHBoxLayout()
    h.setSpacing(10)
    parent.addLayout(h)
    for w in items:
        if w is None:
            h.addStretch()
        else:
            h.addWidget(w)
    return h


def table(headers):
    t = W.QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(48)
    t.horizontalHeader().setDefaultAlignment(C.Qt.AlignVCenter | C.Qt.AlignLeft)
    t.setSelectionBehavior(W.QAbstractItemView.SelectRows)
    t.setShowGrid(False)
    return t


GLYPHS = {
    "merge": [[3, 5, 21, 5, 21, 19, 3, 19, 3, 5], [8, 5, 8, 19], [15, 5, 15, 19]],
    "down": [[6, 9, 12, 15, 18, 9]],
    "add": [[12, 5, 12, 19], [5, 12, 19, 12]],
    "folder": [[2, 7, 2, 5, 9, 5, 11, 7, 22, 7, 22, 19, 2, 19, 2, 7], [2, 10, 22, 10]],
    "log": [[2, 12, 6, 12, 9, 4, 14, 20, 17, 12, 22, 12]],
    "settings": [
        [3, 6, 6, 6],
        [10, 6, 21, 6],
        [3, 12, 14, 12],
        [18, 12, 21, 12],
        [3, 18, 8, 18],
        [12, 18, 21, 18],
        (8, 6, 2),
        (16, 12, 2),
        (10, 18, 2),
    ],
    "search": [(10, 10, 7), [15, 15, 21, 21]],
    "review": [[4, 4, 20, 4, 20, 20, 4, 20, 4, 4], [10, 9, 15, 12, 10, 15, 10, 9]],
    "export": [
        [12, 3, 12, 15],
        [7, 10, 12, 15, 17, 10],
        [4, 15, 4, 20, 20, 20, 20, 15],
    ],
    "analyze": [
        [3, 10, 3, 14],
        [7.5, 6, 7.5, 18],
        [12, 3, 12, 21],
        [16.5, 8, 16.5, 16],
        [21, 10, 21, 14],
    ],
    "more": [(5, 12, 1), (12, 12, 1), (19, 12, 1)],
    "restore": [
        [3, 4, 3, 10, 9, 10],
        [3, 10, 6, 5, 12, 3, 18, 5, 21, 11, 20, 16, 16, 20, 10, 21, 5, 18],
        [12, 8, 12, 13, 15, 15],
    ],
}


def glyph(key, color, size=18):
    px = G.QPixmap(size * 2, size * 2)
    px.fill(C.Qt.transparent)
    px.setDevicePixelRatio(2)
    paint = G.QPainter(px)
    paint.setRenderHint(G.QPainter.Antialiasing)
    paint.scale(size / 24, size / 24)
    paint.setPen(
        G.QPen(G.QColor(color), 1.85, C.Qt.SolidLine, C.Qt.RoundCap, C.Qt.RoundJoin)
    )
    for part in GLYPHS[key]:
        if len(part) == 3:
            x, y, r = part
            paint.drawEllipse(C.QPointF(x, y), r, r)
        else:
            paint.drawPolyline(
                G.QPolygonF([C.QPointF(x, y) for x, y in zip(part[::2], part[1::2])])
            )
    paint.end()
    return px


def apply_theme(w, light=None):
    if light is None:
        light = w.config.get("light", False)
    w.tones = (
        ("#b02242", "#06785b", "#2656bc", "#945213")
        if light
        else ("#ff8c98", "#56dbb1", "#92b8ff", "#f6bb76")
    )
    red, green, accent, warn = w.tones
    bg, card, ink, muted, line, hover, select, dim, subtle = (
        (
            "#f2f5fa",
            "#ffffff",
            "#152137",
            "#50617a",
            "#d5dfeb",
            "#edf3fc",
            "#deebff",
            "#788498",
            "#f7f9fc",
        )
        if light
        else (
            "#0c1019",
            "#131a26",
            "#f1f5fe",
            "#9cacbf",
            "#293549",
            "#1c283b",
            "#1d3457",
            "#8492a7",
            "#101723",
        )
    )
    palette = G.QPalette()
    for role, color in [
        ("Window", bg), ("Base", card), ("AlternateBase", subtle), ("Button", card),
        ("WindowText", ink), ("ButtonText", ink), ("Text", ink),
        ("Highlight", "#3766db"), ("HighlightedText", "#ffffff"),
        ("ToolTipBase", card), ("ToolTipText", ink),
    ]:
        palette.setColor(getattr(G.QPalette.ColorRole, role), G.QColor(color))
    W.QApplication.instance().setPalette(palette)
    W.QApplication.instance().setStyleSheet(f"""
    QWidget {{color:{ink};font: 14px 'Segoe UI','Noto Sans','DejaVu Sans';}}
    QMainWindow,QDialog,QMessageBox,QWidget#base {{background:{bg};}}
    QLabel {{background:transparent;}}
    QLabel#title {{font-size:24px;font-weight:700;}}
    QLabel#brand {{font-size:21px;font-weight:700;}}
    QLabel#heading {{font-size:17px;font-weight:600;}}
    QLabel#small {{color:{muted};font-size:13px;}}
    QLabel#caption {{color:{muted};font-size:12px;font-weight:600;letter-spacing:1px;}}
    QLabel#accent {{color:{accent};font-weight:600;}}
    QLabel#good {{color:{green};font-weight:600;}}
    QLabel#warning {{color:{warn};font-weight:600;}}
    QFrame#card,QFrame#top {{background:{card};border:1px solid {line};border-radius:11px;}}
    QFrame#top {{border:0;border-bottom:1px solid {line};border-radius:0;}}
    QFrame#delivery {{background:{card};border-radius:11px;border:1px solid {line};}}
    QPushButton#path {{min-height:17px;text-align:left;padding:2px 2px;font-weight:400;font-size:13px;background:transparent;border:0;color:{muted};}}
    QPushButton#path:hover {{color:{accent};}}
    QPushButton#path:focus {{color:{accent};}}
    QPushButton#change {{color:{accent};font-size:13px;padding:2px 4px;border:0;background:transparent;min-height:18px;}}
    QPushButton#change:hover {{background:{hover};}}
    QPushButton#change:focus {{background:{hover};}}
    QFrame#drop {{background:{subtle};border:1px dashed {dim};border-radius:14px;}}
    QFrame#drop[active="true"] {{background:{select};border:2px dashed {accent};}}
    QPushButton,QComboBox,QLineEdit,QSpinBox {{background:{card};border:1px solid {line};border-radius:7px;padding:8px 14px;min-height:20px;}}
    QLineEdit,QSpinBox {{background:{subtle};selection-background-color:#325dc0;selection-color:white;}}
    QLineEdit:disabled {{color:{muted};}}
    QPushButton {{font-weight:600;}}
    QPushButton#saveChoice {{padding:5px 10px; font-size:13px; color:{muted};}}
    QPushButton#saveChoice:checked {{background:#2857bf;color:#ffffff;border:1px solid #4876dd;}}
    QPushButton#saveChoice:disabled {{color:{muted};background:transparent;border:0;}}
    QPushButton#ghost {{color:{muted};border-color:transparent;background:transparent;padding:8px 10px;}}
    QPushButton:hover,QPushButton#ghost:hover,QComboBox:hover {{color:{ink};background:{hover};border:1px solid {dim};}}
    QPushButton#primary {{background:#3766db;color:white;border:1px solid #5786ff;}}
    QPushButton#primary:hover {{background:#4777e9;}}
    QPushButton[part="left"] {{border-top-right-radius:0;border-bottom-right-radius:0;}}
    QPushButton[part="right"] {{border-top-left-radius:0;border-bottom-left-radius:0;padding:8px 8px;}}
    QPushButton#primary[part="right"] {{border-left-color:#7a9bee;}}
    QCheckBox#automatic {{color:{muted};font-size:13px;}}
    QCheckBox#automatic:checked {{color:{accent};font-weight:600;}}
    QPushButton:pressed,QPushButton#primary:pressed {{background:#284ea8;color:white;}}
    QPushButton#stop {{color:{red};}}
    QPushButton:focus,QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QPushButton#ghost:focus {{border:1px solid {accent};}}
    QPushButton:disabled,QPushButton#primary:disabled,QComboBox:disabled {{color:{dim};background:{subtle};border-color:{line};}}
    QComboBox {{padding-right:22px;}}
    QComboBox#saveMode {{padding:4px 24px 4px 10px;font-weight:600;min-height:18px;}}
    QComboBox QAbstractItemView,QListView,QMenu {{background:{card};color:{ink};selection-background-color:{select};selection-color:{ink};}}
    QTableWidget,QPlainTextEdit,QTextEdit {{border:1px solid {line};background:{card};border-radius:9px;selection-background-color:{select};selection-color:{ink};outline:none;}}
    QTableWidget::item {{padding:6px 8px;border-bottom:1px solid {line};}}
    QTableWidget::item:hover {{background:{hover};}}
    QTableWidget::item:selected {{background:{select};}}
    QTableWidget QComboBox {{padding:3px 7px;min-height:18px;margin:5px;}}
    QTableWidget QLineEdit {{padding:0;}}
    QHeaderView {{background:{card};}}
    QHeaderView::section {{background:{subtle};color:{muted};border:none;border-bottom:1px solid {line};padding:11px 8px;font-size:13px;font-weight:600;}}
    QProgressBar {{background:{line};border:none;border-radius:2px;max-height:4px;}}
    QProgressBar::chunk {{background:#5187ff;border-radius:2px;}}
    QToolTip {{background:{card};color:{ink};border:1px solid {line};padding:6px;}}
    QComboBox::drop-down {{width:18px;border:0;}}
    QCheckBox {{spacing:8px;}}
    QCheckBox::indicator {{width:16px;height:16px;}}
    QCheckBox::indicator:unchecked {{background:{card};border:1px solid {dim};border-radius:4px;}}
    QCheckBox::indicator:unchecked:hover {{border-color:{accent};}}
    QListWidget#navigation {{background:{card};border:1px solid {line};padding:5px;border-radius:10px;outline:none;}}
    QListWidget#navigation::item {{padding:12px 9px;border-radius:6px;margin:2px;}}
    QListWidget#navigation::item:hover {{background:{hover};}}
    QListWidget#navigation::item:selected {{background:{select};color:{accent};font-weight:600;}}
    QFrame#selectedAnime {{background:{card};border:2px solid #4878de;border-radius:11px;}}
    QToolButton#appearance {{background:{card};padding:10px;border-radius:10px;border:2px solid {line};font-weight:600;}}
    QToolButton#appearance:hover {{border-color:{dim};}}
    QToolButton#appearance:checked {{border-color:#5182ee;color:{accent};background:{select};}}
    QMenu {{padding:5px;border:1px solid {line};}}
    QMenu::item {{padding:9px 20px;}}
    QMenu::item:disabled {{color:{dim};}}
    QMenu::item:selected {{background:{select};}}
    QListWidget#covers {{background:{bg};border:0;outline:none;}}
    QScrollBar:vertical {{background:{subtle};width:10px;}}
    QScrollBar::handle:vertical {{background:{line};border-radius:4px;min-height:30px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    """)
    for b in w.findChildren(W.QPushButton):
        key = b.property("symbol")
        if key:
            b.setIcon(
                G.QIcon(glyph(key, "#ffffff" if b.objectName() == "primary" else ink))
            )
    w.drop_icon.setPixmap(glyph("folder", accent, 46))
    w.ink = ink
    w.muted = muted
    w.path.setIcon(G.QIcon(glyph("folder", muted)))
    w.inspector.setStyleSheet(f"QLabel#small {{color:{muted};}}")


def emphasize(w, control, primary, symbol, text):
    kind = "primary" if primary else ""
    if control.objectName() != kind:
        control.setObjectName(kind)
        control.style().unpolish(control)
        control.style().polish(control)
    control.setText(" " + text if text else "")
    if text:
        control.setAccessibleName(text.replace("&&", "&"))
    control.setProperty("symbol", symbol)
    control.setIcon(G.QIcon(glyph(symbol, "#ffffff" if primary else w.ink)))


class PathButton(W.QPushButton):
    def __init__(self, fn):
        super().__init__()
        self.setObjectName("path")
        self.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        self.setCursor(C.Qt.PointingHandCursor)
        self.clicked.connect(fn)
        self.path = ""

    def show_path(self, value):
        self.path = value
        self.setToolTip("Choose output folder\n" + value)
        self.setAccessibleName("Output folder " + value)
        self.update_text()

    def update_text(self):
        text = self.fontMetrics().elidedText(
            self.path, C.Qt.ElideMiddle, max(0, self.width() - 36)
        )
        self.setText(" " + text.replace("&", "&&"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_text()


class StatusDelegate(W.QStyledItemDelegate):
    def __init__(self, w):
        super().__init__(w.grid)
        self.window = w

    def paint(self, p, opt, index):
        style = W.QStyleOptionViewItem(opt)
        self.initStyleOption(style, index)
        text = style.text
        style.text = ""
        style.widget.style().drawControl(
            W.QStyle.CE_ItemViewItem, style, p, style.widget
        )
        p.save()
        p.setRenderHint(G.QPainter.Antialiasing)
        red, green, blue, amber = self.window.tones
        ink = G.QColor(
            {
                "Ready": green,
                "Confirmed": green,
                "Merged": blue,
                "Error": red,
                "Review": amber,
            }.get(text, self.window.muted)
        )
        fill = G.QColor(ink)
        fill.setAlpha(29)
        font = opt.font
        font.setPixelSize(12)
        font.setWeight(G.QFont.DemiBold)
        p.setFont(font)
        area = C.QRect(
            opt.rect.x() + 8,
            opt.rect.center().y() - 11,
            min(opt.rect.width() - 12, p.fontMetrics().horizontalAdvance(text) + 20),
            24,
        )
        p.setPen(C.Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(area, 7, 7)
        p.setPen(ink)
        p.drawText(
            area,
            C.Qt.AlignCenter,
            p.fontMetrics().elidedText(text, C.Qt.ElideRight, area.width() - 6),
        )
        p.restore()
