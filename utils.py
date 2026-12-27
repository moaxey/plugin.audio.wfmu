from dataclasses import dataclass
from datetime import datetime
import re
import sys
from typing import List
from urllib.parse import urlencode

from bs4 import BeautifulSoup, Tag
import requests

# WFMU is fronted by Cloudflare; a browser-ish UA keeps us from being treated
# as a suspicious scraper.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 plugin.audio.wfmu"
)


def build_url(query):
    base_url = sys.argv[0]
    return base_url + "?" + urlencode(query)


def get_page(url) -> BeautifulSoup:
    return BeautifulSoup(
        requests.get(url, headers={"User-Agent": USER_AGENT}).text,
        "html.parser",
    )


playlist_hrefs = re.compile(r"^/playlists/[A-Z]{2,4}$")


def is_playlist_anchor(tag: Tag) -> bool:
    return (
        tag.name == "a"
        and "href" in tag.attrs
        and playlist_hrefs.search(tag.attrs["href"]) is not None
    )


def is_djs_playlists_header(tag: Tag) -> bool:
    return tag.name == "b" and tag.get_text() == "DJ Playlists & Archives"


@dataclass
class PlaylistLink:
    title: str
    description: str
    source: str


@dataclass
class EpisodeMediaLink:
    date: datetime
    title: str
    # A page that still has to be resolved to a playable media URL. Either a
    # legacy /listen.m3u playlist or a /flashplayer.php (AccuPlayer) link.
    source: str
    playlist: str


def media_link_from_elements(elements: List[Tag]) -> str | None:
    """Find the resolvable listen URL for an episode.

    Current WFMU pages expose a ``/flashplayer.php`` pop-up link (which now
    redirects to the AccuPlayer page carrying the media URL and its offset).
    Older episodes also carry a ``/listen.m3u`` playlist, but the flashplayer
    link is always present and yields a cleaner URL, so prefer it; the m3u is
    only a fallback.
    """
    hrefs = []
    for element in elements:
        if not isinstance(element, Tag):
            continue
        anchor = element if element.name == "a" else element.find(name="a")
        if anchor is None or "href" not in anchor.attrs:
            continue
        hrefs.append(anchor.attrs["href"])
    for href in hrefs:
        if href.startswith("/flashplayer.php"):
            return "https://wfmu.org" + href
    for href in hrefs:
        if href.startswith("/listen.m3u?"):
            return "https://wfmu.org" + href
    return None


def resolve_media_url(url: str) -> str | None:
    """Resolve a listen link to a URL Kodi can actually play.

    ``/listen.m3u`` returns a one-line m3u playlist; ``/flashplayer.php``
    redirects to the AccuPlayer page, which embeds the media URL as the
    ``src`` of ``#audio-player``. Returns ``None`` when no media can be found.
    """
    response = requests.get(url, headers={"User-Agent": USER_AGENT})
    content_type = response.headers.get("content-type", "")
    body = response.text.strip()
    if "mpegurl" in content_type or body.startswith(("#EXTM3U", "http")):
        for line in body.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                return line
        return None
    return media_url_from_player_page(BeautifulSoup(response.text, "html.parser"))


def media_url_from_player_page(page: BeautifulSoup) -> str | None:
    """Extract the playable media URL from an AccuPlayer page."""
    player = page.find(id="audio-player")
    if player is None:
        return None
    source = player.attrs.get("src")
    if not source:
        return None
    offset = player_start_offset(page)
    return f"{source}#t={offset}" if offset else source


def player_start_offset(page: BeautifulSoup) -> int:
    """Seconds into the media file where this show/segment begins.

    Archives can be shared between episodes, in which case the AccuPlayer
    records the show start as ``data-offset`` (and an optional
    ``data-starttime`` for playlist segments).
    """
    body = page.find("body")
    if body is None:
        return 0

    def as_int(attr: str) -> int:
        try:
            return int(body.attrs.get(attr, 0))
        except (TypeError, ValueError):
            return 0

    return as_int("data-offset") + as_int("data-starttime")


whitespace_dash = re.compile(r"[\s\-]+")
starting_with_the = re.compile(r"^The ")


# WFMU episode dates are rendered as e.g. "May 8, 2023".
_MONTHS = {
    "January": 1,
    "February": 2,
    "March": 3,
    "April": 4,
    "May": 5,
    "June": 6,
    "July": 7,
    "August": 8,
    "September": 9,
    "October": 10,
    "November": 11,
    "December": 12,
}


