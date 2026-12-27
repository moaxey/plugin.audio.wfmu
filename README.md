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

## Add-on repository

`tools/build_repo.py` packages each add-on as `<id>/<id>-<version>.zip` and
generates the repository index `docs/addons.xml` + `docs/addons.xml.md5`, which
GitHub Pages serves at <https://moaxey.github.io/plugin.audio.wfmu/>. After
changing an add-on's version or files, rebuild and commit:

```sh
python tools/build_repo.py
git add docs && git commit -m "Rebuild repository"
```

## Development

Uses [uv](https://docs.astral.sh/uv/). Requires Python 3.11+.

The oldest supported Kodi is **20 Nexus / LibreELEC 11**, which ships Python
3.11; `.python-version` and the GitHub Actions workflows are pinned there so
the floor is not regressed.

```sh
uv venv --python 3.11
uv pip install --python .venv/bin/python beautifulsoup4 requests pytest
.venv/bin/python -m pytest
```

Note: the tests exercise the live WFMU site.

## License

MIT — see [LICENSE](LICENSE).
