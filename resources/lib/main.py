"""WFMU Archives add-on: Kodi directory screens and playback routing."""

from __future__ import annotations

from typing import List
import sys
import urllib

import xbmc
import xbmcgui
import xbmcplugin

from utils import (
    get_page,
    parse_shows_page,
    parse_show_page,
    parse_show_subpages,
    resolve_media_url,
    PlaylistLink,
    build_url,
    EpisodeMediaLink,
)

SHOWS_URL = "https://wfmu.org/playlists"

# Get the plugin handle as an integer number.
HANDLE = int(sys.argv[1])


def fail(message: str) -> None:
    """Tell the user something went wrong and close the directory."""
    xbmc.log(f"plugin.audio.wfmu: {message}", xbmc.LOGERROR)
    xbmcgui.Dialog().notification("WFMU", message, xbmcgui.NOTIFICATION_ERROR)
    xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def build_shows_screen(shows: List[PlaylistLink]) -> None:
    items = []
    for show_playlists in shows:
        li = xbmcgui.ListItem(label=show_playlists.title, offscreen=True)
        li.setIsFolder(True)
        url = build_url({"mode": "playlist", **show_playlists.__dict__})
        items.append((url, li, True))
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.endOfDirectory(HANDLE)


def build_episodes_screen(
    episodes: List[EpisodeMediaLink], subpages: List[PlaylistLink]
) -> None:
    items = []
    # Older shows only list the current year here and link the rest as
    # per-year archive pages; show those as folders so they stay reachable.
    for subpage in subpages:
        li = xbmcgui.ListItem(label=subpage.title, offscreen=True)
        li.setIsFolder(True)
        url = build_url({"mode": "playlist", **subpage.__dict__})
        items.append((url, li, True))
    for episode in episodes:
        xbmc.log(str(episode.__dict__), xbmc.LOGDEBUG)
        li = xbmcgui.ListItem(label=episode.title, offscreen=True)
        li.setProperty("IsPlayable", "true")
        url = build_url({"mode": "stream", "url": episode.source})
        items.append((url, li, False))
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.endOfDirectory(HANDLE)


def play_stream(url: str) -> None:
    # Episodes point at a player/m3u page, not a media file; resolve it now
    # (only when the user actually hits play) and hand Kodi the real URL.
    try:
        resolved_url = resolve_media_url(url)
    except Exception as error:  # noqa: BLE001 - report any network failure
        xbmc.log(f"plugin.audio.wfmu: resolve failed: {error}", xbmc.LOGERROR)
        xbmcgui.Dialog().notification(
            "WFMU", "Could not reach wfmu.org", xbmcgui.NOTIFICATION_ERROR
        )
        resolved_url = None
    if not resolved_url:
        xbmc.log(f"Could not resolve a stream from {url}", xbmc.LOGERROR)
        xbmcplugin.setResolvedUrl(HANDLE, False, listitem=xbmcgui.ListItem())
        return
    xbmc.log(f"Resolved stream: {resolved_url}", xbmc.LOGDEBUG)
    play_item = xbmcgui.ListItem(path=resolved_url, offscreen=True)
    xbmcplugin.setResolvedUrl(HANDLE, True, listitem=play_item)


def route() -> None:
    args = urllib.parse.parse_qs(sys.argv[2][1:])
    mode = args.get("mode", None)
    source = args.get("source", None)
    xbmc.log(f"router: {mode} {source}", xbmc.LOGDEBUG)
    if mode is None:
        try:
            shows = parse_shows_page(get_page(SHOWS_URL))
        except Exception as error:  # noqa: BLE001 - network / parse failure
            xbmc.log(f"plugin.audio.wfmu: {error}", xbmc.LOGERROR)
            fail("Could not reach wfmu.org")
            return
        build_shows_screen(shows)
    elif mode == ["playlist"] and source:
        try:
            show_page = get_page("https://wfmu.org" + source[0])
            episodes = parse_show_page(show_page)
            subpages = parse_show_subpages(show_page)
        except Exception as error:  # noqa: BLE001 - network / parse failure
            xbmc.log(f"plugin.audio.wfmu: {error}", xbmc.LOGERROR)
            fail("Could not load this show")
            return
        build_episodes_screen(episodes, subpages)
    elif mode == ["stream"]:
        play_stream(args["url"][0])


def run() -> None:
    xbmc.log(str(sys.argv), xbmc.LOGDEBUG)
    route()
