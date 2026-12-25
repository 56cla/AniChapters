import hashlib
import re
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
BUILD = Path(next((arg for arg in sys.argv[1:] if not arg.startswith("-")), "build/linux")).resolve()
BUILD.mkdir(exist_ok=True, parents=True)
WHEELS = BUILD / "wheels"
VERSION = re.search(r'^VERSION = "([^"]+)"', (ROOT / "src/anichapters/core/project.py").read_text("utf8"), re.M)[1]
OUTPUT = BUILD / f"AniChapters-{VERSION}-x86_64.AppImage"
SITE = "python/lib/python3.12/site-packages/"
PYTHON_URL = "https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.12.16%2B20261211-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
RUNTIME_URL = "https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64"


def download(name, url, digest):
    path = BUILD / name
    if not path.exists():
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(
                f"Upstream {name} changed. Check the new release and digest before rebuilding."
            )
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Bad digest for {name}")
    return path


def qt_files():

    base = WHEELS / "PySide6"
    lib = base / "Qt/lib"
    pending = [
        base / f"Qt{k}.abi3.so"
        for k in ("Widgets", "Core", "Gui", "Multimedia", "Network")
    ]
    pending.extend(base.glob("libpyside*.so.*"))
    plugins = base / "Qt/plugins"
    for sub in (
        "multimedia",
        "platforms",
        "imageformats",
        "tls",
        "platforminputcontexts",
        "xcbglintegrations",
        "wayland-*-client",
        "wayland-shell-integration",
    ):
        pending.extend(plugins.glob(sub + "/*.so"))
    seen = set()
    external = set()
    while pending:
        f = pending.pop()
        if f in seen or f.name=="libqtiff.so":
            continue
        seen.add(f)
        with f.open("rb") as handle:
            elf = ELFFile(handle)
            for dep in elf.get_section_by_name(".dynamic").iter_tags("DT_NEEDED"):
                if (lib / dep.needed).is_file():
                    pending.append(lib / dep.needed)
                elif (
                    not (base / dep.needed).exists()
                    and not (WHEELS / "shiboken6" / dep.needed).exists()
                ):
                    external.add(dep.needed)
    missing = [
        s
        for s in external
        if s.startswith(("libQt", "libpyside", "libav", "libicu", "libshiboken"))
    ]
    if missing:
        raise RuntimeError(f"Unresolved Qt libraries: {missing}")
    print(f"Qt payload: {len(seen)} libraries and extensions")
    return seen


def put(tar, name, data, mode=0o644):
    if isinstance(data, str):
        data = data.encode()
    item = tarfile.TarInfo(name)
    item.mode = mode
    item.size = len(data)
    tar.addfile(item, io.BytesIO(data))


def stage(tar, python):
    with tarfile.open(python, "r:gz") as py:
        for m in py:
            if m.isdir() or m.name.startswith(
                (
                    "python/include/",
                    "python/share/",
                    "python/lib/python3.12/site-packages/",
                )
            ):
                continue
            if m.name.startswith("python/bin/") and m.name != "python/bin/python3.12":
                continue
            if "/__pycache__/" in m.name:
                continue
            tar.addfile(m, py.extractfile(m) if m.isfile() else None)
    qt = qt_files()
    for f in WHEELS.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(WHEELS)
        if (
            rel.parts[0] in ("bin", ".lock")
            or "tests" in rel.parts
            or "__pycache__" in rel.parts
        ):
            continue
        if rel.parts[0] == "PySide6" and f not in qt:
            if rel.parts[1] == "Qt" or f.suffix not in (".py", ".zip"):
                continue
        put(tar, SITE + rel.as_posix(), f.read_bytes())
    for f in [
        ROOT / "main.py",
        *(ROOT / "src/anichapters").rglob("*.py"),
        ROOT / "README.md",
        ROOT / "database/supabase/supabase_setup.sql",
        ROOT / "LICENSE",
    ]:
        if f.name == "supabase_config.py" or f.name.startswith("."):
            continue
        put(tar, "app/" + f.relative_to(ROOT).as_posix(), f.read_bytes())
    put(
        tar,
        "AppRun",
        """#!/bin/sh
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "$base" = /opt/anichapters ]; then export ANICHAPTERS_FORMAT=deb; else export ANICHAPTERS_FORMAT=appimage; fi
export PYTHONHOME="$base/python"
unset PYTHONPATH PYTHONSTARTUP
export PATH="$base/python/bin:$PATH"
export QT_PLUGIN_PATH="$base/python/lib/python3.12/site-packages/PySide6/Qt/plugins"
exec "$base/python/bin/python3.12" -B -s "$base/app/main.py" "$@"
""",
        0o755,
    )
    put(
        tar,
        "AniChapters.desktop",
        """[Desktop Entry]
Name=AniChapters
Comment=Detect, review and merge anime chapters
Type=Application
Exec=AppRun %F
Icon=AniChapters
Categories=AudioVideo;Video;
Terminal=false
""",
    )
    icon = (ROOT / "assets/icons/app_icon_256.png").read_bytes()
    put(tar, "app/assets/icons/app_icon_256.png", icon)
    put(tar, "AniChapters.png", icon)
    put(tar, ".DirIcon", icon)


def prepare():
    python = download(
        "python.tgz",
        PYTHON_URL,
        "cd332a11067f6b347839bc5f88a350b0bc00437a1e1db7629d66e03a7d4fba56",
    )
    if not all((WHEELS / name).exists() for name in ("PySide6", "numpy", "requests", "rapidfuzz", "watchdog")):
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--python",
                sys.executable,
                "--python-platform",
                "x86_64-manylinux_2_35",
                "--only-binary",
                ":all:",
                "--target",
                str(WHEELS),
                "pyside6==6.10.3",
                "numpy==2.5.5",
                "requests==2.34.2",
                "rapidfuzz==4.0.1",
                "watchdog==7.1.1",
            ],
            check=True,
        )
    with tarfile.open(BUILD / "root.tar", "w", format=tarfile.GNU_FORMAT) as tar:
        stage(tar, python)


def build():
    runtime = download(
        "runtime",
        RUNTIME_URL,
        "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46",
    )
    prepare()
    with (BUILD / "root.tar").open("rb") as src:
        subprocess.run(
            [
                "mksquashfs",
                "-",
                "payload.sqfs",
                "-tar",
                "-noappend",
                "-all-root",
                "-no-progress",
                "-comp",
                "gzip",
                "-processors",
                "4",
            ],
            cwd=BUILD,
            stdin=src,
            check=True,
        )
    with OUTPUT.open("wb") as out:
        for p in (runtime, BUILD / "payload.sqfs"):
            with p.open("rb") as part:
                shutil.copyfileobj(part, out)
    OUTPUT.chmod(0o755)
    listing = subprocess.check_output(
        ["unsquashfs", "-offset", str(runtime.stat().st_size), "-ll", OUTPUT.name],
        cwd=BUILD,
    )
    for entry in (
        b"/AppRun",
        b"/python/bin/python3.12",
        b"/app/main.py",
        b"/app/assets/icons/app_icon_256.png",
        b"libffmpegmediaplugin.so",
        b"QtWidgets.abi3.so",
    ):
        if entry not in listing:
            raise RuntimeError(f"Missing {entry}")
    print(OUTPUT)


if __name__ == "__main__":
    prepare() if "--stage" in sys.argv else build()
