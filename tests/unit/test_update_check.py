"""Unit tests for the PyPI update check module."""

import json
import os
import subprocess
import sys
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from gd_tools import update_check
from gd_tools.update_check import check_for_update

pytestmark = pytest.mark.unit


# --- Helpers ---


def _make_cache_entry(version: str, hours_ago: float = 0) -> dict:
    """Create a cache entry dict with the given version and age."""
    timestamp = (
        datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    ).isoformat()
    return {"last_check": timestamp, "latest_version": version}


def _write_cache_file(cache_dir, version: str, hours_ago: float = 0) -> None:
    """Write a cache file in the given directory."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "update-check.json"
    entry = _make_cache_entry(version, hours_ago)
    cache_file.write_text(json.dumps(entry), encoding="utf-8")


# --- Fresh cache notices (no network, no refresh) ---


def test_fresh_cache_returns_notice_without_network_or_spawn(
    tmp_path, mock_urlopen
):
    """FR-4, AC-5: Fresh cache yields the notice with no refresh/network."""
    _write_cache_file(tmp_path, "1.0.0", hours_ago=1)
    with (
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
        mock_urlopen(json_data={"info": {"version": "2.0.0"}}) as mock_open,
    ):
        result = check_for_update()
    assert result == "1.0.0"
    spawn_refresh.assert_not_called()
    mock_open.assert_not_called()


def test_returns_none_when_fresh_cache_matches_installed(
    tmp_path, mock_urlopen
):
    """FR-4: Fresh cache matching installed version returns None."""
    _write_cache_file(tmp_path, "0.1.0", hours_ago=1)
    with (
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
        mock_urlopen() as mock_open,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_not_called()
    mock_open.assert_not_called()


def test_returns_none_when_fresh_cache_older_than_installed(
    tmp_path, mock_urlopen
):
    """FR-4: Fresh cache older than installed version returns None."""
    _write_cache_file(tmp_path, "1.0.0", hours_ago=1)
    with (
        patch("gd_tools.update_check.__version__", "2.0.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
        mock_urlopen() as mock_open,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_not_called()
    mock_open.assert_not_called()


def test_unparseable_fresh_cache_version_returns_none(tmp_path):
    """FR-4: Unparseable cached version stays silent and schedules no refresh."""
    _write_cache_file(tmp_path, "not-a-version", hours_ago=1)
    with (
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_not_called()


# --- Missing/stale/corrupt cache schedules exactly one refresh ---


def test_stale_cache_schedules_refresh_and_returns_none_immediately(
    tmp_path, mock_urlopen
):
    """FR-4, AC-5: Stale cache schedules refresh, never blocks on network."""
    _write_cache_file(tmp_path, "1.0.0", hours_ago=25)
    with (
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
        mock_urlopen(json_data={"info": {"version": "2.0.0"}}) as mock_open,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_called_once_with()
    mock_open.assert_not_called()


def test_missing_cache_schedules_refresh_and_returns_none(
    tmp_path, mock_urlopen
):
    """FR-4, AC-5: Missing cache schedules refresh and returns None."""
    with (
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
        mock_urlopen(json_data={"info": {"version": "2.0.0"}}) as mock_open,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_called_once_with()
    mock_open.assert_not_called()


def test_corrupt_cache_schedules_refresh_and_returns_none(
    tmp_path, mock_urlopen
):
    """FR-4, AC-5: Corrupt cache is treated as a miss and schedules refresh."""
    cache_file = tmp_path / "update-check.json"
    cache_file.write_text("not valid json {{{", encoding="utf-8")
    with (
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
        mock_urlopen(json_data={"info": {"version": "2.0.0"}}) as mock_open,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_called_once_with()
    mock_open.assert_not_called()


def test_cache_missing_keys_schedules_refresh(tmp_path):
    """FR-4: Cache missing required keys is treated as a miss."""
    cache_file = tmp_path / "update-check.json"
    cache_file.write_text(json.dumps({"last_check": "2026-01-01"}), "utf-8")
    with (
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_called_once_with()


def test_spawn_failure_is_silent(tmp_path):
    """NFR-4: Failure to spawn the detached worker never raises."""
    with (
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch(
            "gd_tools.update_check._spawn_refresh",
            side_effect=OSError("cannot spawn"),
        ),
    ):
        result = check_for_update()
    assert result is None


# --- Suppression rules ---


def test_skips_check_for_dev_install(tmp_path):
    """FR-4: Returns None when __version__ is '0.0.0'."""
    with (
        patch("gd_tools.update_check.__version__", "0.0.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_not_called()


def test_env_var_disables_check(tmp_path):
    """FR-4: GD_TOOLS_NO_UPDATE_CHECK=1 skips check entirely."""
    with (
        patch.dict("os.environ", {"GD_TOOLS_NO_UPDATE_CHECK": "1"}),
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_not_called()


def test_json_mode_disables_check(tmp_path):
    """FR-4: JSON mode suppresses cache refresh entirely."""
    with (
        patch("gd_tools.update_check.is_json_mode", return_value=True),
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_not_called()


def test_quiet_mode_disables_check(tmp_path):
    """FR-4: Quiet verbosity suppresses cache refresh entirely."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.QUIET)
    with (
        patch("gd_tools.update_check.__version__", "0.1.0"),
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
    ):
        result = check_for_update()
    assert result is None
    spawn_refresh.assert_not_called()


