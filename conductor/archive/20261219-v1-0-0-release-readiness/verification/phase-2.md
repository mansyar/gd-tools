# Phase 2 Verification — v1.0.0 Version Bump and Test Pin Alignment

- Track: 20261219-v1-0-0-release-readiness — Prepare v1.0.0 release readiness, CI hardening, and docs truth pass
- Phase: 2 — v1.0.0 Version Bump and Test Pin Alignment
- Date: 2026-12-19
- Branch: chore/20261219-v1-0-0-release-readiness
- Base commit: 236fef1b1b6a11029aec4e543c984e79b046a846
- Head commit: 42fcb5aa43eac81eeec8d5b104f81c5d0b28ae03
- Result: verified

## Commits

| Commit | Subject | Task |
|---|---|---|
| 4679749f | chore(release): bump package and editor plugin version to 1.0.0 | P2.T1 |
| 42fcb5aa | test(release): align version-pinned assertions to 1.0.0 | P2.T2 |

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| targeted unit (changed test files) | `$env:CI='true'; pytest tests/unit/test_doctor.py tests/unit/test_init.py tests/unit/test_editor_plugin_capture_polish.py tests/unit/test_coverage_addon_gate.py -q --no-cov` | 0 | 204 passed. |
| grep audit (whole suite) | `grep 0\.10\.0` / `grep 0\.18\.0` over `tests/` | 0 | No `0.18.0` matches. Remaining `0.10.0` matches are only mocked fixtures in `tests/unit/test_cli_json_payloads.py` (see Notes); no other assertion pins `0.10.0` as the real version. |
| static + unit + integration (full verification) | `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit tests/integration -q` | 0 | Ruff: all checks passed. Black: 231 files would be left unchanged. Pytest: 2586 passed, 11 skipped; coverage 94.31% (gate 80%). |
| setup (local dist metadata refresh) | `python -m pip install -e . --no-deps --no-build-isolation -q` | 0 | Refreshed the locally installed distribution metadata so `gd_tools.__version__` (via `importlib.metadata`) reports `1.0.0` for local verification; `python -c "from gd_tools import __version__; print(__version__)"` printed `1.0.0`. No tracked files changed. |

The brief's verification command uses the POSIX `CI=true` prefix, which
PowerShell rejects; `$env:CI='true';` sets the same environment variable in
the same position, and the command order/exit semantics are unchanged. All
commands were run synchronously in the foreground.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-3 | `pyproject.toml`, `plugin.cfg`, and all updated unit tests agree on `1.0.0`, and `pytest tests/unit tests/integration -q` passes (FR-3) | `pyproject.toml`: `version = "1.0.0"`, `[tool.commitizen] version = "1.0.0"`, classifier `Development Status :: 5 - Production/Stable`. `plugin.cfg`: `version="1.0.0"` (only line changed). Version pins updated to `1.0.0` in `test_doctor.py` (2 sites), `test_init.py` (2 sites), `test_editor_plugin_capture_polish.py` (1 site); `NEWER_VERSION` in `test_coverage_addon_gate.py` set to `1.1.0`, strictly greater than `1.0.0`. Full verification exit 0: 2586 passed, 11 skipped. | verified |

## Evidence paths

- `pyproject.toml` — project version, commitizen version, and Production/Stable classifier (P2.T1.1)
- `src/gd_tools/addons/gd-tools-editor/plugin.cfg` — version line only (P2.T1.2)
- `tests/unit/test_doctor.py` — `__version__ == "1.0.0"` assertion and editor-plugin `_version.txt` stamp fixture `1.0.0` (P2.T2.1)
- `tests/unit/test_init.py` — `__version__ == "1.0.0"` assertion and deployed `_version.txt` expectation `1.0.0\n` (P2.T2.1)
- `tests/unit/test_editor_plugin_capture_polish.py` — `plugin_version == "1.0.0"`, still cross-checked against `pyproject.toml` project version (P2.T2.1)
- `tests/unit/test_coverage_addon_gate.py` — `NEWER_VERSION = "1.1.0"` (> `1.0.0`) (P2.T2.2)

## Deviations

- Verification was run with the PowerShell environment syntax
  (`$env:CI='true'; ...`) instead of the POSIX `CI=true ...` prefix, which
  `pwsh` does not accept. Same variable, same value, same command order.
- The local editable install was refreshed
  (`python -m pip install -e . --no-deps --no-build-isolation`) so the
  installed distribution metadata reports `1.0.0`; `__version__` is read via
  `importlib.metadata`, so the pinned assertions cannot pass locally against
  stale `0.10.0` metadata. Environment-only; no tracked files changed.
- No files outside the phase Touches list were modified.

## Notes

- `NEWER_VERSION` was updated from `0.10.0` to `1.1.0` per P2.T2.2 so it
  remains strictly greater than `1.0.0` (it is compared against the mocked
  `CLI_VERSION = "0.9.0"` in that file, and `1.1.0` satisfies both readings).
  It was not set to `1.0.0`.
- A whole-suite grep found no `0.18.0` pins and no remaining real-version
  `0.10.0` pins outside Touches. The only remaining `0.10.0` literals are
  mocked fixtures in `tests/unit/test_cli_json_payloads.py` (`_addon_status`
  helper `cli_version`/`deployed_version` values and a hand-built
  `FixAction` label); per the spec edge cases those mock literals that do not
  assert live `__version__` are intentionally left intact and were not churned.
- Mocked `"0.10.0"`-style fixtures in editor-plugin capture tests were not
  churned beyond the real-version assertion in
  `test_plugin_cfg_version_matches_project_version`.
- `python -m build` checks belong to Phase 3 and were not run here.
- This evidence file is left uncommitted for the primary state commit, as
  permitted by the phase brief.
- No push, tag, merge, rebase, reset, clean, switch, checkout, or stash was
  performed.
