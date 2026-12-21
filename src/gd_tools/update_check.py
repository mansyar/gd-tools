"""PyPI update notification module.

Checks PyPI for a newer version of ``gd-tools-cli`` and caches the
result locally (24h TTL) to avoid network calls on every invocation.
Command invocations only read a fresh cache; missing or stale cache
entries schedule a detached, non-blocking stdlib refresh worker that
updates the cache atomically. Fails silently on any error and can be
disabled via the ``GD_TOOLS_NO_UPDATE_CHECK`` environment variable.
"""

import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from packaging.version import parse as parse_version

from gd_tools import __version__
from gd_tools.json_envelope import is_json_mode
from gd_tools.verbosity import Verbosity, get_verbosity

PYPI_URL = "https://pypi.org/pypi/gd-tools-cli/json"
REQUEST_TIMEOUT = 3
CACHE_TTL_HOURS = 24
CACHE_DIR = Path.home() / ".gd-tools"
CACHE_FILENAME = "update-check.json"


def check_for_update() -> Optional[str]:
    """Return the latest version string if a fresh cached update exists.

    Never performs network I/O. A fresh cache entry (< 24h) is used for
    the current notice; a missing, stale, or corrupt cache schedules a
    detached refresh worker and returns ``None`` immediately. Suppressed
    in JSON mode, quiet mode, when ``GD_TOOLS_NO_UPDATE_CHECK=1``, and
    for dev installs (``__version__ == "0.0.0"``). All failures are silent.

    Returns:
        The latest version string from the fresh cache if an update is
        available, or ``None``.
    """
    # JSON mode suppresses the update check entirely.
    if is_json_mode():
        return None

    # Environment variable disables check entirely.
    if os.environ.get("GD_TOOLS_NO_UPDATE_CHECK") == "1":
        return None

    # Quiet verbosity suppresses non-essential update checks.
    if get_verbosity() == Verbosity.QUIET:
        return None

    # Skip dev install (editable install without metadata).
    if __version__ == "0.0.0":
        return None

    latest_version = _read_cached_version()
    if latest_version is None:
        _schedule_refresh()
        return None

    # Compare versions using packaging.version.parse().
    try:
        is_newer = parse_version(latest_version) > parse_version(__version__)
    except (TypeError, ValueError):
        return None
    if is_newer:
        return latest_version
    return None


def _read_cached_version() -> Optional[str]:
    """Read the cached latest version if the cache is fresh (< 24h).

    Returns ``None`` on cache miss, stale cache, or corrupt cache file
    (corrupt cache is treated as a cache miss).
    """
    cache_file = CACHE_DIR / CACHE_FILENAME
    if not cache_file.exists():
        return None
    try:
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        last_check = datetime.fromisoformat(data["last_check"])
        if last_check.tzinfo is None:
            last_check = last_check.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - last_check
        if age < timedelta(hours=CACHE_TTL_HOURS):
            return data["latest_version"]
        return None
    except (ValueError, KeyError, OSError, TypeError):
        return None


def _schedule_refresh() -> None:
    """Spawn the detached refresh worker, silently ignoring failures."""
    try:
        _spawn_refresh()
    except Exception:
        pass


def _spawn_refresh() -> None:
    """Start a detached background process that refreshes the cache.

    The worker's standard streams are connected to ``DEVNULL`` so it
    never writes into the CLI output stream or keeps the CLI alive.
    Platform-safe flags hide any console window on Windows
    (``CREATE_NO_WINDOW`` alone; Win32 ignores it when combined with
    ``DETACHED_PROCESS``) and detach via a new session on POSIX.
    """
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(
        [sys.executable, "-m", "gd_tools.update_check", "--refresh"],
        **kwargs,
    )


def _fetch_latest_version() -> Optional[str]:
    """Fetch the latest version from the PyPI JSON API.

    Returns ``None`` on any network or parsing error.
    """
    try:
        with urllib.request.urlopen(
            PYPI_URL, timeout=REQUEST_TIMEOUT
        ) as response:
            payload = response.read().decode("utf-8")
        data = json.loads(payload)
        return data["info"]["version"]
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        return None


def _write_cache(version: str) -> None:
    """Write the cache file atomically with the current timestamp and version.

    Creates the cache directory if it does not exist, writes to a temp
    file in the same directory, then replaces the cache file via
    ``os.replace``. Silently ignores write errors -- the main
    functionality is unaffected if the cache cannot be persisted.
    """
    tmp_path: Optional[Path] = None
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file = CACHE_DIR / CACHE_FILENAME
        entry = {
            "last_check": datetime.now(timezone.utc).isoformat(),
            "latest_version": version,
        }
        fd, tmp_name = tempfile.mkstemp(
            dir=str(CACHE_DIR),
            prefix=f".{CACHE_FILENAME}.",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(entry))
        os.replace(tmp_path, cache_file)
        tmp_path = None
    except (OSError, TypeError, ValueError):
        pass
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _refresh_cache() -> None:
    """Fetch the latest version and write the cache if available."""
    latest_version = _fetch_latest_version()
    if latest_version is not None:
        _write_cache(latest_version)


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point for the detached refresh worker.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Process exit code (always ``0``).
    """
    args = sys.argv[1:] if argv is None else argv
    if "--refresh" in args:
        try:
            _refresh_cache()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