# --- urllib fetch ---


def test_fetch_latest_version_parses_pypi_json(mock_urlopen):
    """FR-4: Fetch uses urllib.request and parses info.version."""
    with mock_urlopen(json_data={"info": {"version": "1.2.3"}}) as mock_open:
        result = update_check._fetch_latest_version()
    assert result == "1.2.3"
    mock_open.assert_called_once_with(
        update_check.PYPI_URL, timeout=update_check.REQUEST_TIMEOUT
    )


def test_fetch_latest_version_returns_none_on_url_error(mock_urlopen):
    """AC-5: urllib network errors stay silent."""
    error = urllib.error.URLError("offline")
    with mock_urlopen(side_effect=error):
        result = update_check._fetch_latest_version()
    assert result is None


def test_fetch_latest_version_returns_none_on_timeout(mock_urlopen):
    """AC-5: Timeout errors stay silent."""
    with mock_urlopen(side_effect=TimeoutError("timed out")):
        result = update_check._fetch_latest_version()
    assert result is None


def test_fetch_latest_version_returns_none_on_json_parse_error(mock_urlopen):
    """AC-5: Invalid JSON response stays silent."""
    with mock_urlopen(payload=b"not valid json {"):
        result = update_check._fetch_latest_version()
    assert result is None


def test_fetch_latest_version_returns_none_on_key_error(mock_urlopen):
    """AC-5: Missing info.version stays silent."""
    with mock_urlopen(json_data={"info": {}}):
        result = update_check._fetch_latest_version()
    assert result is None


def test_fetch_latest_version_returns_none_on_unexpected_shape(mock_urlopen):
    """AC-5: Non-object JSON response stays silent."""
    with mock_urlopen(json_data=["unexpected"]):
        result = update_check._fetch_latest_version()
    assert result is None


# --- Atomic cache writes ---


def test_write_cache_is_atomic_and_leaves_no_temp_files(tmp_path):
    """AC-6: Cache is written via temp file + os.replace."""
    cache_file = tmp_path / "update-check.json"
    with (
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch(
            "gd_tools.update_check.os.replace", wraps=os.replace
        ) as mock_replace,
    ):
        update_check._write_cache("2.0.0")
    mock_replace.assert_called_once()
    source, destination = mock_replace.call_args.args
    assert Path(source) != cache_file
    assert Path(source).suffix == ".tmp"
    assert Path(destination) == cache_file
    assert not Path(source).exists()
    assert list(tmp_path.iterdir()) == [cache_file]
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    assert data["latest_version"] == "2.0.0"
    assert "last_check" in data


def test_write_cache_failure_is_silent_and_cleans_up_temp(tmp_path):
    """AC-6: Replace failure is silent, keeps old cache, removes temp file."""
    cache_file = tmp_path / "update-check.json"
    cache_file.write_text("old-content", encoding="utf-8")
    with (
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch(
            "gd_tools.update_check.os.replace",
            side_effect=OSError("disk full"),
        ),
    ):
        update_check._write_cache("2.0.0")
    assert cache_file.read_text(encoding="utf-8") == "old-content"
    assert list(tmp_path.iterdir()) == [cache_file]


