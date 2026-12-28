#!/usr/bin/env python3
"""Build ``docs/shows.json``: per-show title, host, description and artwork.

Scrapes the WFMU show pages (the same pages the add-on lists episodes from) so
the add-on can show a blurb and picture for every series without fetching all
of them at runtime. The result is shipped inside the add-on as
``resources/shows.json`` (an add-on rule: this must not be fetched from the
author's own server).

Run from anywhere::

    python tools/build_show_index.py
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESOURCES = ROOT / "resources"
sys.path.insert(0, str(ROOT))

from utils import get_page, parse_shows_page, parse_show_metadata  # noqa: E402

WFMU = "https://wfmu.org"


def collect(show):
    try:
        metadata = parse_show_metadata(get_page(WFMU + show.source))
    except Exception:  # noqa: BLE001 - skip a show we cannot read
        return show.source, None
    return show.source, {
        "title": metadata.title or show.title,
        "host": metadata.host,
        "description": metadata.description,
        "image": metadata.image,
    }


def main() -> int:
    shows = parse_shows_page(get_page(WFMU + "/playlists"))
    result: dict[str, dict[str, str]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for source, data in pool.map(collect, shows):
            if data:
                result[source] = data

    # No timestamp: the file must be byte-stable when the data is unchanged so
    # the weekly workflow only commits real changes.
    payload = {
        "count": len(result),
        "shows": result,
    }
    RESOURCES.mkdir(parents=True, exist_ok=True)
    (RESOURCES / "shows.json").write_text(json.dumps(payload, indent=1, sort_keys=True))

    described = sum(1 for d in result.values() if d["description"])
    pictured = sum(1 for d in result.values() if d["image"])
    print(
        f"{len(result)}/{len(shows)} shows -> resources/shows.json "
        f"(descriptions {described}, images {pictured})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
