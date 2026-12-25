from dataclasses import asdict
import json
import shutil
import subprocess

import numpy as np
import pytest

from anichapters.core import analyzer
from anichapters.media import media
from anichapters.core import specials
from anichapters.database.library import Library
from anichapters.core.project import Episode
from anichapters.core.season import Hit, Window
from anichapters.utils.settings import PRESETS
from tests.test_special_episodes import episode


NAMES = PRESETS["Default"]


def refuse_chapters(monkeypatch):
    run = media.run

    def guard(*args, **kwargs):
        if "-show_chapters" in args or "mkvextract" in args:
            pytest.fail("Analysis tried to read input chapters")
        return run(*args, **kwargs)

    monkeypatch.setattr(media, "run", guard)
    monkeypatch.setattr(specials, "run", guard)


@pytest.mark.parametrize("kind", ["embedded", "credits"])
def test_legacy_markers_never_supply_automatic_timings(tmp_path, kind):
    original = episode(tmp_path)
    original.ed = Hit(1340000, 1430000, 90, kind, title="Rolling credits")
    original.origin = "Embedded MKV" if kind == "embedded" else "Rolling credits"
    original.build(NAMES)
    restored = Episode.from_dict(asdict(original))
    assert not restored.ed and not restored.rows and not restored.verified
    fresh = episode(tmp_path)
    with pytest.raises(ValueError):
        fresh.load_timing(original.timing(), NAMES)
    assert not fresh.ed and not fresh.rows


def test_credits_require_independent_audio_boundaries(tmp_path, monkeypatch):
    e = episode(tmp_path)
    features = np.zeros((3000, 96), dtype="f")
    features[:, 0] = 1
    features[1900:1915] = 0
    tail = Window(1230000, features)
    refuse_chapters(monkeypatch)
    monkeypatch.setattr(specials, "credit_frames", lambda *a: True)
    opts = {"OP": [], "ED": [80000]}
    specials.special_checks(e, tail, 0, opts, lambda: None)
    assert not e.ed
    features[1088:1100] = 0
    specials.special_checks(e, tail, 0, opts, lambda: None)
    assert (e.ed.start, e.ed.end) == (1340000, 1420000)


@pytest.mark.skipif(not all(shutil.which(t) for t in ("ffmpeg", "ffprobe")), reason="FFmpeg required")
def test_no_match_with_real_named_mkv_chapters(tmp_path, monkeypatch):
    p = tmp_path / "Example - 01.mkv"
    meta = tmp_path / "metadata.txt"
    intervals = [(0, 90000, "Opening"), (90000, 180000, "Episode"), (180000, 270000, "Ending")]
    meta.write_text(";FFMETADATA1\n" + "".join(
        f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={a}\nEND={b}\ntitle={title}\n"
        for a, b, title in intervals
    ), encoding="utf8")
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=size=32x32:rate=1",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=16000",
        "-f", "ffmetadata", "-i", str(meta), "-map", "0:v", "-map", "1:a",
        "-map_chapters", "2", "-t", "270", "-c:v", "mpeg4", "-c:a", "flac", str(p),
    ], check=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    original = p.read_bytes()
    data = json.loads(media.run("ffprobe", "-v", "error", "-show_chapters", "-of", "json", p))
    assert [c["tags"]["title"] for c in data["chapters"]] == [r[2] for r in intervals]
    refuse_chapters(monkeypatch)
    result, = analyzer.analyze([Episode(str(p))], NAMES, db=Library(tmp_path))
    assert not result.error, result.error
    assert result.origin == "No match"
    assert result.op is None and result.ed is None
    assert result.reasons == ["OP missing", "ED missing"]
    assert [role for _, _, role in result.rows] == ["episode"]
    assert p.read_bytes() == original