def test_write_cache_directory_created_if_not_exists(tmp_path):
    """AC-6: Cache directory is created if it does not exist."""
    cache_dir = tmp_path / ".gd-tools"
    with patch("gd_tools.update_check.CACHE_DIR", cache_dir):
        update_check._write_cache("2.0.0")
    assert cache_dir.exists()
    assert (cache_dir / "update-check.json").exists()


def test_write_cache_silent_when_cache_dir_unusable(tmp_path):
    """AC-6: Directory creation failures never raise."""
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("file", encoding="utf-8")
    with patch("gd_tools.update_check.CACHE_DIR", blocker):
        update_check._write_cache("2.0.0")


def test_write_cache_silent_when_mkstemp_fails(tmp_path):
    """AC-6: Temp-file creation failures never raise."""
    with (
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        patch(
            "gd_tools.update_check.tempfile.mkstemp",
            side_effect=OSError("no space"),
        ),
    ):
        update_check._write_cache("2.0.0")


# --- Detached refresh worker and spawn helper ---


def test_refresh_worker_fetches_and_writes_cache(
    tmp_path, mock_urlopen, capsys
):
    """AC-5, AC-6: Worker refreshes cache with no stdout/stderr output."""
    with (
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        mock_urlopen(json_data={"info": {"version": "2.0.0"}}),
    ):
        exit_code = update_check.main(["--refresh"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == ""
    assert captured.err == ""
    data = json.loads(
        (tmp_path / "update-check.json").read_text(encoding="utf-8")
    )
    assert data["latest_version"] == "2.0.0"


def test_refresh_worker_silent_on_fetch_failure(tmp_path, mock_urlopen, capsys):
    """NFR-4: Worker tolerates offline network with no output."""
    with (
        patch("gd_tools.update_check.CACHE_DIR", tmp_path),
        mock_urlopen(side_effect=urllib.error.URLError("offline")),
    ):
        exit_code = update_check.main(["--refresh"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == ""
    assert captured.err == ""
    assert not (tmp_path / "update-check.json").exists()


def test_refresh_worker_without_flag_does_nothing():
    """Worker entrypoint without --refresh does not fetch or write."""
    with patch("gd_tools.update_check._fetch_latest_version") as fetch:
        exit_code = update_check.main([])
    assert exit_code == 0
    fetch.assert_not_called()


def test_spawn_refresh_posix_uses_start_new_session():
    """NFR-6: POSIX spawn detaches with start_new_session=True."""
    with (
        patch.object(update_check.sys, "platform", "linux"),
        patch("gd_tools.update_check.subprocess.Popen") as mock_popen,
    ):
        update_check._spawn_refresh()
    mock_popen.assert_called_once()
    args, kwargs = mock_popen.call_args
    assert args[0] == [
        sys.executable,
        "-m",
        "gd_tools.update_check",
        "--refresh",
    ]
    assert kwargs["stdin"] == subprocess.DEVNULL
    assert kwargs["stdout"] == subprocess.DEVNULL
    assert kwargs["stderr"] == subprocess.DEVNULL
    assert kwargs["close_fds"] is True
    assert kwargs["start_new_session"] is True
    assert "creationflags" not in kwargs


def test_spawn_refresh_windows_uses_no_console_flags():
    """NFR-6: Windows spawn uses detached/no-window creation flags."""
    expected_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
        subprocess, "DETACHED_PROCESS", 0
    )
    with (
        patch.object(update_check.sys, "platform", "win32"),
        patch("gd_tools.update_check.subprocess.Popen") as mock_popen,
    ):
        update_check._spawn_refresh()
    mock_popen.assert_called_once()
    args, kwargs = mock_popen.call_args
    assert args[0] == [
        sys.executable,
        "-m",
        "gd_tools.update_check",
        "--refresh",
    ]
    assert kwargs["stdin"] == subprocess.DEVNULL
    assert kwargs["stdout"] == subprocess.DEVNULL
    assert kwargs["stderr"] == subprocess.DEVNULL
    assert kwargs["close_fds"] is True
    assert kwargs["creationflags"] == expected_flags
    assert "start_new_session" not in kwargs


def test_importing_update_check_does_not_import_requests():
    """AC-5: The module is stdlib-only and never imports requests."""
    src_dir = Path(update_check.__file__).resolve().parents[1]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(src_dir)
    code = (
        "import sys; import gd_tools.update_check; "
        "raise SystemExit(1 if 'requests' in sys.modules else 0)"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert not hasattr(update_check, "requests")
