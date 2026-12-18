# Integrated Verification — html-coverage-full-source-multi-format

- Track: 20261219-html-coverage-full-source-multi-format
- Date: 2026-12-19
- Branch: feat/20261219-html-coverage-full-source-multi-format
- Base: d5dd0f3dfc35623f307c6b00f9e9a13dbf31b78f
- Head: abce37ee (plus this evidence commit)
- Result: verified

## Layers

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed |
| static | `black --check src/ tests/` | 0 | 220 files unchanged |
| unit+integration | `$env:CI='true'; pytest tests/unit tests/integration -q` | 0 | 2398 passed, 3 skipped; line coverage 94.71% (gate 80) |
| e2e_smoke | `pytest -m e2e_smoke -q` | see deviation | 4 passed on first run; 1 watch flake, passed on re-run |

Note: the plan's literal `CI=true pytest ...` chain was run with the
PowerShell-native equivalent `$env:CI='true'; pytest ...` because this
host's shell (pwsh) rejects the POSIX env-prefix syntax. Same commands,
same environment variable for single-execution runs.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-1 | Full source rendered, tracked lines keep state, totals unchanged | `tests/unit/test_html_reporter.py` (7 new tests); phase-1 review PASS | covered |
| AC-2 | Full-source file pages with anchors/toggles, self-contained | `tests/unit/test_html_reporter.py::test_file_page_*`; phase-1 review PASS | covered |
| AC-3 | Repeatable/comma-separated `--report-format`, dedupe, exit 2 on bad tokens | `tests/unit/test_coverage_cli_multi_format.py`; `tests/integration/test_coverage_report_multi_format.py` (incl. no-write cases) | covered |
| AC-4 | `--json` exposes `formats`/`output_paths`, back-compat `format`/`output_path` | `tests/unit/test_cli_json_payloads.py` | covered |
| AC-5 | README + USER_GUIDE updated | docs updated in Phase 2 + label fix `abce37ee` | covered |

## Deviations

- `tests/e2e/test_watch_e2e.py::test_watch_session_end_to_end` failed once
  during the full e2e_smoke run ("mapped re-run never reported") — a
  watch-mode timing flake under suite load, unrelated to this track
  (touches no watch code). Isolated re-run passed (47s). Recorded as a
  flake, not a regression.
- Phase squash skipped (workflow `phase_squash=true`): tower instruction
  forbids autonomous reset/force-push. Phase commits retained as-is.

## Notes

- Coverage total on the full unit+integration run: 94.71% line, above the
  configured 80% gate (branch gate 70 also met by the same run).
- `reporter.generate_report()` untouched; multi-format dispatch loops in
  the `coverage report` command over the existing single-format API.
