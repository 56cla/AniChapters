from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from xml.etree import ElementTree as ET
import numpy as np

from anichapters.core.season import RATE, Window, fingerprint
from anichapters.core.timestamps import timestamp_to_ms


def tool(name):
    exe = name + (".exe" if sys.platform == "win32" else "")
    root = (
        Path(sys.executable if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3] / "main.py")
        .resolve()
        .parent
    )
    for folder in [
        root,
        root / "bin",
        Path(os.environ.get("ProgramFiles", "/usr")) / "MKVToolNix",
    ]:
        if (folder / exe).is_file():
            return str(folder / exe)
    return shutil.which(name)


def run(name, *args, timeout=120):
    binary = tool(name)
    if not binary:
        raise RuntimeError(f"Missing {name}. Install it or put it beside AniChapters.")
    result = subprocess.run(
        [binary, *map(str, args)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=timeout,
    )
    if result.returncode:
        raise RuntimeError(
            f"{name} ({result.returncode}) "
            + (result.stderr or result.stdout).decode(errors="replace")[-600:]
        )
    return result.stdout


@dataclass(frozen=True)
class Track:
    index: int
    language: str
    title: str
    default: bool

    @property
    def label(self):
        return f"#{self.index}  {self.language.upper()}   {self.title}".strip()


def probe(path):
    info = json.loads(
        run(
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            path,
            timeout=25,
        )
    )
    tracks = []
    for s in info["streams"]:
        if s["codec_type"] != "audio":
            continue
        tags = s.get("tags", {})
        tracks.append(
            Track(
                s["index"],
                tags.get("language", "und"),
                tags.get("title", s["codec_name"]),
                bool(s.get("disposition", {}).get("default")),
            )
        )
    if not tracks:
        raise ValueError("No audio tracks")
    duration = round(float(info["format"]["duration"]) * 1000)
    if duration <= 0:
        raise ValueError("Unknown duration")
    return duration, tracks


def choose(tracks, index=None):
    if index is not None:
        for t in tracks:
            if t.index == index:
                return t
        raise ValueError("Selected track no longer exists")

    def priority(t):
        name = t.title.lower()
        return (
            "commentary" not in name,
            t.language.lower() in ("ja", "jpn", "jp")
            or "japanese" in name
            or "日本語" in name,
            t.default,
        )

    return max(tracks, key=priority)


def window(path, index, start, duration):
    data = run(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-ss",
        f"{start / 1000:.3f}",
        "-i",
        path,
        "-map",
        f"0:{index}",
        "-t",
        f"{duration / 1000:.3f}",
        "-vn",
        "-ac",
        "1",
        "-ar",
        RATE,
        "-f",
        "f32le",
        "pipe:1",
    )
    if not data:
        raise ValueError("Empty audio stream")
    return Window(start, fingerprint(np.frombuffer(data, dtype="<f4")))


def extract(path, index, duration, workers=1, compact=False):
    head = min(185000 if compact else 360000, duration // 2)
    tail = min(310000 if compact else 420000, duration // 2)
    if workers > 1:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(window, path, index, 0, head)
            last = window(path, index, duration - tail, tail)
            return first.result(), last
    return (window(path, index, 0, head), window(path, index, duration - tail, tail))


def audio_id(windows):
    h = hashlib.sha256()
    for w in windows:
        h.update(np.rint(w.features * 100).astype("i1").tobytes())
    return h.hexdigest()


def atomic(path, data):
    path = Path(path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fd:
            tmp = Path(fd.name)
            fd.write(data)
        tmp.replace(path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def chapter_xml(path):
    raw = run("mkvextract", path, "chapters")
    if raw.strip():
        ET.fromstring(raw)
    return raw


def unique(path):
    p = Path(path)
    i = 1
    while p.exists():
        i += 1
        p = Path(path).with_name(f"{Path(path).stem} ({i}){Path(path).suffix}")
    return p


def chapter_count(data):
    return len(ET.fromstring(data).findall(".//ChapterAtom")) if data.strip() else 0


def chapter_entries(data):

    return (
        [
            (
                timestamp_to_ms(node.findtext("ChapterTimeStart", "")),
                node.findtext("ChapterDisplay/ChapterString", ""),
            )
            for node in ET.fromstring(data).findall(".//ChapterAtom")
        ]
        if data.strip()
        else []
    )


def verify_chapters(path, expected):
    if tool("mkvextract"):
        actual = chapter_entries(chapter_xml(path))
    else:
        raw = run("ffprobe", "-v", "error", "-show_chapters", "-of", "json", path)
        actual = [
            (round(float(c["start_time"]) * 1000), c.get("tags", {}).get("title", ""))
            for c in json.loads(raw).get("chapters", [])
        ]
    if expected != actual:
        raise RuntimeError(
            "Chapter verification failed. Check the chapter names and times."
        )


def copy_mkv(video, temp, xml, check, progress):

    size = max(1, video.stat().st_size)
    last = 0
    with video.open("rb") as src, temp.open("xb") as dst:
        while chunk := src.read(4 * 1024**2):
            check()
            dst.write(chunk)
            value = min(90, 90 * dst.tell() // size)
            if value > last:
                progress(value)
                last = value
    check()
    run("mkvpropedit", temp, "--chapters", xml)


def merge(video, xml, folder=None, *, check=lambda: None, progress=lambda value: None):

    video = Path(video).resolve(strict=True)
    xml = Path(xml).resolve(strict=True)
    expected = chapter_entries(xml.read_bytes())
    if not expected:
        raise ValueError("Empty chapter list")
    if folder is not None:
        output = unique(Path(folder) / f"{video.stem} chapters.mkv")
        before = video.stat()
        check()
        with tempfile.TemporaryDirectory(dir=folder) as scratch:
            temp = Path(scratch) / "output.mkv"
            if video.suffix.lower() == ".mkv" and tool("mkvpropedit"):
                try:
                    copy_mkv(video, temp, xml, check, progress)
                except RuntimeError:
                    if not tool("mkvmerge"):
                        raise
                    temp.unlink(missing_ok=True)
            if not temp.exists():
                check()
                try:
                    run(
                        "mkvmerge",
                        "-o",
                        temp,
                        "--chapters",
                        xml,
                        "--no-chapters",
                        video,
                        timeout=7200,
                    )
                except RuntimeError:
                    if video.suffix.lower() == ".mkv":
                        raise
                    from anichapters.media.containers import remux

                    temp.unlink(missing_ok=True)
                    remux(video, temp, expected, check, progress)
            check()
            progress(95)
            verify_chapters(temp, expected)
            after = video.stat()
            if (after.st_size, after.st_mtime_ns) != (
                before.st_size,
                before.st_mtime_ns,
            ):
                raise RuntimeError("Video changed during the merge. Analyze it again.")
            check()
            if output.exists():
                raise FileExistsError(output)
            if sys.platform == "win32":
                temp.rename(output)
            else:
                try:
                    os.link(temp, output)
                except FileExistsError:
                    raise
                except OSError:
                    with output.open("xb"):
                        pass
                    try:
                        temp.replace(output)
                    except OSError:
                        output.unlink(missing_ok=True)
                        raise
        return output
    from anichapters.media.containers import ISO, replace_iso

    if video.suffix.lower() in ISO:
        return replace_iso(video, expected, check, progress)
    if video.suffix.lower() != ".mkv":
        raise ValueError("This format requires a new MKV copy.")
    before = chapter_xml(video)
    backup = unique(str(video) + ".before.xml")
    atomic(backup, before or b"<Chapters/>")
    try:
        run("mkvpropedit", video, "--chapters", xml)
        verify_chapters(video, expected)
    except Exception:
        restore(video, backup)
        raise
    return backup


def restore(video, backup):
    src = Path(backup)
    target = Path(video).resolve(strict=True)
    if (
        src.resolve().parent != target.parent
        or not src.name.startswith(target.name + ".before")
        or src.suffix != ".xml"
    ):
        raise ValueError("Choose a chapter backup for this video")
    data = src.read_bytes()
    from anichapters.media.containers import ISO, replace_iso

    if target.suffix.lower() in ISO:
        return replace_iso(target, chapter_entries(data))
    run("mkvpropedit", target, "--chapters", src if chapter_count(data) else "")
