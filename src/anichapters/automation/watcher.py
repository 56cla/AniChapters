import os
import queue
import re
import sys
import time
from pathlib import Path
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer
from anichapters.media.containers import INPUTS
from anichapters.api.identify import hints, key, season
from anichapters.api.api_animethemes import suggest_title
from anichapters.automation.watch_history import history, media_key

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
ACTIONS = ["Notify only", "Import", "Import and analyze", "Full automation"]


def linux_startup(enabled):
    import os
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    target = config / "autostart" / "anichapters.desktop"
    if not enabled:
        target.unlink(missing_ok=True)
        return
    if os.environ.get("APPIMAGE"):
        args = [os.environ["APPIMAGE"]]
    elif os.environ.get("ANICHAPTERS_FORMAT") == "appimage":
        raise ValueError("Launch the original AppImage before enabling startup.")
    elif os.environ.get("ANICHAPTERS_FORMAT") == "deb":
        args = ["/usr/bin/anichapters"]
    else:
        args = [sys.executable, str(Path(__file__).resolve().parents[3] / "main.py")]
    def quote(value):
        if any(c in value for c in "\n\r\0"):
            raise ValueError("Invalid launcher path")
        value = value.replace("%", "%%")
        value = "".join("\\" + c if c in '\\`"$' else c for c in value)
        return '"' + value.replace("\\", "\\\\") + '"'
    cmd = " ".join(quote(str(arg)) for arg in args)
    target.parent.mkdir(parents=True, exist_ok=True)
    from anichapters.media.media import atomic
    atomic(target, ("[Desktop Entry]\nType=Application\nName=AniChapters\n"
                    "Terminal=false\nExec=" + cmd + " --background\n").encode("utf8"))



def startup(enabled):
    if sys.platform.startswith("linux"):
        return linux_startup(enabled)
    if sys.platform != "win32":
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
        if enabled:
            if not getattr(sys, "frozen", False):
                raise ValueError("Use the installed Windows app for startup.")
            winreg.SetValueEx(k, "AniChapters", 0, winreg.REG_SZ, f'"{sys.executable}" --background')
        else:
            try:
                winreg.DeleteValue(k, "AniChapters")
            except FileNotFoundError:
                pass


def writer_closed(path):
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes as win
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [win.LPCWSTR, win.DWORD, win.DWORD, win.LPVOID, win.DWORD, win.DWORD, win.HANDLE]
    create.restype = win.HANDLE
    handle = create(str(path), 0x80000000, 1, None, 3, 0x80, None)
    if handle == win.HANDLE(-1).value:
        return False
    kernel.CloseHandle(win.HANDLE(handle))
    return True


def trusted_name(path, root):
    p = Path(path)
    name, number, year = hints(p)
    if not name or not key(suggest_title(Path(p.name))) or not name.strip() or not key(name):
        return False
    if not re.search(r"\d", p.stem):
        return False
    folder = p.parent
    if folder != Path(root) and season(folder.name):
        if number and number != season(folder.name):
            return False
        if not suggest_title(Path(folder.name + ".mkv")):
            folder = folder.parent
    if folder == Path(root):
        return True
    parent, n, y = hints(Path(folder.name + ".mkv"))
    return key(name) == key(parent) and not (n and number and n != number or year and y and year != y)


def trusted_result(e):
    return bool(e.number and not e.reasons and e.origin == "AnimeThemes" and e.unchanged()
                and 1200000 <= e.duration <= 1800000 and e.op and e.ed
                and e.op.end < e.ed.start and e.op.start < e.duration * .5
                and e.ed.start > e.duration * .65 and e.duration - e.ed.end <= 180000
                and all(h.source == "theme" and h.score >= 95 and 45000 <= h.end-h.start <= 135000
                        for h in (e.op, e.ed)))


class Watch(FileSystemEventHandler):
    def __init__(self, root, records=None):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("Choose an existing watch folder.")
        self.events = queue.SimpleQueue()
        self.pending = {}
        self.records = records if records is not None else history
        self.observer = Observer()

    def start(self):
        self.observer.schedule(self, str(self.root), recursive=True)
        self.observer.start()

    def stop(self):
        if self.observer.is_alive():
            self.observer.stop()
            self.observer.join(2)

    def on_any_event(self, event):
        if event.event_type not in ("created", "moved"):
            return
        path = Path(event.dest_path or event.src_path)
        previous = Path(event.src_path) if event.event_type == "moved" and event.src_path else None
        if event.is_directory:
            if event.event_type in ("created", "moved"):
                for folder, dirs, names in os.walk(path):
                    dirs[:] = [d for d in dirs if not os.path.islink(Path(folder)/d) and not getattr(os.path, "isjunction", os.path.islink)(Path(folder)/d)]
                    for name in names:
                        child = Path(folder)/name
                        self.offer(child, previous / child.relative_to(path) if previous else None)
        else:
            self.offer(path, previous)

    def eligible(self, path):
        if path.suffix.lower() not in INPUTS or not path.is_relative_to(self.root):
            return False
        if any(x.startswith(".") or x.lower() == "chaptered" for x in path.relative_to(self.root).parts):
            return False
        return not re.search(r"(?i)(?:\.part|\.tmp|\.partial|\.download| chapters(?: \(\d+\))?)\.\w+$", path.name)

    def offer(self, path, previous=None):
        if self.eligible(path):
            self.events.put((path, previous))

    def ready(self, now=None):
        now = time.monotonic() if now is None else now
        while not self.events.empty():
            path, previous = self.events.get()
            if previous and previous.is_relative_to(self.root) and re.search(
                r"(?i) chapters(?: \(\d+\))?\.mkv$", previous.name
            ):
                continue
            if previous and self.eligible(previous):
                if previous not in self.pending:
                    continue
                del self.pending[previous]
            self.pending[path] = None
        found = []
        for path, old in list(self.pending.items()):
            try:
                st = path.stat()
                state = st.st_size, st.st_mtime_ns
                if not old or old[0] != state:
                    self.pending[path] = state, now
                elif state[0] and now - old[1] >= 30 and writer_closed(path) and path.resolve().is_relative_to(self.root):
                    if self.records.claim(media_key(path)):
                        found.append(str(path))
                    del self.pending[path]
            except FileNotFoundError:
                self.pending.pop(path, None)
            except OSError:
                continue
        return found


def roots(config):
    paths = config.get("watch_paths") or [config.get("watch_path")]
    selected = []
    for value in paths:
        if not value:
            continue
        path = Path(value).resolve()
        if any(path.is_relative_to(parent) for parent in selected):
            continue
        selected = [p for p in selected if not p.is_relative_to(path)]
        selected.append(path)
    return tuple(selected)


class LibraryWatch:
    def __init__(self, folders):
        self.folders = folders
        self.monitors = []

    def start(self):
        errors = []
        for folder in self.folders:
            try:
                monitor = Watch(folder)
                monitor.start()
                self.monitors.append(monitor)
            except (OSError, ValueError, RuntimeError) as ex:
                errors.append(f"{folder} • {ex}")
        return errors

    def ready(self):
        return list(dict.fromkeys(path for monitor in self.monitors for path in monitor.ready()))

    def stop(self):
        for monitor in self.monitors:
            monitor.stop()
        self.monitors.clear()
