# plugin.audio.wfmu

A Kodi audio add-on for browsing and playing the
[WFMU](https://wfmu.org/) program archive (<https://wfmu.org/playlists>).

## How it works

- `addon.xml` — Kodi add-on manifest.
- `default.py` — Kodi entry point and a small mode router:
  - no mode → the list of DJ shows
  - `playlist` → the episodes for a show
  - `stream` → resolve the selected episode and hand the media URL to Kodi
- `utils.py` — BeautifulSoup/requests scraping of the WFMU site.

Episodes are listed from the show page alone; the media URL is resolved
**lazily, only when the user presses play**. This matters because WFMU serves
two kinds of listen link and each needs an extra request to turn into audio:

- older episodes use `/listen.m3u?show=…&archive=…`, a one-line m3u playlist
  pointing at an mp3;
- current episodes use `/flashplayer.php?…`, which redirects to the AccuPlayer
  page (`/archiveplayer/`) whose `#audio-player` element carries the media URL.
  Its `data-offset` (plus `data-starttime`) is turned into a `#t=` fragment for
  shows that share an archive file.

Resolving every episode up front would mean hundreds of requests per show, so
it is deferred to `resolve_media_url()` in `utils.py`.

## Development

Uses [uv](https://docs.astral.sh/uv/). Requires Python 3.11+.

The oldest supported Kodi is **20 Nexus / LibreELEC 11**, which ships Python
3.11; `.python-version` and `.gitlab-ci.yml` are pinned there so the floor is
not regressed.

```sh
uv venv --python 3.11
uv pip install --python .venv/bin/python beautifulsoup4 requests pytest
.venv/bin/python -m pytest
```

Note: the tests exercise the live WFMU site.

## License

MIT — see [LICENSE](LICENSE).
