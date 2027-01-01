"""Plugin routing/screens, exercised with stubbed Kodi modules."""

from datetime import datetime

import pytest

from utils import EpisodeMediaLink, PlaylistLink, ShowMetadata


def _items(kodi):
    return [call[2] for call in kodi.calls if call[0] == "addDirectoryItems"][0]


def test_root_lists_shows(load_main, kodi, monkeypatch):
    main = load_main("")
    monkeypatch.setattr(main, "get_page", lambda url: object())
    monkeypatch.setattr(
        main,
        "parse_shows_page",
        lambda page: [PlaylistLink("A Show", "desc", "/playlists/AS")],
    )
    monkeypatch.setattr(main, "load_show_index", lambda *a, **k: {})
    main.run()
    names = [call[0] for call in kodi.calls]
    assert "addDirectoryItems" in names and "endOfDirectory" in names
    items = _items(kodi)
    assert items[0][2] is True
    assert items[0][1].is_folder is True


def test_root_applies_show_metadata(load_main, kodi, monkeypatch):
    main = load_main("")
    monkeypatch.setattr(main, "get_page", lambda url: object())
    monkeypatch.setattr(
        main,
        "parse_shows_page",
        lambda page: [PlaylistLink("A Show", "", "/playlists/AS")],
    )
    monkeypatch.setattr(
        main,
        "load_show_index",
        lambda *a, **k: {
            "/playlists/AS": {
                "description": "A blurb",
                "host": "A Host",
                "image": "https://img/x.jpg",
            }
        },
    )
    main.run()
    item = _items(kodi)[0][1]
    assert item.art["thumb"] == "https://img/x.jpg"
    assert item.info["comment"] == "A blurb"
    assert item.info["artist"] == "A Host"


def test_playlist_lists_subpages_and_episodes(load_main, kodi, monkeypatch):
    main = load_main("?mode=playlist&source=%2fplaylists%2fBZ")
    monkeypatch.setattr(main, "get_page", lambda url: object())
    monkeypatch.setattr(
        main,
        "parse_show_page",
        lambda page: [
            EpisodeMediaLink(
                datetime(2023, 5, 8), "Episode", "https://wfmu.org/flashplayer.php?x", ""
            )
        ],
    )
    monkeypatch.setattr(
        main,
        "parse_show_subpages",
        lambda page: [PlaylistLink("2021 playlists", "", "/playlists/BZ2021")],
    )
    monkeypatch.setattr(
        main,
        "parse_show_metadata",
        lambda page: ShowMetadata(
            title="BZ", host="A Host", description="A blurb", image="https://img/bz.jpg"
        ),
    )
    main.run()
    items = _items(kodi)
    assert len(items) == 2
    assert items[0][2] is True  # year folder
    assert items[1][2] is False  # playable episode
    assert items[1][1].art["thumb"] == "https://img/bz.jpg"
    assert items[1][1].info["album"] == "BZ"


def test_playlist_uses_direct_media_for_newest(load_main, kodi, monkeypatch):
    main = load_main("?mode=playlist&source=%2fplaylists%2fAY")
    src = "https://wfmu.org/flashplayer.php?show=1&archive=2"
    monkeypatch.setattr(main, "get_page", lambda url: object())
    monkeypatch.setattr(
        main, "parse_show_page", lambda page: [EpisodeMediaLink(datetime(2026, 7, 5), "Ep", src, "")]
    )
    monkeypatch.setattr(main, "parse_show_subpages", lambda page: [])
    monkeypatch.setattr(main, "parse_show_metadata", lambda page: ShowMetadata())
    monkeypatch.setattr(
        main, "resolve_media_many", lambda sources, *a, **k: {src: ("https://arch.wfmu.org/x.mp3", 457)}
    )
    main.run()
    items = _items(kodi)
    assert items[0][0] == "https://arch.wfmu.org/x.mp3"  # direct, not a plugin url
    assert items[0][1].properties["StartOffset"] == "457"


def test_playlist_marks_episodes_without_audio(load_main, kodi, monkeypatch):
    main = load_main("?mode=playlist&source=%2fplaylists%2fAZ")
    monkeypatch.setattr(main, "get_page", lambda url: object())
    monkeypatch.setattr(
        main,
        "parse_show_page",
        lambda page: [
            EpisodeMediaLink(datetime(2002, 10, 10), "Swimming Headless", "", "")
        ],
    )
    monkeypatch.setattr(main, "parse_show_subpages", lambda page: [])
    monkeypatch.setattr(main, "parse_show_metadata", lambda page: ShowMetadata())
    monkeypatch.setattr(main, "resolve_media_many", lambda sources, *a, **k: {})
    main.run()
    items = _items(kodi)
    assert len(items) == 1
    assert "mode=unavailable" in items[0][0]


