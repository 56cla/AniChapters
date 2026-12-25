from dataclasses import dataclass
import numpy as np

RATE = 8000
FPS = 10
HOP = RATE // FPS
MIN_SECONDS = 18


@dataclass(frozen=True)
class Hit:
    start: int
    end: int
    score: int
    source: str = "season"
    support: int = 1
    title: str = ""


@dataclass
class Window:
    origin: int
    features: np.ndarray


def fingerprint(audio):

    n = len(audio) // HOP
    if not n:
        return np.empty((0, 96), dtype="f")
    frames = np.asarray(audio[: n * HOP], dtype="f").reshape(n, HOP)
    padded = np.pad(frames.ravel(), 2 * HOP)
    spans = np.lib.stride_tricks.sliding_window_view(padded, 5 * HOP)[::HOP]
    edges = np.rint(np.geomspace(30, 2000, 49)).astype(int)
    edges = np.maximum.accumulate(edges - np.arange(49)) + np.arange(49)
    bands = np.empty((n, 48), dtype="f")
    hann = np.hanning(5 * HOP).astype("f")
    for pos in range(0, n, 512):
        spectrum = np.abs(np.fft.rfft(spans[pos : pos + 512] * hann))
        bands[pos : pos + 512] = np.log(
            np.maximum(
                1e-5, np.add.reduceat(spectrum, edges[:-1], axis=1) / np.diff(edges)
            )
        )
    centered = bands - bands.mean(axis=1, keepdims=True)
    detail = centered - (np.roll(centered, 1, 1) + np.roll(centered, -1, 1)) * 0.5
    change = centered - np.roll(centered, 1, 0)
    change[0] = 0
    result = np.hstack((detail, change * 0.72))
    result /= np.maximum(np.linalg.norm(result, axis=1, keepdims=True), 1e-6)
    result[np.max(np.abs(frames), axis=1) < 0.0008] = 0
    return result.astype("f")


def compare(a, b, reference=False):

    x, y = a.features, b.features
    m, n = len(x), len(y)
    required = MIN_SECONDS * FPS
    if min(m, n) < required:
        return None
    size = 1 << (m + n - 2).bit_length()

    f = np.fft.rfft(x.T, size)
    g = np.fft.rfft(y[::-1].T, size)
    curve = np.fft.irfft((f * g).sum(axis=0), size)[: m + n - 1]
    best = None
    for _ in range(6):
        peak = int(curve.argmax())
        if curve[peak] < required * 0.24:
            break
        curve[max(0, peak - 4) : peak + 5] = -np.inf
        delta = peak - (n - 1)
        i, j = max(delta, 0), max(-delta, 0)
        length = min(m - i, n - j)
        if length < required:
            continue
        sims = np.einsum("ij,ij->i", x[i : i + length], y[j : j + length])
        smooth = np.convolve(sims, np.ones(13) / 13, mode="same")
        strong = np.flatnonzero(smooth > 0.34)
        for run in np.split(strong, np.flatnonzero(np.diff(strong) > 17) + 1):
            if not len(run):
                continue
            start, end = int(run[0]), int(run[-1]) + 1
            if end - start < required - 2:
                continue
            similarity = float(np.mean(sims[start:end]))
            coverage = len(run) / (end - start)
            if similarity < 0.42 or coverage < 0.72:
                continue

            threshold = max(
                0.40, min(0.83, float(np.quantile(smooth[start:end], 0.75)) * 0.85)
            )
            core = np.flatnonzero(smooth[start:end] >= threshold)
            if not len(core):
                continue
            lo, hi = start + int(core[0]), start + int(core[-1]) + 1
            if hi - lo >= required - 10:
                start, end = max(0, lo - 4), min(length, hi + 4)
            segment = x[i + start : i + end]
            if np.linalg.norm(segment.mean(axis=0)) > 0.91:
                continue
            if reference:
                blocks = np.array_split(sims, 6)
                if (end - start) / n < 0.68 or sum(
                    float(np.mean(b)) >= 0.36 for b in blocks
                ) < 5:
                    continue
                start, end = -j, n - j
                if i + start < -5 or i + end > m + 5:
                    continue
            elif end - start > 180 * FPS or similarity < 0.56:
                continue
            duration = (end - start) / FPS
            quality = min(1, similarity * 1.18)
            score = round(
                100 * (0.68 * quality + 0.17 * coverage + 0.15 * min(1, duration / 55))
            )
            if duration < 35 and not reference:
                score = min(score, 79)
            rank = score * min(1, duration / 75) ** 0.5

            def hit(w, idx, start=start, end=end, score=score):
                first = w.origin + 100 * max(0, idx + start)
                last = w.origin + 100 * min(len(w.features), idx + end)
                return Hit(
                    first, last, min(99, score), "theme" if reference else "season"
                )

            if best is None or rank > best[0]:
                best = rank, hit(a, i), hit(b, j)
    return best[1:] if best else None
