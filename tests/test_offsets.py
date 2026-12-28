"""Unit tests for the offset cache and its background workers."""

import json

from resources.lib.offsets import OffsetCache, episode_key


def test_episode_key():
    assert (
        episode_key("https://wfmu.org/flashplayer.php?show=171341&archive=298609")
        == "171341:298609"
    )
    assert episode_key("https://wfmu.org/listen.m3u?show=1&archive=2") == "1:2"
    assert episode_key("") == ""
    assert episode_key("https://wfmu.org/playlists/WP") == ""


def test_set_get_and_persist(tmp_path):
    path = str(tmp_path / "offsets.json")
    cache = OffsetCache(path, fetch_offset=lambda source: None)
    cache.set("1:2", 457)
    assert cache.get("1:2") == 457
    assert json.load(open(path))["1:2"] == 457
    # a fresh instance reads the same file
    assert OffsetCache(path, fetch_offset=lambda source: None).get("1:2") == 457


def test_get_missing_is_none(tmp_path):
    cache = OffsetCache(str(tmp_path / "o.json"), fetch_offset=lambda source: None)
    assert cache.get("nope") is None
    assert cache.get("") is None


def test_prefetch_fills_cache(tmp_path):
    calls = []

    def fetch(source):
        calls.append(source)
        return 457

    cache = OffsetCache(str(tmp_path / "o.json"), fetch_offset=fetch, workers=2)
    assert cache.prefetch([("1:2", "src-a"), ("3:4", "src-b")]) == 2
    assert cache.wait_idle(5)
    assert cache.get("1:2") == 457 and cache.get("3:4") == 457
    assert sorted(calls) == ["src-a", "src-b"]


def test_resolve_is_blocking_and_caches(tmp_path):
    cache = OffsetCache(str(tmp_path / "o.json"), fetch_offset=lambda s: 457, workers=1)
    assert cache.resolve([("1:2", "a"), ("3:4", "b")], workers=2) == 2
    assert cache.get("1:2") == 457 and cache.get("3:4") == 457
    assert cache.resolve([("1:2", "a")]) == 0  # already cached


def test_prefetch_skips_cached_and_dedupes(tmp_path):
    cache = OffsetCache(str(tmp_path / "o.json"), fetch_offset=lambda s: 1, workers=1)
    cache.set("1:2", 99)
    assert cache.prefetch([("1:2", "src")]) == 0
    assert cache.get("1:2") == 99
    assert cache.prefetch([("3:4", "src")]) == 1
    assert cache.prefetch([("3:4", "src")]) == 0


def test_bad_fetch_is_ignored(tmp_path):
    def fetch(source):
        raise RuntimeError("boom")

    cache = OffsetCache(str(tmp_path / "o.json"), fetch_offset=fetch, workers=1)
    cache.prefetch([("1:2", "a")])
    assert cache.wait_idle(5)
    assert cache.get("1:2") is None


def test_workers_stop_on_abort(tmp_path):
    stop = {"flag": False}
    cache = OffsetCache(
        str(tmp_path / "o.json"),
        fetch_offset=lambda s: 1,
        workers=1,
        abort=lambda: stop["flag"],
    )
    cache.prefetch([("1:2", "a")])
    assert cache.wait_idle(5)
    stop["flag"] = True
    assert cache.get("1:2") == 1