def test_empty_show_gets_a_message(load_main, kodi, monkeypatch):
    main = load_main("?mode=playlist&source=%2fplaylists%2fIW")
    monkeypatch.setattr(main, "get_page", lambda url: object())
    monkeypatch.setattr(main, "parse_show_page", lambda page: [])
    monkeypatch.setattr(main, "parse_show_subpages", lambda page: [])
    monkeypatch.setattr(main, "parse_show_metadata", lambda page: ShowMetadata())
    monkeypatch.setattr(main, "resolve_media_many", lambda sources, *a, **k: {})
    main.run()
    items = _items(kodi)
    assert len(items) == 1
    assert items[0][1].label == "string-32006"


def test_unavailable_route_notifies(load_main, kodi):
    main = load_main("?mode=unavailable")
    main.run()
    assert kodi.dialog.notifications
    assert ("setResolvedUrl", 1, False) in kodi.calls


def test_stream_resolves(load_main, kodi, monkeypatch):
    main = load_main("?mode=stream&url=x")
    monkeypatch.setattr(
        main, "resolve_media", lambda url: ("https://arch.wfmu.org/x.mp3", 0)
    )
    main.run()
    assert ("setResolvedUrl", 1, True) in kodi.calls
    assert kodi.listitems[-1].path == "https://arch.wfmu.org/x.mp3"
    assert kodi.builtins == []  # no seek, so no mute


def test_stream_seeks_to_offset(load_main, kodi, monkeypatch):
    main = load_main("?mode=stream&url=x")
    monkeypatch.setattr(
        main, "resolve_media", lambda url: ("https://arch.wfmu.org/x.mp3", 457)
    )
    main.run()
    # The plugin waits for Kodi's start event, then seeks the item it resolved.
    assert kodi.players[-1].seeks == [457]
    assert kodi.builtins == []  # never touches the user's mute


def test_seek_waits_for_the_start_event(load_main, kodi, monkeypatch):
    # Nothing was playing: the seek must not go out before Kodi opens the
    # stream and reports that this item started.
    main = load_main("?mode=stream&url=x")
    player = main.EpisodePlayer()
    player.started = False

    class FlipMonitor:
        def __init__(self):
            self.calls = 0

        def waitForAbort(self, timeout=0):
            self.calls += 1
            if self.calls == 1:
                player.started = True  # Kodi starts the item while we wait
                return False
            return True

    monkeypatch.setattr(main.xbmc, "Monitor", lambda: FlipMonitor())
    main.seek_when_playing(player, 457)
    assert player.seeks == [457]


def test_stream_never_seeks_another_item(load_main, kodi, monkeypatch):
    # Something else (e.g. a video) started: a seek would overwrite its resume
    # point, so we must not touch it.
    main = load_main("?mode=stream&url=x")
    monkeypatch.setattr(
        main, "resolve_media", lambda url: ("https://arch.wfmu.org/x.mp3", 457)
    )

    class OtherItem:
        def getPath(self):
            return "smb://nas/film.mkv"

    class OtherPlayer(main.EpisodePlayer):
        def getPlayingItem(self):
            return OtherItem()

    class OneShotMonitor:
        def __init__(self):
            self.calls = 0

        def waitForAbort(self, timeout=0):
            self.calls += 1
            return self.calls >= 2

    monkeypatch.setattr(main, "EpisodePlayer", OtherPlayer)
    monkeypatch.setattr(main.xbmc, "Monitor", lambda: OneShotMonitor())
    main.run()
    assert kodi.players[-1].seeks == []


def test_stream_reports_error(load_main, kodi, monkeypatch):
    main = load_main("?mode=stream&url=x")

    def boom(url):
        raise RuntimeError("offline")

    monkeypatch.setattr(main, "resolve_media", boom)
    main.run()
    assert ("setResolvedUrl", 1, False) in kodi.calls
    assert kodi.dialog.notifications


def test_root_reports_network_error(load_main, kodi, monkeypatch):
    main = load_main("")

    def boom(url):
        raise RuntimeError("offline")

    monkeypatch.setattr(main, "get_page", boom)
    main.run()
    assert ("endOfDirectory", 1, False) in kodi.calls
    assert kodi.dialog.notifications


def test_playlist_reports_network_error(load_main, kodi, monkeypatch):
    main = load_main("?mode=playlist&source=%2fplaylists%2fBZ")

    def boom(url):
        raise RuntimeError("offline")

    monkeypatch.setattr(main, "get_page", boom)
    main.run()
    assert ("endOfDirectory", 1, False) in kodi.calls


def test_run_safety_net_closes_directory(load_main, kodi, monkeypatch):
    main = load_main("")

    def boom():
        raise RuntimeError("unexpected")

    monkeypatch.setattr(main, "route", boom)
    main.run()
    assert ("endOfDirectory", 1, False) in kodi.calls
    assert kodi.dialog.notifications


def test_run_safety_net_stream(load_main, kodi, monkeypatch):
    main = load_main("?mode=stream&url=x")

    def boom():
        raise RuntimeError("unexpected")

    monkeypatch.setattr(main, "route", boom)
    main.run()
    assert ("setResolvedUrl", 1, False) in kodi.calls
