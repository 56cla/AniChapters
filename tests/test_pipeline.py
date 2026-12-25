import shutil
import pytest
from anichapters.core.analyzer import analyze, output
from anichapters.core.project import new_episode
from anichapters.database.library import Library
from anichapters.utils.settings import PRESETS
from tests.demo import make


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg absent"
)
def test_season_offline(tmp_path, monkeypatch):
    def prohibit(*args):
        pytest.fail("Offline mode attempted network")

    monkeypatch.setattr("anichapters.core.analyzer.references", prohibit)
    monkeypatch.setattr("anichapters.core.analyzer.lookup", prohibit)
    eps = [new_episode(make(tmp_path, i, i != 3)) for i in range(1, 4)]
    db = Library(tmp_path)
    items = analyze(eps, PRESETS["Default"], community=True, db=db)
    a, b, c = items
    assert abs(a.op.start - 4000) < 600 and abs(b.op.end - 45000) < 600
    assert a.op.score >= 85 and c.op is None and c.ed.score >= 85
    assert not b.reasons and c.reasons == ["OP missing"]
    assert c.rows[0][1] == "Episode"
    assert "Ending" in output(c, tmp_path).read_text("utf8")
    with pytest.raises(ValueError):
        output(a, None, "inplace")
    c.confirm(c.rows)
    db.store(c)
    cached = analyze([c], PRESETS["Default"], db=db)[0]
    assert cached.verified and not cached.reasons and cached.op is None
