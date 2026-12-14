# Review: Fix editor plugin coverage heatmap, output capture, and dock polish

- **Track:** `20261214-editor-plugin-heatmap-capture-polish`
- **Type:** `bug`
- **Branch:** `fix/20261214-editor-plugin-heatmap-capture-polish`
- **Range:** `a2e95349ca14aa3d83cbabe38771fb2893daf4e5..f93ab6f6` (code diff `-- . ':!conductor'`)
- **Date:** 2026-12-14
- **Verdict:** `BLOCK`

## Summary

All planned phases are implemented and the configured static/unit/integration layers pass, but the read-only review found three High-severity correctness defects in the editor-plugin runtime paths that the Python-port and pure-helper tests did not exercise: blocking pipe reads plus truncated output, incorrect BBCode escaping, and failure routing that hides normal test/coverage results. Two Medium findings (TOML parsing via `ConfigFile`, stale-banner reset) and one Low docs nit are also recorded. A Phase R1 fix round is required; no PR may be opened until the High findings are resolved and re-reviewed.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test | `CI=true pytest -m "unit or integration"` | pass (`1996 passed, 3 skipped, 235 deselected`; 95.37% coverage) | `verification/integrated.md` (reused from `55979bf1`) |
| lint | `ruff check src/ tests/` | pass (`All checks passed!`) | `verification/integrated.md` |
| format | `black --check src/ tests/` | pass (`206 files would be left unchanged.`) | `verification/integrated.md` |
| e2e (track-scoped, real Godot) | `CI=true pytest tests/e2e/test_editor_plugin.py -q --no-cov` | pass (`9 passed`) | `verification/phase-3.md` |
| packaging/init/doctor | `pytest tests/unit/test_init.py tests/unit/test_doctor.py -q --no-cov` | pass (`126 passed`) | `verification/phase-3.md` |
| coverage | included in pytest gate (80% line / 70% branch) | pass (95.37% line) | `verification/integrated.md` |
| typecheck | — | not configured | `conductor/workflow.md` |
| build | not configured for this track | n/a | `conductor/workflow.md` |
| full-repo E2E | `CI=true pytest tests/e2e -q --no-cov` | blocked by pre-existing unrelated native/watch E2E failures/hang | `verification/integrated.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 | phase-1 parity + E2E heatmap probe | covered |
| FR-2 | P1.T2 | phase-1 parity + E2E configured dir | partial (F4) |
| FR-3 | P2.T1 | capture-polish tests + E2E bounded drain | partial (F1) |
| FR-4 | P2.T2 | capture-polish + E2E stale/freshness | partial (F3, F6) |
| FR-5 | P2.T3 | capture-polish + E2E PATH resolution | covered |
| FR-6 | P2.T4 | capture-polish/init/doctor + E2E dock | partial (F2, F5) |
| NFR-1 | all | Godot 4.7 parse/runtime, no new deps/keys | covered |
| NFR-2 | P2.T1 | bounded `_process()` drains | partial (F1) |
| NFR-3 | P2.T1 | argument-array invocation | covered |
| NFR-4 | P1.T2, P2.T3 | zero-config fallbacks | covered |
| AC-1 | P1.T3 | phase-1 evidence + E2E | covered |
| AC-2 | P1.T3, P3.T1 | phase-1/3 evidence | partial (F4) |
| AC-3 | P2.T1, P3.T1 | phase-2/3 evidence | partial (F1) |
| AC-4 | P2.T2, P3.T1 | phase-2/3 evidence | partial (F3) |
| AC-5 | P2.T3, P3.T2 | phase-2/3 evidence | covered |
| AC-6 | P2.T4, P3.T2 | phase-2/3 evidence | partial (F2, F5) |

## Findings

### Critical

- <none>

### High

- **F1 — Blocking pipe reads and truncated output capture**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:202` (also `:96-97`, `:74-76`)
  - **What:** `OS.execute_with_pipe(executable, args)` omits `blocking = false`, and `_append_available_lines()` stops on `line.is_empty()`.
  - **Why:** Godot's `execute_with_pipe()` defaults to blocking pipes, so `file.get_line()` in `_process()` can block the editor UI and defeat responsive Stop cancellation (FR-3, NFR-2). Treating an empty line as EOF also drops legitimate blank lines and prematurely stops draining — including during the final drain before `_close_pipes()` — truncating stdout/stderr.
  - **Fix:** Pass `false` as the third argument (`OS.execute_with_pipe(executable, args, false)`). In `_append_available_lines()`, detect EOF/error via `file.get_error()` (or `ERR_FILE_EOF`/`ERR_BUSY`) instead of `line.is_empty()`, preserve blank lines, and fully drain remaining buffered lines before closing pipes.
  - **Requirement:** FR-3, NFR-2, AC-3
  - **Test gap:** E2E only feeds a regular `FileAccess` file without blank lines and never spawns a child via `OS.execute_with_pipe()`; the unit port mirrors `if line == "": break`.

