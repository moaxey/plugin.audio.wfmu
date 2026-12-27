from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
import sys
from typing import List, Optional
from urllib.parse import urlencode

from bs4 import BeautifulSoup, NavigableString, Tag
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
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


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


def resolve_media_url(url: str) -> Optional[str]:
    """Resolve a listen link to a URL Kodi can actually play.

    ``/listen.m3u`` returns a one-line m3u playlist; ``/flashplayer.php``
    redirects to the AccuPlayer page, which embeds the media URL as the
    ``src`` of ``#audio-player``. Returns ``None`` when no media can be found.
    """
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "")
    body = response.text.strip()
    if "mpegurl" in content_type or body.startswith(("#EXTM3U", "http")):
        for line in body.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                return line
        return None
    return media_url_from_player_page(BeautifulSoup(response.text, "html.parser"))


def media_url_from_player_page(page: BeautifulSoup) -> Optional[str]:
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


_MONTH_NAMES = {number: name for name, number in _MONTHS.items()}
_MONTH_PATTERN = "|".join(_MONTHS)
_FULL_DATE = re.compile(r"\b(" + _MONTH_PATTERN + r")\s+(\d{1,2}),?\s+(\d{4})\b")
_MONTH_DAY = re.compile(r"\b(" + _MONTH_PATTERN + r")\s+(\d{1,2})\b")
_NUMERIC_DATE = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{2,4})\b")
_YEAR = re.compile(r"\b(19\d{2}|20\d{2})\b")
# How far back to look for the very first episode's metadata.
_HEADER_WINDOW = 200


def is_listen_link(href: str) -> bool:
    """True for links that resolve to a playable archive.

    ``/flashplayer.php`` (the AccuPlayer pop-up) is used by current pages;
    older ones also offer ``/listen.m3u?...&archive=...``. Plain live-stream
    m3u links carry no archive id and are ignored.
    """
    return href.startswith("/flashplayer.php") or (
        href.startswith("/listen.m3u") and "archive=" in href
    )


def date_from_text(text: str, current_year: Optional[int]):
    """Best-effort episode date from the text around a listen link.

    Understands ``May 8, 2023``, numeric ``11.26.14`` and a month/day with no
    year (``July 24:``), the year then coming from a nearby year heading.
    """
    match = None
    for match in _FULL_DATE.finditer(text):
        pass
    if match:
        return (int(match.group(3)), _MONTHS[match.group(1)], int(match.group(2)))
    for match in _NUMERIC_DATE.finditer(text):
        pass
    if match:
        year = int(match.group(3))
        if year < 100:
            year += 2000 if year <= datetime.now().year % 100 else 1900
        return (year, int(match.group(1)), int(match.group(2)))
    for match in _MONTH_DAY.finditer(text):
        pass
    if match:
        years = _YEAR.findall(text)
        year = int(years[-1]) if years else current_year
        if year:
            return (year, _MONTHS[match.group(1)], int(match.group(2)))
    return None


def episode_metadata(window, current_year):
    """Pull ``(date, title, playlist, year)`` out of one episode's nodes."""
    chunks = []
    title = ""
    playlist = ""
    for node in window:
        if isinstance(node, NavigableString):
            text = str(node).strip()
            if text:
                chunks.append(text)
            continue
        if not isinstance(node, Tag):
            continue
        if node.name in ("a", "b"):
            text = node.get_text(" ", strip=True)
            if text:
                chunks.append(text)
        if node.name == "b":
            text = node.get_text(" ", strip=True)
            if text and not _YEAR.fullmatch(text):
                title = text
        if node.name == "a" and "/playlists/shows/" in node.attrs.get("href", ""):
            playlist = "https://wfmu.org" + node.attrs["href"]
    text = " ".join(chunks)
    years = _YEAR.findall(text)
    return (
        date_from_text(text, current_year),
        title,
        playlist,
        int(years[-1]) if years else current_year,
    )


def parse_show_page(show_page: BeautifulSoup) -> List[EpisodeMediaLink]:
    """Parse a show's episode list.

    WFMU uses several generations of markup: ``<ul>`` lists, layout tables and
    hand-written ``<div class="showlist">`` blocks, some without any
    ``KDBepisode`` markers. Rather than depend on any of that, episodes are
    located by their listen link -- the date, title and playlist link always
    come before it, so the nodes between one listen link and the next describe
    exactly one episode.
    """
    scope = show_page.find(class_="showlist") or show_page
    nodes = list(scope.descendants)
    positions = {id(node): index for index, node in enumerate(nodes)}
    listen_links = [
        node
        for node in nodes
        if isinstance(node, Tag)
        and node.attrs.get("href")
        and is_listen_link(node.attrs["href"])
    ]

    episodes: List[EpisodeMediaLink] = []
    current: Optional[EpisodeMediaLink] = None
    current_year: Optional[int] = None
    for index, anchor in enumerate(listen_links):
        end = positions[id(anchor)]
        previous = listen_links[index - 1] if index else None
        start = (
            positions[id(previous)] + 1
            if previous is not None
            else max(0, end - _HEADER_WINDOW)
        )
        date, title, playlist, current_year = episode_metadata(
            nodes[start:end], current_year
        )
        href = anchor.attrs["href"]
        if date is not None:
            if current is not None:
                episodes.append(current)
            year, month, day = date
            current = EpisodeMediaLink(
                date=datetime(year, month, day),
                title=title or f"{_MONTH_NAMES[month]} {day}, {year}",
                source="https://wfmu.org" + href,
                playlist=playlist,
            )
        elif current is None:
            # A listen link with no episode metadata before it (e.g. a live
            # stream); nothing to attach it to.
            continue
        # Some episodes expose both an m3u and an AccuPlayer link; the latter
        # resolves to a cleaner URL, so upgrade to it when we see one.
        if href.startswith("/flashplayer.php") and not current.source.startswith(
            "https://wfmu.org/flashplayer.php"
        ):
            current.source = "https://wfmu.org" + href
    if current is not None:
        episodes.append(current)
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
