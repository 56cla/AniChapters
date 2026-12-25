import numpy as np
from anichapters.core.season import RATE, Window, fingerprint, compare


def noise(seconds, seed):
    return (
        np.random.default_rng(seed).normal(0, 0.07, round(RATE * seconds)).astype("f")
    )


def clip(lead, seed, theme):
    return Window(
        0, fingerprint(np.concatenate([noise(lead, seed), theme, noise(20, seed + 21)]))
    )


def test_local():
    theme = noise(44, 5)
    a = clip(8, 1, theme)
    b = clip(16.05, 2, theme * 0.6 + noise(44, 4) * 0.03)
    op, op2 = compare(a, b)
    assert abs(op.start - 8000) <= 500 and abs(op.end - 52000) <= 500
    assert abs(op2.start - 16000) <= 500 and op.score > 85
    assert compare(a, clip(8, 4, noise(44, 8))) is None
    assert compare(a, Window(0, fingerprint(np.zeros(RATE * 60)))) is None
    assert compare(a, Window(0, fingerprint(theme)), True)[0].start == 8000
