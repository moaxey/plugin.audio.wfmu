"""WFMU Archives add-on: Kodi directory screens and playback routing."""

from __future__ import annotations

from typing import List, Optional
import os
import sys
import threading
import time
import urllib

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from resources.lib.offsets import OffsetCache, episode_key
from utils import (
    get_page,
    parse_shows_page,
    parse_show_page,
    parse_show_subpages,
    parse_show_metadata,
    load_show_index,
    resolve_media,
    ShowMetadata,
    PlaylistLink,
    build_url,
    EpisodeMediaLink,
)

SHOWS_URL = "https://wfmu.org/playlists"
ADDON = xbmcaddon.Addon()
ADDON_NAME = ADDON.getAddonInfo("name")

# User-facing messages live in resources/language/.../strings.po.
MSG_CANNOT_REACH = 32001
MSG_CANNOT_LOAD = 32002
MSG_CANNOT_PLAY = 32003
MSG_GENERIC = 32004
MSG_NO_AUDIO = 32005
MSG_NO_EPISODES = 32006

# Resolve the newest N episodes' offsets while building the list (a short
# blocking step) so they start at the offset with no initial blast; the rest
# are filled in by the background workers.
SYNC_RESOLVE_LIMIT = 24

# Get the plugin handle as an integer number.
HANDLE = int(sys.argv[1])

_OFFSETS: Optional[OffsetCache] = None


def offset_cache() -> OffsetCache:
    """The shared start-offset cache, filled in the background."""
    global _OFFSETS
    if _OFFSETS is None:
        profile = xbmcvfs.translatePath(
            "special://profile/addon_data/plugin.audio.wfmu/"
        )
        _OFFSETS = OffsetCache(
            os.path.join(profile, "offsets.json"),
            fetch_offset=lambda source: resolve_media(source)[1],
            abort=xbmc.Monitor().abortRequested,
        )
    return _OFFSETS


def string(string_id: int) -> str:
    """Return a localized add-on string."""
    return ADDON.getLocalizedString(string_id)


def fail(string_id: int) -> None:
    """Tell the user something went wrong and close the directory."""
    message = string(string_id)
    xbmc.log(f"plugin.audio.wfmu: failed: {message}", xbmc.LOGERROR)
    xbmcgui.Dialog().notification(ADDON_NAME, message, xbmcgui.NOTIFICATION_ERROR)
    xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def apply_music_info(li: "xbmcgui.ListItem", info: dict) -> None:
    """Fill a ListItem through the InfoTagMusic API (setInfo is deprecated)."""
    tag = li.getMusicInfoTag()
    if info.get("title"):
        tag.setTitle(info["title"])
    if info.get("artist"):
        tag.setArtist(info["artist"])
    if info.get("album"):
        tag.setAlbum(info["album"])
    if info.get("comment"):
        tag.setComment(info["comment"])
    if info.get("genre"):
        tag.setGenres([info["genre"]])
    if info.get("year"):
        tag.setYear(int(info["year"]))


def seek_when_playing(offset: int, unmute: bool = False) -> None:
    """Seek once playback starts.

    Kodi applies a start offset neither on the item a plugin hands to
    ``setResolvedUrl`` nor on the listing item, so playback begins at 0 and we
    seek after it starts. The caller mutes first so the preceding programme is
    not heard during the jump; we always unmute again, even on timeout.
    """

    def worker():
        player = xbmc.Player()
        monitor = xbmc.Monitor()
        deadline = time.monotonic() + 20
        try:
            while time.monotonic() < deadline:
                if monitor.abortRequested():
                    return
                try:
                    if player.isPlaying():
                        player.seekTime(offset)
                        return
                except Exception:  # noqa: BLE001 - player may not be ready yet
                    return
                monitor.waitForAbort(0.2)
        finally:
            if unmute:
                xbmc.executebuiltin("Mute")

    threading.Thread(target=worker, name="wfmu-seek", daemon=True).start()


def build_shows_screen(shows: List[PlaylistLink], metadata: dict) -> None:
    items = []
    for show_playlists in shows:
        li = xbmcgui.ListItem(label=show_playlists.title, offscreen=True)
        li.setIsFolder(True)
        meta = metadata.get(show_playlists.source) or {}
        image = meta.get("image")
        if image:
            li.setArt({"thumb": image, "fanart": image})
        info = {"title": show_playlists.title, "genre": "Radio"}
        if meta.get("description"):
            info["comment"] = meta["description"]
        if meta.get("host"):
            info["artist"] = meta["host"]
        apply_music_info(li, info)
        url = build_url({"mode": "playlist", **show_playlists.__dict__})
        items.append((url, li, True))
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.endOfDirectory(HANDLE)


