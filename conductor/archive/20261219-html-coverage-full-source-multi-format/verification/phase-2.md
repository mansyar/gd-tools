# Phase 2 Verification — Multi-Format `coverage report`

- **Track:** 20261219-html-coverage-full-source-multi-format — Upgrade HTML coverage report with full source context and multi-format output
- **Phase:** 2 — Multi-Format `coverage report`
- **Date:** 2026-12-19
- **Branch:** `feat/20261219-html-coverage-full-source-multi-format`
- **Base commit:** `5d6f769e01d9659cbbc3e6b5bda22fdc72ba3f97`
- **Head commit (implementation):** `aa33012c1c867955b4e06b6734a35de21ba3ae49`
  (`83833d263403ed6388f742218a3da922a57181e2` test-first commit, then
  `aa33012c` implementation commit, then
  `5927db1cf3d17c6990eb1e3dd1c2174458ec4125` docs commit; this evidence
  file is committed on top of the docs head)
- **Result:** verified

## Summary

Only the `coverage report` command's `--report-format` changed
(`diff`/`run` keep their single-value options). It is now repeatable
(`multiple=True`) and accepts comma-separated values in each occurrence:
`_parse_report_formats()` in `src/gd_tools/commands/coverage.py` strips
whitespace, lowercases, and deduplicates case-insensitively preserving
first-seen order, raising a Click usage error (exit 2) for invalid or
empty tokens (`bogus`, `html,bogus`, `html,,lcov`, `html,`, `,html`,
`""`). The hidden `--format` alias remains a single-value case-insensitive
`Choice` and is mutually exclusive with `--report-format` (exit 2 when
both are given). With no flags the configured `[coverage].format` is used
exactly once, as before.

The command loops over the resolved formats calling the existing
single-format `generate_coverage_report()` once per format (so
`reporter.generate_report()` stays single-format and backward-compatible,
and `reporter.py` is untouched). Every requested format is written to
`--output-dir` and `Report written to: <path>` is printed per artifact;
`github-actions` annotations are echoed when that format is included.
`--html-open` opens the HTML artifact when `html` is among the formats
(still suppressed off-TTY). The `--json` payload keeps `format` and
`output_path` (first requested format/path) and adds `formats` and
`output_paths` lists; the config-error payload carries
`format`/`formats` from the request (or `null`/`[]` with no flags),
`output_path: null`, and `output_paths: []`.

Docs updated in the same phase: `README.md` gained a short
**Coverage Reports** subsection, and `docs/USER_GUIDE.md` §3.7.1 now
documents repeatable/comma-separated `--report-format`, the
single-value `--format` alias, per-artifact output, `--html-open` with
mixed formats, the `--json` payload fields, exit 2 for invalid/empty
values, and the Phase 1 full-source HTML rendering (context lines,
`#L<n>` anchors, Full source / Tracked only / Uncovered only toggles,
totals unchanged).

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed |
| static | `black --check src/ tests/` | 0 | 220 files would be left unchanged (after `black` formatting of the two touched Python files) |
| full | `$env:CI='true'; pytest tests/unit tests/integration -q` | 0 | 2396 passed, 3 skipped in 165.82s; total coverage 94.71% (gate 80%) |

The phase verification command as written
(`ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit tests/integration -q`)
was run literally: ruff and black passed, then PowerShell rejected the
Unix-style `CI=true` env-prefix syntax (`CI=true: term not recognized`)
before pytest started. The test layer was therefore executed with the
PowerShell-native equivalent `$env:CI='true'; pytest tests/unit tests/integration -q`,
which passed (2396 passed, 3 skipped). No code was affected by the shell
syntax translation.

