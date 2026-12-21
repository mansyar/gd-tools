"""Versioned SQLite WAL cache store for per-file tool results.

The lint and format runners used to write one JSON file per checked
source file under ``.gd-tools/cache/{lint,format}/``.  That layout is
replaced by a single SQLite database per tool in the same directory, so
``gd-tools clean --cache``/``--all`` keep working unchanged while reads
and writes go through one connection with WAL journaling and a busy
timeout.

All cache operations fail open: an unwritable, corrupt, or locked store
simply behaves as an empty cache and never fails the surrounding lint or
format run.  Schema changes are tracked with ``PRAGMA user_version``.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
"""SQLite schema version stored in ``PRAGMA user_version``."""

DB_FILENAME = "cache.sqlite3"
"""Database filename inside each tool's cache directory."""

BUSY_TIMEOUT_MS = 5000
"""Milliseconds to wait for a lock held by another connection/process."""

ConnectFunc = Callable[[str, int], sqlite3.Connection]


def _connect_database(db_path: str, busy_timeout_ms: int) -> sqlite3.Connection:
    """Open a SQLite connection usable across the runner's worker threads.

    Kept as a module-level factory so tests can inject connection
    failures without touching real file permissions.
    """
    return sqlite3.connect(
        db_path,
        timeout=busy_timeout_ms / 1000.0,
        check_same_thread=False,
    )


class ToolCacheStore:
    """Fail-open SQLite WAL cache keyed by resolved source-file path.

    Args:
        cache_dir: Directory that holds the database and any legacy
            ``*.json`` cache entries.
        connect: Optional connection factory taking ``(db_path, timeout_ms)``.
            Defaults to :func:`_connect_database`.
        busy_timeout_ms: Lock wait budget; defaults to module constant.
    """

    def __init__(
        self,
        cache_dir: str | Path,
        *,
        connect: ConnectFunc | None = None,
        busy_timeout_ms: int | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.db_path = self.cache_dir / DB_FILENAME
        self._connect: ConnectFunc = connect or _connect_database
        self._busy_timeout_ms = (
            BUSY_TIMEOUT_MS if busy_timeout_ms is None else busy_timeout_ms
        )
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self._disabled = False

    def __enter__(self) -> "ToolCacheStore":
        """Return this store for a ``with`` block."""
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Close the connection when leaving a ``with`` block."""
        self.close()

    def get(self, key: str) -> dict[str, Any] | None:
        """Return the cached payload for ``key``, or ``None`` on any failure."""
        with self._lock:
            conn = self._connection()
            if conn is None:
                return None
            try:
                row = conn.execute(
                    "SELECT payload FROM cache_entries WHERE path = ?",
                    (key,),
                ).fetchone()
            except sqlite3.Error:
                self._disable_locked()
                return None
        if row is None:
            return None
        try:
            payload = json.loads(row[0])
        except (TypeError, ValueError):
            return None
        if not isinstance(payload, dict):
            return None
        return payload

    def set(self, key: str, entry: Mapping[str, Any]) -> bool:
        """Persist ``entry`` for ``key`` in one atomic transaction.

        Returns:
            ``True`` when the row was committed, ``False`` when caching
            failed and the caller should continue without cache.
        """
        try:
            payload = json.dumps(entry, sort_keys=True)
        except (TypeError, ValueError):
            return False
        with self._lock:
            conn = self._connection()
            if conn is None:
                return False
            try:
                with conn:
                    conn.execute(
                        "INSERT INTO cache_entries (path, payload) "
                        "VALUES (?, ?) "
                        "ON CONFLICT(path) DO UPDATE SET "
                        "payload = excluded.payload",
                        (key, payload),
                    )
            except sqlite3.Error:
                self._disable_locked()
                return False
        return True

    def close(self) -> None:
        """Close the connection; later operations become no-ops."""
        with self._lock:
            self._disable_locked()

    def _connection(self) -> sqlite3.Connection | None:
        """Return the initialized connection, or ``None`` when disabled."""
        if self._disabled:
            return None
        if self._conn is not None:
            return self._conn
        conn: sqlite3.Connection | None = None
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            conn = self._connect(str(self.db_path), self._busy_timeout_ms)
            self._configure(conn)
        except (OSError, sqlite3.Error):
            if conn is not None:
                try:
                    conn.close()
                except (OSError, sqlite3.Error):
                    pass
            self._disabled = True
            return None
        self._conn = conn
        self._cleanup_legacy_json()
        return conn

    def _configure(self, conn: sqlite3.Connection) -> None:
        """Set WAL mode, busy timeout, and the versioned table schema."""
        conn.execute(f"PRAGMA busy_timeout = {int(self._busy_timeout_ms)}")
        conn.execute("PRAGMA journal_mode = WAL").fetchone()
        version_row = conn.execute("PRAGMA user_version").fetchone()
        version = version_row[0] if version_row else 0
        if version != SCHEMA_VERSION:
            with conn:
                conn.execute("DROP TABLE IF EXISTS cache_entries")
                conn.execute(
                    "CREATE TABLE cache_entries ("
                    "path TEXT PRIMARY KEY, "
                    "payload TEXT NOT NULL)"
                )
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        else:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS cache_entries ("
                "path TEXT PRIMARY KEY, "
                "payload TEXT NOT NULL)"
            )

    def _cleanup_legacy_json(self) -> None:
        """Best-effort remove legacy per-file JSON entries."""
        try:
            legacy_entries = list(self.cache_dir.glob("*.json"))
        except OSError:
            return
        for legacy in legacy_entries:
            try:
                legacy.unlink()
            except OSError:
                pass

    def _disable_locked(self) -> None:
        """Close and disable the store. Caller must hold ``self._lock``."""
        if self._conn is not None:
            try:
                self._conn.close()
            except (OSError, sqlite3.Error):
                pass
            self._conn = None
        self._disabled = True
