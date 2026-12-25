from pathlib import Path
import json
import os
import re
import tempfile
from xml.etree import ElementTree as ET

from anichapters.core.timestamps import ms_to_mkv_timestamp

ISO = {".mp4", ".mov", ".m4v"}
REPLACEABLE = ISO | {".mkv"}
INPUTS = REPLACEABLE | {
    ".avi",
    ".webm",
    ".m2ts",
    ".ts",
    ".mts",
    ".mpg",
    ".mpeg",
    ".flv",
    ".wmv",
}


def can_replace(path):
    return Path(path).suffix.lower() in REPLACEABLE


def inspect(path):
    from anichapters.media.media import run

    for attempt in range(2):
        data = run(
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,codec_name,codec_tag_string,width,height,channels,sample_rate:"
            "chapter=start_time:chapter_tags=title:format=duration",
            "-of", "json", path,
        )
        try:
            info = json.loads(data)
            break
        except json.JSONDecodeError:
            if attempt:
                raise ValueError("Could not verify media. The original was left unchanged.")
    tracks = []
    for stream in info["streams"]:
        if stream["codec_type"] == "data":
            if stream.get("codec_tag_string") == "text" and info.get("chapters"):
                continue
            raise ValueError(
                "Extra data track detected. The original was left unchanged."
            )
        tracks.append(
            tuple(
                stream.get(k)
                for k in (
                    "codec_type",
                    "codec_name",
                    "width",
                    "height",
                    "channels",
                    "sample_rate",
                )
            )
        )
    chapters = [
        (round(float(c["start_time"]) * 1000), c.get("tags", {}).get("title", ""))
        for c in info.get("chapters", [])
    ]
    return tracks, chapters, round(float(info["format"]["duration"]) * 1000)


def xml_backup(rows):
    root = ET.Element("Chapters")
    edition = ET.SubElement(root, "EditionEntry")
    for t, title in rows:
        node = ET.SubElement(edition, "ChapterAtom")
        ET.SubElement(node, "ChapterTimeStart").text = ms_to_mkv_timestamp(t)
        ET.SubElement(
            ET.SubElement(node, "ChapterDisplay"), "ChapterString"
        ).text = title
    return ET.tostring(root, encoding="utf8")


def remux(video, target, expected, check, progress, replace=False):
    from anichapters.media.media import run, atomic, unique

    original = video.stat()
    tracks, old, duration = inspect(video)
    if not any(t[0] == "video" for t in tracks):
        raise ValueError("No video stream")
    lines = [";FFMETADATA1"]
    for i, (start, title) in enumerate(expected):
        end = expected[i + 1][0] if i + 1 < len(expected) else duration
        if not 0 <= start < end:
            raise ValueError("Invalid chapter boundaries")
        if "\n" in title or "\r" in title:
            raise ValueError("Chapter names must fit on one line")
        escaped = re.sub(r"([\\;=#])", r"\\\1", title)
        lines.extend(
            [
                "[CHAPTER]",
                "TIMEBASE=1/1000",
                f"START={start}",
                f"END={end}",
                "title=" + escaped,
            ]
        )
    meta = target.with_name("timings.ffmeta")
    meta.write_text("\n".join(lines) + "\n", encoding="utf8")
    check()
    progress(15)
    opts = (
        ["-f", "mov" if video.suffix.lower() == ".mov" else "mp4"]
        if replace
        else ["-f", "matroska"]
    )
    run(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-n",
        "-i",
        video,
        "-f",
        "ffmetadata",
        "-i",
        meta,
        "-map",
        "0",
        "-map",
        "-0:d?",
        "-map_metadata",
        "0",
        "-map_chapters",
        "1",
        "-c",
        "copy",
        *opts,
        target,
        timeout=7200,
    )
    check()
    progress(90)
    new, actual, length = inspect(target)
    if new != tracks or abs(length - duration) > 180 or actual != expected:
        raise ValueError(
            "Tracks, duration or chapters did not match. Source unchanged."
        )
    if not replace:
        return
    backup = unique(str(video) + ".before.xml")
    atomic(backup, xml_backup(old))
    check()
    current = video.stat()
    if (original.st_size, original.st_mtime_ns) != (
        current.st_size,
        current.st_mtime_ns,
    ):
        raise ValueError("Source changed while merging. Please analyze again.")
    os.replace(target, video)
    return backup


def replace_iso(video, expected, check=lambda: None, progress=lambda _: None):
    import shutil

    if shutil.disk_usage(video.parent).free < video.stat().st_size + 8 * 1024**2:
        raise OSError("Not enough free space for a temporary video.")
    with tempfile.TemporaryDirectory(dir=video.parent) as scratch:
        return remux(
            video,
            Path(scratch) / ("output" + video.suffix),
            expected,
            check,
            progress,
            True,
        )
