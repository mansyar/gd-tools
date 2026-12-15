# Phase R1 Verification — Review Fixes

- Track: `20261215-dep-graph-changed-watch-v2`
- Phase: R1 — Review Fixes
- Date: 2026-12-15
- Branch: `t3/implement-dep-graph-changed-watch-v2`
- Phase base: `10f18233f8004721a49661d911026a68b6b3cf2b` (`10f18233`)
- Head: `2ddcf4224ec077e7b7764df60c89d8381ca0ba6d` (`2ddcf422`)
- Result: **verified**

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Unit (F1, pre-fix) | `$env:CI='true'; python -m pytest tests/unit/test_watch_session.py -k "suite_filter" --no-cov -q` | 1 | 2 new tests fail (suite forwarded as `None`), 2 existing narrowing tests pass — reproduces F1. |
| Unit (F1, post-fix) | `$env:CI='true'; python -m pytest tests/unit/test_watch_session.py --no-cov -q` | 0 | 20 passed. |
| Unit (F2, pre-fix) | `$env:CI='true'; python -m pytest tests/unit/test_watch_loop.py -k "cbreak or read_key or restores_terminal" --no-cov -q` | 1 | Collection error: `_posix_cbreak` missing — reproduces F2. |
| Unit (F2, post-fix) | `$env:CI='true'; python -m pytest tests/unit/test_watch_loop.py --no-cov -q` | 0 | 31 passed. |
| Unit (F3/F4, pre-fix) | `$env:CI='true'; python -m pytest tests/unit/test_dep_graph.py tests/unit/test_watch_scope.py tests/unit/test_watch_mapping.py -k "shared_watch_scope or nested" --no-cov -q` | 1 | 4 new tests fail (missing shared resolver; nested config accepted as watched/global) — reproduces F3/F4. |
| Unit (F3/F4, post-fix) | `$env:CI='true'; python -m pytest tests/unit/test_dep_graph.py tests/unit/test_watch_scope.py tests/unit/test_watch_mapping.py --no-cov -q` | 0 | 58 passed (19 dep_graph tests included). |
| Verification (exact) | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/ -k "watch or changed or dep_graph" --no-cov` | 0 | `All checks passed!`; `213 files would be left unchanged`; `188 passed, 1904 deselected in 5.35s`. Run via Git Bash (`C:\Program Files\Git\bin\bash.exe` with the Python `Scripts` dir on `PATH`) so the exact chain, including `CI=true`, executed unchanged. |

## Findings

| ID | Severity | Fix summary | Test added | Status |
| --- | --- | --- | --- | --- |
| F1 | High | `session.py` `runner()` now initializes `suite_filter: str \| None = suite`, so full runs preserve the configured `--suite` (which `discover()` already applies); docstring updated. | `test_watch_preserves_suite_filter_on_initial_full_run`, `test_watch_preserves_suite_filter_on_global_config_fallback` (plus `suite=` support in the `_run_watch` test helper; existing narrowing tests stay green). | Fixed |
| F2 | Medium | `loop.py` adds `_posix_cbreak()` which enables `tty.setcbreak` once for an interactive POSIX session and returns a `termios` restore callback; `watch_loop()` calls it when interactive and restores in `finally` (after `event_source.stop()`), degrading to no hotkeys on non-TTY/setup failure. `_read_key()` no longer toggles raw mode per read; Windows `msvcrt` path and CI/non-TTY behavior unchanged. | `test_posix_cbreak_enables_and_restores`, `test_posix_cbreak_degrades_without_a_tty`, `test_read_key_posix_relies_on_session_cbreak`, `test_interactive_watch_loop_restores_terminal` (platform-safe via monkeypatched `os.name`, `sys.modules`, `sys.stdin` and an injectable `terminal_setup`). | Fixed |
| F3 | Low | `dep_graph.py` `build_dependency_graph()` now enumerates via `resolve_watched_files(root)` and parses each canonical `res://` node; duplicated `os.walk` pruning, exclude matching and extension checks removed, along with now-unused `os`/`WATCH_EXCLUDES` imports and `_excluded_prefix`. No import cycle (`scope` does not import `dep_graph`). | `test_build_uses_the_shared_watch_scope` (monkeypatched resolver proves delegation); all 19 existing dep_graph tests pass. | Fixed |
| F4 | Low | `scope.py` `is_watched_path()` accepts `project.godot` only at the root; `mapping.py` `classify_changed_paths()` treats `project.godot`/`gd-tools.toml` as global config only when `"/" not in relative`; nested copies fall through and are ignored. | `test_is_watched_path_rejects_nested_project_config`, `test_nested_config_paths_are_not_global`, `test_nested_config_does_not_force_full_run`. | Fixed |
| F5 | Low | `mapping.py` docstrings now state the actual supported inputs (project-relative, `res://`, `./`, Windows separators) for `classify_changed_paths()` and `select_for_changes()` instead of claiming absolute-path support; no behavioral change. | Covered by existing `test_classify_normalizes_res_and_windows_paths` and normalization tests; no new test needed for a docstring-only change. | Fixed |
| F6 | Low | `commands/test.py` `--changed` help now mentions dependency-graph transitive suite selection, root global config running all suites, non-runtime changes being ignored, and unmapped runtime fallback; no behavioral change. | Existing `test_cli.py`/`test_cli_changed.py` CLI tests stay green; help text is documentation-only. | Fixed |

