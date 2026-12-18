## Summary

HTML coverage per-file pages now render the full source file with neutral context lines for non-tracked code, `#L<n>` anchors, uncovered-line jump links, and self-contained view toggles — without changing any coverage totals. `gd-tools coverage report --report-format` additionally accepts repeatable and/or comma-separated format lists (e.g. `--report-format html,lcov`), with `--json` exposing all requested formats and output paths.

## Track

- **ID:** `20261219-html-coverage-full-source-multi-format`
- **Type:** `feat`
- **Spec:** [`conductor/archive/20261219-html-coverage-full-source-multi-format/spec.md`](conductor/archive/20261219-html-coverage-full-source-multi-format/spec.md)
- **Plan:** [`conductor/archive/20261219-html-coverage-full-source-multi-format/plan.md`](conductor/archive/20261219-html-coverage-full-source-multi-format/plan.md)
- **Review:** [`conductor/archive/20261219-html-coverage-full-source-multi-format/review.md`](conductor/archive/20261219-html-coverage-full-source-multi-format/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Full-source HTML report | Render 1..N source lines with context views; totals unchanged | verified | `5d6f769e` | Phase squash skipped (no-reset instruction); commits retained |
| 2: Multi-format `coverage report` | Repeatable/comma-separated `--report-format` + docs | verified | `abce37ee` | `reporter.generate_report()` untouched; dispatch loops in the command |

## Requirements

- [x] `FR-1` — Full-source line views: every source line rendered; non-tracked lines are neutral context (test: `tests/unit/test_html_reporter.py`)
- [x] `FR-2` — Self-contained HTML controls: context styling, `#L<n>` anchors, uncovered jump links, Full source / Tracked only / Uncovered / partial toggles, zero external URLs (test: `tests/unit/test_html_reporter.py`)
- [x] `FR-3` — Multi-format `coverage report`: repeatable + comma-separated `--report-format`, case-insensitive first-seen dedupe, exit 2 on invalid/empty tokens before any writes (test: `tests/unit/test_coverage_cli_multi_format.py`, `tests/integration/test_coverage_report_multi_format.py`)
- [x] `FR-4` — Documentation updated (test: `README.md`, `docs/USER_GUIDE.md`)
- [x] `NFR-1` — HTML remains self-contained and auto-escaped (test: `tests/unit/test_html_reporter.py::test_file_page_escapes_source_html`)
- [x] `NFR-2` — Backward compatibility: single-format, `--format` alias, config default, `--html-open`, `--json` keys preserved (test: `tests/unit/test_cli_json_payloads.py`)
- [x] `AC-1` — Tracked lines keep hits/classes/branches/exclusions; totals unchanged; plan-only fallback when source unavailable
- [x] `AC-2` — Generated file pages show full source, anchors, toggles, escaped source
- [x] `AC-3` — `html,lcov` and repeated flags write all artifacts; invalid tokens exit 2 with no writes
- [x] `AC-4` — `--json` exposes `formats`/`output_paths` alongside back-compat `format`/`output_path`
- [x] `AC-5` — README + User Guide document multi-format usage and full-source HTML controls

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass | `conductor/archive/20261219-html-coverage-full-source-multi-format/verification/integrated.md` |
| format | `black --check src/ tests/` | pass | same |
| unit+integration | `CI=true pytest tests/unit tests/integration -q` | pass — 2398 passed, 3 skipped, coverage 94.71% | same |
| e2e_smoke | `pytest -m e2e_smoke -q` | pass with noted flake (watch timing test passed on re-run) | same |

## Review

- **Verdict:** `PASS WITH FINDINGS` (all Low, all fixed)
- **Rounds:** 1 final review (plus per-phase reviews)
- **Fixed:** 4 findings (2 doc wording, 1 test tightening, 1 test hardening)
- **Accepted/deferred:** 0

## Deviations and risks

- Phase squash skipped despite `phase_squash=true`: the implementing session was instructed never to reset/force-push autonomously, so phase commits are retained as-is. No functional impact.
- PR media capture skipped: headless browser screenshot tooling was unavailable in the implementation environment; the generated demo HTML was verified instead. The HTML output is covered by unit tests.
- The plan's literal `CI=true pytest ...` chain was run with the PowerShell-native `$env:CI='true'` equivalent (pwsh rejects POSIX env prefixes); same variable, same commands.
- One unrelated e2e_smoke watch-mode timing flake during the full run; passed on isolated re-run (47s). Recorded in `verification/integrated.md`.

## Follow-ups

- none

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No migrations, feature flags, or data changes: single-format invocations, the `--format` alias, the config default, and existing `--json` keys behave exactly as before.
