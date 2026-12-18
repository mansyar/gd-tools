# Phase 2 Verification — doctor --fix and addons status|update

- Track: `20261219-unified-check-doctor-fix-addons-sarif`
- Phase: 2 — doctor --fix and addons status|update
- Date: 2026-12-19
- Branch: `feat/20261219-unified-check-doctor-fix-addons-sarif`
- Phase base: `c7ec83958002d59a6bcc3f4d222c5e77dd22c62c`
- Head (code): `5825f82d1473b1d812c55771fdf417a13708a0ed`
  (evidence committed separately on top)

## Result

Verified. `doctor --fix` applies safe, idempotent remediations for
tool-owned scaffolding only, and `gd-tools addons status|update`
inspect and update the three managed addons through the existing
`init.py` installers. `src/gd_tools/init.py` was not modified.

## Implementation summary

- **P2.T1 — `doctor --fix`** (`src/gd_tools/doctor.py`,
  `src/gd_tools/commands/doctor.py`): new
  `fix_doctor_issues()` returning `DoctorFixResult`/`FixAction`.
  Fixes only tool-owned items: managed addons via
  `addons_manager.update_addons` (init installers, `.backups/`
  preserved), missing `gd-tools.toml` via `create_config_file`,
  missing `gdlintrc`/`gdformatrc` from `config.py` content
  generators, and missing `.gd-tools/` via `create_data_dir`.
  Existing files are never overwritten (invalid `gd-tools.toml`
  untouched); a fix is reported only when this call created or
  updated something, so a second `--fix` reports nothing newly
  fixed. The Godot binary, user `.gd` scripts, and
  `project.godot` are never modified. Outside a project
  (`project.godot` missing) the result carries the `ConfigError`,
  no files are created, and checks are still reported. The command
  re-runs `run_doctor()` after fixing and reports fixed vs
  remaining; exit code follows the after-result (0 pass / 1 fail,
  2 on a `GdToolsError` raised by the fixer). Default (non-`--fix`)
  behavior and payload keys are unchanged.
- **P2.T2 — `addons` group** (`src/gd_tools/addons_manager.py`,
  `src/gd_tools/commands/addons.py`, registered in
  `src/gd_tools/cli.py`): `MANAGED_ADDONS` covers
  `gd-tools-coverage`, `gd-tools-test`, `gd-tools-editor`.
  `get_addons_status()` classifies each addon as `current`,
  `missing`, `outdated`, `unparseable` (missing/unreadable
  `_version.txt` with files present, or a partial file set), or
  `newer` (deployed newer than CLI — compatible, never
  downgraded). `update_addons()` installs only
  missing/outdated/unparseable addons via the `init` installers
  (resolved through this module's globals by `installer_name`, so
  the dispatch is patchable in tests). `addons status` exits 0 by
  default; `--check` exits 1 when any addon needs update.
  `addons update --dry-run` performs zero writes. Outside-project
  invocation exits 2 via `capture_error`.
- **JSON parity (FR-4)**: root `--json` payloads via
  `set_data_payload(...)` / `capture_error(...)`. Doctor `--fix`
  adds `fix`, `fixed`, `fixed_checks`, `remaining`,
  `remaining_checks`, `errors` alongside the existing
  `all_passed`/`checks`/`passed`/`total`. Addons status carries
  `cli_version`, `addons[]` (name/label/status/deployed_version/
  cli_version/needs_update/directory/detail), `all_current`,
  `needs_update`, `check`. Addons update carries `cli_version`,
  `dry_run`, `planned`, `updated`, `skipped`, `addons[]`
  (after-statuses), `all_current`.

## Commits

- `e14178415c7b7d4eb7aa078d307940511186b6e7 feat(doctor): add safe idempotent --fix remediation`
- `5825f82d1473b1d812c55771fdf417a13708a0ed feat(addons): add status and update subcommands for managed addons`

## Verification commands (foreground, Windows pwsh)

| Command | Exit | Observed |
|---|---|---|
| `ruff check src/ tests/` | 0 | All checks passed! |
| `black --check src/ tests/` | 0 | 223 files would be left unchanged |
| `$env:CI='true'; pytest tests/unit tests/integration -q` | 0 | 2427 passed, 3 skipped in 174.29s; coverage 94.49% (gate 80%) |