## Commits

- `5a8ddcf8f461e044b00cf35eacfd88c9f6d8ee82` — `fix(watch): preserve --suite filter in full watch runs` (R1.T1 / F1)
- `20281d73f1431bf399fba58e87f36c8edbe665a0` — `fix(watch): enable POSIX cbreak for interactive hotkeys` (R1.T2 / F2)
- `2ddcf4224ec077e7b7764df60c89d8381ca0ba6d` — `fix(watch): dedupe graph scan and restrict config paths to root` (R1.T3 / F3–F6)

## Evidence paths

- `src/gd_tools/watch/session.py`
- `src/gd_tools/watch/loop.py`
- `src/gd_tools/watch/dep_graph.py`
- `src/gd_tools/watch/scope.py`
- `src/gd_tools/watch/mapping.py`
- `src/gd_tools/commands/test.py`
- `tests/unit/test_watch_session.py`
- `tests/unit/test_watch_loop.py`
- `tests/unit/test_dep_graph.py`
- `tests/unit/test_watch_scope.py`
- `tests/unit/test_watch_mapping.py`
- This report: `conductor/tracks/20261215-dep-graph-changed-watch-v2/verification/phase-R1.md`

## Deviations

- None. All changes stayed within the phase Touches; only this evidence report was written outside them.

## Notes

- Tests were written first for F1–F4 and confirmed failing before each fix; all fixes then passed their targeted tests.
- F2 tests run on Windows CI because POSIX terminal modules and `os.name` are monkeypatched; the injected `terminal_setup` seam verifies setup/restore lifecycle without a real TTY.
- All lint, format and test commands ran synchronously in the foreground. No push, merge, rebase, reset or checkout was performed.
- `## Primary verification` is reserved for the primary to append.

## Primary verification

Independent primary verification on checkpoint `f8f7e9a6`:

| Layer | Command | Exit | Result |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed! |
| static | `black --check src/ tests/` | 0 | 213 files would be left unchanged. |
| unit | `$env:CI='true'; pytest tests/unit/ -k "watch or changed or dep_graph" --no-cov -q` | 0 | 188 passed, 1904 deselected in 4.91s |

Diff scope inspected (`10f18233..f8f7e9a6`): all changes within Phase R1 Touches. Verified F1 (`suite_filter` initialized from session `suite`; new unit tests), F2 (POSIX cbreak enabled once and restored in `finally`; Windows/CI behavior unchanged), F3 (`dep_graph` uses shared `resolve_watched_files`), F4 (root-only global config in scope/mapping), F5 (docstring narrowed), F6 (`--changed` help text updated). Full-suite re-verification run separately after review-fix acceptance and recorded in `verification/integrated.md`.
