# Phase 1 Verification — Fix `use_parameters` Case-Selector Preflight Resolution

- **Track:** `20261214-use-parameters-after-each-e2e`
- **Phase:** 1 of 2
- **Branch:** `t3/use-parameters-after-e2e`
- **Phase base:** `a3090b68`

## Reproduction

Command (run before any edit; `--no-cov` used only to isolate the assertion
from the repo-wide coverage gate, output captured under `.conductor/evidence/`):

```powershell
$env:CI="true"; python -m pytest tests/e2e/test_native_cli.py -k test_native_cli_selects_use_parameters_case_by_original_index --no-cov
```

Observed: exit code **1**, `1 failed, 9 deselected`.

```
assert result.returncode == 1, result.stdout + result.stderr
E       AssertionError: Error: Suite 'res://test/use_parameters_suite.gd' test method 'test_item' is not parameterized
E       assert 2 == 1
```

The subprocess argv in the failure was
`[python.exe, -m, gd_tools, ...]`, i.e. the harness asked Python to import
`gd_tools` from its default path — the globally installed `0.10.0` package in
site-packages, not this checkout.

Root-cause confirmation: running the identical test with `PYTHONPATH` set to
this checkout's `src` directory passed (`1 passed, 9 deselected`, exit 0),
proving the product code here already resolves `use_parameters` case selectors
correctly and that the E2E harness was exercising a different implementation.

## Root cause

`pyproject.toml` sets `pythonpath = ["src"]` for pytest, but that only changes
the in-process `sys.path` of the pytest process — it is not exported to child
processes. `_run_cli()` copied `os.environ` and set only `GODOT_BIN`,
`GD_TOOLS_NO_UPDATE_CHECK` and `PYTHONIOENCODING`, so the `python -m gd_tools`
subprocess had no checkout `src` on its path and imported the stale global
`gd_tools` 0.10.0 (about 150 commits behind this tree). That old CLI deployed
its old addon copy into the temporary project, whose preflight rejects the
case selector with `is not parameterized`.

`_gd_tools_command()` also only looked for a console script next to the
interpreter and otherwise fell back to `-m gd_tools`; without an explicit
`PYTHONPATH` that fallback still resolved the global package. Net effect: the
E2E harness could silently test a different implementation than the tree under
test, contrary to the intent documented in `pyproject.toml`.

## What changed and why

1. `tests/e2e/test_native_cli.py`
   - Added `SRC_DIR = Path(__file__).resolve().parents[2] / "src"` so the
     harness knows this checkout's source root regardless of cwd.
   - `_gd_tools_command()` now returns `[sys.executable, "-m", "gd_tools"]`
     whenever the checkout's `src/gd_tools` directory exists, and only falls
     back to an installed console script when it is absent. This makes the
     source checkout the default while preserving the previous fallback.
   - `_run_cli()` prepends `SRC_DIR` to the subprocess `PYTHONPATH` (joined
     with `os.pathsep`), preserving any inherited `PYTHONPATH` entries after
     it — the same precedence pytest's `pythonpath = ["src"]` gives in-process.
2. `tests/unit/test_native_cli_harness.py` (new)
   - Loads the E2E helper module by file path with `importlib.util` and asserts
     that `_gd_tools_command()` resolves to `[sys.executable, "-m",
     "gd_tools"]`, so a regression to a global console script fails.
   - Patching the module's `subprocess` with a capture stub, asserts that
     `_run_cli()` puts checkout `src` first in `PYTHONPATH` with the inherited
     entry following it.

No product code changed: the case-selector path in `src/gd_tools` already
behaves correctly and no reproducible checkout-only defect was found. The AC-1
E2E test was left unchanged; it already encodes the contract.

## Verification

Exact phase verification command, run verbatim:

```powershell
ruff check src/ tests/; black --check src/ tests/; $env:CI="true"; python -m pytest tests/e2e/test_native_cli.py -k test_native_cli_selects_use_parameters_case_by_original_index
```

Overall exit code: **1**. Per-command results:

| Command | Exit code | Result |
|---|---|---|
| `ruff check src/ tests/` | 0 | `All checks passed!` |
| `black --check src/ tests/` | 0 | `210 files would be left unchanged.` |
| `python -m pytest tests/e2e/test_native_cli.py -k test_native_cli_selects_use_parameters_case_by_original_index` | 1 | `1 passed, 9 deselected` |

The pytest exit code 1 is **not** a test assertion failure. The selected test
passed; the repo-wide `addopts` (`--cov=gd_tools`, `fail_under = 80`) produced:

```
ERROR: Coverage failure: total of 0 is less than fail-under=80
FAIL Required test coverage of 80.0% not reached. Total coverage: 0.00%
```