Targeted runs before the full suite (all foreground):
`pytest tests/unit/test_doctor.py -q -k fix` (9 passed; subset-run
coverage gate only), `pytest tests/unit/test_addons_command.py -q
--no-cov` (20 passed),
`pytest tests/unit/test_cli_json_payloads.py -q --no-cov -k "doctor_fix or addons"`
(10 passed). New-module coverage in the full run:
`addons_manager.py` 100%, `commands/addons.py` 95%,
`commands/doctor.py` 92%, `doctor.py` 95%. Touched files were
formatted with `black` before the check run; the three
`init` installer imports in `addons_manager.py` carry targeted
`# noqa: F401` markers because they are resolved via `globals()`
at call time.

## Acceptance criteria

| Criterion | Evidence | Result |
|---|---|---|
| FR-2 / P2.T1: safe idempotent `doctor --fix` | `tests/unit/test_doctor.py` fix tests: creates addons + `gd-tools.toml`/`gdlintrc`/`gdformatrc`/`.gd-tools/`; second run fixes nothing; stale addon updated with `.backups/` preserved; newer addon not downgraded; invalid toml untouched; outside project creates no files; plain doctor creates nothing | Pass |
| FR-3 / P2.T2: `addons status` / `update` | `tests/unit/test_addons_command.py`: status classification (missing/unparseable/outdated/current/newer), `--check` exit 1/0, update installs missing, `--dry-run` zero writes (tree snapshot), idempotent second update, installer dispatch via patched `init` installers, outside-project exit 2 with no writes | Pass |
| FR-4: root `--json` envelope parity | `tests/unit/test_cli_json_payloads.py`: doctor `--fix` success/remaining/outside-project/fixer-error envelopes; addons status, status `--check`, update, update `--dry-run`, and outside-project error envelopes (single-line stdout, `command`, `exit_code`, captured `errors[0].code`) | Pass |
| AC-2: `--fix` remediation reported after re-check | CLI test asserts `Fixed Coverage Addon` in output, `Remaining failure: Godot Binary`, exit 1; second run reports no `Fixed` lines | Pass |
| AC-3: addons update/check semantics | Manager + CLI tests above, including no-downgrade for newer-than-CLI and `.backups/` preservation | Pass |
| AC-5: JSON payload fields for new surfaces | Payload tests above assert `fixed`/`remaining`/`errors` (doctor) and `cli_version`/`addons`/`all_current`/`needs_update`/`planned`/`updated`/`skipped`/`dry_run` (addons) | Pass |
| NFR-1: no regressions to existing behavior | Full suite green (2427 passed, 3 skipped); non-`--fix` doctor payload keys unchanged; existing doctor/payload tests pass unmodified in behavior | Pass |

## Evidence paths

- `conductor/tracks/20261219-unified-check-doctor-fix-addons-sarif/verification/phase-2.md` (this file)
- Commits `e1417841`, `5825f82d` (code + tests, listed above)
- `tests/unit/test_doctor.py`, `tests/unit/test_addons_command.py`,
  `tests/unit/test_cli_json_payloads.py`

## Deviations

None. All changes stayed within the Phase 2 Touches list;
`src/gd_tools/init.py` was imported/reused read-only (all needed
installers/helpers are exported: `install_coverage_addon`,
`install_native_test_addon`, `install_editor_plugin`,
`create_config_file`, `create_data_dir`). Generated `htmlcov/`
output from the test run is gitignored and was not committed.

## Notes

- Deliberate scope choice: `--fix` does not register the
  `gdtools` autoload in `project.godot` (the Autoload check is
  optional and `gd-tools init` does not register it either), and
  never installs Godot — non-fixable failures remain in the
  remaining report.
- Version comparisons read `gd_tools.__version__` dynamically in
  new tests (no hardcoded version literals introduced).
- Per-fix failures (e.g. an unwritable rc file) are collected in
  the result `errors` and do not stop other fixes from applying.

## Primary verification

- Primary re-ran `ruff check src/ tests/` (pass), `black --check src/ tests/`
  (pass, 223 files unchanged), and targeted suites
  `test_doctor.py` + `test_addons_command.py` + `test_cli_json_payloads.py`
  (136 passed, `--no-cov`). Delegate's full run: 2427 passed, 3 skipped,
  coverage 94.49%.
- Scope guard: `git diff --name-only c7ec839..HEAD` limited to Phase 2
  Touches plus this evidence file; `src/gd_tools/init.py` untouched
  (verified by empty diff for that path). No deviations recorded.
- Acceptance criteria: AC-2, AC-3, AC-5, FR-2, FR-3, FR-4, NFR-1 verified
  by the delegate's tests as tabled above.
- Squash: kept delegate range (`e1417841..169ce7ec`) as `fallback_range`
  (local reset prohibited by tower mandate).
