# plugin.audio.wfmu

A Kodi audio add-on for browsing and playing the
[WFMU](https://wfmu.org/) program archive (<https://wfmu.org/playlists>).

## Install

Kodi 20 (Nexus) or newer. Install the repository once, then the add-on (and
future updates) come from it:

1. Download the repository zip:
   <https://moaxey.github.io/plugin.audio.wfmu/repository.wfmu/repository.wfmu-1.0.0.zip>
2. In Kodi: **Settings → System → Add-ons** and enable **Unknown sources**.
3. **Settings → Add-ons → Install from zip file** and select the downloaded zip.
4. **Settings → Add-ons → Install from repository → WFMU Add-on Repository →
   Music add-ons → WFMU Archives Kodi audio Plugin → Install**.

The add-on then appears under **Add-ons → Music add-ons** (and in
**Music → Add-ons**).

## How it works

- `addon.xml` — Kodi add-on manifest.
- `default.py` — Kodi entry point and a small mode router:
  - no mode → the list of DJ shows
  - `playlist` → the episodes for a show
  - `stream` → resolve the selected episode and hand the media URL to Kodi
- `utils.py` — BeautifulSoup/requests scraping of the WFMU site.

Episodes are listed from the show page alone; the media URL is resolved
**lazily, only when the user presses play**. Every episode links to
`/flashplayer.php?…`, which redirects to the AccuPlayer page (`/archiveplayer/`)
whose `#audio-player` element carries the media URL; its `data-offset` (plus
`data-starttime`) becomes a `#t=` fragment for shows that share an archive.
Older episodes also offer a `/listen.m3u` playlist, but that can be a legacy
"jump" URL, so the flashplayer link is preferred and the m3u is only a fallback.

Resolving every episode up front would mean hundreds of requests per show, so
it is deferred to `resolve_media_url()` in `utils.py`.

## Show descriptions and artwork

Show pages also carry a blurb and often a picture. `parse_show_metadata()` reads
them (title, host, description, image), and `tools/build_show_index.py` scrapes
every show into `resources/shows.json`, **shipped inside the add-on** (the
add-on rules forbid fetching such content from the author's own server at run
time). The root listing reads that index and sets each show's artwork and
`comment`/`artist`; opening a show re-reads its page, so shows added since the
last release are covered too.

Coverage is partial and the markup is inconsistent: currently ~430/497 shows
yield a clean description and ~245 have artwork. Shows without them simply fall
back to the add-on icon and no comment.

## Add-on repository

`tools/build_repo.py` packages each add-on as `<id>/<id>-<version>.zip` and
generates the repository index `docs/addons.xml` + `docs/addons.xml.md5`, which
GitHub Pages serves at <https://moaxey.github.io/plugin.audio.wfmu/>. After
changing an add-on's version or files, rebuild and commit:

```sh
python tools/build_repo.py
git add docs && git commit -m "Rebuild repository"
```

`tools/build_show_index.py` regenerates the bundled show metadata
(`resources/shows.json`); run and commit it when you want to refresh it.

`tools/build_show_index.py` builds `docs/shows.json` (the per-show metadata
index); a scheduled GitHub Actions workflow refreshes it weekly.

## Development

Uses [uv](https://docs.astral.sh/uv/).

```sh
uv venv --python 3.11
uv pip install --python .venv/bin/python beautifulsoup4 requests pytest pytest-cov

pytest -m "not live"     # offline unit tests
pytest -m live           # tests that hit the live WFMU site
pytest --cov=utils --cov=resources --cov-report=term-missing
```

The add-on targets **Kodi 20 Nexus / LibreELEC 11 (Python 3.11) or newer**,
but the repository requires 3.8-compatible syntax, and the logic runs on
Python 3.8–3.13. `tox` (via `tox-uv`) runs the offline suite on all of them:

```sh
uv tool install tox --with tox-uv
tox                 # py38 .. py313
tox -e live         # network tests
tox -e coverage
```

Kodi's own modules (`xbmc`, `xbmcgui`, ...) are stubbed in `tests/conftest.py`,
so the plugin routing and screens are covered without a Kodi install.

## Credits

The add-on icon and fanart use WFMU's logo, taken from Wikimedia Commons
([File:WFMU.gif](https://commons.wikimedia.org/wiki/File:WFMU.gif)), where it is
tagged `{{PD-textlogo}}` — public domain (it also carries a `{{Trademark}}`
note). WFMU is a trademark of WFMU; this add-on is unofficial and not
affiliated with or endorsed by WFMU.

## License

MIT — see [LICENSE](LICENSE).
