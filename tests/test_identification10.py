from unittest.mock import Mock
from pathlib import Path
import time
import pytest
from anichapters.api import identify
from anichapters.ui import app
from anichapters.core.project import Episode

def hit(name,slug,year=2020):
    return dict(name=name,slug=slug,year=year,cover="",english="")

one=hit("One Piece","one_piece",1999)
kuro=hit("Kuroko no Basket","kuroko_no_basket",2012)
second=hit("Kuroko no Basket 2nd Season","kuroko_2",2013)

@pytest.mark.parametrize("p,title,number",[
    ("[Peakium] One Piece - 1015 (BD 1080p x265 10-bit FLAC) [BD7F9BE3].mkv","One Piece",None),
    ("One.Piece.S01E003.1080p.mp4","One Piece",1),
    ("Kuroko no Basket/Season 02/E12 [1080p].mov","Kuroko no Basket",2),
    ("[Judas] Hunter x Hunter (2011) - S01E005.mkv","Hunter x Hunter",1),
    ("One Piece - 1015 - A Long Episode Title.mkv","One Piece",None),
    ("Black Clover 2nd Season - 01.ts","Black Clover",2),
])
def test_names(p,title,number):
    assert identify.hints(p)[:2]==(title,number)

def test_filter(monkeypatch):
    lookup=Mock(return_value=[one,kuro,second,hit("One Piece Movie 9","movie")])
    monkeypatch.setattr(identify,"search_anime",lookup)
    assert identify.identify(["[Series] One Piece - 23 [720p].mkv"])==("One Piece",[one],True)
    lookup.assert_called_once_with("One Piece")
    assert identify.identify(["Kuroko no Basket S02E05.mkv"])[1:]==([second],True)
    assert identify.identify(["Kuroko no Basket - 02.mp4"])[1:]==([kuro,second],False)
    assert identify.identify(["One Piece - 02.mp4","Kuroko no Basket - 04.mp4"])[1:]==([],False)
    assert identify.candidates("One Piece",[kuro],partial=True)==([],False)

def test_remake():
    results=[hit("Hunter x Hunter","original",1999),hit("Hunter x Hunter","remake",2011)]
    assert identify.candidates("Hunter x Hunter",results)==(results,False)
    assert identify.candidates("Hunter x Hunter",results,1,2011)==([results[1]],True)

def test_automatic_gui(tmp_path,monkeypatch):
    gui=app.W.QApplication.instance() or app.W.QApplication([])
    w=app.Application()
    w.episodes=[Episode(str(tmp_path/"Kuroko no Basket - 02.mp4"))]
    w.load_match=Mock()
    w.warn=Mock()
    monkeypatch.setattr(identify,"search_anime",lambda q:[kuro,one,second])
    choices=[]
    def pick(owner,title,q,options,*args):
        choices.extend(options)
        return options[-1],True
    monkeypatch.setattr(app.W.QInputDialog,"getItem",pick)
    w.auto_identify()
    limit=time.monotonic()+6
    while w.worker and time.monotonic()<limit:
        gui.processEvents()
        time.sleep(.01)
    assert not w.worker and len(choices)==2 and choices[1].startswith("Season 2")
    w.load_match.assert_called_once_with(second)
    w.config["auto_title"]=False
    w.auto_identify()
    assert not w.worker
    w.close()

def test_poster_finished_after_window_shutdown():
    from anichapters.ui import picker
    import shiboken6
    request = picker.Request(0, "poster", lambda: None)
    shiboken6.delete(request.events)
    request.run()
