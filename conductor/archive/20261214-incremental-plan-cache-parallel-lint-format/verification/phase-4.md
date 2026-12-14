# Phase 4 Verification — Config Schema, Clean Target Integration, Benchmarks & Docs Sync

- **Track:** 20261214-incremental-plan-cache-parallel-lint-format
- **Phase:** 4
- **Date:** 2026-12-14
- **Branch:** `t3/incremental-plan-cache-parallel-lint-format`
- **Base commit:** `19da936a4ddd9fe46e97444b337816143819dc7d`
- **Head commit:** `fa707e86`
- **Result:** **failed** — the exact primary verification command exits 1 because of 5 pre-existing Godot native-runtime e2e failures in code untouched by this phase. All phase-scoped fast checks, unit tests, and opt-in warm-cache benchmarks pass; the coverage gate is satisfied (95.62% >= 80%).

## Primary verification

Exact command (run on Windows PowerShell with `CI` exported as `$env:CI='true'`,
per the phase brief):

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest
```

**Exit code: 1**

- `ruff check src/ tests/` → `All checks passed!` (exit 0).
- `black --check src/ tests/` → `204 files would be left unchanged.` (exit 0).
- `pytest` → `5 failed, 2237 passed, 10 skipped in 861.19s (0:14:21)` (exit 1).
  - Coverage: `TOTAL ... 96%`, `Required test coverage of 80.0% reached. Total coverage: 95.62%` — the coverage gate passed.
  - The 5 failures are all e2e tests that require Godot (v4.7.2.stable.mono on this machine) and exercise native test-parameter selection, error-status classification, and coverage instrumentation/reload:
    - `tests/e2e/test_native_cli.py::test_native_cli_selects_use_parameters_case_by_original_index` — `test_item` reported as not parameterized (exit 2, expected 1).
    - `tests/e2e/test_native_cli.py::test_native_cli_error_status_dominates_failed_in_both_orders` — runner reported `failed` (exit 1, expected error/exit 2).
    - `tests/e2e/test_native_runtime.py::test_native_coverage_annotates_inferred_declarations`
    - `tests/e2e/test_native_runtime.py::test_coverage_repro_omission_classes_from_bug_report`
    - `tests/e2e/test_native_runtime.py::test_native_omission_reports_reload_error_code`
      (all three: Godot manifest run exited 2 with no diagnostics; expected 0).
  - `git diff --name-only 19da936a..HEAD` contains no `native_test/`, `coverage/` (other than the generated schema JSON under `docs/`), or e2e test files; these failures are unrelated to Phase 4 and no project configuration was changed to mask or fix them.

The exact command was executed at head `c941bb2a`; the only later change is the opt-in benchmark refinement in `fa707e86`, which is skipped by default. That refinement was re-checked with `ruff`/`black` and by running the benchmark opt-in (see commands table).

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Lint | `ruff check src/ tests/` | 0 | All checks passed (run as part of the exact primary command). |
| Format check | `black --check src/ tests/` | 0 | 204 files unchanged; run again after final benchmark edit — unchanged. |
| Full suite (primary) | `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest` | 1 | 5 pre-existing Godot e2e failures; 2237 passed, 10 skipped; coverage 95.62% (gate met). |
| Unit — schema | `python -m pytest tests/unit/test_schema.py -q --no-cov` | 0 | 12 passed — snapshot current, new `jobs`/`cache` schema keys, round-trip. |
| Unit — clean/CLI clean | `python -m pytest tests/unit/test_clean.py tests/unit/test_cli_clean.py -q --no-cov` | 0 | 44 passed — `--cache`/`--all`, inventory, dry-run, inventory labels, help. |
| Performance (opt-in) | `$env:GD_TOOLS_RUN_BENCHMARK='1'; python -m pytest tests/performance/test_warm_cache_benchmark.py -q --no-cov -s` | 0 | 3 passed (100 files): plan warm/cold ratio 0.015, lint 1.56 (functional cache-hit assertion), format 0.114. Re-run after final edit: 3 passed, plan ratio 0.015. |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| FR-4 | Optional `jobs`/`cache` on `LintConfig`/`FormatConfig`, regenerated schema; `.gd-tools/cache` in `clean --cache`/`--all` | `config.py` (`f4a3543d`), `docs/gd-tools.schema.json` snapshot test, `clean.py`/`commands/clean.py` (`9db25fc7`), 44 clean tests passing | Pass |
| NFR-3 | 100-file warm plan hits do zero `parse_gdscript()` and are substantially faster; parallel lint/format writes stay safe | Opt-in benchmark patches `parse_gdscript` to raise on warm hit; 100 files; warm/cold ratio ~0.015; lint/format cache-hit sentinels raise if the tool is invoked on a hit; 3 benchmarks passing | Pass |
| AC-4 | Unit tests for config options, current schema snapshot, `clean --cache`/`--all` removal, warm-vs-cold checks | `tests/unit/test_schema.py` (12 passed), `tests/unit/test_clean.py` + `tests/unit/test_cli_clean.py` (44 passed), `tests/performance/test_warm_cache_benchmark.py` (3 passed) | Pass |

## Evidence paths

- [src/gd_tools/config.py](src/gd_tools/config.py) — `jobs`/`cache` fields (commit `f4a3543d`).
- [docs/gd-tools.schema.json](docs/gd-tools.schema.json) — regenerated schema.
- [src/gd_tools/clean.py](src/gd_tools/clean.py), [src/gd_tools/commands/clean.py](src/gd_tools/commands/clean.py) — `tool_cache` target (commit `9db25fc7`).
- [tests/unit/test_schema.py](tests/unit/test_schema.py), [tests/unit/test_clean.py](tests/unit/test_clean.py), [tests/unit/test_cli_clean.py](tests/unit/test_cli_clean.py) — updated unit coverage.
- [tests/performance/test_warm_cache_benchmark.py](tests/performance/test_warm_cache_benchmark.py) — opt-in 100-file warm-cache benchmarks (commits `f2786a64`, `fa707e86`).
- [docs/USER_GUIDE.md](docs/USER_GUIDE.md), [docs/ROADMAP.md](docs/ROADMAP.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — docs sync (commit `e3b25aca`).
- [tests/unit/test_cli_clean.py](tests/unit/test_cli_clean.py) — black formatting fix (commit `c941bb2a`).

## Deviations

- Runtime CLI consumption of the new config keys was not wired: `src/gd_tools/commands/lint.py` and `src/gd_tools/commands/format.py` are outside this phase's Touches, and the Phase 2 regression (`767ebf33`) warns against reintroducing unconditional keyword forwarding. The `jobs`/`cache` keys are schema-validated and documented; `--jobs`/`-j` and `--no-cache` remain the runtime controls. Documented explicitly in `USER_GUIDE.md`.
- `.gd-tools/cache` was added as a distinct `tool_cache` target selected with `--cache`/`--all`, preserving the legacy `cache` → `.gd-tools/native` meaning and per-target freed-byte accounting.
- The primary verification command fails on 5 Godot e2e tests in code untouched by this phase (Godot 4.7.2 environment behavior). No fix was attempted because those modules are outside Touches; no project config was changed.
- The final benchmark-only commit `fa707e86` was made after the exact primary command ran at `c941bb2a`; it is skipped by default and independently re-checked with ruff, black, and the opt-in benchmark run.
- The lint warm-cache benchmark records timings but asserts cache hits functionally (patched `lint_code` must never be called) because reading 100 small JSON entries is not reliably faster than parsing tiny files; the plan and format benchmarks assert both hits and warm < cold.

## Notes

- Task commits: `f4a3543d` (P4.T1), `9db25fc7` (P4.T2 + clean tests), `f2786a64` (P4.T3 benchmark), `e3b25aca` (P4.T4 docs), `c941bb2a` (format fix), `fa707e86` (NFR-3 benchmark refinement).
- No files outside Touches were modified; no Conductor state files were edited.
- Status is `failed` solely because of the exact-command exit code 1 from unrelated pre-existing e2e failures; phase-scoped verification is green.
