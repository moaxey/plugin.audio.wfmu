from dataclasses import dataclass
from datetime import datetime
import json
import re
import sys
from typing import List
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Tag
import requests

# http://www.crummy.com/software/BeautifulSoup/bs4/doc/
from bs4 import BeautifulSoup


def build_url(query):
    base_url = sys.argv[0]
    return base_url + "?" + urlencode(query)


def get_page(url) -> BeautifulSoup:
    return BeautifulSoup(requests.get(url).text, "html.parser")


playlist_hrefs = re.compile(r"^/playlists/[A-Z]{2,4}$")


def is_playlist_anchor(tag: Tag) -> bool:
    return (
        tag.name == "a"
        and "href" in tag.attrs
        and playlist_hrefs.search(tag.attrs["href"]) is not None
    )


def is_djs_playlists_header(tag: Tag) -> bool:
    return tag.name == "b" and tag.get_text() == "DJ Playlists & Archives"


def is_listen_m3u_link(tag: Tag) -> bool:
    return (
        tag.name == "a"
        and "href" in tag.attrs
        and tag.attrs["href"].startswith("/listen.m3u?")
    )


@dataclass
class PlaylistLink:
    title: str
    description: str
    source: str


@dataclass
class EpisodeMediaLink:
    date: datetime
    title: str
    source: str
    playlist: str


whitespace_dash = re.compile(r"[\s\-]+")
starting_with_the = re.compile(r"^The ")


def parse_show_page(show_page: BeautifulSoup) -> List[EpisodeMediaLink]:
    episodes: List[EpisodeMediaLink] = []
    episode_groups = show_page.find(class_="showlist").find_all(name="ul")
    for episode_group in episode_groups:
        for episode_span in episode_group.find_all(name="span", class_="KDBepisode"):
            episode_els = [
                n
                for n in episode_span.next_siblings
                if n.name != "li" and n.get_text().replace("|", "").strip() != ""
            ]
            episode_date = datetime.strptime(
                episode_els[0].get_text().strip().split("\n")[0].rstrip(":"),
                "%B %d, %Y",
            ).astimezone(ZoneInfo("US/Eastern"))
            episode_title = episode_els[1].get_text().strip()
            try:
                episode_playlist_link = (
                    "https://wfmu.org"
                    + [
                        e for e in episode_els[2:] if "playlist" in e.get_text().lower()
                    ][0].attrs["href"]
                )
            except (KeyError, IndexError):
                episode_playlist_link = ""
            try:
                episode_media_link = (
                    "https://wfmu.org"
                    + [
                        e for e in episode_els[2:] if "mp3" in e.get_text().lower()
                    ].pop().attrs["href"]
                )
            except IndexError:
                episode_media_link = None
            try:
                popup_link = [
                    e for e in episode_els[2:] if "pop-up" in e.get_text().lower()
                ].pop().find(name="a")
            except IndexError:
                continue
            if episode_media_link is None:
                if len(episodes) < 20:
                    # This was too slow, need to implement pagination for these
                    popup_player = get_page(
                        "https://wfmu.org" + popup_link.attrs["href"]
                    )
                    playlist_page_data = popup_player.find(id="playlist-data")
                    playlist_data = (
                        {}
                        if playlist_page_data is None
                        else json.loads(playlist_page_data.get_text())
                    )
                    offset = sum(
                        [
                            a * b
                            for a, b in zip(
                                [
                                    int(n)
                                    for n in playlist_data["@attributes"][
                                        "offset"
                                    ].split(":")
                                ],
                                [3600, 60, 1],
                            )
                        ]
                    )
                    episode_media_link = (
                        "https:"
                        + playlist_data["mp4_server"]
                        + playlist_data["audio"]["@attributes"]["url"].rsplit(":", 1)[1]
                        + f"#t={offset}"
                    )
                else:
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
