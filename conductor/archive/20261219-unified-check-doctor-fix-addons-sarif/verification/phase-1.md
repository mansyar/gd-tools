# Phase 1 Verification — SARIF 2.1.0 Formatter and Lint Parity

- Track: `20261219-unified-check-doctor-fix-addons-sarif`
- Branch: `feat/20261219-unified-check-doctor-fix-addons-sarif`
- Phase base: `22387f066f4d72d5b82699268115e53b254236e7`
- Date: 2026-12-19

## Tasks

- **P1.T1 — Shared SARIF formatter** (`src/gd_tools/sarif.py`):
  `format_sarif_report(results, *, rules=None, tool_name="gd-tools",
  tool_version=None)` returns a JSON-serializable dict with `$schema`,
  `version: "2.1.0"`, and `runs[0].tool.driver` (name, version,
  semanticVersion, rules) plus `runs[0].results`. Accepts
  `SarifResult`, plain dicts, and LintIssue-shaped objects; derives
  rule metadata for ruleIds without caller-supplied rules (most-severe
  default level wins); maps gd severities to SARIF levels; normalizes
  URIs to POSIX with `res://` stripped; omits `region` for
  line/column < 1 and `locations` when no URI. Empty input yields
  `results: []`. Unit tests in `tests/unit/test_sarif.py` (25 tests:
  structure, empty, URI normalization, severity mapping, rule
  metadata, explicit/SARIF-shaped rules, custom tool name/version,
  JSON serializability, invalid-input rejection).
- **P1.T2 — Lint SARIF wiring**: `format_lint_sarif()` in
  `src/gd_tools/lint_runner.py` (sorted by file/line/column, delegates
  to the shared formatter) and `--report-format sarif` choice in
  `src/gd_tools/commands/lint.py`. Default text output and root
  `--json` envelope payload (`set_data_payload`) are unchanged; under
  root `--json` the SARIF body is redirected to stderr by the existing
  envelope machinery and stdout stays a valid single-line envelope.
  Tests added to `tests/unit/test_lint_runner.py` (structure, sorting,
  empty) and `tests/unit/test_cli_json_payloads.py` (SARIF on stdout
  with exit 1, clean exit 0 with `results: []`, root `--json` envelope
  parity with exit 1).

## Commits

- `55e5d365 feat(sarif): add shared SARIF 2.1.0 formatter`
- `6429b2bb feat(lint): add --report-format sarif via shared formatter`

## Verification (foreground, Windows pwsh equivalents)

Commands run synchronously in the foreground worktree:

```powershell
ruff check src/ tests/
black --check src/ tests/
$env:CI='true'; pytest tests/unit -q
```

Observed results:

- `ruff check src/ tests/` — exit 0, "All checks passed!"
- `black --check src/ tests/` — exit 0, "220 files would be left unchanged."
- `pytest tests/unit -q` (CI=true) — exit 0,
  `2250 passed, 3 skipped in 34.91s`, coverage 93.95% (gate 80%).

The `CI=true` requirement was applied via `$env:CI='true'` as
instructed for Windows. Targeted pre-commit run of
`test_sarif.py`, `test_lint_runner.py`, `test_cli_json_payloads.py`,
and `test_lint_rejects_unknown_report_format` also passed
(133 tests) before the full run.

## Deviations

- `tests/unit/test_cli.py::test_lint_rejects_unknown_report_format`
  (outside the phase Touches list) used `"sarif"` as its
  unknown-format example and expected exit 2. Since `"sarif"` is now
  a valid choice, the example was changed to `"xml"` (still unknown,
  still exit 2) — a one-line change in commit `6429b2bb`, required
  for the full unit suite to pass. No other out-of-Touches files were
  modified; `src/gd_tools/init.py` was not touched.

## Primary verification

- Primary re-ran `ruff check src/ tests/` (pass), `black --check src/ tests/`
  (pass, 220 files unchanged), targeted SARIF/lint/CLI-payload tests
  (132 passed; coverage gate failure on the partial run only), and the full
  unit suite `CI=true pytest tests/unit -q --no-cov`
  (2250 passed, 3 skipped).
- Scope guard: `git diff --name-only 22387f0..HEAD` limited to Phase 1
  Touches plus the recorded one-line deviation in
  `tests/unit/test_cli.py` and this evidence file. No `conductor/**`
  non-evidence files, no `.env*`, `src/gd_tools/init.py` untouched.
- Acceptance criteria: AC-4 (valid SARIF structure, POSIX URIs, empty
  results) verified by `tests/unit/test_sarif.py` and CLI payload tests;
  NFR-1 (default text/`--json` unchanged) verified by existing payload
  tests. Deviation accepted as smallest necessary change.
- Squash: kept delegate commit range (`55e5d365..ebe550e1`) as
  `fallback_range` — local reset/force operations are prohibited by the
  tower mandate, so `can_squash` is false for this track.
