"""Guards on addon.xml that the official repository enforces."""

from pathlib import Path
from xml.etree import ElementTree

ADDON_XML = Path(__file__).resolve().parent.parent / "addon.xml"


def test_news_within_length_limit():
    # xbmc.addon.metadata schema: <news> maxLength is 1500.
    root = ElementTree.parse(ADDON_XML).getroot()
    news = root.findtext(".//news") or ""
    assert len(news) <= 1500, f"<news> is {len(news)} characters (limit 1500)"


def test_name_has_no_kodi_or_xbmc():
    root = ElementTree.parse(ADDON_XML).getroot()
    assert "kodi" not in root.get("name", "").lower()
    assert "xbmc" not in root.get("name", "").lower()


def test_metadata_declares_icon_and_fanart():
    root = ElementTree.parse(ADDON_XML).getroot()
    assets = root.find(".//assets")
    assert assets is not None
    assert assets.find("icon") is not None
    assert assets.find("fanart") is not None
