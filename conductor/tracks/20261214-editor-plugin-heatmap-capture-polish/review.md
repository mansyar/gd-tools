# Review: Fix editor plugin coverage heatmap, output capture, and dock polish

- **Track:** `20261214-editor-plugin-heatmap-capture-polish`
- **Type:** `bug`
- **Branch:** `fix/20261214-editor-plugin-heatmap-capture-polish`
- **Range:** `a2e95349ca14aa3d83cbabe38771fb2893daf4e5..f93ab6f6` (code diff `-- . ':!conductor'`)
- **Date:** 2026-12-14
- **Verdict:** `PASS`

## Summary

The track is ready. Round 1 found three High and four Medium/Low correctness defects in the editor-plugin runtime paths that Python-port and pure-helper tests did not exercise; Phase R1 fixed all seven with tests, and the round-2 delta re-review confirmed them resolved while surfacing three further findings (N1 Medium, N2/N3 Low), fixed by the Phase R2 fast path. The round-3 delta re-review returns `PASS` with no findings. Static, unit/integration (95.37% coverage), track-scoped real-Godot E2E, and packaging/init/doctor layers all pass on the final code tree. The only non-green layer is the full-repo E2E baseline, which is blocked by pre-existing unrelated native/watch E2E tests documented in `verification/integrated.md`.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test | `CI=true pytest -m "unit or integration"` | pass (`2002 passed, 3 skipped, 238 deselected` after Phase R2; 95.37% coverage) | `verification/integrated.md`, `verification/phase-R2.md` |
| lint | `ruff check src/ tests/` | pass (`All checks passed!`) | `verification/phase-R2.md` |
| format | `black --check src/ tests/` | pass (`206 files would be left unchanged.`) | `verification/phase-R2.md` |
| e2e (track-scoped, real Godot) | `CI=true pytest tests/e2e/test_editor_plugin.py -q --no-cov` | pass (12 tests) | `verification/phase-R2.md` |
| packaging/init/doctor | `pytest tests/unit/test_init.py tests/unit/test_doctor.py -q --no-cov` | pass (`126 passed`) | `verification/phase-3.md` |
| coverage | included in pytest gate (80% line / 70% branch) | pass (95.37% line) | `verification/phase-R2.md` |
| typecheck | — | not configured | `conductor/workflow.md` |
| build | not configured for this track | n/a | `conductor/workflow.md` |
| full-repo E2E | `CI=true pytest tests/e2e -q --no-cov` | blocked by pre-existing unrelated native/watch E2E failures/hang | `verification/integrated.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 | phase-1 parity + E2E heatmap probe | covered |
| FR-2 | P1.T2 | phase-1 parity + E2E configured dir + R2 TOML reader tests | covered |
| FR-3 | P2.T1 | capture-polish tests + E2E bounded drain, tail flush | covered |
| FR-4 | P2.T2 | capture-polish + E2E stale/freshness + R1 guard | covered |
| FR-5 | P2.T3 | capture-polish + E2E PATH resolution | covered |
| FR-6 | P2.T4 | capture-polish/init/doctor + E2E dock + `[lb]` round-trip | covered |
| NFR-1 | all | Godot 4.7 parse/runtime, no new deps/keys | covered |
| NFR-2 | P2.T1 | non-blocking spawn + bounded `_process()` drains | covered |
| NFR-3 | P2.T1 | argument-array invocation | covered |
| NFR-4 | P1.T2, P2.T3 | zero-config fallbacks | covered |
| AC-1 | P1.T3 | phase-1 evidence + E2E | covered |
| AC-2 | P1.T3, P3.T1 | phase-1/3 evidence + R2 TOML tests | covered |
| AC-3 | P2.T1, P3.T1 | phase-2/3 evidence + R1/R2 drain fixes | covered |
| AC-4 | P2.T2, P3.T1 | phase-2/3 evidence + R1 guard, R2 header gate | covered |
| AC-5 | P2.T3, P3.T2 | phase-2/3 evidence | covered |
| AC-6 | P2.T4, P3.T2 | phase-2/3 evidence + R1 escaping/banner fixes | covered |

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

### Round 2 (delta re-review of the fix set)

- **N1 — Unterminated pipe lines were dropped** (`dock.gd:103`, Medium)
  - **What:** An `OK`-only read meant a non-OK read discarded the text it returned, losing an unterminated final line and a partial live write.
  - **Fix:** Per-stream `_stream_partials` buffer, prepended to the next complete line and flushed by `_flush_stream_partials()` during the final unbounded drain.
  - **Status:** resolved in Phase R2 (`0550d878`).
- **N2 — Quoted TOML value with a quote-ending comment** (`dock.gd:568`, `coverage_overlay.gd:326`, Low)
  - **What:** A trailing-quote shortcut mis-parsed `output_dir = "custom" # "docs"`; a `[coverage] # comment` header failed the `ends_with("]")` test.
  - **Fix:** The first closing quote always terminates the value; headers parse up to the first `]`.
  - **Status:** resolved in Phase R2.
- **N3 — Green header over an empty summary** (`dock.gd:445`, Low)
  - **What:** `int(summary.get("failed", 0))` defaulted to 0, so an empty summary printed `All tests passed.` above `No test artifacts found.`
  - **Fix:** Header also requires `not summary.is_empty()`.
  - **Status:** resolved in Phase R2.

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

`none` — the review fixes changed internal behavior (pipe tail buffering, TOML
scalar parsing, success-header gating) inside the contract already documented in
`docs/USER_GUIDE.md` §7; the one user-facing wording defect (F7) was corrected in
Phase R1. `conductor/tech-stack.md` already records the pipe-capture behavior.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 3 | 3 | 1 | 0 |
| 2 (delta) | PASS WITH FINDINGS | 0 | 0 | 1 | 2 | 7 |
| 3 (delta) | PASS | 0 | 0 | 0 | 0 | 3 |
