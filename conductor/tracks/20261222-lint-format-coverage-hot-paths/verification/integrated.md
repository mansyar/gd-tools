# Integrated Verification

- **Track:** 20261222-lint-format-coverage-hot-paths
- **Date:** 2026-12-22
- **Branch:** refactor/20261222-lint-format-coverage-hot-paths
- **Track base:** 262c17e1
- **Final phase checkpoint:** 9bf952db
- **Integrated rework head:** a4ce2a79
- **Result:** PASS

## Freshness and reuse

`git diff --name-only 9bf952db..HEAD -- . ':!conductor'` was empty at the final phase checkpoint, so the final phase's `## Primary verification` in `verification/phase-4.md` was initially reused for static checks, targeted unit/integration tests, and opt-in performance tests.

The full configured unit+integration layer surfaced one stale unit test unrelated to the targeted Phase 4 subset (`test_run_format_default_paths` monkeypatched the removed `discover_gd_files` symbol). A targeted Phase 4 rework (`a4ce2a79`, test-only change) fixed it. Because a non-`conductor/` file changed after the phase checkpoint, all configured layers were re-run on the reworked tree as recorded below.

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed |
| static | `black --check src/ tests/` | 0 | 236 files unchanged |
| unit + integration | `CI=true pytest tests/unit tests/integration -q` | 0 | 2716 passed, 11 skipped, 11 warnings in 234.20s; coverage gate passed (94.34% total, line+branch enabled) |
| e2e | `CI=true pytest -m e2e_smoke --no-cov -q` | 0 | 5 passed, 2935 deselected in 66.62s |
| performance | `GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance/test_warm_cache_benchmark.py -m slow --no-cov -q` | 0 | 4 passed in 5.92s |

## Acceptance criteria and evidence

- Phase evidence: `verification/phase-1.md`, `phase-2.md`, `phase-3.md`, `phase-4.md`.
- Before/after benchmark evidence: `verification/benchmarks.md` (includes honest target shortfalls for 100-tiny-file cold synthetic runs, causal explanation, and unchanged worker threshold).
- Coverage gate met: total coverage 94.34% with line+branch measurement (`fail_under = 80`).
- Working tree clean before this report was committed; integrated rework commit `a4ce2a79` included.
- Initial integrated failure and rework resolution documented in `verification/phase-4.md` under `## Integrated verification rework`.

## Notes

- The full unfiltered `pytest` invocation was not completed because it runs all non-smoke Godot E2E suites (outside the configured required layers for this track); configured unit, integration, e2e_smoke, static, and opt-in performance layers all passed.
- No changes to product behavior, CLI flags, config keys, runtime dependencies, or public contracts were introduced beyond the track spec.