def build_episodes_screen(
    episodes: List[EpisodeMediaLink],
    subpages: List[PlaylistLink],
    metadata: Optional[ShowMetadata] = None,
) -> None:
    items = []
    image = metadata.image if metadata else ""
    # Older shows only list the current year here and link the rest as
    # per-year archive pages; show those as folders so they stay reachable.
    for subpage in subpages:
        li = xbmcgui.ListItem(label=subpage.title, offscreen=True)
        li.setIsFolder(True)
        if image:
            li.setArt({"fanart": image})
        url = build_url({"mode": "playlist", **subpage.__dict__})
        items.append((url, li, True))
    cache = offset_cache()
    entries = [(episode_key(episode.source), episode.source) for episode in episodes]
    entries = [entry for entry in entries if entry[0]]
    # Resolve the newest episodes now so playback starts at the offset (Kodi
    # only honours StartOffset on the item returned here); the rest fill in
    # from the background workers.
    cache.resolve(entries[:SYNC_RESOLVE_LIMIT])
    cache.prefetch(entries)
    for episode in episodes:
        xbmc.log(str(episode.__dict__), xbmc.LOGDEBUG)
        li = xbmcgui.ListItem(label=episode.title, offscreen=True)
        li.setProperty("IsPlayable", "true")
        offset = cache.get(episode_key(episode.source))
        if offset:
            li.setProperty("StartOffset", str(offset))
        if image:
            li.setArt({"thumb": image, "fanart": image})
        info = {"title": episode.title, "genre": "Radio", "year": episode.date.year}
        if metadata:
            if metadata.title:
                info["album"] = metadata.title
            if metadata.host:
                info["artist"] = metadata.host
            if metadata.description:
                info["comment"] = metadata.description
        apply_music_info(li, info)
        # Episodes WFMU lists without an archive get a "nothing to play" action.
        url = (
            build_url({"mode": "stream", "url": episode.source})
            if episode.source
            else build_url({"mode": "unavailable"})
        )
        items.append((url, li, False))
    if not items:
        # Nothing at all to show; explain instead of presenting an empty folder.
        li = xbmcgui.ListItem(label=string(MSG_NO_EPISODES), offscreen=True)
        li.setProperty("IsPlayable", "true")
        items.append((build_url({"mode": "unavailable"}), li, False))
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.endOfDirectory(HANDLE)


def play_stream(url: str) -> None:
    # Episodes point at a player/m3u page, not a media file; resolve it now
    # (only when the user actually hits play) and hand Kodi the real URL.
    try:
        media_url, offset = resolve_media(url)
    except Exception as error:  # noqa: BLE001 - report any request failure
        xbmc.log(f"plugin.audio.wfmu: resolve failed: {error}", xbmc.LOGERROR)
        media_url, offset = None, 0
    if not media_url:
        xbmc.log(f"plugin.audio.wfmu: no stream for {url}", xbmc.LOGERROR)
        xbmcgui.Dialog().notification(
            ADDON_NAME, string(MSG_CANNOT_PLAY), xbmcgui.NOTIFICATION_ERROR
        )
        xbmcplugin.setResolvedUrl(HANDLE, False, listitem=xbmcgui.ListItem())
        return
    if offset:
        # Remember it so a later listing starts this episode at the right
        # point; Kodi drops an offset set on a resolved item.
        offset_cache().set(episode_key(url), offset)
    xbmc.log(f"Resolved stream: {media_url} (+{offset}s)", xbmc.LOGDEBUG)
    play_item = xbmcgui.ListItem(path=media_url, offscreen=True)
    if offset:
        # Silence the preceding programme while we seek past it.
        xbmc.executebuiltin("Mute")
    xbmcplugin.setResolvedUrl(HANDLE, True, listitem=play_item)
    if offset:
        seek_when_playing(offset, unmute=True)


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
            fail(MSG_CANNOT_REACH)
            return
        build_shows_screen(shows, load_show_index())
    elif mode == ["playlist"] and source:
        try:
            show_page = get_page("https://wfmu.org" + source[0])
            episodes = parse_show_page(show_page)
            subpages = parse_show_subpages(show_page)
            metadata = parse_show_metadata(show_page)
        except Exception as error:  # noqa: BLE001 - network / parse failure
            xbmc.log(f"plugin.audio.wfmu: {error}", xbmc.LOGERROR)
            fail(MSG_CANNOT_LOAD)
            return
        build_episodes_screen(episodes, subpages, metadata)
    elif mode == ["stream"]:
        play_stream(args["url"][0])
    elif mode == ["unavailable"]:
        xbmcgui.Dialog().notification(
            ADDON_NAME, string(MSG_NO_AUDIO), xbmcgui.NOTIFICATION_INFO
        )
        xbmcplugin.setResolvedUrl(HANDLE, False, listitem=xbmcgui.ListItem())


def run() -> None:
    xbmc.log(str(sys.argv), xbmc.LOGDEBUG)
    try:
        route()
    except Exception as error:  # noqa: BLE001 - last-resort safety net
        xbmc.log(f"plugin.audio.wfmu: unexpected error: {error}", xbmc.LOGERROR)
        mode = urllib.parse.parse_qs(sys.argv[2][1:]).get("mode")
        if mode == ["stream"]:
            xbmcplugin.setResolvedUrl(HANDLE, False, listitem=xbmcgui.ListItem())
        else:
            xbmcgui.Dialog().notification(
                ADDON_NAME, string(MSG_GENERIC), xbmcgui.NOTIFICATION_ERROR
            )
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
