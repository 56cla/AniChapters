from pathlib import Path
import re
import sqlite3
from contextlib import closing
from anichapters.core.project import HOME


def stamp(path):
    s = path.stat()
    return f"{s.st_dev}:{s.st_ino}:{s.st_size}:{s.st_mtime_ns}"


def register(path, kind):
    if not path:
        return
    try:
        path = Path(path).absolute()
        HOME.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(HOME / "outputs.sqlite")) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS outputs(path TEXT PRIMARY KEY, kind TEXT, stamp TEXT)")
            db.execute("INSERT OR REPLACE INTO outputs VALUES(?,?,?)", (str(path), kind, stamp(path)))
    except (OSError, sqlite3.Error):
        return


def inventory(videos):
    groups = {k: {} for k in ("cache", "exports", "backups")}
    def include(p, kind, expected=None):
        try:
            if p.is_file() and not p.is_symlink() and (not expected or stamp(p) == expected):
                groups[kind][p] = (stamp(p), p.stat().st_size)
        except OSError:
            pass

    for folder, extensions in (("references", (".ogg", ".webm", ".part")), ("catalog", (".json",)), ("covers", (".img",))):
        root = HOME / folder
        if not root.is_dir() or root.is_symlink() or getattr(root, "is_junction", lambda: False)():
            continue
        for p in root.iterdir():
            if p.suffix.lower() in extensions:
                include(p, "cache")
    known = set()
    if (HOME / "outputs.sqlite").is_file():
        with closing(sqlite3.connect(HOME / "outputs.sqlite")) as db:
            for name, kind, token in db.execute("SELECT path,kind,stamp FROM outputs"):
                p = Path(name)
                known.add(p)
                if kind in ("exports", "backups") and p.suffix.lower() == ".xml":
                    include(p, kind, token)
    folders = {}
    for video in videos:
        p = Path(video).absolute()
        if not p.parent.is_dir():
            continue
        if p.parent not in folders:
            folders[p.parent] = list(p.parent.glob("*.xml"))
        for base, kind in ((p.stem + "_chapters", "exports"), (p.name + ".before", "backups")):
            for item in folders[p.parent]:
                if item not in known and re.fullmatch(re.escape(base) + r"(?: \(\d+\))?\.xml", item.name):
                    include(item, kind)
    return groups


def remove_files(items):
    removed, failed = [], []
    for p, (token, size) in items.items():
        try:
            if p.is_symlink() or stamp(p) != token:
                failed.append(p)
                continue
            p.unlink()
            removed.append(p)
        except OSError:
            failed.append(p)
    if removed and (HOME / "outputs.sqlite").is_file():
        with closing(sqlite3.connect(HOME / "outputs.sqlite")) as db, db:
            db.executemany("DELETE FROM outputs WHERE path=? AND stamp=?", [(str(p), items[p][0]) for p in removed])
    return removed, failed


def clear_dialog(window):
    from PySide6 import QtWidgets as W
    from anichapters.core.analyzer import reference_features
    if window.worker:
        return window.warn("Wait for the current task to finish.")
    try:
        groups = inventory(e.path for e in window.episodes)
    except (sqlite3.Error, OSError) as error:
        return window.warn(str(error))
    dialog = W.QDialog(window)
    dialog.setWindowTitle("Clear cache & XML files")
    dialog.resize(570, 410)
    layout = W.QVBoxLayout(dialog)
    label = W.QLabel("Select files to remove. Review the paths below before deleting. Videos, settings and confirmed timings are kept.")
    label.setWordWrap(True)
    layout.addWidget(label)
    boxes = {}
    for kind, title in (("cache", "Theme downloads, covers and catalog"), ("exports", "Exported chapters (.xml)"), ("backups", "Restore backups (.before.xml)")):
        items = groups[kind]
        size = sum(i[1] for i in items.values())
        box = boxes[kind] = W.QCheckBox(f"{title}   ·   {len(items)} files   ·   {size/1048576:.2f} MB")
        box.setChecked(kind == "cache")
        box.setEnabled(bool(items) or kind == "cache")
        layout.addWidget(box)
    count, verified = window.db.stats()
    automatic = W.QCheckBox(f"Clear {count - verified} automatic results and audio index (keep {verified} confirmed)")
    layout.addWidget(automatic)
    paths = W.QPlainTextEdit()
    paths.setReadOnly(True)
    layout.addWidget(paths)
    buttons = W.QDialogButtonBox(W.QDialogButtonBox.Cancel)
    clear = buttons.addButton("Clear selected", W.QDialogButtonBox.AcceptRole)
    layout.addWidget(buttons)
    selected = {}
    def refresh():
        selected.clear()
        for kind, box in boxes.items():
            if box.isChecked():
                selected.update(groups[kind])
        paths.setPlainText("\n".join(map(str, selected)) or "No files selected. In-memory theme data can still be cleared.")
        clear.setEnabled(bool(selected) or boxes["cache"].isChecked() or automatic.isChecked())
    for box in boxes.values():
        box.toggled.connect(refresh)
    automatic.toggled.connect(refresh)
    refresh()
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    if not dialog.exec() or window.worker:
        return
    if boxes["exports"].isChecked() or boxes["backups"].isChecked():
        if not window.ask(f"Permanently delete the {len(selected)} selected files? Deleted XML exports and backups cannot be restored."):
            return
    if boxes["cache"].isChecked():
        reference_features.cache_clear()
    try:
        removed, failed = remove_files(selected)
        cleared = window.db.clear_automatic() if automatic.isChecked() else 0
        if automatic.isChecked():
            total, confirmed = window.db.stats()
            window.stats.setText(f"     {total} cached    ·    {confirmed} confirmed")
    except sqlite3.Error as exc:
        return window.warn(str(exc))
    message = f"Removed {len(removed)} files and {cleared} automatic results. Skipped {len(failed)}."
    window.log(message)
    if failed:
        window.warn(message + "\n" + "\n".join(map(str, failed[:5])))
    else:
        W.QMessageBox.information(window, "Cleanup complete", message)