Targeted runs during development:

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| unit (red, before implementation) | `pytest tests/unit/test_coverage_cli_multi_format.py tests/unit/test_cli_json_payloads.py tests/integration/test_coverage_report_multi_format.py -q --no-cov` | 1 | Collection error: `ImportError: cannot import name '_parse_report_formats'` |
| payload+integration (red, before implementation) | `pytest tests/unit/test_cli_json_payloads.py tests/integration/test_coverage_report_multi_format.py -q --no-cov` (new tests only) | 1 | 7 failed — `KeyError: 'formats'`/`'format'`, orchestrator called once instead of 3 times, integration exit 2 `Invalid value for '--report-format': 'html,lcov'`, missing `index.html` |
| unit+integration (targeted, after implementation) | `pytest tests/unit/test_coverage_cli_multi_format.py tests/unit/test_cli_json_payloads.py tests/integration/test_coverage_report_multi_format.py tests/unit/test_cli.py -q --no-cov -k "coverage_report or coverage_cli or multi_format or json_payload"` | 0 | 73 passed, 141 deselected (one iteration fixed a Windows path-separator expectation in the new payload test) |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-3 | `coverage report --report-format` accepts repeatable and comma-separated values; case-insensitive first-seen-order dedupe; every format written to `--output-dir`; each written path printed | `test_comma_separated_generates_both_artifacts`, `test_repeatable_generates_both_artifacts`, `test_mixed_repeatable_and_comma_combine_in_order`, `test_dedupe_case_insensitive_preserving_first_seen_order`, `test_whitespace_around_tokens_is_stripped`, `test_each_written_path_is_printed` in `tests/unit/test_coverage_cli_multi_format.py`; `test_coverage_report_comma_separated_writes_both_artifacts` and `test_coverage_report_repeatable_writes_both_artifacts` in `tests/integration/test_coverage_report_multi_format.py` (real on-disk plan/coverage data through CLI → orchestrator → reporter) | verified |
| FR-3 (invalid input) | Invalid or empty format tokens exit 2 without generating reports | `test_invalid_or_empty_token_exits_2` (parametrized: `bogus`, `html,bogus`, `html,,lcov`, `html,`, `,html`, `""`), `test_parse_report_formats_helper_rejects_bad_tokens` | verified |
| FR-4 / backward compat | Hidden `--format` alias stays single-value and mutually exclusive with `--report-format`; no flags falls back to configured `[coverage].format` exactly once; existing single-format behavior unchanged | `test_report_format_and_format_alias_conflict_exit_2`, `test_format_alias_alone_still_works`, `test_no_flags_uses_configured_default_once`; pre-existing `test_coverage_report_*` tests in `tests/unit/test_cli.py` still pass (help hides `--format`, invalid value exits 2, `--html-open` happy/degrade paths) | verified |
| NFR-2 / `--json` payload | Payload exposes `format`/`formats`/`output_path`/`output_paths`; config-error payload mirrors the requested formats with empty paths | `test_coverage_report_json_payload` (extended), `test_coverage_report_json_payload_multi_format`, `test_coverage_report_json_payload_config_default`, `test_coverage_report_json_payload_format_alias`, `test_coverage_report_json_payload_config_error` in `tests/unit/test_cli_json_payloads.py` | verified |
| AC-3 (`--html-open`) | Browser opens when `html` is among the requested formats; no-op when absent | `test_html_open_opens_when_html_among_formats`, `test_html_open_does_not_open_when_html_absent` | verified |
| AC-4 (reporter compat) | `reporter.generate_report()` remains single-format and backward-compatible; HTML reporter untouched | No changes under `src/gd_tools/coverage/`; dispatch loops in the command over the existing single-format `generate_coverage_report()` | verified |
| AC-5 (docs) | `README.md` and `docs/USER_GUIDE.md` document multi-format usage and the full-source HTML report | README **Coverage Reports** subsection; USER_GUIDE §3.7.1 flags table, multi-format paragraph and examples, exit codes, HTML-report bullets (context lines, `#L<n>` anchors, view toggles) | verified |

## Evidence paths

- `conductor/tracks/20261219-html-coverage-full-source-multi-format/verification/phase-2.md` (this file)
- `tests/unit/test_coverage_cli_multi_format.py` — red-first tests in commit `83833d26`, final form in `aa33012c`
- `tests/unit/test_cli_json_payloads.py` — payload tests in `83833d26`, final form in `aa33012c`
- `tests/integration/test_coverage_report_multi_format.py` — real-files integration tests in `83833d26`
- `src/gd_tools/commands/coverage.py` — implementation in `aa33012c` (`_parse_report_formats`, multi-format loop)
- `README.md`, `docs/USER_GUIDE.md` — docs in `5927db1c`

## Deviations

None. All changes stayed within the Phase 2 `Touches` list
(`src/gd_tools/commands/coverage.py`,
`tests/unit/test_coverage_cli*.py`, `tests/unit/test_cli.py`,
`tests/unit/test_cli_json_payloads.py`, `tests/integration/test_coverage*.py`,
`README.md`, `docs/USER_GUIDE.md`); new test files
`tests/unit/test_coverage_cli_multi_format.py` and
`tests/integration/test_coverage_report_multi_format.py` were created
instead of editing `test_cli.py`. The orchestrator and reporter layers
needed no changes: multi-format dispatch is a command-level loop over
the existing single-format `generate_coverage_report()`. The only
PowerShell translation is the documented `$env:CI='true'` equivalent
for the verification command (see Commands).

## Notes

- **Failing-first evidence:** the new tests were committed first
  (`83833d26`) and run before implementation: collection failed on the
  missing `_parse_report_formats` helper, and the payload+integration
  subset failed 7 tests (`KeyError` on the new payload fields,
  single-call dispatch, Click rejecting `html,lcov`, missing HTML
  artifact). After implementation the targeted selection passed
  73/73, and the full unit+integration suite passed 2396 tests
  (3 skipped) with ruff/black clean.
- `github-actions` behavior inside a multi-format run is covered by
  `test_github_actions_annotations_printed_when_included` (annotations
  echoed, `Report written to:` still printed per artifact).
- Phase 1 HTML rendering (full source, `#L<n>` anchors, view toggles)
  is documented but its code/templates were not modified in this phase.
