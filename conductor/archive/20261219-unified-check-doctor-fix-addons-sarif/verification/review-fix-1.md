# Review-fix round 1 — evidence

- Track: `20261219-unified-check-doctor-fix-addons-sarif`
- Branch: `feat/20261219-unified-check-doctor-fix-addons-sarif`
- Base HEAD: `0307652aacd140ace4f5aacedf6e65fd6ca6e1d5`
- Head after fixes: `9f62f237` (docs commit; this evidence file is a
  follow-up docs(conductor) commit appending only this file)

## Commits

| Commit | Subject |
|---|---|
| `44b2b1fc` | fix(check): parse test locations, preserve structured errors, and aggregate exit codes |
| `335f28dd` | fix(addons): classify newer-than-CLI addons before missing-file checks |
| `139bc6f1` | fix(doctor): exit 2 on config errors and recognize dot-prefixed rc files |
| `9f62f237` | docs: document check json exit_code and error_stages |

## Findings addressed

- **R1 (major)** — `src/gd_tools/commands/check.py::_parse_location()`
  now consumes trailing numeric `:line`/`:col` segments iteratively
  from the right (`rpartition`), preserving colons in `res://` URIs
  and Windows drive letters; `"line N"` parses as `("", N, None)`.
  Tests (test-first, red before fix): parametrized SARIF cases for
  `res://path/test.gd:42`, `res://path/test.gd:42:7`,
  `C:\proj\test.gd:42`, plus `"line 42"` (absent as a URI) and the
  matching GitHub Actions annotations in
  `tests/unit/test_check_command.py`.
- **R2** — `--coverage` addon-gate refusal now calls
  `capture_error(error_entry("AddonVersionError", refusal))` before
  recording the error stage; the gate-refusal test asserts the
  `--json` envelope code/message/`exit_code`/stage status.
- **R3** — all check exit-aggregation sites use
  `exit_code = max(exit_code, code)` (exit 2 precedence); two
  precedence tests added.
- **R4** — redundant pre-`finish(2)` warning loop removed from the
  all-skipped text path; test asserts each skipped line prints once.
- **R5** — `doctor --fix` exits `fix_result.config_error.exit_code`
  (2) when present in `src/gd_tools/commands/doctor.py`; updated
  `tests/unit/test_cli_json_payloads.py::test_doctor_fix_json_payload_outside_project`
  (exit 2) and `tests/unit/test_doctor.py::test_fix_outside_project_creates_no_files`
  (asserts `config_error.exit_code == 2`).
- **R6** — `src/gd_tools/addons_manager.py::_inspect_one()` classifies
  a parseable version stamp first: deployed > CLI returns
  `STATUS_NEWER` with `needs_update=False` before legacy
  missing-file checks. Test-first: newer addon (`999.0.0`) missing a
  legacy-listed file asserts status `newer`, `needs_update` False.
- **R7** — lint annotations appended in GitHub Actions mode only when
  non-empty; test asserts clean-run stdout is empty (no blank line).
- **R8** — `src/gd_tools/doctor.py::fix_doctor_issues()` treats
  existing `.gdlintrc`/`.gdformatrc` as satisfying the rc check (no
  duplicate created, dotfiles untouched). Test added.
- **R9** — `docs/USER_GUIDE.md` section 3.14 JSON payload now
  documents `exit_code` and `error_stages`.

## Constraints honored

- `src/gd_tools/init.py` untouched: diff from base is empty.
- No conductor state edited except this evidence file.
- No push/merge/rebase/reset/stash.

## Verification (foreground)

```
python -m ruff check src/ tests/                      -> All checks passed!
python -m black --check src/ tests/                    -> 226 files would be left unchanged.
$env:CI='true'; python -m pytest tests/unit tests/integration -q
  -> 2475 passed, 3 skipped in 77.69s; coverage 94.42% (gate 80%)
```

Targeted red/green runs during development (all `--no-cov`):
`test_check_command.py` location cases (8 passed after fix),
gate/precedence/all-skipped/blank-line cases, full
`test_check_command.py` (40 passed), `test_addons_command.py`
(21 passed), `test_doctor.py` + `test_cli_json_payloads.py`
(117 passed).

## Changed files (base..head, excluding this evidence file)

```
docs/USER_GUIDE.md
src/gd_tools/addons_manager.py
src/gd_tools/commands/check.py
src/gd_tools/commands/doctor.py
src/gd_tools/doctor.py
tests/unit/test_addons_command.py
tests/unit/test_check_command.py
tests/unit/test_cli_json_payloads.py
tests/unit/test_doctor.py
```

## Primary verification

Primary agent independently verified round 1 (foreground, 2026-12-19):

- `python -m ruff check src/ tests/` — pass.
- `python -m black --check src/ tests/` — pass (226 files unchanged).
- Targeted suites (`test_check_command`, `test_addons_command`,
  `test_doctor`, `test_cli_json_payloads`, integration `test_check_cli`,
  `--no-cov`) — 184 passed.
- Scope guard: fix diff limited to the R1–R9 files above plus this
  evidence; `src/gd_tools/init.py` diff empty.
- R1 spot-check (direct `_parse_location` calls):
  `res://tests/test_calc.gd:42` → `('res://tests/test_calc.gd', 42, None)`;
  `:42:7` → line 42 col 7; `C:\proj\test.gd:42` → line 42;
  `line 42` → `('', 42, None)`; plain path unchanged.

Delegate full run: 2475 passed, 3 skipped, coverage 94.42%. AC-4/AC-5
partials from round 1 are addressed by R1/R2; confirm via re-review.
Accepted as review-fix round 1 (fall-back range `44b2b1fc..f52467a2`;
no reset per tower mandate).
