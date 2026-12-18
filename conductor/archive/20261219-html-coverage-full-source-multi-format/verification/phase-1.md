# Phase 1 Verification — Full Source Context in HTML Coverage Report

- **Track:** 20261219-html-coverage-full-source-multi-format — Upgrade HTML coverage report with full source context and multi-format output
- **Phase:** 1 — Full Source Context in HTML Coverage Report
- **Date:** 2026-12-19
- **Branch:** `feat/20261219-html-coverage-full-source-multi-format`
- **Base commit:** `872b65099bf704bb88414dd4ba1a5d7b8d44ad97`
- **Head commit (implementation):** `0ad11a22e26cf794bda0f00c199421153df21da1`
  (`9d78c4b4` test-first commit, then `0ad11a22` implementation commit; this
  evidence file is committed on top of the implementation head)
- **Result:** verified

## Summary

`build_line_views()` now returns one view for every source line `1..N` when
`source_lines` is non-empty: tracked/excluded lines keep their exact existing
view dicts (max-across-points hits, branch arms, exclusion flag/annotation,
covered/uncovered/partial/excluded), and every other line is a neutral
`context` view (`hits=None`, `branches=[]`, `excluded=False`, `annotation=""`).
Plan/excluded lines beyond `len(source_lines)` are preserved. With
`source_lines` of `None` or `[]` the legacy plan/excluded-only behavior is
returned unchanged. `compute_file_summary`/`compute_summary` and all coverage
totals are untouched — `context` lines never enter denominators.

`file.html` keeps `id="line-<n>"` on each row and adds a per-line
`id="L<n>"` anchor (`<a id="L<n>" href="#L<n>">`) in the line-number cell,
`.context` neutral styling, per-uncovered-line jump links
(`<a href="#line-<n>">#L<n></a>`) in the uncovered panel alongside the existing
ranges text, `–` for `hits is none` (never `Nonex`), and self-contained inline
view toggles — **Full source** (default), **Tracked only** (hides `.context`),
**Uncovered / partial** (shows only uncovered/partial) — implemented with inline
`<script>` only, zero external assets. `index.html` was left untouched (not
needed). No `|safe` was added; all source text stays Jinja2-escaped.

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed |
| static | `black --check src/ tests/` | 0 | 218 files would be left unchanged |
| unit | `CI=true pytest tests/unit -q` | 0 | 2229 passed, 3 skipped; total coverage 94.10% (gate 80%) |

The phase verification command as written
(`ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit -q`)
was run literally first: ruff and black passed, then PowerShell rejected the
Unix-style `CI=true` env-prefix syntax (`CI=true: term not recognized`) before
pytest started. The unit layer was therefore executed with the PowerShell-native
equivalent `$env:CI='true'; pytest tests/unit -q`, which passed (2229 passed,
3 skipped). No code was affected by the shell syntax translation.

Targeted runs during development:

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| unit (red, before implementation) | `pytest tests/unit/test_html_reporter.py -q` | 1 | 7 failed, 37 passed — new full-source/anchor/toggle/escaping tests failed as expected |
| unit (targeted, after implementation) | `pytest tests/unit/test_html_reporter.py -q --no-cov` | 0 | 44 passed |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-1 | `build_line_views()` renders all source lines `1..len(source_lines)` with `css_class="context"`, `hits=None`, `excluded=False`, `branches=[]` for non-tracked lines; legacy fallback when source absent/empty | `test_build_line_views_includes_all_source_lines`, `test_build_line_views_context_lines_are_neutral`, `test_build_line_views_fallback_without_source_lines` (parametrized `[]`/`None`), `test_build_line_views_preserves_tracked_lines_beyond_source` in `tests/unit/test_html_reporter.py` | verified |
| AC-1 | Tests prove all `1..N` lines present, `context` styling, covered/uncovered/partial/excluded + hit counts preserved exactly, empty-source fallback | `test_build_line_views_preserves_tracked_state_with_full_source` plus the FR-1 tests above; existing view-model tests (arms, labels, max-hits, exclusions) still pass unchanged | verified |
| FR-2 | `file.html` renders `#L<n>` anchors, neutral `context` styling, uncovered/branch jump links, inline Full/Tracked/Uncovered toggles | `test_file_page_has_line_anchors_and_uncovered_jump_links`, `test_file_page_has_self_contained_view_toggles`, `test_file_page_renders_full_source_with_context_lines` | verified |
| AC-2 | Generated `file_<id>.html` contains full source lines, `#L<n>` anchors, view toggles, escaped source, zero external asset URLs | The three FR-2 tests plus `test_file_page_escapes_source_html` (`&lt;`, `&amp;`, no raw `<b>`/`<script>` from source, no `Nonex`, no `http://`/`https://`) | verified |
| NFR-1 | HTML 100% self-contained, Jinja2 autoescape preserved | Inline-CSS/inline-JS only; escaping test above; `|safe` not introduced; full unit suite green | verified |

## Evidence paths

- `conductor/tracks/20261219-html-coverage-full-source-multi-format/verification/phase-1.md` (this file)
- `tests/unit/test_html_reporter.py` — red-first tests in commit `9d78c4b4`, final form in `0ad11a22`
- `src/gd_tools/coverage/html_reporter.py`, `src/gd_tools/coverage/templates/file.html` — implementation in `0ad11a22`

## Deviations

None. All changes stayed within the Phase 1 `Touches` list
(`src/gd_tools/coverage/html_reporter.py`,
`src/gd_tools/coverage/templates/file.html`,
`tests/unit/test_html_reporter.py`); `index.html` was not needed and is
unchanged. `generate_html_report` additionally passes `uncovered_lines=fs.uncovered_lines`
to the file template, as anticipated by the brief.

## Notes

- **Failing-first evidence:** the new tests were committed first (`9d78c4b4`)
  and run before implementation: 7 failed / 37 passed on
  `tests/unit/test_html_reporter.py` (missing context lines, missing `#L<n>`
  anchors, missing toggles, unrendered non-tracked source). One further
  iteration fixed a test-data error in the beyond-source test (branch hit data,
  not production code), after which the targeted file passed 44/44.
- Coverage totals are computed from the plan (`compute_file_summary` /
  `compute_summary`), which were not modified; the full unit suite
  (2229 passed, 3 skipped, 94.10% total coverage) verifies no regression.
- PowerShell env-prefix translation for the verification command is documented
  in the Commands section above; ruff/black exited 0 in the literal chained run.
