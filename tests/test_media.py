import shutil
import pytest
from anichapters.media.media import choose, Track, probe, merge, restore, chapter_count, chapter_xml
from tests.demo import make
from anichapters.core.chapters import write_chapters_xml
from anichapters.core.models import Chapter


def test_tracks():
    tracks = [Track(1, "eng", "Main", True), Track(3, "jpn", "Main", False)]
    assert choose(tracks).index == 3
    assert choose(tracks, 1).index == 1
    with pytest.raises(ValueError):
        choose(tracks, 2)


@pytest.mark.skipif(
    not all(
        shutil.which(t)
        for t in ["ffmpeg", "ffprobe", "mkvmerge", "mkvextract", "mkvpropedit"]
    ),
    reason="media tools unavailable",
)
def test_real_merge(tmp_path):
    one = make(tmp_path / "a", 1)
    two = tmp_path / "b" / one.name
    two.parent.mkdir()
    shutil.copy(one, two)
    assert choose(probe(two)[1]).index == 2
    xml = tmp_path / "new.xml"
    assert write_chapters_xml([Chapter(0, "Start"), Chapter(4000, "Opening")], str(xml))
    merged = merge(two, xml, tmp_path)
    assert merged != merge(one, xml, tmp_path)
    assert chapter_count(chapter_xml(merged)) == 2
    backup = merge(two, xml)
    assert not chapter_xml(one) and chapter_count(chapter_xml(two)) == 2
    restore(two, backup)
    assert not chapter_xml(two)
