from bs4 import Tag

from utils import get_page, parse_shows_page, parse_show_page, is_playlist_anchor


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


def test_parse_show_page():
    old_popup_items = parse_show_page(get_page("https://wfmu.org/playlists/TN"))
    assert len(old_popup_items) == 20
    new_inline_items = parse_show_page(get_page("https://wfmu.org/playlists/WP"))
    assert len(new_inline_items) > 107
