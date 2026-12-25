import re

import numpy as np

from anichapters.media.media import run
from anichapters.core.season import Hit


def continuous_dialogue(path, until, theme_ms):

    data = run(
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-i",
        path,
        "-t",
        str(until / 1000),
        "-map",
        "0:s:m:language:eng",
        "-c:s",
        "srt",
        "-f",
        "srt",
        "pipe:1",
        timeout=15,
    )
    return dialogue_times(data, until, theme_ms)


def dialogue_times(data, until, theme_ms):
    def ms(h, m, s, f):
        return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(f)

    stamps = re.findall(
        rb"(?m)^(\d\d):(\d\d):(\d\d),(\d{3}) --> (\d\d):(\d\d):(\d\d),(\d{3})", data
    )
    last = 0
    count = 0
    gap = 0
    for v in stamps:
        start, end = ms(*v[:4]), ms(*v[4:])
        if end - start < 350 or end - start > 10500 or start >= until:
            continue
        gap = max(gap, start - last)
        last = max(last, end)
        count += 1
    return count >= until / 12500 and max(gap, until - last) < min(
        58000, theme_ms * 0.68
    )


def credit_frames(path, start, length):

    raw = run(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-ss",
        str(start / 1000),
        "-threads",
        "2",
        "-skip_frame",
        "nokey",
        "-i",
        path,
        "-t",
        str(length / 1000),
        "-map",
        "0:v:0",
        "-an",
        "-sn",
        "-vf",
        "scale=192:108",
        "-fps_mode",
        "vfr",
        "-pix_fmt",
        "gray",
        "-frames:v",
        "120",
        "-f",
        "rawvideo",
        "pipe:1",
        timeout=20,
    )
    frames = np.frombuffer(raw, "u1").reshape(-1, 108, 192)
    if len(frames) < 5:
        return False
    dark = (frames < 28).mean(axis=(1, 2))
    bright = (frames > 55).mean(axis=(1, 2))
    rows = ((frames > 55).sum(axis=2) > 2).sum(axis=1)
    visible = (dark > 0.82) & (bright > 0.003) & (bright < 0.16) & (rows >= 8)
    return np.mean(visible) >= 0.78 and np.std(bright) > 0.003


def credit_hit(e, tail, outro, reference_ms):

    if not 45000 <= reference_ms <= 180000 or not tail.origin <= outro < e.duration:
        return None
    start = (outro - tail.origin) // 100
    stop = min(len(tail.features), start + int(reference_ms * 1.22 / 100))
    x = tail.features[start:stop]
    quiet = np.flatnonzero(np.linalg.norm(x, axis=1) < 0.01)
    for group in np.split(quiet, np.flatnonzero(np.diff(quiet) > 1) + 1):
        if len(group) < 9:
            continue
        n = int(group[0])
        length = n * 100
        if not reference_ms * 0.82 <= length <= reference_ms * 1.18:
            continue
        if not 0 <= e.duration - outro - length <= min(240000, e.duration * 0.16):
            continue

        consistency = np.einsum("ij,ij->i", x[1:n, :48], x[: n - 1, :48])
        if np.median(consistency) < 0.80 or np.mean(consistency > 0.50) < 0.94:
            continue
        if credit_frames(e.path, outro, length):
            return Hit(
                outro,
                tail.origin + (start + n) * 100,
                90,
                "credits",
                title="Audio and visual credits",
            )
    return None


def find_credits(e, tail, reference_ms, check):
    if tail is None or not 45000 <= reference_ms <= 180000:
        return None
    quiet = np.linalg.norm(tail.features, axis=1) < 0.01
    edges = np.flatnonzero(np.diff(np.r_[False, quiet, False])).reshape(-1, 2)
    candidates = []
    for start, stop in edges:
        if stop - start < 4:
            continue
        onset = tail.origin + int(stop) * 100
        if onset < e.duration * 0.72 or onset + reference_ms * 0.82 >= e.duration:
            continue
        if e.duration - onset > reference_ms * 1.18 + min(240000, e.duration * 0.16):
            continue
        check()
        hit = credit_hit(e, tail, onset, reference_ms)
        if hit:
            candidates.append(hit)
            if len(candidates) > 1:
                return None
    return candidates[0] if candidates else None


def special_checks(e, tail, scanned_ms, lengths, check):
    if e.duration < 1200000 or (e.op and e.ed):
        return
    try:
        check()
        if not e.ed and "ED" not in e.absent and len(lengths["ED"]) == 1:
            check()
            e.ed = find_credits(e, tail, lengths["ED"][0], check)
        if e.op or "OP" in e.absent or not e.ed or e.ed.score < 85:
            return
        if e.ed.source not in ("theme", "credits") or e.ed.start < e.duration * 0.72:
            return
        if scanned_ms < min(900000, e.duration * 0.58) - 500 or len(lengths["OP"]) != 1:
            return
        ms = lengths["OP"][0]
        check()
        if 65000 <= ms <= 125000 and continuous_dialogue(e.path, scanned_ms, ms):
            e.absent.append("OP")
            e.omitted = ["OP"]
    except InterruptedError:
        raise
    except (ValueError, OSError, RuntimeError, KeyError, TypeError):
        return
