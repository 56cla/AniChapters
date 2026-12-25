from pathlib import Path

import pytest
from PySide6 import QtCore as C, QtWidgets as W

from anichapters.ui import app
from anichapters.ui import picker
from anichapters.api.api_animethemes import suggest_title, cover_url
from anichapters.media.media import Track
from anichapters.core.project import Episode
from anichapters.core.season import Hit
from anichapters.utils.settings import PRESETS


@pytest.mark.parametrize(
    "file,title",
    [
        ("[Group] Black Clover S2 - 08 [1080p][H.265 - 10Bit].mkv", "Black Clover"),
        ("Black.Clover.S02E08.1080p.WEB-DL.x265.mkv", "Black Clover"),
        (r"C:\Video\Black Clover 2nd Season\08.mkv", "Black Clover"),
        ("Blue Lock/Season 2/Episode 4.mp4", "Blue Lock"),
        ("[Fansubs] One Piece - 1086v2 (1080p) [abc123de].mkv", "One Piece"),
        ("Vinland_Saga_Season_2_Ep.04_720p.webm", "Vinland Saga"),
        ("Attack on Titan The Final Season Part 2 - 03.mkv", "Attack on Titan"),
        ("Naruto Shippuden 148 [1080p].mkv", "Naruto Shippuden"),
        ("Hunter x Hunter (2011) - 12 [BD].mkv", "Hunter x Hunter"),
        ("Mob Psycho 100 S03E01 1080p.mkv", "Mob Psycho 100"),
        ("86 - 04.mkv", "86"),
        ("3-gatsu no Lion 2nd Season - 03.mkv", "3-gatsu no Lion"),
        ("Re:Zero S02E03.mkv", "Re:Zero"),
        ("[Group] Frieren - Episode 14 - The Title.mp4", "Frieren"),
        ("One Piece - 1050 WEB-DL HEVC.mkv", "One Piece"),
    ],
)
def test_clean_query(file, title):
    assert suggest_title(file) == title


def test_cover_envelopes():
    images = [
        {"facet": "SMALL_COVER", "link": "https://small"},
        {"facet": "LARGE_COVER", "link": "https://large"},
    ]
    assert (
        cover_url({"imagesV2": images})
        == cover_url({"images": {"nodes": images}})
        == "https://large"
    )
    assert not cover_url({"imagesV2": []})


def test_folder_only_skips_existing_exports(tmp_path):
    for name in (
        "A.mkv",
        "A chapters.mkv",
        "A chapters (2).mkv",
        "B chapters.mkv",
        "other.txt",
    ):
        (tmp_path / name).touch()
    assert [Path(f).name for f in app.paths([tmp_path])] == ["A.mkv", "B chapters.mkv"]
    assert app.paths([tmp_path / "A chapters.mkv"])


def test_picker_waits_for_selection_and_ignores_late_results(monkeypatch):
    gui = W.QApplication.instance() or W.QApplication([])
    win = app.Application()
    jobs = []
    monkeypatch.setattr(picker, "submit", lambda *args: jobs.append(args))
    dialog = picker.AnimePickerDialog(win, "Black Clover")
    dialog.query.setText("Other")
    dialog.find()
    data = [
        dict(slug="tv", name="Title", year=2000),
        dict(slug="ova", name="Title", year=2000),
    ]
    dialog.ready(2, "search", data)
    dialog.ready(1, "search", data[:1])
    assert not dialog.use.isEnabled() and dialog.results.count() == 2
    dialog.results.setCurrentRow(1)
    assert dialog.use.isEnabled() and dialog.chosen is None
    dialog.use.click()
    assert dialog.chosen["slug"] == "ova"
    win.close()
    gui.processEvents()


def test_audio_only_when_applicable_and_button_geometry(monkeypatch, tmp_path):
    gui = W.QApplication.instance() or W.QApplication([])
    monkeypatch.setattr(app, "SESSION", tmp_path / "temp.json")
    win = app.Application()
    win.setAttribute(C.Qt.WA_DontShowOnScreen)
    win.show()
    episode = Episode(
        "example" * 20 + ".mkv",
        130000,
        [Track(1, "jpn", "Main", True)],
        op=Hit(0, 40000, 94),
        ed=Hit(85000, 130000, 95),
    )
    episode.build(PRESETS["Default"])
    win.episodes = [episode]
    win.series = {"slug": "show", "name": "Long name " * 80}
    win.render()
    entries = []
    monkeypatch.setattr(
        win, "menu", lambda w, items, *args: entries.extend(i[0] for i in items)
    )
    win.actions()
    assert all("Audio track" not in text for text in entries)
    episode.tracks.append(Track(2, "eng", "Dub", False))
    win.actions()
    assert any("Audio track" in text for text in entries)
    for width, height in [(784, 550), (980, 640), (1240, 805)]:
        win.resize(width, height)
        for working in (True, False):
            win.busy(working)
            gui.processEvents()
            buttons = [
                b
                for b in win.centralWidget().findChildren(W.QPushButton)
                if b.isVisible()
            ]
            boxes = [C.QRect(b.mapTo(win, C.QPoint(0, 0)), b.size()) for b in buttons]
            for i, rect in enumerate(boxes):
                assert win.rect().contains(rect), buttons[i].text()
                assert all(not rect.intersects(other) for other in boxes[:i]), buttons[
                    i
                ].text()
    win.close()


def test_cache_invalidates_on_sample_or_stream_changes(tmp_path):
    from anichapters.core.analyzer import index_key

    video = tmp_path / "demo.mkv"
    video.write_bytes(b"abc")
    episode = Episode(
        str(video), 1000, [Track(1, "jpn", "Main", True), Track(2, "eng", "Dub", False)]
    )
    first = index_key(episode)
    episode.selected = 2
    assert index_key(episode) != first
    episode.selected = None
    video.write_bytes(b"abd")
    assert index_key(episode) != first
