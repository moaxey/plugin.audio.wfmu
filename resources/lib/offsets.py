"""Persistent cache of episode start offsets, filled in the background.

Kodi only honours the ``StartOffset`` of the item selected in a listing, not
the one a plugin hands to ``setResolvedUrl`` (``CPluginDirectory::
GetPluginResult`` copies path/info only). So an episode's offset has to be
known when the list is built -- and finding it costs one request per episode.
The cache is therefore filled by background workers and applied on later
listings, without blocking playback or navigation.

Stdlib only, so it can be modelled and tested off-device; the Kodi-specific
bits (profile path, abort signal, fetch function) are injected.
"""

from __future__ import annotations

import json
import os
import queue
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, Iterable, List, Optional, Tuple

DEFAULT_WORKERS = 4


def episode_key(source: str) -> str:
    """Cache key (``"show:archive"``) for an episode's listen URL.

    Returns an empty string when the URL has no archive id (nothing to look
    up), so callers can skip it.
    """
    if not source:
        return ""
    query = urllib.parse.parse_qs(urllib.parse.urlparse(source).query)
    show = (query.get("show") or [""])[0]
    archive = (query.get("archive") or [""])[0]
    return f"{show}:{archive}" if show and archive else ""


class OffsetCache:
    """A JSON file of ``"show:archive" -> start offset (seconds)``.

    ``fetch_offset`` maps an episode's listen URL to its offset (or None); it
    is called from the background workers. ``abort`` should return True once
    Kodi is shutting down so the workers stop.
    """

    def __init__(
        self,
        path: str,
        fetch_offset: Callable[[str], Optional[int]],
        workers: int = DEFAULT_WORKERS,
        abort: Optional[Callable[[], bool]] = None,
    ) -> None:
        self._path = path
        self._fetch = fetch_offset
        self._workers = max(1, workers)
        self._abort = abort or (lambda: False)
        self._lock = threading.Lock()
        self._data: Dict[str, int] = self._load()
        self._queued: set = set()
        self._queue: "queue.Queue[Tuple[str, str]]" = queue.Queue()
        self._started = False
        self._active = 0

    # -- persistence ----------------------------------------------------
    def _load(self) -> Dict[str, int]:
        try:
            with open(self._path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        result: Dict[str, int] = {}
        for key, value in data.items():
            try:
                result[str(key)] = int(value)
            except (TypeError, ValueError):
                continue
        return result

    def _save(self) -> None:
        directory = os.path.dirname(self._path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        temp = f"{self._path}.tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, sort_keys=True)
        os.replace(temp, self._path)

    # -- public API -----------------------------------------------------
    def get(self, key: str) -> Optional[int]:
        if not key:
            return None
        with self._lock:
            return self._data.get(key)

    def set(self, key: str, offset: Optional[int]) -> None:
        if not key or not offset:
            return
        with self._lock:
            self._data[key] = int(offset)
            self._save()

    def prefetch(self, items: Iterable[Tuple[str, str]]) -> int:
        """Queue ``(key, source)`` pairs whose offset is not cached yet.

        Returns how many were newly queued.
        """
        fresh: List[Tuple[str, str]] = []
        with self._lock:
            for key, source in items:
                if not key or key in self._data or key in self._queued:
                    continue
                self._queued.add(key)
                fresh.append((key, source))
        for item in fresh:
            self._queue.put(item)
        if fresh:
            self._ensure_workers()
        return len(fresh)

    def resolve(self, items: Iterable[Tuple[str, str]], workers: int = 24) -> int:
        """Resolve ``(key, source)`` pairs now, blocking (used for the items on
        the first screen so playback starts at the right point, no seek).
        """
        todo: List[Tuple[str, str]] = []
        with self._lock:
            for key, source in items:
                if not key or key in self._data or key in self._queued:
                    continue
                self._queued.add(key)
                todo.append((key, source))
        if not todo:
            return 0
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            offsets = list(pool.map(self._safe_fetch, [src for _, src in todo]))
        for (key, _), offset in zip(todo, offsets):
            with self._lock:
                self._queued.discard(key)
            if offset:
                self.set(key, offset)
        return len(todo)

    def pending(self) -> int:
        with self._lock:
            return len(self._queued)

    def wait_idle(self, timeout: float = 30.0) -> bool:
        """Block until the queue drains (used by tests/models)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.pending() == 0 and self._active == 0:
                return True
            time.sleep(0.02)
        return self.pending() == 0 and self._active == 0

    # -- workers --------------------------------------------------------
    def _ensure_workers(self) -> None:
        with self._lock:
            if self._started:
                return
            self._started = True
        for index in range(self._workers):
            threading.Thread(
                target=self._worker, name=f"wfmu-offset-{index}", daemon=True
            ).start()

    def _safe_fetch(self, source: str) -> Optional[int]:
        try:
            return self._fetch(source)
        except Exception:  # noqa: BLE001 - a bad fetch must not kill the worker
            return None

    def _worker(self) -> None:
        while not self._abort():
            try:
                key, source = self._queue.get(timeout=1)
            except queue.Empty:
                continue
            with self._lock:
                self._active += 1
            offset = self._safe_fetch(source)
            with self._lock:
                self._active -= 1
                self._queued.discard(key)
            if offset:
                self.set(key, offset)
