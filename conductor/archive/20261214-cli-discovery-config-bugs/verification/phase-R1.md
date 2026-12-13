# Review Fix Verification — Round 1 (`phase-R1`)

- **Track:** `20261214-cli-discovery-config-bugs` — Fix critical CLI, file discovery, and config-generation bugs
- **Date:** 2026-12-14
- **Branch:** `fix/20261214-cli-discovery-config-bugs`
- **Result:** `verified`

## Findings Resolved

- **F1 (`src/gd_tools/file_discovery.py:135-150`):** Computed `outside_cwd = not cwd_relative or cwd_relative[0] == ".."` and gated the segment-sequence fallback on `_is_absolute_path(path) and outside_cwd`, so absolute paths inside `os.getcwd()` obey cwd-anchored prefix matching just like relative paths. Added regression test `tests/unit/test_file_discovery.py::test_discover_single_gd_file_absolute_inside_cwd_prefix_not_matched`.
- **F2 (`src/gd_tools/format_runner.py:40-41`):** Updated `FormatResult.files_skipped` attribute docstring to `"Number of files skipped due to I/O, syntax, or formatting safety errors."`

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| static (lint) | `ruff check src/ tests/` | 0 | All checks passed |
| static (format) | `black --check src/ tests/` | 0 | 205 files would be left unchanged |
| unit + coverage | `$env:CI='true'; $env:TERM='xterm-256color'; pytest tests/unit -k "not test_package_version_is_0_8_0 and not test_checked_in_schema_snapshot_is_current" -q` | 0 | 1910 passed, 3 skipped, 2 deselected; total coverage **95.00%** (`file_discovery.py` 94%, `format_runner.py` 100%) |
| integration (affected) | `$env:CI='true'; pytest tests/integration/test_format_integration.py tests/integration/test_lint_integration.py -q --no-cov` | 0 | 17 passed in 1.83s |
