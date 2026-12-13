# Phase 1 Evidence — File Discovery & Standalone `gdformatrc` Generation

- Track: 20261214-cli-discovery-config-bugs — Fix critical CLI, file discovery, and config-generation bugs
- Phase: 1 (P1.T1, P1.T2)
- Date: 2026-12-14
- Branch: fix/20261214-cli-discovery-config-bugs
- Base: dbfd1c4864f1ca2e0874dd34e3e2deab9760feb5
- Head: 74127b1
- Result: verified

## What changed

- `src/gd_tools/file_discovery.py`: `discover_gd_files()` now handles a
  single existing `.gd` file (case-insensitive). A non-excluded file
  returns `[path]` as passed; a file under a bare-name excluded parent
  directory or matching a path-prefix exclude returns `[]`; non-`.gd`
  and missing paths return `[]`. Directory walking is unchanged.
  Path-prefix matching is anchored to the cwd for relative paths
  (so `other/scripts/generated/x.gd` is not excluded by
  `scripts/generated`); for absolute paths outside the cwd the prefix
  is matched as a contiguous segment sequence, since no search root
  is available to anchor against. Separators in paths and excludes
  are normalized (`\` and `/`) so matching is identical on Windows
  and POSIX.
- `src/gd_tools/config.py`: `gdformatrc_content()` now emits
  bare-`gdformat`-compatible YAML — an `excluded_directories` `!!set`
  (same pattern as `gdlintrc_content()`) plus `line_length` from
  `config.format.max_line_length` — instead of one exclude per line,
  which bare `gdformat` parsed as a plain string and crashed on.
  `use_spaces`/`safety_checks` are omitted (no gd-tools counterpart).
  `generate_gdformatrc()` docstring updated to match.
- `src/gd_tools/init.py`: stale `# gdformatrc — one exclude per line`
  comment updated to describe the YAML mapping.
- Tests: 12 new single-file discovery tests in
  `tests/unit/test_file_discovery.py`; YAML `gdformatrc` tests in
  `tests/unit/test_config.py` (parse-back via `yaml.load`, custom
  excludes, `line_length` follows config, empty excludes, and loading
  through gdtoolkit's own `_load_config_file_or_default` from
  `gdtoolkit.formatter.__main__`) and `tests/unit/test_init.py`
  (generated `gdformatrc` parses to the expected mapping). Test-first:
  both task test sets were run red against the old code before
  implementing (discovery returned `[]` for files; plain text parsed
  as `str`/`None` instead of a mapping).

## Commits

- `26f6ad3` fix(discovery): support single .gd file paths with exclude filtering (P1.T1)
- `74127b1` fix(config): generate bare-gdformat-compatible YAML gdformatrc (P1.T2)

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| static+unit+integration | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_file_discovery.py tests/unit/test_config.py tests/unit/test_init.py tests/unit/test_pre_commit.py tests/integration -q` (run via `$env:CI='true'` PowerShell equivalent) | 1 | ruff clean; black clean (204 files unchanged); **335 passed**, 0 failed. Exit 1 is only the pytest-cov `fail_under=80` gate tripping on this subset run (46.78% total project coverage) — no test failed. |
| static+unit+integration | Same command with `--no-cov` appended | 0 | ruff clean; black clean; 335 passed in 43.67s. Isolates the real signal, matching archived phase precedent for subset runs. |
| unit (targeted, red check T1) | `pytest tests/unit/test_file_discovery.py -q -k single --no-cov` before implementation | 1 | 3 positive-case tests failed (`[]` returned for valid single files); excluded/non-`.gd` cases passed trivially on the old walk-only code. |
| unit (targeted, red check T2) | `pytest tests/unit/test_config.py tests/unit/test_init.py tests/integration/test_format_integration.py -q --no-cov -k gdformatrc` before implementation | 1 | 6 YAML tests failed with `TypeError` (plain text parses as string/`None`, not a mapping). |
| unit (targeted, green check) | `pytest tests/unit/test_config.py tests/unit/test_init.py tests/unit/test_file_discovery.py tests/integration/test_format_integration.py -q --no-cov` | 0 | 222 passed. `tests/unit/test_pre_commit.py --no-cov` separately: 19 passed. |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | Single non-excluded `.gd` file discovered by `discover_gd_files()`; excluded (bare dir and path-prefix) returns `[]`; `.txt`/nonexistent returns `[]` | `test_discover_single_gd_file_non_excluded`, `_uppercase_extension`, `_bare_dir_excluded`, `_bare_dir_excluded_at_depth`, `_default_excludes`, `_path_prefix_excluded_relative`, `_path_prefix_excluded_absolute`, `_path_prefix_backslash_exclude`, `_relative_bare_excluded`, `_forward_slash_path`, `test_discover_single_non_gd_file_returns_empty`, `test_discover_single_nonexistent_path_returns_empty` — all pass | pass |
| AC-2 | Generated `gdformatrc` is YAML with `excluded_directories` + `line_length` and loads via bare `gdformat`'s config loader | `test_generate_gdformatrc_creates_file`, `_custom_excludes`, `_line_length_follows_config`, `_empty_excludes`, `_loadable_by_bare_gdformat` (gdtoolkit `_load_config_file_or_default` returns the expected mapping); `test_generate_rcs_generates_if_missing` parses the init-generated file | pass |
| FR-1 | `discover_gd_files(path, excludes=None)` accepts single file, case-insensitive, exclude-filtered as above | Same AC-1 tests; directory behavior unchanged (all 9 pre-existing directory tests still pass) | pass |
| FR-2 | `gdformatrc` YAML mapping with `excluded_directories` (`!!set`) + `line_length` from `config.format.max_line_length`; no obsolete keys | AC-2 tests; `_line_length_follows_config` asserts key set is exactly `{excluded_directories, line_length}` | pass |
| NFR-1 | Directory behavior unchanged; only tests codifying the old broken behavior updated | All pre-existing directory discovery tests pass unmodified; only `gdformatrc` plain-text expectations changed (see Deviations) | pass |
| NFR-2 | Windows/POSIX separator normalization consistent with existing hybrid matching | Backslash-prefix single-file test passes; forward-slash path test passes; relative/absolute both covered | pass |
| NFR-3 | Existing lint/format caller behavior preserved | `lint_runner`/`format_runner` call `discover_gd_files` per path unchanged; integration suite (335 tests incl. format/lint flows) passes | pass |

## Evidence paths

- `src/gd_tools/file_discovery.py` (`discover_gd_files` single-file branch + `_is_excluded_single_file` helpers)
- `src/gd_tools/config.py` (`gdformatrc_content`, `generate_gdformatrc` docstring)
- `src/gd_tools/init.py` (comment at `generate_lint_format_rcs`)
- `tests/unit/test_file_discovery.py`, `tests/unit/test_config.py`, `tests/unit/test_init.py`
- `tests/integration/test_format_integration.py` (deviation below)
- This file: `conductor/tracks/20261214-cli-discovery-config-bugs/verification/phase-1.md`

## Deviations

- **`tests/integration/test_format_integration.py` (outside Touches)**: updated
  `test_gdformatrc_generated_matches_config_excludes`, which codified the old
  plain-text format (`excludes_in_file == list(DEFAULT_EXCLUDES)` from
  line-splitting), to parse the YAML mapping and assert
  `excluded_directories == set(DEFAULT_EXCLUDES)` and
  `line_length == config.format.max_line_length`; added `import yaml`.
  Smallest necessary change — the verification command includes
  `tests/integration`, and this expectation cannot pass against the fixed
  YAML output.
- **POSIX `CI=true` syntax**: run via the PowerShell `$env:CI='true'`
  equivalent; semantics identical.
- **`--no-cov` supplementary rerun**: the exact verification command exits 1
  solely because `pyproject.toml` sets coverage `fail_under = 80` for the
  whole project, which any subset run trips (46.78% here) regardless of test
  outcome. The identical command with `--no-cov` exits 0 with 335 passed.
  Recorded per archived phase precedent (e.g.
  `conductor/archive/20261027-addon-version-mismatch/verification/phase-2.md`).
- **`tests/unit/test_pre_commit.py`**: in Touches but required no changes —
  it has no `gdformatrc` plain-text expectations and passes as-is (19 passed).

## Notes

- Path-prefix semantics for single files (within FR-1's "normalized path
  prefix" wording): relative paths anchor at the cwd, mirroring the
  directory walk's anchoring at the search root; absolute paths inside the
  cwd use the same anchored check via `os.path.relpath`; absolute paths
  outside the cwd (e.g. a tmp dir passed by absolute path) match the prefix
  as a contiguous segment sequence. Bare excludes match any parent
  directory segment at any depth, consistent with the directory walk.
- gdtoolkit's loader is `_load_config_file_or_default` in
  `gdtoolkit.formatter.__main__` (not `gdtoolkit.formatter`); tests import
  it from there and pass against the installed gdtoolkit.
- Empty-exclude configs emit `excluded_directories: !!set {}` plus
  `line_length`, which the gdtoolkit loader reads back as an empty set.
- No files outside Touches were changed other than the recorded integration
  test deviation and this evidence file.


## Primary verification

- **Verified by:** primary orchestrator (2026-12-14)
- **Commands:**
  - `ruff check src/ tests/` -> exit `0` (`All checks passed!`)
  - `black --check src/ tests/` -> exit `0` (`204 files would be left unchanged.`)
  - `$env:CI='true'; pytest tests/unit/test_file_discovery.py tests/unit/test_config.py tests/unit/test_init.py tests/unit/test_pre_commit.py tests/integration/test_format_integration.py -q --no-cov` -> exit `0` (`241 passed in 2.23s`, including primary cross-drive `ValueError` guard in `src/gd_tools/file_discovery.py`)
  - `$env:CI='true'; pytest tests/unit/test_file_discovery.py tests/unit/test_config.py tests/unit/test_init.py tests/unit/test_pre_commit.py tests/integration -q --no-cov` -> `334 passed, 1 failed` (`tests/integration/test_coverage_playtest_cli.py::test_coverage_run_reports_after_clean_exit` failed due to Rich 80-col truncation of `res://scripts/playtest_subject.gd` -> `res://sc…` in the Windows PTY, unrelated to Phase 1)
- **Deviations accepted:** `tests/integration/test_format_integration.py` (`test_gdformatrc_generated_matches_config_excludes` updated to match new YAML `gdformatrc` format) and cross-drive `ValueError` fallback in `src/gd_tools/file_discovery.py`.
- **Result:** verified
