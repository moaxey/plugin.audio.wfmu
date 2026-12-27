from datetime import datetime

from bs4 import BeautifulSoup, Tag

from utils import (
    get_page,
    parse_shows_page,
    parse_show_page,
    parse_episode_date,
    media_url_from_player_page,
    resolve_media_url,
    is_playlist_anchor,
)


def test_is_playlist_anchor():
    not_a = Tag(name="nota")
    assert is_playlist_anchor(not_a) is False
    a = Tag(name="a")
    assert is_playlist_anchor(a) is False
    a.attrs["href"] = "/"
    assert is_playlist_anchor(a) is False
    a.attrs["href"] = "/playlists/"
    assert is_playlist_anchor(a) is False
    a.attrs["href"] = "/playlists/R"
    assert is_playlist_anchor(a) is False
    a.attrs["href"] = "/playlists/RE"
    assert is_playlist_anchor(a) is True
    a.attrs["href"] = "/playlists/REA"
    assert is_playlist_anchor(a) is True
    a.attrs["href"] = "/playlists/READ"
    assert is_playlist_anchor(a) is True
    a.attrs["href"] = "/playlists/READS"
    assert is_playlist_anchor(a) is False


def test_get_page():
    playlists_list = get_page("https://wfmu.org/playlists")
    assert playlists_list.title.get_text() == "WFMU Playlists and Archives"


def test_parse_shows_page():
    playlist_list_items = parse_shows_page(get_page("https://wfmu.org/playlists"))
    assert len(playlist_list_items) > 0


def test_parse_episode_date():
    # Must not use datetime.strptime: its lazy _strptime hook is broken in
    # Kodi's embedded interpreter.
    assert parse_episode_date("May 8, 2023") == datetime(2023, 5, 8)
    assert parse_episode_date("December 31, 1999") == datetime(1999, 12, 31)


def test_parse_show_page():
    # TN is an old "pop-up player" show: it has no inline mp3 links, so every
    # episode resolves through the AccuPlayer at playback time.
    old_popup_items = parse_show_page(get_page("https://wfmu.org/playlists/TN"))
    assert len(old_popup_items) > 20
    # WP mixes legacy /listen.m3u links with AccuPlayer links.
    new_inline_items = parse_show_page(get_page("https://wfmu.org/playlists/WP"))
    assert len(new_inline_items) > 107


def test_media_url_from_player_page():
    page = BeautifulSoup(
        '<body data-offset="0" data-starttime="0">'
        '<video id="audio-player" src="https://arch.wfmu.org/WP/wp-20230508p.mp4">'
        "</video></body>",
        "html.parser",
    )
    assert (
        media_url_from_player_page(page)
        == "https://arch.wfmu.org/WP/wp-20230508p.mp4"
    )


def test_media_url_from_player_page_offset():
    page = BeautifulSoup(
        '<body data-offset="125" data-starttime="5">'
        '<video id="audio-player" src="https://arch.wfmu.org/WP/wp-20230508p.mp4">'
        "</video></body>",
        "html.parser",
    )
    assert (
        media_url_from_player_page(page)
        == "https://arch.wfmu.org/WP/wp-20230508p.mp4#t=130"
    )


def test_resolve_media_url_from_accuplayer():
    url = resolve_media_url(
        "https://wfmu.org/flashplayer.php?version=3&show=127822&archive=235450"
    )
    assert url is not None
    assert url.startswith("https://arch.wfmu.org/")
    assert url.endswith(".mp4")


def test_resolve_media_url_from_m3u():
    url = resolve_media_url("https://wfmu.org/listen.m3u?show=87810&archive=176637")
    assert url is not None
    assert url.startswith("http")
    assert url.endswith(".mp3")
