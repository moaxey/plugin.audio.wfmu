from datetime import datetime

import pytest
from bs4 import BeautifulSoup, Tag

from utils import (
    get_page,
    parse_shows_page,
    parse_show_page,
    parse_show_subpages,
    parse_episode_date,
    media_url_from_player_page,
    player_start_offset,
    parse_show_metadata,
    load_show_index,
    resolve_media_url,
    resolve_media_many,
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


@pytest.mark.live
def test_get_page():
    playlists_list = get_page("https://wfmu.org/playlists")
    assert playlists_list.title.get_text() == "WFMU Playlists and Archives"


@pytest.mark.live
def test_parse_shows_page():
    playlist_list_items = parse_shows_page(get_page("https://wfmu.org/playlists"))
    assert len(playlist_list_items) > 0


def test_parse_episode_date():
    # Must not use datetime.strptime: its lazy _strptime hook is broken in
    # Kodi's embedded interpreter.
    assert parse_episode_date("May 8, 2023") == datetime(2023, 5, 8)
    assert parse_episode_date("December 31, 1999") == datetime(1999, 12, 31)


def test_parse_show_page_empty_title_falls_back_to_date():
    # Older shows render an empty <b></b> for untitled episodes; the item used
    # to be mislabelled with the "See the playlist" anchor text.
    html = (
        '<div class="showlist"><ul><li>'
        '<span class="KDBFavIcon KDBepisode" id="KDBepisode-1"></span>'
        'December 7, 2026:<b></b>'
        '<a href="/playlists/shows/1">See the playlist</a>'
        '| Listen: <span><a href="/flashplayer.php?version=3&amp;show=1&amp;archive=2">'
        'Pop-up player!</a></span><br></li></ul></div>'
    )
    episodes = parse_show_page(BeautifulSoup(html, "html.parser"))
    assert len(episodes) == 1
    assert episodes[0].title == "December 7, 2026"
    assert episodes[0].source == (
        "https://wfmu.org/flashplayer.php?version=3&show=1&archive=2"
    )
    assert episodes[0].playlist == "https://wfmu.org/playlists/shows/1"


def test_parse_show_page_without_playlist_link():
    # Episodes with no "See the playlist" anchor leave text nodes in the
    # sibling list. Those are str subclasses whose .find is str.find, so they
    # must not be searched as Tags (Airborne Event hit this).
    html = (
        '<div class="showlist"><ul><li>'
        '<span class="KDBFavIcon KDBepisode" id="KDBepisode-1"></span>'
        'May 8, 2023:<b>Some Title</b>'
        '| Listen: <span><a href="/flashplayer.php?version=3&amp;show=1&amp;archive=2">'
        'Play</a></span><br></li></ul></div>'
    )
    episodes = parse_show_page(BeautifulSoup(html, "html.parser"))
    assert len(episodes) == 1
    assert episodes[0].title == "Some Title"
    assert episodes[0].playlist == ""
    assert episodes[0].source == (
        "https://wfmu.org/flashplayer.php?version=3&show=1&archive=2"
    )


@pytest.mark.live
def test_parse_show_page_airborne_event():
    # https://wfmu.org/playlists/AE used to raise TypeError while building the
    # episode list (text node searched as a Tag).
    episodes = parse_show_page(get_page("https://wfmu.org/playlists/AE"))
    assert len(episodes) > 100


def test_parse_show_page_table_layout():
    # Some shows lay episodes out in a table: the listen link lives in a
    # different cell from the span/date (e.g. Choking On Cufflinks).
    html = (
        '<div class="showlist"><table><tr>'
        '<td><span class="KDBFavIcon KDBepisode" id="KDBepisode-1"></span>'
        '<a href="/playlists/shows/1">March 25, 2010</a></td>'
        '<td>| <span style="white-space:nowrap"><a href="/flashplayer.php?version=3&amp;show=1&amp;archive=2">'
        'Pop-up player!</a></span></td></tr></table></div>'
    )
    episodes = parse_show_page(BeautifulSoup(html, "html.parser"))
    assert len(episodes) == 1
    assert episodes[0].date == datetime(2010, 3, 25)
    assert episodes[0].playlist == "https://wfmu.org/playlists/shows/1"
    assert episodes[0].source.endswith("archive=2")


def test_parse_show_page_no_kdbepisode_span():
    # Some older pages have no KDBepisode markers at all (e.g. Incorrect
    # Music); episodes are recognised by their listen link.
    html = (
        '<div class="showlist">'
        'May 8, 2023:<b></b>'
        '| <span><a href="/flashplayer.php?version=3&amp;show=1&amp;archive=2">Play</a></span>'
        '<br/></div>'
    )
    episodes = parse_show_page(BeautifulSoup(html, "html.parser"))
    assert len(episodes) == 1
    assert episodes[0].date == datetime(2023, 5, 8)
    assert episodes[0].title == "May 8, 2023"


def test_parse_show_page_numeric_date():
    # A few shows use numeric dates like "11.26.14" (e.g. Kenny G's Hour of Pain).
    html = (
        '<div class="showlist">'
        '<a href="/playlists/shows/9">11.26.14 playlist</a>'
        '| Listen: <span><a href="/flashplayer.php?version=3&amp;show=9&amp;archive=7">Play</a></span>'
        '<br/></div>'
    )
    episodes = parse_show_page(BeautifulSoup(html, "html.parser"))
    assert len(episodes) == 1
    assert episodes[0].date == datetime(2014, 11, 26)


@pytest.mark.live
def test_parse_show_page_legacy_layouts_live():
    # Shows whose episode lists used to come back empty.
    for code in ("TW", "VR", "HN", "IM"):
        episodes = parse_show_page(get_page(f"https://wfmu.org/playlists/{code}"))
        assert episodes, code


def test_parse_show_page_lists_episodes_without_audio():
    # Alan Watts Lecture Series lists dated episodes with no listen link; they
    # must still appear (with an empty source) instead of an empty folder.
    html = (
        '<div class="showlist"><ul>'
        '<li><span class="KDBFavIcon KDBepisode" id="KDBepisode-1"></span>'
        "October 10, 2002:<b>Swimming Headless</b><br/></li>"
        '<li><span class="KDBFavIcon KDBepisode" id="KDBepisode-2"></span>'
        "October 17, 2002:<b>Not What Should Be</b><br/></li>"
        "</ul></div>"
    )
    episodes = parse_show_page(BeautifulSoup(html, "html.parser"))
    assert [e.title for e in episodes] == ["Swimming Headless", "Not What Should Be"]
    assert all(e.source == "" for e in episodes)


def test_parse_show_page_skips_impossible_dates():
    # A bad row (February 30) must not stop the whole show from listing.
    html = (
        '<div class="showlist"><ul>'
        '<li><span class="KDBFavIcon KDBepisode" id="KDBepisode-1"></span>'
        "February 30, 2020:<b>Bad</b>"
        '| <span><a href="/flashplayer.php?version=3&amp;show=1&amp;archive=2">P</a></span>'
        "<br/></li>"
        '<li><span class="KDBFavIcon KDBepisode" id="KDBepisode-2"></span>'
        "May 8, 2023:<b>Good</b>"
        '| <span><a href="/flashplayer.php?version=3&amp;show=2&amp;archive=3">P</a></span>'
        "<br/></li></ul></div>"
    )
    episodes = parse_show_page(BeautifulSoup(html, "html.parser"))
    assert [e.title for e in episodes] == ["Good"]


def test_parse_show_page_does_not_inherit_previous_title():
    # An untitled episode must not take the previous (titled, unplayable)
    # episode's title.
    html = (
        '<div class="showlist"><ul>'
        '<li><span class="KDBFavIcon KDBepisode"></span>'
        "May 1, 2023:<b>Titled but no audio</b><br/></li>"
        '<li><span class="KDBFavIcon KDBepisode"></span>'
        "May 8, 2023:<b></b>"
        '| <span><a href="/flashplayer.php?version=3&amp;show=2&amp;archive=3">P</a></span>'
        "<br/></li></ul></div>"
    )
    episodes = parse_show_page(BeautifulSoup(html, "html.parser"))
    assert len(episodes) == 1
    assert episodes[0].title == "May 8, 2023"


def test_parse_show_subpages():
    html = (
        '<a href="/playlists/BZ2021">2021 playlists</a>'
        '<a href="/playlists/BZ2020">2020 playlists</a>'
        '<a href="/playlists/BZ">Bill Zurat</a>'
    )
    subpages = parse_show_subpages(BeautifulSoup(html, "html.parser"))
    assert [s.source for s in subpages] == ["/playlists/BZ2021", "/playlists/BZ2020"]
    assert subpages[0].title == "2021 playlists"


@pytest.mark.live
def test_parse_show_subpages_live():
    subpages = parse_show_subpages(get_page("https://wfmu.org/playlists/BZ"))
    assert len(subpages) > 1
    assert all(s.source.startswith("/playlists/") for s in subpages)


@pytest.mark.live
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
    assert media_url_from_player_page(page) == "https://arch.wfmu.org/WP/wp-20230508p.mp4"
    assert player_start_offset(page) == 130


def test_media_url_from_player_page_missing_src():
    page = BeautifulSoup('<body><video id="audio-player"></video></body>', "html.parser")
    assert media_url_from_player_page(page) is None


def test_media_url_from_player_page_without_player():
    assert media_url_from_player_page(BeautifulSoup("<body></body>", "html.parser")) is None


def test_parse_show_metadata_from_everything_block():
    html = (
        '<html><head><meta property="og:image" content="https://img/og.jpg"></head>'
        '<body><h2>Airborne Event: Playlists and Archives</h2>'
        '<div class="everything">'
        '<p align="center"><img src="https://img/banner.jpg"></p>'
        '<p><font size="-1"><b>You see a blanket on the ground.</b></font></p>'
        '<div><b>On <a href="/">WFMU</a> | 91.1 FM</b></div>'
        '</div><div class="showlist"></div></body></html>'
    )
    meta = parse_show_metadata(BeautifulSoup(html, "html.parser"))
    assert meta.title == "Airborne Event"
    assert meta.description == "You see a blanket on the ground."
    assert meta.image == "https://img/og.jpg"


def test_parse_show_metadata_header_fallback():
    html = (
        '<body><h2>Acid Jazz Hands with Bronwyn Bishop: Playlists and Archives</h2>'
        "View Bronwyn Bishop's profile "
        "Musical theater from off the beaten path and beyond. "
        '<div class="showlist"></div></body>'
    )
    meta = parse_show_metadata(BeautifulSoup(html, "html.parser"))
    assert meta.title == "Acid Jazz Hands with Bronwyn Bishop"
    assert meta.host == "Bronwyn Bishop"
    assert meta.description == "Musical theater from off the beaten path and beyond."


def test_parse_show_metadata_relative_image():
    html = (
        '<body><h2>Some Show: Archives</h2>'
        '<img src="/Playlists/HT/pic.jpg">'
        '<div class="showlist"></div></body>'
    )
    meta = parse_show_metadata(BeautifulSoup(html, "html.parser"))
    assert meta.image == "https://wfmu.org/Playlists/HT/pic.jpg"


def test_parse_show_metadata_rejects_noise():
    html = (
        '<body><h2>Some Show: Archives</h2>'
        "View Someone's profile WFMU LIVE Audio Streams ( Get help ): Pop-up"
        '<div class="showlist"></div></body>'
    )
    meta = parse_show_metadata(BeautifulSoup(html, "html.parser"))
    assert meta.description == ""


def test_load_show_index_reads_the_bundled_file():
    shows = load_show_index()
    assert len(shows) > 100
    assert "/playlists/WP" in shows


def test_load_show_index_handles_missing_file(monkeypatch):
    monkeypatch.setattr("utils.SHOWS_INDEX_FILE", "/nonexistent/shows.json")
    assert load_show_index() == {}


def test_player_start_offset_defaults():
    assert player_start_offset(BeautifulSoup("<div></div>", "html.parser")) == 0
    bad = BeautifulSoup(
        '<body data-offset="x" data-starttime="y"></body>', "html.parser"
    )
    assert player_start_offset(bad) == 0


def test_resolve_media_url_m3u_without_url(monkeypatch):
    class FakeResponse:
        headers = {"content-type": "audio/x-mpegurl"}
        text = "#EXTM3U\n"

        def raise_for_status(self):
            return None

    monkeypatch.setattr("utils._SESSION.get", lambda *args, **kwargs: FakeResponse())
    assert resolve_media_url("https://wfmu.org/listen.m3u?show=1&archive=2") is None


def test_parse_show_subpages_dedup():
    html = (
        '<a href="/playlists/BZ2021">2021 playlists</a>'
        '<a href="/playlists/BZ2021">2021 playlists</a>'
    )
    assert len(parse_show_subpages(BeautifulSoup(html, "html.parser"))) == 1


def test_parse_shows_page_without_header():
    assert parse_shows_page(BeautifulSoup("<html></html>", "html.parser")) == []


def test_parse_show_page_ignores_listen_link_without_date():
    html = (
        '<div class="showlist">'
        '<a href="/flashplayer.php?version=3&amp;show=1&amp;archive=2">Listen</a>'
        "</div>"
    )
    assert parse_show_page(BeautifulSoup(html, "html.parser")) == []


@pytest.mark.live
def test_resolve_media_url_from_accuplayer():
    url = resolve_media_url(
        "https://wfmu.org/flashplayer.php?version=3&show=127822&archive=235450"
    )
    assert url is not None
    assert url.startswith("https://arch.wfmu.org/")
    assert url.endswith(".mp4")


@pytest.mark.live
def test_resolve_media_url_from_m3u():
    url = resolve_media_url("https://wfmu.org/listen.m3u?show=87810&archive=176637")
    assert url is not None
    assert url.startswith("http")
    assert url.endswith(".mp3")


def test_resolve_media_many_resolves_all(monkeypatch):
    monkeypatch.setattr(
        "utils.resolve_media", lambda source, timeout=20: ("media:" + source, 1)
    )

    class _Never:
        def waitForAbort(self, timeout=0):
            return False

    result = resolve_media_many(["a", "b", "a"], _Never())
    assert result == {"a": ("media:a", 1), "b": ("media:b", 1)}


def test_resolve_media_many_stops_on_abort(monkeypatch):
    import threading

    gate = threading.Event()

    def slow(source, timeout=20):
        gate.wait(5)
        return "media:" + source, 1

    monkeypatch.setattr("utils.resolve_media", slow)

    class _Abort:
        def waitForAbort(self, timeout=0):
            return True

    try:
        result = resolve_media_many(["a", "b"], _Abort())
    finally:
        gate.set()
    assert result == {}


def test_resolve_media_many_gives_up_after_limit(monkeypatch):
    import threading
    import time as _time

    gate = threading.Event()

    def slow(source, timeout=20):
        gate.wait(5)
        return "media:" + source, 1

    monkeypatch.setattr("utils.resolve_media", slow)

    class _Wait:
        def waitForAbort(self, timeout=0):
            _time.sleep(timeout)
            return False

    try:
        start = _time.monotonic()
        result = resolve_media_many(["a", "b"], _Wait(), limit=0.3)
        elapsed = _time.monotonic() - start
    finally:
        gate.set()
    assert result == {}
    assert elapsed < 2
