# Phase 1 Verification — Root `--json` Envelope & Stdout/Stderr Hygiene

- **Track:** `20261215-universal-json-envelope-agent-output`
- **Phase:** 1 — Root `--json` Envelope & Stdout/Stderr Hygiene
- **Date:** 2026-12-15
- **Branch:** `feat/20261215-universal-json-envelope-agent-output`
- **Base commit:** `64d16eec` (phase base)
- **Implementation commits:** `bfe4c4da` (feat), `41c58aa1` (test)
- **Result:** verified

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Static | `ruff check src/ tests/` | 0 | `All checks passed!` |
| Static | `black --check src/ tests/` | 0 | `213 files would be left unchanged.` |
| Static (phase gate) | `ruff check src/ tests/ && black --check src/ tests/` | 0 | Both clean |
| Unit (phase gate) | `$env:CI='true'; pytest tests/unit/ -k "cli or output or json or update_check" --no-cov` | 0 | `484 passed, 1579 deselected` |
| Unit (full) | `$env:CI='true'; pytest tests/unit --no-cov` | 0 | `2060 passed, 3 skipped` |
| Unit (new tests) | `$env:CI='true'; pytest tests/unit/test_json_envelope.py tests/unit/test_cli_json.py --no-cov` | 0 | `81 passed` |
| Smoke (real process) | `$env:PYTHONPATH='src'; python -m gd_tools --json version` | 0 | stdout = exactly one envelope line; version table on stderr |
| Smoke (real process) | `$env:PYTHONPATH='src'; python -m gd_tools --json doctor --badflag` | 2 | envelope with `NoSuchOption`, exit code 2 preserved |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | stdout parses as one JSON object across subcommand success + failure, including warnings | `tests/unit/test_cli_json.py::TestSuccessEnvelope`, `::TestFailureEnvelope`; smoke runs above | PASS |
| AC-2 | default human output unchanged | `tests/unit/test_cli_json.py::TestDefaultOutputUnchanged`; full suite `2060 passed, 3 skipped` | PASS |
| FR-1 | root `--json` flag; envelope fields `schema_version`, `command`, `ok`, `exit_code`, `data`, `warnings`, `errors` | `src/gd_tools/json_envelope.py`, `src/gd_tools/cli.py::cli`, `tests/unit/test_json_envelope.py::TestEnvelopeShape` | PASS |
| FR-2 | no Rich output, banners, addon warnings or plain logs on stdout in JSON mode; update check suppressed | `output.py::_render_text`, `update_check.py`, `addon_check.py`, `GdToolsGroup.invoke` redirect; `TestSuccessEnvelope` | PASS |
| FR-5 | structured `{code, message, hint}` errors; exit codes 0/1/2 preserved | `errors.py::structured_error`, `TestStructuredErrors`, `TestFailureEnvelope` | PASS |
| NFR-1 | `--report-format` json/JUnit/LCOV/Cobertura/HTML and `version --json` subcommand flag backward compatible | existing suite green incl. lint/coverage format tests; `TestDefaultOutputUnchanged` | PASS |
| NFR-2 | `json.loads(stdout)` unconditional, UTF-8 clean, no ANSI in stdout | `TestEmitEnvelope::test_emit_is_single_json_line_no_ansi`, `::test_emit_preserves_unicode`; smoke stdout capture | PASS |
| P1.T1 | envelope model + root flag | `src/gd_tools/json_envelope.py`, `src/gd_tools/cli.py` | PASS |
| P1.T2 | stdout/stderr hygiene across helpers and runner | `src/gd_tools/output.py`, `update_check.py`, `addon_check.py`, `cli.py` | PASS |
| P1.T3 | unit tests for envelope structure, error envelopes, `--help` pass-through, zero stdout pollution | `tests/unit/test_json_envelope.py`, `tests/unit/test_cli_json.py` (81 tests) | PASS |

## Evidence paths

- `src/gd_tools/json_envelope.py`
- `src/gd_tools/cli.py`
- `src/gd_tools/output.py`
- `src/gd_tools/update_check.py`
- `src/gd_tools/addon_check.py`
- `src/gd_tools/errors.py`
- `tests/unit/test_json_envelope.py`
- `tests/unit/test_cli_json.py`
- `tests/unit/conftest.py`
- `tests/unit/test_output.py`
- `tests/unit/test_errors.py`

## Deviations

- None.

## Notes

- `--help` (group and subcommand) intentionally bypasses the envelope: readable help stays on stdout with exit 0, per the brief's edge case.
- Root-level Click parse errors (e.g. `gd-tools --json --badflag`) happen before `GdToolsGroup.invoke`, so they still print usage on stderr without an envelope. Subcommand parse errors *are* enveloped (`NoSuchOption` smoke above). Root parse coverage can be added in a later phase if required.
- `print_info()` messages are captured into the envelope's `warnings` list as the only non-fatal message channel; they are still rendered on stderr for humans.
- Phase 2 will attach typed `data` per subcommand; Phase 1 envelopes carry `data: {}`.
- Real-process smoke required `$env:PYTHONPATH='src'` because the ambient interpreter otherwise imports an installed gd-tools copy from site-packages rather than the worktree.

## Primary verification

Re-run independently by the primary agent on 2026-12-15 against the phase
implementation (base `64d16eec`, squashed phase head below):

| Command | Exit | Result |
|---|---|---|
| `ruff check src/ tests/` | 0 | `All checks passed!` |
| `black --check src/ tests/` | 0 | `213 files would be left unchanged.` |
| `$env:CI='true'; pytest tests/unit/ -k "cli or output or json or update_check" --no-cov -q` | 0 | `484 passed, 1579 deselected in 3.63s` |

Phase guard independently confirmed: working tree clean, no state/secret
violations, no files outside `Touches`, all reported commits present, squash
guard `can_squash: true`, evidence exists. Result: **verified**.
