from typing import List
import sys
import urllib

# http://mirrors.kodi.tv/docs/python-docs/
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmc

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

# Get the plugin handle as an integer number.
__handle__ = int(sys.argv[1])
xbmc.log(str(sys.argv))


def build_shows_screen(shows: List[PlaylistLink]):
    playlist_list = []
    for show_playlists in shows:
        # create a list item using the song filename for the label
        li = xbmcgui.ListItem(label=show_playlists.title)
        li.setIsFolder(True)
        # build the plugin url for Kodi
        url = build_url({"mode": "playlist", **show_playlists.__dict__})
        # add the current list item to a list
        playlist_list.append((url, li, True))
    xbmcplugin.addDirectoryItems(__handle__, playlist_list, len(playlist_list))
    # set the content of the directory
    # xbmcplugin.setContent(__handle__, "show_playlists")
    xbmcplugin.endOfDirectory(__handle__)


def build_episodes_screen(episodes: List[EpisodeMediaLink], subpages: List[PlaylistLink]):
    items = []
    # Older shows only list the current year here and link the rest as
    # per-year archive pages; show those as folders so they stay reachable.
    for subpage in subpages:
        li = xbmcgui.ListItem(label=subpage.title)
        li.setIsFolder(True)
        url = build_url({"mode": "playlist", **subpage.__dict__})
        items.append((url, li, True))
    for episode in episodes:
        xbmc.log(str(episode.__dict__))
        li = xbmcgui.ListItem(label=episode.title)
        li.setProperty("IsPlayable", "true")
        # build the plugin url for Kodi
        url = build_url({"mode": "stream", "url": episode.source})
        items.append((url, li, False))
    xbmcplugin.addDirectoryItems(__handle__, items, len(items))
    xbmcplugin.endOfDirectory(__handle__)


def play_stream(url):
    # Episodes point at a player/m3u page, not a media file; resolve it now
    # (only when the user actually hits play) and hand Kodi the real URL.
    resolved_url = resolve_media_url(url)
    if not resolved_url:
        xbmc.log(f"Could not resolve a stream from {url}", xbmc.LOGERROR)
        xbmcplugin.setResolvedUrl(__handle__, False, listitem=xbmcgui.ListItem())
        return
    xbmc.log(f"Resolved stream: {resolved_url}", xbmc.LOGINFO)
    play_item = xbmcgui.ListItem(path=resolved_url)
    xbmcplugin.setResolvedUrl(__handle__, True, listitem=play_item)


def router():
    args = urllib.parse.parse_qs(sys.argv[2][1:])
    mode = args.get("mode", None)
    source = args.get("source", None)
    xbmc.log(f"router: {mode} {source}")
    match mode:
        case None:
            shows_page = get_page("https://wfmu.org/playlists")
            shows = parse_shows_page(shows_page)
            build_shows_screen(shows)
        case ["playlist"]:
            show_page = get_page("https://wfmu.org" + source[0])
            show_episodes = parse_show_page(show_page)
            show_subpages = parse_show_subpages(show_page)
            build_episodes_screen(show_episodes, show_subpages)
        case ["stream"]:
            play_stream(args["url"][0])


if __name__ == "__main__":
    router()
