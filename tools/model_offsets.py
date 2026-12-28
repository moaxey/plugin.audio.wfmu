#!/usr/bin/env python3
"""Model the episode offset cache locally: no Kodi, no network.

Shows the intended behaviour -- opening a show lists immediately, background
workers fill the cache while the list is on screen, and a later visit applies
the offsets as StartOffset on the episode items.

    python tools/model_offsets.py
"""

import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from resources.lib.offsets import OffsetCache, episode_key  # noqa: E402

FETCH_SECONDS = 0.15


def fake_fetch(source: str) -> int:
    """Pretend to fetch an archiveplayer page (offset = archive id * 10)."""
    time.sleep(FETCH_SECONDS)
    return int(episode_key(source).split(":")[1]) * 10


def show_episodes(count: int):
    return [
        (f"https://wfmu.org/flashplayer.php?show=1&archive={n}", n)
        for n in range(1, count + 1)
    ]


def applied(cache, episodes) -> int:
    return sum(1 for source, _ in episodes if cache.get(episode_key(source)))


def main() -> None:
    path = str(Path(tempfile.mkdtemp()) / "offsets.json")
    cache = OffsetCache(path, fetch_offset=fake_fetch, workers=4)
    episodes = show_episodes(20)
    total = len(episodes)

    start = time.monotonic()
    cache.prefetch([(episode_key(source), source) for source, _ in episodes])
    print(f"visit 1: listed {total} episodes in {time.monotonic() - start:.3f}s")
    print(f"         {applied(cache, episodes)}/{total} offsets known (none yet)\n")

    while cache.pending():
        time.sleep(0.3)
        print(f"  on screen: {applied(cache, episodes)}/{total} offsets cached")
    cache.wait_idle(10)

    print(f"\nvisit 2: {applied(cache, episodes)}/{total} offsets applied as StartOffset")
    print(f"cache file: {path}")


if __name__ == "__main__":
    main()