This is the single-selection coverage-gate artifact anticipated by the brief.
`pyproject.toml` was not edited. No retries were needed (the command was run
verbatim once, plus one instrumented pass to record individual exit codes).

Supporting confirmation runs:

| Command (all with `$env:CI="true"`) | Exit code | Result |
|---|---|---|
| `python -m pytest tests/unit/test_native_cli_harness.py --no-cov -q` | 0 | `2 passed` |
| `python -m pytest tests/e2e/test_native_cli.py -k test_native_cli_selects_use_parameters_case_by_original_index --no-cov -q` | 0 | `1 passed, 9 deselected` |
| `python -m pytest tests/e2e/test_native_preflight.py -k test_preflight_rejects_invalid_case_selectors --no-cov -q` | 0 | `2 passed, 36 deselected` |

The last row confirms both required negative variants already exist and pass:
an unknown case reports `"has no case '[nobody]'"` and a non-parameterized
method reports `"is not parameterized"`. No new preflight case was needed.

## Files changed

- `tests/e2e/test_native_cli.py` — harness resolution fix
- `tests/unit/test_native_cli_harness.py` — regression pin (new)
- `conductor/tracks/20261214-use-parameters-after-each-e2e/verification/phase-1.md` — this evidence file

## Deviations

None. No product code changed; no other E2E file changed; the AC-1 test was not
modified; no plan/spec/metadata/registry files were edited; no branch switch,
push, merge, rebase, reset, clean, tag or stash was performed.

## Blockers

None.

## JSON report

```json
{
  "phase": 1,
  "status": "ok",
  "tasks": [
    {"id": "P1.T1", "status": "done", "commits": ["5f32d6a3"]},
    {"id": "P1.T2", "status": "done", "commits": ["9214efcf"]}
  ],
  "commits": ["5f32d6a3", "9214efcf"],
  "files_changed": [
    "tests/e2e/test_native_cli.py",
    "tests/unit/test_native_cli_harness.py",
    "conductor/tracks/20261214-use-parameters-after-each-e2e/verification/phase-1.md"
  ],
  "verification": {
    "command": "ruff check src/ tests/; black --check src/ tests/; $env:CI=\"true\"; python -m pytest tests/e2e/test_native_cli.py -k test_native_cli_selects_use_parameters_case_by_original_index",
    "exit_code": 1,
    "notes": "ruff exit 0, black exit 0; pytest selected 1 passed / 9 deselected with no assertion failure. Exit 1 is solely the repo-wide coverage gate (0.00% < fail-under=80) on a single-test selection; pyproject.toml untouched."
  },
  "deviations": [],
  "blockers": [],
  "notes": "Confirmed root cause by PYTHONPATH proof: same test passes with checkout src on the subprocess path. Product code already resolves use_parameters case selectors; the defect was the E2E harness importing a stale global gd_tools."
}
```

## Primary verification

Verified independently by the primary on the clean tree at `7f3c66f3` (no
uncommitted changes; `git status --porcelain` empty).

| Check | Command | Exit | Result |
| --- | --- | ---: | --- |
| lint | `ruff check src/ tests/` | 0 | All checks passed |
| format | `black --check src/ tests/` | 0 | 210 files would be left unchanged |
| AC-1 E2E | `$env:CI="true"; python -m pytest tests/e2e/test_native_cli.py -k test_native_cli_selects_use_parameters_case_by_original_index` | 1 | `1 passed, 9 deselected`; exit 1 is only the scoped-run coverage gate (0.00% of the repo-wide 80% line gate), no assertion failure |
| AC-2 preflight | `pytest tests/e2e/test_native_preflight.py -k "rejects_invalid_case_selectors or resolves_use_parameters_declarations or trims_use_parameters_case_selector or trims_use_parameters_selector_to_original_index" -o addopts=""` | 0 | `5 passed, 33 deselected`; both `"has no case '[nobody]'"` and `"is not parameterized"` variants green |
| harness pin | `pytest tests/unit/test_native_cli_harness.py -o addopts=""` | 0 | `2 passed` |

Independent root-cause check performed by the primary before the phase ran:
with `PYTHONPATH=<checkout>/src`, `python -m gd_tools test --suite
NativeUseParametersSuite --test 'test_item[beta]'` exits `1` and reports exactly
`test_item[beta]` failed, while the stale global `gd-tools.exe` (released
`0.10.0`) exits `2` with `is not parameterized`. `pyproject.toml` documents the
intent the harness now follows (`pythonpath = ["src"]`).

Acceptance: AC-1 met (only `test_item[beta]` failed, exit 1); AC-2 met
(unparameterized selectors still rejected with `is not parameterized`).