- **F2 — BBCode escaping uses backslash instead of `[lb]`**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:114`
  - **What:** `_escape_bbcode()` replaces `[` with `\\[`.
  - **Why:** Godot's `RichTextLabel` with `bbcode_enabled = true` does not use backslash as a BBCode escape; `\\[` renders a literal backslash and still parses tags such as `[b]`/`[color=...]`, so test names, messages, and paths can inject BBCode.
  - **Fix:** Replace with `return text.replace("[", "[lb]")`.
  - **Requirement:** FR-6, AC-6
  - **Test gap:** Tests assert the escaped string literal rather than `RichTextLabel.get_parsed_text()` round-tripping to the original text.

- **F3 — Normal failing runs bypass results and coverage rendering**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:282`
  - **What:** `_on_run_finished()` routes every `exit_code != 0` run to `_render_failure()` before reading test/coverage summaries.
  - **Why:** `gd-tools test` exits 1 when tests fail or thresholds fail while still publishing a fresh `artifacts.json`. The guard makes per-test failure breakdown, `_read_coverage_summary()`, and `coverage_updated.emit()` unreachable in normal usage.
  - **Fix:** Guard early failures on cancellation, staleness, and `index_status in ["error", "incomplete", "cancelled"]` rather than `exit_code != 0`; surface `exit_code` via diagnostics and still render structured results.
  - **Requirement:** FR-4, AC-4
  - **Test gap:** No test invokes `_on_run_finished(1)` with a fresh `status == "failed"` artifacts index.

### Medium

- **F4 — `ConfigFile` parses TOML incorrectly**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:517` (duplicated at `coverage_overlay.gd:290`)
  - **What:** `[coverage].output_dir` is read with Godot's INI-style `ConfigFile`.
  - **Why:** Valid TOML (`#` comments, top-level `$schema`, single quotes, multiline arrays) can fail `config.load()`, silently falling back to `res://.gd-tools/coverage` and ignoring a custom output directory.
  - **Fix:** Parse the `[coverage]` section / `output_dir` from `FileAccess` text, tracking sections, ignoring `#` comments and blank lines, and stripping matching `"`/`'` quotes.
  - **Requirement:** FR-2, AC-2
  - **Test gap:** E2E writes a 2-line INI-compatible config whose value equals the default fallback.

- **F5 — Saving an unrelated resource clears the stale banner**
  - **File:** `src/gd_tools/addons/gd-tools-editor/plugin.gd:61`
  - **What:** `_on_resource_saved()` always forwards `stale` (including `false`) to `_dock.set_stale_indicator()`.
  - **Why:** Saving a `.tscn` or test script after a covered script became stale reports `false` for that resource and hides the banner while covered scripts remain stale.
  - **Fix:** Only call `set_stale_indicator(true)` when `stale` is true, or check whether any covered script is still stale before resetting.
  - **Requirement:** FR-6, AC-6
  - **Test gap:** No test saves an unrelated resource after a covered script becomes stale.

- **F6 — `All tests passed.` gated on informational diagnostics**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:430`
  - **What:** `_render_results()` gates the green header on `diagnostics.is_empty()`.
  - **Why:** `preflight.result` is always written by `publish_artifact_index()`, so `_format_diagnostics()` is never empty on real runs and the success header is suppressed; conversely an empty-diagnostics run with failures could print it.
  - **Fix:** Gate on `failed == 0 and exit_code == 0` (or `failed == 0`), independent of informational diagnostics; consider emitting `Preflight result:` only on error/non-zero exit.
  - **Requirement:** FR-4, AC-4
  - **Test gap:** E2E `ARTIFACTS_INDEX` omits `preflight` and never exercises `_render_results()`.

### Low

- **F7 — Wrong exclusion terminology in heatmap legend**
  - **File:** `docs/USER_GUIDE.md:2738`
  - **What:** Legend says `(listed in exclude_lines)`.
  - **Why:** Users exclude lines with `# gd-tools: no cover` annotations (stored as `excluded_lines`); `exclude` in `gd-tools.toml` excludes whole paths. `exclude_lines` is not a config key.
  - **Fix:** Change to `(marked with \`# gd-tools: no cover\`)`.
  - **Requirement:** FR-1
  - **Test gap:** none

## Overrides

- <none>

## Plan compliance

All three phases (P1.T1–P1.T3, P2.T1–P2.T4, P3.T1–P3.T3) are marked complete and stayed within their declared `Touches`; deviations (Godot 4.7 API replacements, pure-helper E2E scope, USER_GUIDE-only docs) are documented in the phase evidence. However, three runtime GDScript defects (F1–F3) were masked by Python-port unit tests and pure-helper E2E probes that never spawn a real pipe, parse a `RichTextLabel`, or invoke `_on_run_finished(1)`.

## Out of scope

- Full-repo E2E baseline failures/hang in `tests/e2e/test_native_cli.py`, `test_native_runtime.py`, and `test_watch_e2e.py` — pre-existing, unrelated to this track's files, documented in `verification/integrated.md`.
- Godot 4.5/4.6 execution: compatibility was verified by API inspection and Godot 4.7.2 runs only.

## Debt

- <none; all findings are assigned to Phase R1>

## Doc sync

`pending`

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 3 | 3 | 1 | 0 |
