#!/usr/bin/env python3
"""Build the Kodi add-on repository into ``docs/`` for GitHub Pages.

For every add-on it writes ``docs/<id>/<id>-<version>.zip`` (a zip whose top
level is the add-on folder), then generates ``docs/addons.xml`` -- the index a
Kodi repository add-on reads -- plus its ``.md5`` checksum.

Run from anywhere::

    python tools/build_repo.py
"""

from __future__ import annotations

import hashlib
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

# addon id -> (source directory, files to include in the package)
ADDONS: dict[str, tuple[Path, list[str]]] = {
    "plugin.audio.wfmu": (
        ROOT,
        [
            "addon.xml",
            "default.py",
            "utils.py",
            "icon.png",
            "fanart.png",
            "LICENSE",
            "resources/shows.json",
            "resources/lib/main.py",
            "resources/language/resource.language.en_gb/strings.po",
        ],
    ),
    "repository.wfmu": (
        ROOT / "repository.wfmu",
        ["addon.xml", "icon.png"],
    ),
}


def version_of(addon_xml: Path) -> str:
    return ElementTree.parse(addon_xml).getroot().get("version", "")


def addon_element(addon_xml: Path) -> str:
    """Return just the ``<addon>...</addon>`` element from an addon.xml."""
    text = addon_xml.read_text()
    start = text.index("<addon")
    end = text.rindex("</addon>") + len("</addon>")
    return text[start:end]


def main() -> int:
    # Only remove what this script owns, so sibling generated files such as
    # shows.json (see tools/build_show_index.py) survive a rebuild.
    DOCS.mkdir(parents=True, exist_ok=True)
    for addon_id in ADDONS:
        shutil.rmtree(DOCS / addon_id, ignore_errors=True)
    (DOCS / "addons.xml").unlink(missing_ok=True)
    (DOCS / "addons.xml.md5").unlink(missing_ok=True)
    # Stop GitHub Pages' Jekyll from touching the generated files.
    (DOCS / ".nojekyll").write_text("")

    elements: list[str] = []
    for addon_id, (src, files) in ADDONS.items():
        version = version_of(src / "addon.xml")
        out_dir = DOCS / addon_id
        out_dir.mkdir(parents=True)
        zip_path = out_dir / f"{addon_id}-{version}.zip"
        # Deterministic archive (fixed timestamps, no compression) so that a
        # rebuild in CI produces byte-identical output.
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as zf:
            for name in files:
                path = src / name
                if not path.exists():
                    continue
                info = zipfile.ZipInfo(
                    f"{addon_id}/{name}", date_time=(1980, 1, 1, 0, 0, 0)
                )
                info.compress_type = zipfile.ZIP_STORED
                info.external_attr = 0o644 << 16
                zf.writestr(info, path.read_bytes())
        print(f"packed {zip_path.relative_to(ROOT)} ({zip_path.stat().st_size} bytes)")
        elements.append(addon_element(src / "addon.xml"))

    addons_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        "<addons>\n" + "\n".join(elements) + "\n</addons>\n"
    )
    (DOCS / "addons.xml").write_text(addons_xml)
    md5 = hashlib.md5(addons_xml.encode()).hexdigest()
    (DOCS / "addons.xml.md5").write_text(md5)
    print(f"wrote docs/addons.xml (md5 {md5})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
