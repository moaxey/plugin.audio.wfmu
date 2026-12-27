"""Plugin routing/screens, exercised with stubbed Kodi modules."""

from datetime import datetime

from utils import EpisodeMediaLink, PlaylistLink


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
    main.run()
    names = [call[0] for call in kodi.calls]
    assert "addDirectoryItems" in names and "endOfDirectory" in names
    items = _items(kodi)
    assert items[0][2] is True
    assert items[0][1].is_folder is True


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
    main.run()
    items = _items(kodi)
    assert len(items) == 2
    assert items[0][2] is True  # year folder
    assert items[1][2] is False  # playable episode


def test_stream_resolves(load_main, kodi, monkeypatch):
    main = load_main("?mode=stream&url=https%3a%2f%2fwfmu.org%2fflashplayer.php")
    monkeypatch.setattr(
        main, "resolve_media_url", lambda url: "https://arch.wfmu.org/x.mp3"
    )
    main.run()
    assert ("setResolvedUrl", 1, True) in kodi.calls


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


def test_stream_reports_error(load_main, kodi, monkeypatch):
    main = load_main("?mode=stream&url=x")

    def boom(url):
        raise RuntimeError("offline")

    monkeypatch.setattr(main, "resolve_media_url", boom)
    main.run()
    assert ("setResolvedUrl", 1, False) in kodi.calls
    assert kodi.dialog.notifications
