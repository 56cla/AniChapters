import copy
import io
import sys
import tarfile
from pathlib import Path, PurePosixPath

from build_appimage import BUILD, ROOT, VERSION, prepare, put


def member(ar, name, content):
    header = f"{name + '/':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(content):<10}`\n"
    ar.write(header.encode("ascii"))
    ar.write(content)
    if len(content) % 2:
        ar.write(b"\n")


def add_directories(dest, paths):
    directories = {parent for path in paths for parent in PurePosixPath(path).parents}
    for path in sorted(directories, key=lambda p: (len(p.parts), p.as_posix())):
        entry = tarfile.TarInfo("./" if path == PurePosixPath(".") else f"./{path}/")
        entry.type = tarfile.DIRTYPE
        entry.mode = 0o755
        entry.uname = entry.gname = "root"
        dest.addfile(entry)


def build_deb():
    if "--reuse" not in sys.argv:
        prepare()
    payload = BUILD / "data.tar.gz"
    installed = 0
    seen = set()
    desktop = None
    with tarfile.open(BUILD / "root.tar") as bundle, tarfile.open(
        payload, "w:gz", compresslevel=6, format=tarfile.GNU_FORMAT
    ) as dest:
        paths = [
            "usr/bin/anichapters",
            "usr/share/applications/anichapters.desktop",
            "usr/share/icons/hicolor/256x256/apps/AniChapters.png",
            "usr/share/doc/anichapters/copyright",
        ]
        for entry in bundle.getmembers():
            if PurePosixPath(entry.name).is_absolute() or ".." in PurePosixPath(entry.name).parts:
                raise ValueError(entry.name)
            paths.append("opt/anichapters/" + entry.name)
        add_directories(dest, paths)
        for entry in bundle:
            if entry.isdir():
                continue
            path = Path(entry.name)
            if path.is_absolute() or ".." in path.parts or entry.name in seen:
                raise ValueError(entry.name)
            seen.add(entry.name)
            if entry.name == "AniChapters.desktop":
                desktop = bundle.extractfile(entry).read().decode("utf8")
            new = copy.copy(entry)
            new.name = "./opt/anichapters/" + entry.name
            if entry.islnk():
                new.linkname = "./opt/anichapters/" + entry.linkname
            new.uid = new.gid = new.mtime = 0
            new.uname = new.gname = "root"
            if entry.isfile():
                new.mode = 0o755 if entry.mode & 0o111 else 0o644
                installed += (entry.size + 1023) // 1024
            dest.addfile(new, bundle.extractfile(entry) if entry.isfile() else None)
        for item in ("app/src/anichapters/automation/watcher.py", "app/src/anichapters/automation/watch_history.py", "app/main.py", "AppRun"):
            if item not in seen:
                raise ValueError("Missing " + item)
        desktop = desktop.replace("Exec=AppRun", "Exec=/usr/bin/anichapters")
        put(dest, "./usr/bin/anichapters", '#!/bin/sh\nexec /opt/anichapters/AppRun "$@"\n', 0o755)
        put(dest, "./usr/share/applications/anichapters.desktop", desktop)
        put(dest, "./usr/share/icons/hicolor/256x256/apps/AniChapters.png",
            (ROOT / "assets/icons/app_icon_256.png").read_bytes())
        put(dest, "./usr/share/doc/anichapters/copyright", (ROOT / "LICENSE").read_bytes())
    version = VERSION.replace("-beta.", "~beta.")
    control = f"""Package: anichapters
Version: {version}
Section: video
Priority: optional
Architecture: amd64
Maintainer: AniChapters <56cla@users.noreply.github.com>
Homepage: https://github.com/56cla/AniChapters
Installed-Size: {installed + 512}
Depends: libc6 (>= 2.35), libstdc++6, libgcc-s1, libatomic1, libcrypt1, libgssapi-krb5-2, libwayland-cursor0, libwayland-egl1, libgl1, libopengl0, libegl1, libdbus-1-3, libglib2.0-0 | libglib2.0-0t64, libfontconfig1, libpulse0, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-xinerama0, libxcb-render-util0, libxcb-shape0, libxcb-sync1, libx11-xcb1, libxrender1, libxext6, libxi6, libxrandr2, libsm6, zlib1g, ca-certificates, ffmpeg, mkvtoolnix
Description: Detect and merge chapters in anime episodes
 Compare episode audio, match opening and ending themes, inspect
 boundaries and export XML or merge reviewed chapters into video files.
"""
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz", format=tarfile.GNU_FORMAT) as tar:
        put(tar, "./control", control)
    deb = BUILD / f"AniChapters-{VERSION}-amd64.deb"
    with deb.open("wb") as ar:
        ar.write(b"!<arch>\n")
        member(ar, "debian-binary", b"2.0\n")
        member(ar, "control.tar.gz", stream.getvalue())
        member(ar, "data.tar.gz", payload.read_bytes())
    print(deb)
    return deb


if __name__ == "__main__":
    build_deb()

