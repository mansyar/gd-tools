# Phase R2 Verification — Review Fixes (Round 2)

- **Track:** `20261214-editor-plugin-heatmap-capture-polish`
- **Phase:** R2 (trivial-fix fast path, review-fix round 2)
- **Branch:** `fix/20261214-editor-plugin-heatmap-capture-polish`
- **Base:** `eeeb71a9` (state commit after Phase R1)
- **Date:** 2026-12-14
- **Result:** verified

## Findings resolved

Round-2 delta re-review (`1fb87ac6..d21dac53`) returned `PASS WITH FINDINGS` with no
Critical/High issues and three new findings. All three are fixed here.

| ID | Severity | Root cause | Fix | Test |
| --- | --- | --- | --- | --- |
| N1 | Medium | `_append_available_lines()` broke on `get_error() != OK` **before** consuming the returned text, so an unterminated final line and a partial live write were dropped | Each stream now keeps a `_stream_partials` buffer: a non-OK read that still returned text is appended to the buffer and prepended to the next complete line; `_flush_stream_partials()` emits any remaining tail during the final unbounded drain before the pipes close | `test_pipe_drain_keeps_unterminated_lines`; E2E `test_pipe_output_is_drained_in_bounded_frames` (`tail_pending` / `tail_flushed` against a real Godot `FileAccess` at EOF) |
| N2 | Low | `_toml_scalar()` preferred a trailing-quote shortcut, so an inline comment ending with the value's own quote character was mis-parsed; a `[coverage] # comment` header failed the `ends_with("]")` test | The first closing quote always terminates the value; section headers are parsed up to the first `]` | `test_coverage_dir_toml_parser_handles_comments_and_quoting` (inline comment ending in `"docs"`, commented section header), duplicated in the port |
| N3 | Low | `All tests passed.` used `int(summary.get("failed", 0))`, so an empty summary printed the green header above `No test artifacts found.` | The success header now also requires `not summary.is_empty()` | `test_success_header_needs_zero_failures_and_zero_exit` (`has_summary=False`) |

## Commands and results

| Command | Exit | Result |
| --- | --- | --- |
| `ruff check src/ tests/` | 0 | `All checks passed!` |
| `black --check src/ tests/` | 0 | `206 files would be left unchanged.` |
| `CI=true pytest -m "unit or integration"` | 0 | `2002 passed, 3 skipped, 238 deselected in 63.23s`; coverage `95.37%` (80% gate reached) |
| `CI=true pytest tests/unit/test_editor_plugin_capture_polish.py tests/unit/test_editor_plugin_coverage_parity.py tests/e2e/test_editor_plugin.py -q --no-cov` | 0 | `42 passed in 1.22s` |
| `godot --headless --check-only` on `dock.gd`, `coverage_overlay.gd`, `plugin.gd` | 0 | No parse errors |

## AC re-check (affected criteria)

- **AC-3 / NFR-2 (non-blocking capture, no output loss):** non-blocking spawn, bounded
  per-frame drains, blank lines preserved, unterminated tails preserved and flushed,
  Stop/kill unchanged. Pass.
- **AC-2 (coverage `output_dir` honouring):** TOML reader now handles comments,
  `$schema`, quoted values, inline comments and commented headers; falls back safely. Pass.
- **AC-4 (run results and diagnostics):** fresh failing runs render structured results;
  the success header now requires a real, failure-free summary. Pass.
- **AC-6 (dock polish):** unchanged from Phase R1 (`[lb]` escaping and sticky stale
  banner still covered). Pass.

## Deviations

- N1's live-pipe partial-write path is covered by the Python port plus a real-EOF E2E
  probe; a probe that spawns a real child and writes without a newline mid-run was not
  added, because the headless probe harness has no child process to drive.
- GODOT 4.5/4.6 remain verified by API inspection only; 4.7.2 executes.

## Primary verification

- **Date:** 2026-12-14
- **Gate:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"` (Git Bash, foreground) → exit 0; `2002 passed, 3 skipped, 238 deselected`; coverage `95.37%`.
- **Targeted:** `pytest tests/unit/test_editor_plugin_capture_polish.py tests/unit/test_editor_plugin_coverage_parity.py tests/e2e/test_editor_plugin.py -q --no-cov` → `42 passed` (12 of them the real Godot headless probe).
- **Conclusion:** N1–N3 resolved with tests; no regression.
