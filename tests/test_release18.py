from unittest.mock import Mock
import pytest
from anichapters.utils import desktop_services as ds, maintenance as m
from anichapters.automation import watcher
from anichapters.database.library import Library


@pytest.mark.parametrize("kind,asset", [("windows","AniChapters-Setup-7.1-x64.exe"),("deb","AniChapters-7.1-amd64.deb"),("appimage","AniChapters-7.1-x86_64.AppImage")])
def test_target(kind, asset):
    url = f"{ds.ROOT}/download/v7.1/{asset}"
    data = {"tag_name":"v7.1","assets":[{"name":asset,"browser_download_url":url}]}
    assert ds.update_info(data,"7.0",kind)[2] == url
    assert ds.update_info(data,"7.0","unknown")[2] is None


def test_beta(monkeypatch):
    response = Mock()
    response.json.return_value = [{"tag_name":"7.1-beta.2","prerelease":True},{"tag_name":"8.0","draft":True}]
    monkeypatch.setattr(ds.requests,"get",lambda *a,**k: response)
    assert ds.latest_update("7.1-beta.1")[0] == "7.1-beta.2"
    assert ds.latest_update("7.1-beta.2") is None


def test_startup(monkeypatch,tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME",str(tmp_path))
    monkeypatch.setenv("APPIMAGE",str(tmp_path/"My Videos 50%.AppImage"))
    watcher.linux_startup(True)
    entry = tmp_path/"autostart/anichapters.desktop"
    assert '50%%.AppImage" --background' in entry.read_text()
    watcher.linux_startup(False)
    assert not entry.exists()


def test_clean(tmp_path,monkeypatch):
    monkeypatch.setattr(m,"HOME",tmp_path)
    video = tmp_path/"Example.mkv"
    backup = tmp_path/"Example.mkv.before.xml"
    xml = tmp_path/"Example_chapters (2).xml"
    external = tmp_path/"Export"/"Example_chapters.xml"
    other = tmp_path/"private.xml"
    cover = tmp_path/"covers/a.img"
    for p in (xml,video,backup,other,cover,external):
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(b"abc")
    m.register(external,"exports")
    groups = m.inventory([video])
    assert set(groups["exports"]) == {xml,external}
    assert set(groups["backups"]) == {backup}
    assert m.remove_files(groups["cache"]) == ([cover],[])
    assert backup.exists() and external.exists()
    external.write_bytes(b"changed")
    assert m.remove_files(groups["exports"]) == ([xml],[external])
    assert m.remove_files(groups["backups"]) == ([backup],[])
    assert video.exists() and other.exists() and external.exists()


def test_cache_preserves_confirmed(tmp_path):
    db = Library(tmp_path)
    with db.connect() as con:
        con.executemany("INSERT INTO variants(id,verified) VALUES(?,?)",[("a",1),("b",0)])
    assert db.clear_automatic() == 1
    assert db.stats() == (1,1)
