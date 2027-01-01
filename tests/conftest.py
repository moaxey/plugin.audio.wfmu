"""Minimal Kodi module stubs so the plugin glue can be tested off-device."""

import importlib
import sys
import tempfile
import types

import pytest

_PROFILE_DIR = tempfile.mkdtemp(prefix="wfmu-kodi-profile-")


class _MusicInfoTag:
    """Records InfoTagMusic setters back onto the owning ListItem."""

    def __init__(self, item):
        self.item = item

    def setTitle(self, value):
        self.item.info["title"] = value

    def setArtist(self, value):
        self.item.info["artist"] = value

    def setAlbum(self, value):
        self.item.info["album"] = value

    def setComment(self, value):
        self.item.info["comment"] = value

    def setGenres(self, value):
        self.item.info["genre"] = value

    def setYear(self, value):
        self.item.info["year"] = value


class _ListItem:
    def __init__(self, label="", path=None, offscreen=False, **kwargs):
        self.label = label
        self.path = path
        self.offscreen = offscreen
        self.properties = {}
        self.art = {}
        self.info = {}
        self.is_folder = False

    def setIsFolder(self, value):
        self.is_folder = value

    def setProperty(self, key, value):
        self.properties[key] = value

    def setArt(self, art):
        self.art.update(art)

    def setInfo(self, info_type, info):
        self.info.update(info)

    def getMusicInfoTag(self):
        return _MusicInfoTag(self)


class _Monitor:
    def abortRequested(self):
        return False

    def waitForAbort(self, timeout=0):
        return False


class _PlayItem:
    def __init__(self, path):
        self.path = path

    def getPath(self):
        return self.path


class _Player:
    # Every Player the add-on creates, so tests can inspect the seek calls.
    instances = []

    def __init__(self):
        self.seeks = []
        self.playing = None
        self.started = True  # simulate onAVStarted having already fired
        query = sys.argv[2] if len(sys.argv) > 2 else ""
        self.item_path = sys.argv[0] + query
        _Player.instances.append(self)

    def isPlaying(self):
        return True

    def getPlayingFile(self):
        return self.playing

    def getPlayingItem(self):
        return _PlayItem(self.item_path)

    def seekTime(self, seconds):
        self.seeks.append(seconds)

    def onAVStarted(self):
        self.started = True


class _Dialog:
    def __init__(self):
        self.notifications = []

    def notification(self, heading, message, icon=None, **kwargs):
        self.notifications.append((heading, message, icon))


class _Addon:
    def getAddonInfo(self, key):
        return "WFMU Archives" if key == "name" else ""

    def getLocalizedString(self, string_id):
        return f"string-{string_id}"


class KodiStubs:
    """Records everything the plugin passes to the Kodi API."""

    def __init__(self):
        self.reset()
        self._install()

    def reset(self):
        self.logs = []
        self.calls = []
        self.listitems = []
        self.builtins = []
        self.dialog = _Dialog()
        _Player.instances.clear()

    def _listitem(self, label="", **kwargs):
        item = _ListItem(label=label, **kwargs)
        self.listitems.append(item)
        return item

    def _install(self):
        self.xbmc = types.ModuleType("xbmc")
        self.xbmc.LOGDEBUG = 0
        self.xbmc.LOGINFO = 1
        self.xbmc.LOGERROR = 4
        self.xbmc.log = lambda message, level=0: self.logs.append((level, message))
        self.xbmc.Monitor = _Monitor
        self.xbmc.LOGINFO = 1
        self.player = _Player()
        self.xbmc.Player = _Player
        self.players = _Player.instances
        self.xbmc.executebuiltin = lambda command, wait=False: self.builtins.append(
            command
        )

        self.xbmcgui = types.ModuleType("xbmcgui")
        self.xbmcgui.ListItem = self._listitem
        self.xbmcgui.NOTIFICATION_INFO = "info"
        self.xbmcgui.NOTIFICATION_WARNING = "warning"
        self.xbmcgui.NOTIFICATION_ERROR = "error"
        self.xbmcgui.Dialog = lambda: self.dialog

        self.xbmcplugin = types.ModuleType("xbmcplugin")
        self.xbmcplugin.addDirectoryItems = lambda handle, items, total: self.calls.append(
            ("addDirectoryItems", handle, list(items))
        )
        self.xbmcplugin.endOfDirectory = lambda handle, succeeded=True: self.calls.append(
            ("endOfDirectory", handle, succeeded)
        )
        self.xbmcplugin.setResolvedUrl = lambda handle, ok, listitem=None: self.calls.append(
            ("setResolvedUrl", handle, ok)
        )

        self.xbmcaddon = types.ModuleType("xbmcaddon")
        self.xbmcaddon.Addon = lambda *args, **kwargs: _Addon()

        sys.modules.update(
            {
                "xbmc": self.xbmc,
                "xbmcgui": self.xbmcgui,
                "xbmcplugin": self.xbmcplugin,
                "xbmcaddon": self.xbmcaddon,
            }
        )


@pytest.fixture
def kodi():
    return KodiStubs()


@pytest.fixture
def load_main(kodi, monkeypatch):
    """Import a fresh resources.lib.main for a given plugin query string."""

    def _load(query=""):
        kodi.reset()
        monkeypatch.setattr(sys, "argv", ["plugin://plugin.audio.wfmu/", "1", query])
        sys.modules.pop("resources.lib.main", None)
        return importlib.import_module("resources.lib.main")

    return _load
