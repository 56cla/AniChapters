import pytest
from anichapters.media import media
from anichapters.media.containers import inspect, xml_backup, can_replace, INPUTS
from anichapters.media import containers
import shutil


def sample(tmp_path, ext):
    p = tmp_path / ("Video" + ext)
    video, audio = {
        ".webm": ("libaom-av1", "libopus"),
        ".avi": ("mpeg4", "mp3"),
        ".flv": ("flv", "mp3"),
        ".wmv": ("wmv2", "wmav2"),
        ".mpg": ("mpeg2video", "mp2"),
        ".mpeg": ("mpeg2video", "mp2"),
    }.get(ext, ("libx264", "aac"))
    extra = (
        ["-cpu-used", "8"]
        if ext == ".webm"
        else ["-f", "mpegts"]
        if ext in {".mts", ".m2ts", ".ts"}
        else []
    )
    media.run(
        "ffmpeg",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=s=160x90:r=25",
        "-f",
        "lavfi",
        "-i",
        "sine=f=220",
        "-t",
        "3",
        "-c:v",
        video,
        "-c:a",
        audio,
        *extra,
        p,
    )
    return p


@pytest.mark.parametrize("ext", sorted(INPUTS))
def test_keep_and_replace(tmp_path, ext):
    if not shutil.which("ffmpeg") or not shutil.which("mkvmerge"):
        pytest.skip("Media tools needed")
    p = sample(tmp_path, ext)
    original = p.read_bytes()
    xml = tmp_path / "chapters.xml"
    expected = [(0, "Opening"), (1234, "End #2 & test")]
    xml.write_bytes(xml_backup(expected))
    new = media.merge(p, xml, tmp_path)
    assert p.read_bytes() == original and new != p
    media.verify_chapters(new, expected)
    if can_replace(p):
        backup = media.merge(p, xml)
        assert inspect(p)[1] == expected
        xml.write_bytes(xml_backup([(0, "Story"), (1560, "Credits")]))
        another = media.merge(p, xml)
        assert inspect(p)[1][1][0] == 1560
        media.restore(p, another)
        assert inspect(p)[1] == expected
        media.restore(p, backup)
        assert not inspect(p)[1]
    else:
        with pytest.raises(ValueError):
            media.merge(p, xml)
        assert p.read_bytes() == original


def test_reject_mismatch(tmp_path, monkeypatch):
    p = sample(tmp_path, ".mp4")
    before = p.read_bytes()
    real = containers.inspect

    def wrong(path):
        tracks, chapters, length = real(path)
        return tracks, chapters, length if path == p else length + 1000

    monkeypatch.setattr(containers, "inspect", wrong)
    with pytest.raises(ValueError):
        containers.replace_iso(p, [(0, "Opening"), (2000, "End")])
    assert p.read_bytes() == before
