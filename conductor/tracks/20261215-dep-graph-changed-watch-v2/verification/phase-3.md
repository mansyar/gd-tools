# Phase 3 Verification — Polish, Docs Sync & Full Verification

- Track: `20261215-dep-graph-changed-watch-v2`
- Phase: 3 — Polish, Docs Sync & Full Verification
- Date: 2026-12-15
- Branch: `t3/implement-dep-graph-changed-watch-v2`
- Base commit: `ff3e3ca2`
- Head commit (task changes): `06a15c20`
- Result: **verified**

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed. |
| static | `black --check src/ tests/` | 0 | 213 files would be left unchanged. |
| unit (targeted) | `CI=true pytest tests/unit/test_native_command.py tests/unit/test_watch_session.py -q --no-cov` | 0 | 75 passed in 1.70s. |
| e2e (targeted) | `CI=true pytest tests/e2e/test_changed_e2e.py -q --no-cov` | 0 | 1 passed in 29.23s (global config + transitive steps). |
| e2e (targeted) | `CI=true pytest tests/e2e/test_watch_e2e.py -q --no-cov` | 0 | 1 passed in 21.70s (new banner, run counts unchanged). |
| full | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest` | 0 | 2411 passed, 10 skipped in 1210.16s (0:20:10); coverage 94.85% line (gate 80%), ~93% branch (gate 70%). |

The three chained commands of the exact verification command were run as
written in one invocation using Git Bash
(`C:\Program Files\Git\bin\bash.exe`), which accepts the `CI=true` prefix on
Windows. Targeted unit and e2e runs were also synchronous in the foreground.
Full raw output: `C:\Users\Ansyar\AppData\Local\Temp\opencode\phase3-verify.log`.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-2 / P3.T1 | Summary lines stay exact; verbose detail reflects actual graph/stem impacts instead of stem-only mapping; concise ignored-change notice; mixed global + ignored still runs all suites | `src/gd_tools/native_test/command.py` `_narrow_changed_suites` (single shared `build_dependency_graph`, `graph=` passed to `select_for_changes`, per-file `graph.affected_suites` + stem fallback, `transitive dependency (N suites): ...` detail, `--changed: ignoring N non-runtime change(s).`); `src/gd_tools/watch/mapping.py` `select_for_changes(graph=...)` additive parameter; `tests/unit/test_native_command.py` (`test_changed_verbose_detail_reports_graph_selected_suites`, `test_changed_mixed_batch_reports_ignored_changes_once`, `test_changed_global_config_with_ignored_still_runs_all`) and the pre-existing exact-summary tests; `tests/e2e/test_changed_e2e.py` step 3 (global config message, 2 JUnit tests) and new step 4 (transitive helper, 1 JUnit test) | pass |
| AC-3 / AC-4 / P3.T1 | Watch banner, docstring and CLI help describe `.gd`, `.tscn`, `.tres`, `project.godot`, atomic-save `moved`, graph-based selection and TTY hotkeys `a`/`f`/`r`/Enter/`q`; hotkey hint accurate, `f` with no failures helpful, `q` clean exit, non-TTY/`CI=true` never polls keys | `src/gd_tools/watch/session.py` `WATCH_BANNER` and `run_watch_mode` docstring (now mentions Ctrl+C **or `q`**), `src/gd_tools/commands/test.py` `--watch` help, `tests/unit/test_watch_session.py` banner assertion, `tests/unit/test_watch_loop.py` (no-failures message, `q` termination, non-TTY/CI bypass), `tests/e2e/test_watch_e2e.py` | pass |
| P3.T2 | Docs synced with shipped behavior | `README.md` (`--changed`, watch mode), `docs/USER_GUIDE.md` (`--changed` flag row, new selection and watch subsections), `docs/ARCHITECTURE.md` (dispatch order names `dep_graph.py`/`mapping.py`, watch scope and `moved`) | pass |
| AC-5 / P3.T3 | `ruff`, `black`, full `CI=true pytest` pass with coverage gates met | Exact chained command above: exit 0, 2411 passed / 10 skipped, line 94.85% ≥ 80%, branch ~93% ≥ 70% | pass |

## Evidence paths

- `src/gd_tools/native_test/command.py` — graph-backed verbose per-file detail,
  ignored-change notice, unchanged summary lines.
- `src/gd_tools/watch/mapping.py` — optional prebuilt `DependencyGraph`
  argument on `select_for_changes` (additive, no behavior change).
- `src/gd_tools/watch/session.py`, `src/gd_tools/commands/test.py` — watch
  banner, session docstring and `--watch` help copy.
- `tests/unit/test_native_command.py`, `tests/unit/test_watch_session.py` —
  new/updated messaging tests.
- `tests/e2e/test_changed_e2e.py` — global-config expectation, transitive
  dependency step, and repo-local CLI resolution via `PYTHONPATH`.
- `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md` — docs sync.
- Task commits: `d7865778` (P3.T1), `f35598f1` (P3.T2), `06a15c20` (P3.T3).
- Raw verification log:
  `C:\Users\Ansyar\AppData\Local\Temp\opencode\phase3-verify.log`.

## Deviations

- `src/gd_tools/commands/test.py` is outside the Phase 3 Touches list
  (`src/gd_tools/watch/**`, `src/gd_tools/native_test/command.py`, `tests/**`,
  `docs/**`, `README.md`). P3.T1 explicitly requested updating the CLI
  `--watch` help to describe the expanded file scope (`.gd`, `.tscn`, `.tres`,
  `project.godot`), atomic-save `moved` events, dependency-graph selected
  affected suites and the TTY hotkeys; that copy lives in this file, so this
  is the smallest necessary change outside Touches. CLI help text only; no
  behavior change and no other files touched.
- The exact verification command was launched in the foreground with a
  20-minute shell timeout; the harness moved it to the background at that
  boundary. No second copy was started and no polling was performed; it ran
  to completion with exit 0 and was reported back automatically. The command
  text itself was not changed.
- `tests/e2e/test_changed_e2e.py` resolved a globally installed `gd-tools`
  from site-packages (stale pre-Phase-3 behavior) because it did not prepend
  the checkout's `src` to `PYTHONPATH`. It now mirrors
  `tests/e2e/test_watch_e2e.py` by forcing `python -m gd_tools` with the
  repo `src` on `PYTHONPATH`. Test harness only; no product behavior change.
- No conductor state, spec/plan, metadata, changelog, product doc, or version
  file was modified. No push, merge, rebase, reset, clean or branch switch.

## Notes

- Summary lines are unchanged: `--changed: N of M suites selected (<source>)`,
  `--changed: all M suites selected (global config change)`, and
  `--changed: no affected suites; nothing to run.`
- The ignored-change notice is emitted once per batch only when there is a
  runtime or global change alongside it; a non-runtime-only change set stays a
  quiet no-op.
- The dependency graph is built once per `--changed` narrowing and shared
  between selection and verbose detail; it is never rebuilt per changed file.
- `f` with no prior failures still prints `No failed suites to re-run.`,
  `q` exits cleanly, and the key loop is bypassed under `CI=true`/non-TTY.
- The transitive e2e case was practical with the existing real-Godot project
  (a suite preloads a helper that the test edits), so it was added rather
  than relying on Phase 2 unit/integration coverage alone.
- The primary agent should append `## Primary verification` below.

## Primary verification

Independent primary verification on checkpoint `a61f4bae` (rework commit `97952ed9` changed only this evidence file; `git diff --name-only 06a15c20..HEAD -- . ':!conductor'` was empty before acceptance):

| Layer | Command | Exit | Result |
| --- | --- | --- | --- |
| full | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest` (via Git Bash) | 0 | `ruff` all checks passed; `black` 213 files unchanged; 2411 passed, 10 skipped in 1356.54s (0:22:36); total coverage 94.86% (gate 80%) |

Full log: `C:\Users\Ansyar\AppData\Local\Temp\opencode\primary-phase3-verify.log`.

Diff scope inspected across `ff3e3ca2..a61f4bae`: all changes within Phase 3 Touches except the recorded `src/gd_tools/commands/test.py` CLI `--watch` help-text deviation (smallest necessary change for P3.T1). No state or secret violations. Docs updates match implemented behavior; e2e `--changed` expectations updated and a transitive helper step added; full suite passes with coverage gate met.
