from unittest.mock import Mock
import requests
import pytest
from anichapters.api import api_animethemes as api


def test_guess_and_search(monkeypatch):
    title = api.suggest_title(
        "Black Clover 2nd Season/[KiyoshiiSubs] Black Clover S2 - 08 [1080p][H.265 - 10Bit].mkv"
    )
    assert title == "Black Clover"
    item = dict(title={"romaji": title}, slug="black_clover_2nd_season", year=2026)
    response = Mock(status_code=200)
    response.json.return_value = {"data": {"search": {"anime": {"data": [item]}}}}
    post = Mock(return_value=response)
    monkeypatch.setattr(api.requests, "post", post)
    assert api.search_anime(title)[0]["slug"] == item["slug"]
    assert post.call_args.kwargs["json"]["variables"] == {"search": title}
    response.json.return_value = {"data": {"search": {"anime": [item]}}}
    post.side_effect = [requests.HTTPError("503"), response]
    assert api.search_anime(title)[0]["year"] == 2026
    assert post.call_args.args[0] == api._ENDPOINTS[1]
    post.side_effect = requests.Timeout()
    with pytest.raises(api.ThemeServiceError, match="offline"):
        api.search_anime(title)


def test_song_formats(monkeypatch):
    video = {"link": "clip.webm", "audio": {"link": "clip.ogg"}, "overlap": "NONE"}
    entry = dict(version=1, episodes="1-", videos={"nodes": [video]})
    song = dict(
        type="OP", sequence=None, song={"title": {"romaji": "Example"}}, entries=[entry]
    )
    monkeypatch.setattr(
        api, "request_data", lambda *_: {"anime": {"slug": "example", "themes": [song]}}
    )
    t = api.get_anime_themes("example")[0]
    assert (
        t.label == "OP1"
        and t.audio_url == "clip.ogg"
        and t.video_url == "clip.webm"
        and 8 in t.episode_set
    )
    with pytest.raises(api.ThemeServiceError):
        api.get_anime_themes("other")
