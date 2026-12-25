from pathlib import Path
import sys
import numpy as np
from anichapters.media.media import run
from anichapters.core.season import RATE


def song(seed, length):
    rng = np.random.default_rng(seed)
    t = np.arange(RATE // 4) / RATE
    parts = []
    for _ in range(length * 4):
        f = rng.choice([220, 247, 261, 294, 330, 370, 392, 440, 494, 523, 587, 659])
        wave = (
            np.sin(2 * np.pi * f * t)
            + 0.55 * np.sin(2 * np.pi * f * 1.5 * t)
            + 0.25 * np.sin(2 * np.pi * f * 3 * t)
        )
        parts.append(wave * np.sin(t * 4 * np.pi) ** 0.7 * 0.18)
    return np.concatenate(parts).astype("<f4")


def make(folder, n, op=True):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / f"Demo S01E{n:02}.mkv"
    raw = folder / f"{n}.raw"
    y = song(n, 120)
    start = 3 + n
    if op:
        y[start * RATE : (start + 40) * RATE] = song(98, 40)
    end = 114 - n
    y[(end - 40) * RATE : end * RATE] = song(99, 40)
    y.tofile(raw)
    try:
        run(
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=10:duration=120",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={330 + n * 80}:sample_rate=8000:duration=120",
            "-f",
            "f32le",
            "-ar",
            RATE,
            "-ac",
            "1",
            "-i",
            raw,
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map",
            "2:a",
            "-metadata:s:a:0",
            "language=eng",
            "-metadata:s:a:1",
            "language=jpn",
            "-c:v",
            "mpeg4",
            "-q:v",
            "9",
            "-c:a",
            "flac",
            path,
        )
    finally:
        raw.unlink(missing_ok=True)
    return path


if __name__ == "__main__":
    for n in range(1, 4):
        print(make(sys.argv[1], n, n != 3))