def parse_episode_date(text: str) -> datetime:
    """Parse an episode date such as ``"May 8, 2023"``.

    Deliberately avoids ``datetime.strptime``: its lazy ``_strptime`` hook is
    unreliable inside Kodi's embedded interpreter, where it raises
    ``TypeError: 'NoneType' object is not callable`` once an addon has been
    re-invoked a few times. The format is fixed, so a direct construction is
    both simpler and dependable.
    """
    month_name, day, year = text.replace(",", "").split()
    return datetime(int(year), _MONTHS[month_name], int(day))


_year_playlists = re.compile(r"^\d{4} playlists$")


def parse_show_subpages(show_page: BeautifulSoup) -> List[PlaylistLink]:
    """Find links to a show's per-year archive pages.

    Older WFMU programmes list only the current year on their main page and
    link the rest as e.g. ``2021 playlists``; without these the show looks
    almost empty.
    """
    subpages: List[PlaylistLink] = []
    seen = set()
    for anchor in show_page.find_all(name="a", href=True):
        href = anchor.attrs["href"]
        label = anchor.get_text().strip()
        if not _year_playlists.match(label):
            continue
        if not href.startswith("/playlists/") or href in seen:
            continue
        seen.add(href)
        subpages.append(PlaylistLink(title=label, description="", source=href))
    return subpages


def parse_show_page(show_page: BeautifulSoup) -> List[EpisodeMediaLink]:
    episodes: List[EpisodeMediaLink] = []
    showlist = show_page.find(class_="showlist")
    if showlist is None:
        return episodes
    for episode_group in showlist.find_all(name="ul"):
        for episode_span in episode_group.find_all(name="span", class_="KDBepisode"):
            # Keep the title <b> even when empty: some older shows render
            # "<b></b>", and dropping it would push the "See the playlist"
            # anchor into the title position.
            episode_els = [
                n
                for n in episode_span.next_siblings
                if n.name != "li"
                and (n.name == "b" or n.get_text().replace("|", "").strip() != "")
            ]
            if not episode_els:
                continue
            date_text = episode_els[0].get_text().strip().split("\n")[0].rstrip(":")
            try:
                episode_date = parse_episode_date(date_text)
            except (ValueError, KeyError):
                continue
            rest = episode_els[1:]
            episode_title = ""
            for el in rest:
                if isinstance(el, Tag) and el.name == "b":
                    episode_title = el.get_text().strip()
                    break
            episode_title = episode_title or date_text
            episode_playlist_link = ""
            for el in rest:
                # rest mixes Tags and text nodes; text nodes are str subclasses
                # whose .find is str.find, so skip them explicitly.
                if not isinstance(el, Tag):
                    continue
                anchor = el if el.name == "a" else el.find(name="a")
                if anchor is None:
                    continue
                href = anchor.attrs.get("href", "")
                if "/playlists/shows/" in href:
                    episode_playlist_link = "https://wfmu.org" + href
                    break
            # Resolution is deferred to playback: fetching every episode's
            # player page here would mean hundreds of requests per show.
            episode_media_link = media_link_from_elements(rest)
            if episode_media_link is None:
                continue
            episodes.append(
                EpisodeMediaLink(
                    date=episode_date,
                    title=episode_title,
                    source=episode_media_link,
                    playlist=episode_playlist_link,
                )
            )
    return episodes


def parse_shows_page(shows_page: BeautifulSoup) -> List[PlaylistLink]:
    shows: List[PlaylistLink] = []
    try:
        dj_archives = (
            shows_page.find(is_djs_playlists_header)
            .find_parent(name="font")  # type: ignore
            .find_next_sibling(name="ul")  # type: ignore
            .find_all(is_playlist_anchor)  # type: ignore
        )
    except AttributeError:
        return []
    for dj in dj_archives:
        dj_data = dj.find_parent(name="font")
        shows.append(
            PlaylistLink(
                title=dj_data.find("b").get_text(),
                description=whitespace_dash.sub(" ", dj.previous_sibling).strip(),
                source=dj.attrs["href"],
            )
        )
    return sorted(shows, key=lambda playlist: starting_with_the.sub("", playlist.title))
