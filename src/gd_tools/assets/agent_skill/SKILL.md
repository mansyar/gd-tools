---
name: gd-tools
description: Use the gd-tools CLI for Godot 4.5+ projects — run tests, lint, format, and coverage with `gd-tools --json` machine-readable envelopes, `--compact` failure/coverage summaries, and exit codes 0, 1, and 2 instead of invoking Godot or gdlint/gdformat directly.
---

# gd-tools

`gd-tools` is the development workflow CLI for GDScript projects in Godot
4.5+. Prefer it over invoking Godot, `gdlint`, or `gdformat` directly: it
discovers the Godot binary and project root, runs the bundled native test
runtime, and reports structured failures.

## Root flags

Root options come before the subcommand, e.g. `gd-tools --json test`:

- `--json` — emit one machine-readable envelope on stdout (see below).
- `--project <path>` / `-p <path>` — Godot project root (default: discovery
  from the current directory).
- `--verbose` / `-v`, `--quiet` / `-q` — output verbosity (mutually
  exclusive).
- `--help`, `--version` — plain-text help/version, even with `--json`.

## Commands

- `gd-tools init` — bootstrap a project (addons, config, agent onboarding).
- `gd-tools test` — run the native test suites.
- `gd-tools lint` — lint GDScript (`gdlint`).
- `gd-tools format` — format GDScript (`gdformat`).
- `gd-tools coverage report|merge|show|save-baseline|diff|run` — coverage.
- `gd-tools doctor` — check project/addon health.
- `gd-tools version`, `gd-tools clean`, `gd-tools config`,
  `gd-tools migrate`, `gd-tools install-hooks`, `gd-tools completion` —
  supporting commands; run `gd-tools <command> --help` for options.

## Machine-readable output: `--json`

With the root `--json` flag, stdout carries exactly one JSON envelope and
all human-readable output goes to stderr:

```json
{
  "schema_version": 1,
  "command": "test",
  "ok": false,
  "exit_code": 1,
  "data": {},
  "warnings": [],
  "errors": [{"code": "TestFailureError", "message": "...", "hint": null}]
}
```

Fields: `schema_version` (currently `1`), `command`, `ok`, `exit_code`,
`data` (command-specific payload), `warnings`, and `errors` (structured
`{code, message, hint}` objects, empty on success). Parse `data` for
results — e.g. failing tests in `data.failures` and uncovered ranges in
`data.uncovered` — instead of scraping terminal text. Update checks are
suppressed in JSON mode.

## Compact output: `--compact`

Use `--compact` when you want short, one-line-per-item terminal output:

- `gd-tools test --compact` — one short line per failing test, without the
  verbose failure dump or Godot process output.
- `gd-tools coverage show --compact` — one line per uncovered file instead
  of tables.

## Exit codes

- `0` — success (also `ok: true` in the JSON envelope).
- `1` — the tool ran but your code has a problem: tests failed, lint found
  issues, or coverage is below threshold.
- `2` — configuration, usage, or environment error: missing Godot, bad
  config, invalid arguments (for example a `--skill-dir` escaping the
  project root), or malformed `AGENTS.md` gd-tools markers.

Branch on `exit_code` / the process status, then read `errors` (or
`data.failures` / `data.uncovered`) for detail — never re-run commands just
to scrape their human output.
