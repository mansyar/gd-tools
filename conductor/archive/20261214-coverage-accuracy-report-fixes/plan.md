# Fix coverage line/branch accuracy, JSON clobbering, and LCOV/Cobertura compliance — Implementation Plan

> **Branch:** `fix/20261214-coverage-accuracy-report-fixes`
> **Base:** `main` @ `4aba026b0d390c80fe5ad42031ea26cefaa452b4`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Collectors — Post-Header Branch Injection & Chained Boolop Derivation

- **Goal:** Ensure `if_true` and `loop_body` trackers inject inside block bodies after headers and chained boolop `<op>_short` hits derive from each preceding link in both GDScript collectors.
- **Depends on:** none
- **Covers:** FR-1, FR-2, AC-1, AC-2
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`, `src/gd_tools/addons/gd-tools-coverage/coverage.gd`, `tests/fixtures/gdscript/test_coverage_instrumentation.gd`, `tests/e2e/test_boolop_coverage_e2e.py`, `tests/integration/test_coverage_playtest.py`
- **Verification:** `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q"` (plus Godot E2E/playtest coverage suites when `godot` is available)
- **Status:** verified

- [x] **P1.T1: Move if_true and loop_body injection after headers in both collectors** — covers: FR-1
- [x] **P1.T2: Add _find_header_end multiline header helper to playtest coverage.gd** — covers: FR-1
- [x] **P1.T3: Fix chained boolop _short arm derivation to chain prev_arm -> right_k in both collectors** — covers: FR-2
- [x] **P1.T4: Update GDScript instrumentation tests, boolop chained E2E tests, and add unentered if/loop regression tests** — covers: FR-1, FR-2, AC-1, AC-2

**Result:** verified
**Checkpoint:** deeda850
**Evidence:** conductor/tracks/20261214-coverage-accuracy-report-fixes/verification/phase-1.md

## Phase 2: Plan Generator — Exclude Boolop Sites from Branches & Bump Schema Version

- **Goal:** Emit `<op>_site` points with `type="site"` and bump `PLAN_VERSION` to `10` so branch metrics measure conditional outcomes only and stale cached plans regenerate automatically.
- **Depends on:** Phase 1
- **Covers:** FR-2, NFR-2, AC-2
- **Touches:** `src/gd_tools/coverage/plan_generator.py`, `tests/unit/test_plan_generator.py`, `tests/unit/test_plan_generator_boolops.py`, `tests/fixtures/coverage_plans/test_plan.json`, `tests/fixtures/plans/*.expected.json`
- **Verification:** `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q"`
- **Status:** verified

- [x] **P2.T1: Emit <op>_site points with type="site" in CoverageVisitor._add_boolop_points** — covers: FR-2
- [x] **P2.T2: Bump PLAN_VERSION to 10 with version history comment and update plan test fixtures** — covers: NFR-2
- [x] **P2.T3: Update and expand plan generator unit tests for site point type and schema v10** — covers: FR-2, NFR-2, AC-2

**Result:** verified
**Checkpoint:** 46bc3d54
**Evidence:** conductor/tracks/20261214-coverage-accuracy-report-fixes/verification/phase-2.md

## Phase 3: Reporters & Docs — Line Deduplication, Non-Clobbering JSON, LCOV/Cobertura & Format Polish

- **Goal:** Align line and branch counts across all reporters, preserve raw `coverage.json`, fix text/HTML/patch formatting, bring LCOV and Cobertura to multi-branch compliance, and sync documentation.
- **Depends on:** Phase 2
- **Covers:** FR-3, FR-4, FR-5, FR-6, FR-7, NFR-1, AC-3, AC-4, AC-5, AC-6, AC-7
- **Touches:** `src/gd_tools/coverage/reporter.py`, `src/gd_tools/coverage/terminal_reporter.py`, `src/gd_tools/coverage/html_reporter.py`, `src/gd_tools/coverage/patch.py`, `src/gd_tools/coverage/lcov_reporter.py`, `src/gd_tools/coverage/cobertura_reporter.py`, `tests/unit/test_reporter.py`, `tests/unit/test_terminal_reporter.py`, `tests/unit/test_html_reporter.py`, `tests/unit/test_patch_coverage.py`, `tests/unit/test_lcov_reporter.py`, `tests/unit/test_cobertura_reporter.py`, `tests/unit/test_expression_branch_reporting.py`, `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md`
- **Verification:** `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q && pytest tests/integration -q && pytest -m e2e_smoke -q"`
- **Status:** verified

- [x] **P3.T1: Deduplicate source lines by line number with max hits in compute_file_summary** — covers: FR-3, NFR-1
- [x] **P3.T2: Write format="json" output to coverage_report.json in generate_report** — covers: FR-4, AC-4
- [x] **P3.T3: Strip ANSI codes when writing coverage_report.txt, fix HTML covered vs partial classification, and add ::<message> to build_patch_annotations** — covers: FR-5, AC-5
- [x] **P3.T4: Emit per-arm BRDA records in lcov_reporter aligned with compute_file_summary** — covers: FR-6, NFR-1, AC-6
- [x] **P3.T5: Strip res:// prefix and compute per-line arm condition-coverage in cobertura_reporter** — covers: FR-7, NFR-1, AC-7
- [x] **P3.T6: Update reporter/parity/patch unit tests and sync ARCHITECTURE.md & USER_GUIDE.md** — covers: FR-3, FR-4, FR-5, FR-6, FR-7, AC-3, AC-4, AC-5, AC-6, AC-7

**Result:** verified
**Checkpoint:** 179ed153
**Evidence:** conductor/tracks/20261214-coverage-accuracy-report-fixes/verification/phase-3.md

## Phase R1: Review Fixes

- **Goal:** Resolve Round 1 review findings MED-1, MED-2, MED-3, LOW-1, LOW-2, and LOW-3.
- **Depends on:** Phase 3
- **Covers:** MED-1, MED-2, MED-3, LOW-1, LOW-2, LOW-3
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`, `src/gd_tools/addons/gd-tools-coverage/coverage.gd`, `src/gd_tools/coverage/html_reporter.py`, `src/gd_tools/coverage/terminal_reporter.py`, `tests/integration/test_coverage_instrumentation_parses.py`, `tests/integration/test_coverage_playtest.py`, `tests/integration/test_coverage_playtest_cli.py`, `tests/unit/test_html_reporter.py`, `docs/USER_GUIDE.md`
- **Verification:** `$env:CI='true'; $env:TERM=''; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit -q; pytest tests/integration -q --no-cov; pytest -m e2e_smoke -q --no-cov`
- **Status:** verified

- [x] **R1.T1: Resolve MED-1 — require trailing header colon in _find_header_end and add multiline for_stmt_typed test** — covers: MED-1
- [x] **R1.T2: Resolve MED-2 — port _detect_body_indent to gd_tools_native_coverage.gd and test blank line after header colon** — covers: MED-2
- [x] **R1.T3: Resolve MED-3 — aggregate all plan points per line in html_reporter.build_line_views and add multi-statement-point test** — covers: MED-3
- [x] **R1.T4: Resolve LOW-1, LOW-2, and LOW-3 — update terminal_reporter docstring, USER_GUIDE branch-arm lists, and playtest CLI docstring** — covers: LOW-1, LOW-2, LOW-3

**Result:** verified
**Checkpoint:** 708d48e8
**Evidence:** conductor/tracks/20261214-coverage-accuracy-report-fixes/verification/phase-R1.md
