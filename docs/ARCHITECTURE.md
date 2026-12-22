# Architecture

**Version:** 1.0.0 (2026-12-19)

This document describes the internal architecture of `gd-tools`. It covers two
subsystems, each documented in its own part:

| Part | Subsystem | Sections |
|------|-----------|----------|
| I | Coverage system --- the hybrid instrumentation architecture that fills the gap left by the absence of native GDScript coverage tooling in the Godot ecosystem | 1-7 |
| II | Native test runtime --- the Godot-native GDScript test runtime that replaced the GUT bridge | 8-13 |

For the full product specification, see [PRD Section
10](./PRD.md#10-coverage-architecture). For the original proof-of-concept
spike, see [SPIKE: Coverage
Instrumentation](./SPIKE_coverage_instrumentation.md). For the native runtime
migration status, see the [Native Runtime Transition
section](./ROADMAP.md#native-runtime-transition-completed-foundation).

---

## Part I --- Coverage System

## 1. Overview

Godot 4 provides no built-in code coverage mechanism, and GDScript test
runners do not track which lines or branches were executed. `gd-tools`
fills this gap with a
hybrid coverage system that combines Python-side static analysis with
GDScript-side runtime instrumentation.

The coverage system is the most technically complex component of
`gd-tools`. It spans two languages (Python and GDScript), three
execution phases, and four report formats. The architecture was
validated by a dedicated spike (see [SPIKE: Coverage
Instrumentation](./SPIKE_coverage_instrumentation.md)) before full
implementation.

### Why Coverage for GDScript Is Unique

GDScript coverage cannot reuse Python's `coverage.py` or JavaScript's
Istanbul. GDScript runs inside the Godot engine, not a standard
interpreter. The instrumentation must happen at the Godot runtime
level --- modifying `Script.source_code` and calling `Script.reload()`
--- because there is no bytecode hook API comparable to Python's
`sys.settrace`.

---

## 2. Architecture C (Hybrid)

The coverage system uses **Architecture C (Hybrid)** --- a three-phase
approach that splits work between Python (static analysis and
reporting) and GDScript (runtime instrumentation).

### Three Phases

| Phase | Language | Component | Responsibility |
|-------|----------|-----------|----------------|
| 1. Plan generation | Python | `coverage/plan_generator.py` | Parse GDScript via Lark AST, identify trackable lines and branches, emit `plan.json` |
| 2. Runtime instrumentation | GDScript | `gd_tools_native_coverage.gd` (native), `coverage.gd` (playtest), shared `coverage_core.gd` | Inject tracker calls into source at runtime, activate the tracker, collect hit data, write `coverage.json` |
| 3. Report generation | Python | `coverage/reporter.py` | Cross-reference plan with hit data, compute metrics, emit reports (HTML, LCOV, Cobertura, text) |

> **Native runtime note:** in the current flow, Phase 2 runs inside each
> suite's Godot process via `gd_tools_native_coverage.gd` (see §11.11),
> which reuses the same plan format and tracker mechanics. The bundled
> `coverage.gd` now serves only playtest mode; the GUT hook scripts that
> once drove Phase 2 were removed - they extended `GutHookScript`, the
> base class the GUT-bridge removal deleted. Both collectors preload the
> single shared `coverage_core.gd` and delegate the instrumentation
> logic to it (see §5.2), so Phase 2 exists in exactly one place.

### Comparison with Alternatives

Two alternative architectures were evaluated during the spike phase.
All three are documented in [SPIKE: Coverage Instrumentation Section
9](./SPIKE_coverage_instrumentation.md#9-fallback-plans).

**Architecture A --- Pure Python:**

Python generates instrumented copies of all `.gd` files in a temporary
directory, redirects GUT to run tests against the copies, then reads
coverage data. No GDScript addon is needed.

- Advantages: Simplest to implement; no dependency on Godot's
  `Script.source_code` API.
- Disadvantages: Most invasive. Class name resolution may break when
  scripts are moved. Test files need redirection to instrumented
  copies. `preload()` const references may not update.

**Architecture B --- Fork:**

Fork an existing Godot coverage project (e.g.,
`jamie-pate/godot-code-coverage`), update it for Godot 4.5, and use its
instrumentation mechanism while keeping the Python reporting layer.

- Advantages: Leverages existing work.
- Disadvantages: Depends on third-party code that may be unmaintained.
  Their instrumentation approach may be less robust than Lark-based
  parsing. Godot 4.5 compatibility is not guaranteed.

**Architecture C --- Hybrid (chosen):**

Python generates the plan; GDScript performs runtime instrumentation
via `Script.source_code` + `reload()`; Python generates reports.

- Advantages: Original source files on disk are never modified ---
  instrumentation happens in memory. Plan generation uses gdtoolkit's
  Lark parser for accurate AST traversal. The GDScript addon is small
  and self-contained.
- Disadvantages: Depends on Godot's `Script.reload()` working correctly
  in headless CLI mode. Source restoration after a crash is not
  handled (the process exits, discarding in-memory modifications).

### Why C Was Chosen

The spike (2026-07-09) validated all six success criteria for
Architecture C:

1. `Script.source_code` modification compiles via `reload()`.
2. Instrumented code executes and fires tracker calls.
3. Correct lines are recorded (hit counts match expected values).
4. Original test behavior is preserved (tests pass on instrumented
   code).
5. Coverage data is serializable as valid JSON.
6. The full flow works in CLI mode (`godot --headless -s ... -gexit`).

Since all criteria passed, no fallback was necessary. Architecture C
was confirmed for production implementation.

---

## 3. Full Flow

> **Historical note:** this section and its diagram describe the legacy
> standalone coverage flow (a GUT-hook-driven path through
> `run_coverage_test()`), which the native test runtime replaced. The
> entry point no longer exists in `src/`; the current flow runs coverage
> through the native test pipeline (see Part II and the
> [Caching Architecture section](#caching-architecture)). The diagram is
> retained for the coverage-system design rationale that Part I documents.

The following diagram shows the end-to-end flow of
`gd-tools test --coverage --min 80` as implemented by the legacy
standalone coverage path:

```
User runs: gd-tools test --coverage --min 80

+---------------------------+
| CLI (cli.py)              |
|  load_config()            |
|  run_coverage_test()      |
+-----------+---------------+
            |
            v
+---------------------------+     +-----------------------+
| orchestrator.py           |     | plan_generator.py     |
|  run_coverage_test()      |---->|  generate_plan_cached()|
|                           |     |  cache check:         |
|  1. Generate/cached plan  |     |   compare file hashes |
|  2. Write plan.json       |<----|   hit: reuse cached   |
|     (skip on cache hit)   |     |   miss: generate_plan()|
|  3. Run tests w/ coverage |     +-----------------------+
|  4. Read coverage.json    |
|  5. Generate reports      |     plan.json written to:
+-----+---------------------+     .gd-tools/coverage/plan.json
      |
      | 3. Run tests
      v
+---------------------------+     +-----------------------+
| test_runner.py            |     | Godot subprocess      |
|  run_tests(coverage=True) |---->|  (headless)           |
|                           |     |                       |
|  Sets env vars:           |     |  _GDTCoverage._ready()|
|   GD_TOOLS_COVERAGE_      |     |   (first autoload)    |
|     PLAN=<plan.json>      |     |   load plan.json      |
|   GD_TOOLS_COVERAGE_      |     |   inject trackers     |
|     OUTPUT=<coverage.json>|     |   reload scripts      |
|                           |     |   (_active = false)   |
|  Builds GUT args with:   |     |   |                   |
|   -gpre_run_script=...   |     |   v                   |
|   -gpost_run_script=...   |     |  pre_run_hook.gd      |
+---------------------------+     |   set_active(true)    |
                                |   |                   |
                                |   v                   |
                                |  GUT runs tests       |
                                |   (instrumented code  |
                                |    fires tracker.hit) |
                                |   |                   |
                                |   v                   |
                                |  post_run_hook.gd     |
                                |   collect hits        |
                                |   write coverage.json  |
                                +-------+---------------+
                                        |
                                        v
                                .gd-tools/coverage/
                                  coverage.json

      |
      | 4. Read coverage data
      v
+---------------------------+     +-----------------------+
| orchestrator.py           |     | reporter.py           |
|  read coverage.json       |---->|  read_coverage_json() |
|  read plan.json           |     |  compute_summary()    |
|  generate_report()        |---->|  generate_report()    |
+---------------------------+     |                       |
                                  |  Dispatch to:        |
                                  |   html_reporter.py   |
                                  |   lcov_reporter.py   |
                                  |   cobertura_reporter |
                                  |   terminal_reporter  |
                                  +-----------+-----------+
                                              |
                                              v
                                  .gd-tools/coverage/
                                    (report files)
```

### Step-by-Step

1. **CLI entry:** `gd-tools test --coverage` calls
   `orchestrator.run_coverage_test()` with config and flags.

2. **Plan generation (with cache):** `plan_generator.generate_plan_cached()`
   checks if a cached `plan.json` exists and all source file hashes match.
   On a cache hit, the cached plan is reused without AST parsing. On a miss
   (file added/deleted/modified, corrupt plan, or `--no-cache` flag),
   `generate_plan()` discovers all `.gd` files in the project root (excluding
   `addons`, `.godot`, `.gd-tools`, `.git`, and test directories), parses
   each file via gdtoolkit's Lark parser, runs `CoverageVisitor` to identify
   trackable points, and assembles a `CoveragePlan`.

3. **Plan persistence:** The plan is serialized to
   `<output_dir>/plan.json` (skipped on cache hit — the file already
   exists and is unchanged).

4. **Test execution with coverage:** `test_runner.run_tests()` is
   called with `coverage=True`. This:
   - Sets two environment variables on the Godot subprocess.
   - Adds `-gpre_run_script` and `-gpost_run_script` GUT arguments
     pointing to the coverage addon hooks.
   - Launches Godot in headless mode with GUT.

5. **Autoload instrumentation (GDScript):** When Godot starts,
   `_GDTCoverage._ready()` runs as the first autoload (position 0),
   before any other autoload initializes. It:
   - Reads `plan.json` (path from `GD_TOOLS_COVERAGE_PLAN`).
   - Validates the plan structure.
   - For each file in the plan: loads the `GDScript` resource,
     injects `_GDTCoverage.hit(file_id, line_id)` calls before each
     trackable line, sets `script.source_code`, and calls
     `script.reload()`.
   - Leaves `_active = false` (tracker activation deferred to
     `pre_run_hook.gd`).

5b. **Tracker activation (GDScript):** GUT calls
   `pre_run_hook.gd.run()`, which calls `_GDTCoverage.set_active(true)`.
   This ensures hits are only recorded during test execution, not during
   autoload initialization.

6. **Test execution (instrumented):** GUT runs the tests. The
   instrumented code fires `_GDTCoverage.hit()` calls, which the
   tracker autoload records as hit counts in a nested dictionary
   keyed by `file_id` then `line_id`.

7. **Post-run collection (GDScript):** GUT calls
   `post_run_hook.gd.run()`. The hook:
   - Retrieves hits from the `_GDTCoverage` tracker.
   - Builds a JSON object with `version`, `generated_at`, and `files`.
   - Writes the result to `coverage.json` (path from
     `GD_TOOLS_COVERAGE_OUTPUT`).

8. **Report generation (Python):** `reporter.generate_report()` reads
   `coverage.json`, cross-references it with `plan.json` by
   `file_id`, computes line and branch coverage metrics, and
   dispatches to the format-specific reporter. If a `min_threshold`
   is set and not met, `CoverageThresholdError` is raised after the
   report file is written (the exception carries the `ReportResult`
   so the caller can display the coverage summary table without
   recomputation). `run_coverage_test()` prints the coverage summary
   table (Rich) to stdout on success, and before re-raising the
   threshold error.

---

## 4. Data Formats

### 4.1 Instrumentation Plan (`plan.json`)

The plan is generated by Python and consumed by the GDScript
pre-run hook. It identifies every trackable point in the project's
GDScript files.

```json
{
  "version": 1,
  "generated_by": "gd-tools",
  "files": [
    {
      "file_id": 0,
      "path": "res://scripts/calculator.gd",
      "source_hash": "sha256:abc123...",
      "lines": [
        {"line": 8, "id": 0, "type": "statement"},
        {"line": 9, "id": 1, "type": "branch", "branch_type": "if_true"},
        {"line": 11, "id": 2, "type": "branch", "branch_type": "if_false"}
      ]
    }
  ]
}
```

| Field | Type | Description |
|-------|------|-------------|
| `version` | int | Schema version (currently 10; `PLAN_VERSION = 10`) |
| `generated_by` | string | Tool name (`"gd-tools"`) |
| `files` | array | One entry per discovered `.gd` file |
| `files[].file_id` | int | Sequential 0-indexed identifier |
| `files[].path` | string | Godot resource path (`res://` prefix) |
| `files[].source_hash` | string | SHA-256 hash prefixed with `sha256:` |
| `files[].lines` | array | Trackable points in this file |
| `files[].lines[].line` | int | 1-indexed line number in source |
| `files[].lines[].id` | int | Unique identifier within the file (0-indexed) |
| `files[].lines[].type` | string | `"statement"`, `"branch"`, or `"site"` |
| `files[].lines[].branch_type` | string\|null | Branch/site type if `type` is `"branch"` or `"site"`; `null` otherwise |

### Tracked Statement Types

The `CoverageVisitor` (Lark `Visitor`) identifies these statement
nodes in the GDScript AST:

| AST Node | GDScript Construct |
|----------|--------------------|
| `expr_stmt` | Expression statements |
| `return_stmt` | Return statements |
| `func_var_assigned` | Typed variable assignments |
| `func_var_typed_assgnd` | Typed variable assignments (explicit type) |
| `func_var_inf` | Inferred-type assignments (`:=`) |
| `break_stmt` | Break statements |
| `continue_stmt` | Continue statements |

### Tracked Branch Types

| AST Node | `branch_type` | GDScript Construct |
|----------|---------------|--------------------|
| `if_branch` | `if_true` | `if` block body |
| `elif_branch` | `elif_true` | `elif` block body |
| `else_branch` | `if_false` | `else` block body |
| `while_stmt` | `loop_body` | `while` loop body |
| `for_stmt` | `loop_body` | `for` loop body |
| `for_stmt_typed` | `loop_body` | Typed `for` loop body |
| `match_branch` | `match_case` | `match` case body |
| `test_expr` | `ternary_true`, `ternary_false` | Ternary expression (`a if cond else b`) — both value-branches |
| `and_test`, `asless_and_test` | `and_site` (`type="site"`), `and_right`, `and_short` (`type="branch"`) | Boolean `and` chain — whole-expression site, each right operand, and the derived short-circuit arm |
| `or_test`, `asless_or_test` | `or_site` (`type="site"`), `or_right`, `or_short` (`type="branch"`) | Boolean `or` chain — same shape as `and` |
| `standalone_call` (`assert`) | `assert_true`, `assert_false` | `assert(cond)` — condition held / would have aborted |

#### Line placement: a tracker must land on a statement

A recorded line is not merely where a construct was found — it is where a
coverage tracker call can be **inserted**.
`gd_tools_native_coverage.gd` inserts
`GdToolsNativeCoverage.hit(file_id, point_id)` *before* the recorded line,
so that line must be one where a GDScript statement may begin. Five tracked
branch types — `match_case`, `if_false`, `elif_true`, `if_true`, `loop_body`
— are the exception: their recorded line is a header (keyword or case label)
rather than a body, so their tracker is injected *after* the header line,
into the body. Injecting `if_true`/`loop_body` before the header would mark
an untaken `if` body or a zero-iteration loop as covered.

Every tracked node either begins with a keyword (`if`, `elif`, `else`,
`while`, `for`, `match`, `return`, `var`, `break`, `continue`) or is a `match`
case label whose tracker is injected after it. A keyword can only appear at
the start of a statement, and a case label likewise sits on the body's first
line. `test_expr` is the exception: it begins with an arbitrary operand, so
its `meta.line` is the line of the ternary's **first operand**. Whenever the
ternary is nested inside a multi-line parenthesised expression, that is a
continuation line:

```gdscript
var x = (          # statement line (line 2)
    1              # ← test_expr.meta.line lands here (line 3)
    if a > 0
    else 2
)
```

Inserting a tracker before line 3 produced
`Expected closing ")" after grouping expression`, the instrumented script
failed `reload()`, and `_instrument_file` recorded the file as an
**omission** — so it silently left the report and `--min` escalated to
exit 2. A ternary in a `const` or `@export` initialiser failed the same
way with `Unexpected identifier in class body`.

`CoverageVisitor` therefore resolves each ternary, boolean-operator chain
and `assert` call to the nearest
enclosing **anchor node** — one whose line is a legal insertion point — and
records the branch points at that line. The anchor set
(`ANCHOR_NODES`) is the tracked statement nodes plus the control-flow
statement headers (`if_stmt`, `while_stmt`, `for_stmt`, `for_stmt_typed`,
`match_stmt`), so a ternary or `and`/`or` chain in a header is recorded on
the header's own line.
Lark's default `Visitor` traverses flat and bottom-up with no ancestry
exposed, so the mapping is built by one recursive pre-pass over the tree
(`_map_expression_anchors`) that walks downward carrying the most recent anchor
line as context. Three consequences follow:

* A ternary in a position with **no** enclosing anchor node — a class-level
  `const`/`var`/`static var` initialiser, an `@export` initialiser, or a
  default parameter value — has nowhere legal to go and is **not tracked**.
  Those positions are not statement lines, so injecting there would break the
  class body or the signature.
* Because the anchor set is what decides this, widening it is a behaviour
  change: a ternary in a control-flow header is anchored to that header, and
  a class-level initialiser remains dropped because no anchor node encloses
  it. Class-body lines are **not** valid insertion points even when a
  statement is recorded on them: a lambda body assigned to a class-level
  `var` used to record its body statement on the declaration line, and the
  injected tracker broke the parse. The generator now guards this directly -
  `_collect_illegal_lines` pre-pass collects class-member declaration lines
  and function-signature spans, and any point recorded on such a line is
  dropped before it can reach the collector (`PLAN_VERSION` bumped to 4).
  The guard was later widened (v5) to also drop points recorded on
  *continuation* lines - lines that start inside an open bracket or right
  after a backslash - because a lambda body can squash onto such a line
  (for example a statement in a signal-handler dict of lambdas); the AST
  span alone cannot distinguish that from a legal block-lambda body line,
  so the decision needs a small string/comment-aware depth lexer over the
  source. A lambda body on its **own** line (a multi-line class-level
  lambda, or a top-level block lambda) is still tracked normally, since
  that line is a legal statement position.
* `ternary_true` and `ternary_false` each carry an `operand_span` - the
  exact source range of the arm's operand expression. Instead of inserting
  a tracker before the anchor line (where both arms would fire in
  lockstep), the collector replaces each operand with
  `hit_ret(file_id, point_id, operand)`: a value-preserving tracker call
  that records the hit and returns the operand unchanged. Each arm is
  measured exactly when it evaluates; the human report still displays
  ternary branches combined under the anchor line, and `--min-branch`
  gates branch coverage independently of `--min`. Ternaries in class-level
  initialisers and default parameter values remain untracked (no anchor).
* `and`/`or` chains and `assert` calls gain branch points the same way
  (Expression-Level Branch Coverage, `PLAN_VERSION` 7). Each operator
  chain records one whole-expression `*_site` point plus one `*_right`
  point per right operand — both wrapped with `hit_ret` at the operand's
  exact source span, so short-circuit evaluation is measured directly —
  and one derived `*_short` point per right operand, computed at write
  time as `max(0, site_hits - right_hits)` (the operator evaluated but
  skipped its right operand). Each `assert(cond)` records
  `assert_true`/`assert_false` sharing the condition's span; a firing
  `assert` aborts the game, so a passing suite can only ever measure
  `assert_true`. All expression arms sit in the `--min-branch`
  denominator, are suppressed by the same line-level
  `# gd-tools: no cover` annotation as their anchor statement, and are
  anchored like ternaries: no enclosing statement means untracked.
  Collectors reject plans carrying branch types they do not implement,
  so an old addon paired with a v7 plan fails loudly instead of
  silently mis-measuring the unknown arms.
* The branch gate (`--min-branch`, on `gd-tools test --coverage`,
  `gd-tools coverage run`, and `gd-tools coverage show`) is exempt when
  the project plan records **zero** branch points: there is nothing to
  measure a rate against, so the gate prints a "no branch points" note
  and passes instead of failing on the 0/0 case.

Because the meaning of a recorded line changed, `PLAN_VERSION` was bumped
2 → 3 so stale cached plans are regenerated rather than reused. It was
bumped again 4 → 5 to drop points on illegal insertion/continuation
lines, and 5 → 6 when the arms gained `operand_span`s: a plan without
span data falls back to the old anchor-line insertion. It reached
`PLAN_VERSION = 10` when the whole-expression `*_site` points became
`type="site"` (no longer counted as branches in any denominator).
`tests/integration/test_coverage_instrumentation_parses.py` compiles the
instrumented output against a real Godot to hold this invariant.

### 4.2 Coverage Data (`coverage.json`)

The coverage data is produced by the GDScript post-run hook and
consumed by the Python reporter. It contains hit counts keyed by
`file_id` and `line_id`.

```json
{
  "version": 1,
  "generated_at": "2026-07-12T10:30:00Z",
  "files": [
    {
      "file_id": 0,
      "hits": {
        "0": 2,
        "1": 1,
        "2": 1
      }
    }
  ],
  "omitted": [
    {
      "file_id": 7,
      "path": "res://scripts/broken.gd",
      "reason": "The file exists but does not load as GDScript.",
      "fix": "Fix the script, or exclude it from the plan."
    }
  ]
}
```

| Field | Type | Description |
|-------|------|-------------|
| `version` | int | Schema version (currently 1) |
| `generated_at` | string\|null | ISO 8601 timestamp from the runtime tracker |
| `files` | array | One entry per file with hits recorded |
| `files[].file_id` | int | Identifier matching the plan's `file_id` |
| `files[].hits` | object | Map of `line_id` (string) to hit count (int) |
| `omitted` | array\|absent | Optional. Targets the collector could not instrument, each `{file_id, path, reason, fix}` |

Note: The coverage data does not include file paths for hit entries ---
path resolution happens at report-generation time via the plan. Every
target the collector **successfully instrumented** appears in `files`
with an empty `hits` object if it never executed, so the instrumented
set is derivable as the complement of `plan.files - files[].file_id`.
A plan target absent from both `files` and `omitted` was not
instrumented either; the report derives which targets were omitted
from that diff and takes the *reason* from `omitted` (falling back to
a generic message if the two disagree). `omitted` is additive and
optional: readers that predate it ignore it, and readers that expect
it treat it as empty when absent --- the schema version stays `1`.

---

## 5. Component Details

> The GDScript components in this part originate from the legacy
> GUT-hook era. `coverage.gd` (playtest mode) and the shared
> `coverage_core.gd` still ship; the
> `pre_run_hook.gd`/`post_run_hook.gd` hooks were removed - they
> extended `GutHookScript`, deleted by the GUT-bridge removal. The
> native test runtime activates coverage through
> `gd_tools_native_coverage.gd` (Section 11.11), which preloads the
> same `coverage_core.gd` and reuses the same instrumentation plan and
> tracker mechanics without GUT hooks.

### 5.1 plan_generator.py

**Location:** `src/gd_tools/coverage/plan_generator.py`

**Responsibility:** Parses GDScript source files using gdtoolkit's
Lark parser, walks the resulting AST to identify trackable statements
and branch points, and emits an instrumentation plan.

**Key types:**

- `LinePlan` --- a single trackable point (line, id, type,
  branch_type).
- `FilePlan` --- per-file plan (file_id, path, source_hash, lines).
- `CoveragePlan` --- top-level container (version, generated_by,
  files).

**Key functions:**

- `generate_plan(project_root, exclude_dirs, test_dirs)`
  --- discovers `.gd` files, filters test directories, parses each
  file, runs `CoverageVisitor`, assembles a `CoveragePlan`.
- `generate_plan_cached(project_root, exclude_dirs, test_dirs,
  cache_path, use_cache)` --- wraps `generate_plan()` with hash-based
  cache check. Returns `tuple[CoveragePlan, CacheStatus]`. Cache hit:
  all file paths and source hashes match the cached plan. Cache miss:
  any file added/deleted/modified, corrupt plan, or `use_cache=False`.
- `CacheStatus` --- dataclass with `hit: bool` and `reason: str`,
  indicating whether the cached plan was reused.
- `write_plan_json(plan, output_path)` --- serializes a plan to JSON.
- `read_plan_json(path)` --- deserializes a plan from JSON with
  schema validation.
- `parse_gdscript(source)` --- wraps `gdtoolkit.parser.parser.parse()`
  with `gather_metadata=True` for line-number information.

**CoverageVisitor:** A Lark `Visitor` subclass. Each method
corresponds to a GDScript AST node name. When the visitor encounters
a node, it extracts the line number from `tree.meta.line`, assigns a
sequential `id`, and appends a `LinePlan` to `self.points`.

### 5.2 coverage.gd

**Location:** `src/gd_tools/addons/gd-tools-coverage/coverage.gd`,
with the shared instrumentation core in
`src/gd_tools/addons/gd-tools-coverage/coverage_core.gd` (same
directory, deployed alongside it).

**Responsibility:** Autoload singleton registered as `_GDTCoverage`
in `project.godot` (first autoload, position 0). Instruments GDScript
files with coverage tracking calls in `_ready()`, then records line
hit counts during playtest sessions (and, in the legacy flow, test
execution). Hit storage and the active flag are class-level
**static** state behind a `class_name GdToolsCoverage` static
callable, so tracker calls injected into `static func` bodies --
where the autoload singleton is unreachable -- still record hits
into exactly the storage the `_GDTCoverage` instance reads.

**Shared core (`coverage_core.gd`):** a stateless `RefCounted`
module that both this autoload and the native collector
(`gd_tools_native_coverage.gd`, §11.11) preload as `CORE` and
delegate to, so the instrumentation logic exists in exactly one
place: branch validation (`KNOWN_BRANCH_TYPES` -- a plan carrying an
unknown `branch_type` is rejected loudly instead of being silently
mis-measured), operand wrapping, header scanning
(`_find_header_end`, skipping blank lines after a header colon via
`_detect_body_indent` so a blank line cannot dedent the tracker out of
the block), linear tracker injection (`_inject_trackers`, which builds
instrumented source in one pass using precomputed line offsets and carries
same-line `@warning_ignore` prefixes from the plan's `warning_ignores`
entries), short-circuit short-arm derivation, flat hit-table helpers
(`record_hit`, `seed_file`, `_derive_short_hits`, `build_coverage_json`),
and atomic JSON writes (`write_json_atomic`: a `.tmp` sibling renamed over
the target, so a killed playtest cannot leave a truncated payload). The core is
stateless -- collectors own their hit storage, active flag, omitted
list, and derived pairs and pass them in; the only per-collector
difference is the tracker symbol injected into instrumented source
(`GdToolsCoverage` for playtest, `GdToolsNativeCoverage` for the
native runner), passed to the wrapping/injection helpers. This
autoload keeps only lifecycle: playtest-vs-hook activation, the
periodic/exit flush, and omission logging.

**Instrumentation:** In `_ready()`, the autoload checks the
`GD_TOOLS_COVERAGE_PLAN` environment variable. If set, it loads and
validates the plan JSON, then instruments each file by modifying
`script.source_code` and calling `script.reload()`. Because
`_GDTCoverage` is the first autoload, instrumentation happens before
any other autoload's `_ready()` creates instances --- eliminating
`ERR_ALREADY_IN_USE` errors.

**Activation:** After instrumentation, `_active` remains `false`.
The tracker is activated later by `set_active(true)`, ensuring hits
are only recorded during test execution. In the legacy GUT flow the
`pre_run_hook.gd` script made that call; today only playtest mode
activates the tracker, directly after instrumentation. When inactive,
the `hit()` method returns immediately ---
a single boolean check for minimal overhead.

**Data structure:** Hits are stored in flat `Array[PackedInt64Array]`
tables indexed by `file_id` and `line_id` (static class state), initialized
per file through the core's `seed_file` and incremented by `record_hit`.
The static `hit(file_id, line_id)` entrypoint increments the count for the
given pair; `hit_ret`/`hit_bool` wrap ternary/boolean/assert operands and
pass the value through unchanged.

**Key methods:**

- `hit(file_id, line_id)` / `hit_ret(file_id, line_id, value)` /
  `hit_bool(file_id, true_id, false_id, value)` (all static) ---
  record a hit (no-op when inactive); the `_ret`/`_bool` forms pass
  the tracked value through so wrapped operands evaluate once.
- `get_hits()` --- returns the full hits dictionary.
- `reset()` --- clears all recorded hits.
- `set_active(active)` --- programmatically activates/deactivates
  the tracker (used by playtest mode).
- `is_active()` --- returns the current activation state.
- `_instrument_files(plan)` --- instruments all files in the plan
  (moved from `pre_run_hook.gd` in Track 24.5).
- `_instrument_file(file_entry)` --- instruments a single file via
  `load()` -> modify `source_code` -> `reload()`.
- `_inject_trackers(source, file_id, lines, warning_ignores)` ---
  delegates to the core with the `GdToolsCoverage` tracker symbol, which
  builds instrumented source linearly from precomputed line offsets
  (shared with the Python precomputation cache) rather than splicing
  bottom-to-top. `_instrument_file` passes the plan file entry's
  `warning_ignores` through, so same-line `@warning_ignore(...)` prefixes
  keep `:=`-inferred wrapped expressions compiling.
- `_build_coverage_json(hits, omitted)` / `_write_json(path, data)`
  --- delegate payload assembly and the atomic `.tmp`-rename write
  to the core (`build_coverage_json` / `write_json_atomic`).
- `_record_omission(file_id, path, what, cause, fix)` --- records a
  target the collector could not instrument and emits it as a
  `push_warning` with `Cause:`/`Fix:` lines. Per-target failures are
  warnings, never errors: the run continues past them so the remaining
  targets still report (a stale plan and a broken script get distinct
  messages, discriminated by `FileAccess.file_exists`). Plan-level
  problems (missing or malformed plan, wrong version) remain fatal
  `_log_error` paths.
- `get_omitted()` --- returns the recorded omissions as structured
  `{file_id, path, reason, fix}` entries for post-run reporting.

### 5.3 / 5.4 pre_run_hook.gd / post_run_hook.gd (removed)

> These GUT hook scripts were removed from the bundled addon. They
> extended `GutHookScript`, the base class the GUT-bridge removal
> deleted, so no shipped copy could load. Their responsibilities
> moved into the native runtime long before removal: the native
> collector (`gd_tools_native_coverage.gd`, Section 11.11)
> instruments and activates the tracker per suite and writes
> `coverage.json` directly. `gd-tools init` moves stale copies of
> these files from upgraded projects into
> `addons/gd-tools-coverage/.backups/` and reports the cleanup.

### 5.5 reporter.py

**Location:** `src/gd_tools/coverage/reporter.py`

**Responsibility:** Reads the instrumentation plan and coverage data,
cross-references them by `file_id`, computes line and branch coverage
metrics, and dispatches to format-specific reporters.

**Key types:**

- `FileCoverage` --- per-file coverage data (file_id, hits).
- `CoverageData` --- top-level data (version, generated_at, files).
- `CoverageSummary` --- aggregated metrics (line_rate, branch_rate,
  covered/total counts).
- `FileSummary` --- per-file metrics with uncovered line and branch lists.
- `ReportResult` --- output of report generation (output_path,
  format, summary, file_summaries, threshold_met).

**Key functions:**

- `read_coverage_json(path)` --- deserializes coverage data with
  schema validation.
- `merge_coverage_data(files)` --- sums hit counts across multiple
  coverage files (for parallel CI shards).
- `write_coverage_json(data, path)` --- serializes coverage data.
- `compute_file_summary(file_plan, file_data)` --- per-file metrics.
- `compute_summary(plan, data)` --- overall metrics across all files.
- `render_uncovered_panels(file_summaries, plan)` --- renders Rich
  panels showing uncovered lines (as ranges) and branches (with type
  annotations) per file.
- `generate_report(plan, data, output_dir, format, min_threshold)`
  --- dispatches to the format-specific reporter and enforces the
  threshold.

**Supported formats:**

| Format | Output File | Reporter Module |
|--------|-------------|-----------------|
| `html` | `index.html` (in output dir) | `html_reporter.py` |
| `lcov` | `coverage.info` | `lcov_reporter.py` |
| `cobertura` | `cobertura.xml` | `cobertura_reporter.py` |
| `text` | `coverage_report.txt` (plain text, no ANSI) | `terminal_reporter.py` |
| `json` | `coverage_report.json` | `reporter.py` (never overwrites raw `coverage.json`) |
| `github-actions` | `coverage.github-actions.txt` | `reporter.py` |

Line totals count each distinct source line once (max hits across
statement/branch/site points on it); branch totals count every
`type="branch"` point. LCOV emits one `BRDA` per branch arm and Cobertura
emits per-arm `condition-coverage` with `res://`-free class filenames, so
`BRF`/`BRH`/`LF`/`LH` and Cobertura counts match `compute_file_summary()`.

**Threshold enforcement:** If `min_threshold` is set (0.0--1.0) and
`line_rate < min_threshold`, the report file is still written, then
`CoverageThresholdError` is raised (carrying the `ReportResult` so
the caller can display the coverage summary table before the error
propagates).

### 5.6 diff_reporter.py

**Location:** `src/gd_tools/coverage/diff_reporter.py`

**Responsibility:** Baseline snapshots and codecov-style coverage
diffs (see `docs/USER_GUIDE.md` §3.7.4--3.7.5). A baseline is a
single self-contained JSON document nesting the `plan.json` and
`coverage.json` payloads verbatim plus advisory `baseline_meta`
(UTC `saved_at`, best-effort git branch/commit), so a baseline stays
valid across branches even when the plan changes. `compute_diff`
matches files by path (never `file_id`), reuses
`compute_file_summary`/`compute_summary` from `reporter.py`, and
classifies each file as `improved`, `regressed`, `unchanged`, `new`,
or `removed` using rate-based semantics (a count increase can still
be a rate regression). Pure Python --- no Godot process involved.

---

## 6. Design Decisions

### 6.1 Bottom-to-Top Injection

Tracker calls are inserted **before** the target line, which shifts
all subsequent lines down by one. To avoid line-number corruption,
line entries are sorted in descending order before insertion. This
ensures that inserting a tracker at line N does not affect the line
numbers of entries at lines > N, since those have already been
processed.

### 6.2 Environment Variable Activation

Two environment variables control the coverage system:

| Variable | Purpose |
|----------|---------|
| `GD_TOOLS_COVERAGE_PLAN` | Path to `plan.json` for `coverage.gd._ready()` instrumentation |
| `GD_TOOLS_COVERAGE_OUTPUT` | Path for `coverage.json` output |

`coverage run` (playtest sessions) sets both before launching Godot. The
native test pipeline does not use environment variables: the Python side
writes the plan to the coverage output directory, and the bundled
`gd_tools_native_coverage.gd` collector is activated explicitly by
`gd_tools_test_runner.gd` via `activate(plan_path, output_path)`. (The
removed legacy standalone path set the same variables via
`test_runner.run_tests()`; that module was deleted with the GUT bridge.)
The same Godot project can run with or
without coverage ---
no project configuration change is needed. When the plan env var is
absent, `_GDTCoverage._ready()` skips instrumentation and the tracker
remains inactive, so deploying the addon does not affect normal test
runs.

### 6.3 Source Restoration Approach

Source files on disk are **never modified**. Instrumentation happens
entirely in memory:

1. `script.source_code` is set to the instrumented version.
2. `script.reload()` recompiles the script in memory.
3. The original file on disk remains unchanged.

No backup or restore mechanism is needed because the instrumented
source exists only in the Godot process's memory. When the process
exits (after the test run finishes), the instrumented source is discarded.

The spike (see [SPIKE Section 13, Known Limitation
1](./SPIKE_coverage_instrumentation.md#13-spike-results-2026-07-09))
confirmed that source restoration after a crash is not needed for
the spike scope. In production, if `reload()` fails for a file, the
pre-run hook logs an error and skips that file --- the original
source remains in memory from the initial `load()`.

### 6.4 Error Precedence: TestFailureError Before CoverageThresholdError

When tests fail **and** coverage is below threshold, the native test
command reports test failure first: its exit mapping orders
infrastructure errors above test failures above coverage-threshold
violations. This ensures that CI pipelines report test failures as
the primary issue --- a coverage threshold violation is secondary when
tests are already failing. The coverage report is still generated
(written to disk) before either condition is reported, so the report
is available for inspection regardless of the outcome.

In all cases (success, threshold failure, or test failure), the
coverage summary table (Rich, Lines/Branches: Found/Hit/Rate) is
printed to stdout before any error propagates. The table is rendered
by `_print_coverage_table()`, a shared helper extracted from
`show_coverage_summary()`.

### 6.5 Hook Base Class: GutHookScript (legacy)

The pre-run and post-run hooks `extends GutHookScript` (not
`RefCounted`) and use the `run()` method (not `_init()`). This was
discovered during the spike --- GUT 9.x requires hook scripts to
inherit from `GutHookScript` and calls `run()` to execute them. See
[Spike Results, Key Deviation
1](./SPIKE_coverage_instrumentation.md#13-spike-results-2026-07-09).

This decision belongs to the legacy GUT-hook era; the native runtime's
coverage collector (§11.11) does not use GUT hooks.

### 6.6 Tracker Activation: Deferred to Pre-Run Hook (Track 24.5)

Instrumentation happens in `_GDTCoverage._ready()` (triggered by the
`GD_TOOLS_COVERAGE_PLAN` env var), but hit recording is activated
separately by `pre_run_hook.gd.run()` calling `set_active(true)`. This
separation ensures that hits are only recorded during test execution,
not during autoload initialization. When no plan env var is set,
instrumentation is skipped and the tracker stays inactive. The
`pre_run_hook.gd` script described here was later removed with the
GUT hook mechanism; playtest mode activates the tracker directly.

---

## 7. Cross-References

| Topic | Document | Section |
|-------|----------|---------|
| Full coverage specification | [PRD](./PRD.md) | Section 10 |
| Original spike proof-of-concept | [SPIKE](./SPIKE_coverage_instrumentation.md) | Full document |
| CLI command reference | [User Guide](./USER_GUIDE.md) | Command Reference |
| Coverage configuration keys | [User Guide](./USER_GUIDE.md) | Configuration |
| Contributing to the coverage system | [Contributing Guide](./CONTRIBUTING.md) | Project Structure |

---

## Part II --- Native Test Runtime

## 8. Overview

`gd-tools test` runs a GDScript test runtime that lives inside the Godot project
itself. A suite is an ordinary GDScript class extending `GdToolsTest`, which
extends `Node`. The test methods run in the real engine, against the real scene
tree, in the same project the code under test ships in.

The alternative --- driving an external framework over a subprocess boundary ---
cannot express assertions that need a live scene tree. A test that waits for a
signal from an animated `CharacterBody2D`, or that instantiates a scene and
inspects a child's exported state, has nothing to assert against unless the test
code is in the engine with the code under test.

The runtime is a **hybrid** design. Neither half is sufficient alone:

| Concern | Owner | Why |
|---------|-------|-----|
| Configuration, discovery, filtering, process orchestration, reporting, exit codes | Python | Pure logic, far easier to test and evolve off-engine |
| Test loading, lifecycle, assertions, async waits, scene-tree interaction, coverage activation | Godot | Requires a live engine and a live scene tree |

Python never parses GDScript to decide semantics. It reads *text* to find
candidate files (see [11.4](#114-discoverypy)), then delegates every semantic
question to Godot through a preflight process (see
[11.7](#117-gd_tools_test_preflightgd)).

### 8.1 Full Flow

```
gd-tools test
     |
     v
 +------------------+  discovery.py   find suites extending GdToolsTest
 |  Python          |  protocol.py    validate the version-4 contracts
 |                  |  command.py     import project, then preflight
 +------------------+
     |  writes suite-manifest.json
     v
 +------------------+  gd_tools_test_preflight.gd
 |  Godot           |  reads each suite's INTEGRATION constant
 |  (one preflight) |  through engine metadata, never text
 +------------------+
     |  preflight/result.json  (enriched, validated integration)
     v
 +------------------+  orchestrator.py deterministic batch plan
 |  Python          |  -> bounded worker pool (batches of <=12 suites)
 |                  |  isolated retry on batch failure; merge shards
 +------------------+
     |  GD_TOOLS_NATIVE_MANIFEST / _RESULT / _EVENTS / _LOG
     v
 +-----------------------------------------+
 |  Godot: gd_tools_test_runner.gd         |
 |    load suite -> before_all             |
 |    per test: context -> before_each     |
 |               -> test -> after_each     |
 |               -> failure evidence       |
 |    -> after_all -> write result         |
 +-----------------------------------------+
     |
     |  result.json + events.ndjson + coverage.json
     v
 +------------------+  reporter.py / terminal_reporter.py
 |  Python          |  JUnit XML, HTML/LCOV/Cobertura
 +------------------+  exit 0 pass, 1 failure, 2 environment
```

### 8.2 Isolation Model

Compatible headless unit suites are **batched by default** into deterministic
discovery-order batches of up to 12 suites per headless Godot worker process
(`DEFAULT_BATCH_SIZE = 12`). With `--parallel` omitted, the worker count is
`min(cpu_count, ceil(suites / 12))` (floor 1); `--parallel N` (or
`[test].parallel`, 1–32; bare `--parallel` means 4) caps concurrent Godot
workers at `min(cpu_count, N, suites)`. `--parallel 1` still lets a single
worker batch compatible suites.

Batching trades per-suite process isolation for engine startup cost, so
strict isolation remains an explicit escape hatch rather than the default:

- `--isolate=suite` runs every suite in its own Godot process.
- A suite declaring `const ISOLATED = true` (or any non-`false` `ISOLATED`
  value) is always isolated; only suites with no declaration or an explicit
  `ISOLATED = false` are batch-eligible.
- Integration suites (`INTEGRATION` metadata) are always isolated, preserving
  fresh `ProjectSettings`, scene/window, and process state for each one.
- A failure, timeout, or crash affecting a batch retries each affected suite
  once in its own isolated process, so a crashed or hanging suite produces a
  distinguishable outcome without corrupting already-passed results.

Within a worker, a batch gets fresh `ProjectSettings` load and engine state,
and suite-scoped state is retained for each suite and reset for every test.
Dispatch follows discovery order, results are aggregated in discovery order
regardless of completion order, and a failed, timed-out, or crashed suite
never cancels its in-flight neighbors. Coverage shards are merged through the
order-independent merge ([11.2](#112-orchestratorpy)), so batched runs produce
JUnit XML and merged coverage structurally identical to isolated sequential
runs. `--exitfirst` stops submitting new batches after the first failing
aggregated result and drains in-flight batches; suites never started are
recorded as synthetic `not_run` entries. Interrupting a run cancels queued
work, kills every in-flight Godot process tree (including children), and
publishes an `incomplete` artifact index before the CLI exits 130. The warm
import and preflight caches keep workers from re-running project import for
each batch; `--no-cache` bypasses them, and `--isolate=suite` restores
strict per-suite isolation whenever a project needs it.

### 8.3 Parameterization and Suite-Level Skip

A test method may take parameters. The suite declares the value sets once, in
`before_all`, with `parameterize(names, values)`, where `names` is a list of
parameter names and `values` is a list of value-set rows. The runner expands
every method whose arity matches into one **case per value set**, and each
case is a first-class test: it gets its own `before_each`/`after_each`, its
own timeout budget, its own result entry, its own retry accounting, and its
own artifacts.

Case names are pytest-style suffixes on the method name: a single value
renders as its string form (`test_foo[3]`, `test_foo[admin]`), multiple
values are hyphen-joined (`test_foo[3-admin]`), and values without a stable
string form (objects, dictionaries, nested arrays) fall back to the case
index (`test_foo[2]`). Naming is deterministic, and JSON round-tripping
normalizes whole floats back to integers so names do not depend on how the
manifest was parsed.

Two declaration forms are supported:

- `parameterize(names, values)` in `before_all` --- the method receives the
  values as ordinary parameters.
- `use_parameters(values)` inside the test body --- the GUT legacy
  convention. It may be an array (one value per case) or a dictionary
  (each entry becomes one case, keyed by its name for reporting). The
  preflight statically resolves both forms and rejects malformed
  declarations (arity mismatches, duplicate or empty names, non-literal
  values, multiple declarations) with exit `2` before anything runs.
  Declaration expressions are evaluated once at preflight, so they must not
  depend on runtime state; a global call that happens to evaluate (such as
  `randi()`) would bake in the preflight-time value for every run.

Selection: `--test test_foo` matches every expanded case; `--test
"test_foo[admin]"` runs the single matching case; tags apply at the method
level and select all of its cases.

`skip_test()` called in `before_all` skips the **whole suite**: every test,
and every expanded case of every parameterized method, is reported
`skipped` with the recorded reason. No test body or per-test hook runs, and
a suite-level skip is terminal --- it never consumes a retry. Per-test
`skip_test()` inside a test method is unchanged.

## 9. Data Formats

All cross-process data is versioned. `NATIVE_PROTOCOL_VERSION` is `4` in
`protocol.py`, mirrored by `PROTOCOL_VERSION := 4` in both GDScript entrypoints.
Version 3 adds `suite` and `worker_slot` identity to progress events; version 4
adds an optional `first_failure_message` to result payloads for single-pass
failure diagnostics. A mismatch is a protocol error, which surfaces as exit
`2` --- never as a silently mis-parsed result.

Every model is a Pydantic `BaseModel` with `extra='forbid'`, so an unknown key
is a hard error rather than a silently dropped field.

### 9.1 Suite Manifest (`preflight/suite-manifest.json`)

Written by Python, read by Godot. One file per suite.

| Field | Type | Meaning |
|-------|------|---------|
| `protocol_version` | `4` | Wire contract version |
| `project_root` | path | Absolute project root, for `res://` resolution |
| `runtime` | `native` | Runtime selector, echoed for clarity |
| `suite.name` | string | Class name, used for reporting and selection |
| `suite.path` | `res://` string | Suite script path |
| `suite.tests[]` | objects | `name`, `timeout_seconds`, `retries`, optional `parameters` (`names`, `values`) |
| `suite.tags[]` | strings | Class-level tags, from `const TAGS` |
| `suite.integration` | object\|null | `scene`, `resources`, `mode` |

### 9.2 Integration Metadata

The result of merging suite defaults with per-test overrides. `null` for a
field means *remove an inherited entry*; an omitted field means *inherit*.

| Field | Type | Meaning |
|-------|------|---------|
| `integration.scene` | `res://` path\|null | At most one primary scene |
| `integration.resources` | map | Logical name to `res://` resource path |
| `integration.mode` | `headless` \| `windowed` | Execution mode for this suite |

`mode` is validated once per command, in the preflight, before any suite is
constructed. An invalid path, mode, or field is a **configuration** failure and
exits `2` naming the suite and the expected shape --- it is not left to fail
mid-test.

### 9.3 Preflight Result (`preflight/result.json`)

| Field | Type | Meaning |
|-------|------|---------|
| `status` | `ok` \| `error` | Whether validation succeeded |
| `suites[]` | objects | Enriched integration per suite, ready to execute |
| `error` | string\|null | Actionable failure message |

### 9.4 Per-Suite Result (`native/suite-NNNN.result.json`)

| Field | Type | Meaning |
|-------|------|---------|
| `status` | `passed` \| `failed` \| `error` | Suite outcome |
| `tests[]` | objects | `name`, `status`, `duration_seconds`, `attempts`, `message`, `diagnostics` |
| `coverage_data_path` | path\|null | Shard written by `GdToolsNativeCoverage` |
| `artifact_index_path` | path\|null | This run's artifact index |
| `engine_errors[]` | strings | Captured Godot errors |
| `engine_warnings[]` | strings | Captured Godot warnings (including one line per omitted coverage target) |
| `diagnostics` | map | Run-level extras; carries `coverage_omissions` when targets could not be instrumented |
| `started_at` / `finished_at` | ISO-8601 | Wall-clock bounds |

A test `status` may be `passed`, `failed`, `error`, `skipped`, or `pending`. The
protocol models `skipped` and `pending` and Python maps them
([11.1](#111-commandpy)). The assertion surface emits them: `skip_test()`
marks a test skipped and `pending_test()` is a direct alias of it, so both
report as `skipped`. `skip_test()` in `before_all` is propagated by the
runner to every test and every expanded case of the suite (see
[8.3](#83-parameterization-and-suite-level-skip)). A recorded failure
outranks a skip, so a test that fails
before it skips is still reported as `failed` --- a skip never masks a real
failure.

### 9.5 Artifact Index (`artifacts.json`)

The machine-readable record of what a run produced. It lists only artifacts
that actually exist on disk, and `screenshots` lists only captures that were
realized.

| Field | Type | Meaning |
|-------|------|---------|
| `protocol_version` | `4` | Wire contract version |
| `run_id` | string | Run identifier |
| `status` | `passed` \| `failed` \| `error` \| `cancelled` \| `incomplete` | Terminal run status; `incomplete` means the run was interrupted and in-flight suites were killed |
| `artifact_root` / `run_dir` | paths | Where the run wrote |
| `preflight` | map | Preflight artifact paths |
| `suites[]` | objects | Suite name plus its realized artifact paths; suites with flaky tests also carry `flaky_tests` (`[{name, attempts}]`) |
| `omitted` | array\|absent | Present when coverage targets could not be instrumented; each `{file_id, path, reason, fix}` |
| `flaky` | array\|absent | Present when tests passed only after a retry; each `{suite, name, attempts}` in run order. Flaky JUnit `<testcase>` elements carry the same signal as `<properties>` (`flaky=true`, `attempts=N`); non-flaky cases are untouched |

### 9.6 Progress Events (`native/suite-NNNN.events.ndjson`)

One JSON object per line, appended as the run progresses. Streaming, so a run
can be observed while it executes. Every event carries `protocol_version`,
and the runtime's `suite` name and `worker_slot` scheduling hint.

### 9.7 Exit Codes

The exit code is the contract. It is stable across runtimes.

| Code | Meaning |
|------|---------|
| `0` | All selected tests passed, and any configured coverage threshold was met |
| `1` | A test failed, or coverage fell below `--min` |
| `2` | Environment, configuration, protocol, engine, or process failure |
| `130` | The run was interrupted (Ctrl+C or SIGTERM); in-flight Godot processes were killed and the artifact index was published as `incomplete` |

Exit `2` is reserved for conditions where the run could not be trusted. A test
assertion failure is never exit `2` --- it is exit `1`. A windowed suite
requested on a headless renderer is exit `2`, because the suite did not run and
reporting it as a pass would be a lie. A `--min` threshold evaluated over an
**incomplete** measurement is exit `2` for the same reason: some plan targets
could not be instrumented, so the reported percentage does not describe the
whole project the threshold was written for. Without `--min`, the same
condition is a prominent warning and does not change the exit code.

Fail-fast does not introduce a new exit code: `--exitfirst` stops dispatching
new suites after the first failing suite, but the run's exit code follows the
same table — `1` when the triggering result is a test failure, `2` when it is
an infrastructure error. The skipped suites are reported, not treated as
passes.

## 10. Environment Contract

Python passes paths to Godot through the process environment rather than
command-line arguments, so long paths and `res://` values survive intact.

| Variable | Set by | Consumed by |
|----------|--------|-------------|
| `GD_TOOLS_NATIVE_MANIFEST` | orchestrator | runner --- manifest to execute |
| `GD_TOOLS_NATIVE_RESULT` | orchestrator | runner --- where to write the result |
| `GD_TOOLS_NATIVE_EVENTS` | orchestrator | runner --- NDJSON progress stream |
| `GD_TOOLS_NATIVE_LOG` | orchestrator | runner --- captured engine log |
| `GD_TOOLS_NATIVE_SCREENSHOT` | orchestrator | runner --- failure capture path |
| `GD_TOOLS_NATIVE_RUN_ID` | orchestrator | runner --- run identifier |
| `GD_TOOLS_STRICT_ORPHANS` | orchestrator | runner --- when `1`, a per-test orphan leak fails the test instead of only warning (set only when strict orphans are enabled) |
| `GD_TOOLS_NATIVE_PREFLIGHT_MANIFEST` | preflight | preflight script |
| `GD_TOOLS_NATIVE_PREFLIGHT_RESULT` | preflight | preflight script |

The preflight adapter clears every `_RUNNER_ENVIRONMENT_KEYS` entry before
launching. Without that, a preflight process would inherit a stale manifest
path from the environment and could execute the wrong suite.

## 11. Component Details

### 11.1 command.py

CLI-facing adapter. Owns the sequence Python controls end to end: resolve test
directories, discover suites, import the project, run the preflight, prepare
coverage, execute, then translate the run result into an exit code.

`run_native_test_command()` raises `ConfigError` when discovery finds nothing,
naming the remedy: add a suite extending `GdToolsTest`. The most
useful error is the one that tells you what to do next.

There is no pre-run scan of legacy `GutTest` suites: the GUT compatibility
bridge was removed in v0.6.0, so the unsupported-construct catalog survives
only inside the `gd-tools migrate` scanner
([docs/gut-migration.md](./gut-migration.md); constructs that later gained
native equivalents --- orphan assertions, expected-`push_error` matching
--- were dropped from the catalog).

The effective strict-orphans setting is folded here, not in the
orchestrator: `--strict-orphans` / `--no-strict-orphans` win when passed,
else `[test].strict_orphans`, and the boolean travels to
`run_native_tests()` as `strict_orphans`.

`_raise_for_native_error()` maps a terminal `error` status onto exit `2` before
any coverage threshold is evaluated --- an infrastructure failure must not be
reported as a coverage shortfall.

Seeded random ordering (`native_test/ordering.py`) is applied here, after the
preflight has replaced the discovered suite list with its validated one and
after `--shard` selected the shard's subset, so the shuffle can never change
*which* suites run. `resolve_seed()` applies CLI-over-config-over-generated
precedence (seed `0` is a legal seed, hence `is not None` checks rather than
truthiness), and `apply_random_order()` draws suite order and then each
suite's method order from a single `random.Random(seed)` stream, returning a
copy — the input list and suites are never mutated. The resolved seed travels
to the orchestrator for the artifact index, and the command layer prints the
replay line through `output.print_always` --- the one informational line exempt
from `--quiet`, because a shuffled failure cannot be replayed without its seed.
Both interrupted-run index publishers pass the same seed, so a partial run is
replayable too. `run_watch_mode()` resolves one seed before its loop and
forwards that same seed to every re-run, so successive watch runs stay
comparable. The watch path (`watch/scope.py`, `watch/observer.py`,
`watch/session.py`, `watch/loop.py`) observes `.gd`, `.tscn`, `.tres` and root
`project.godot` (atomic-save `moved` events resolve to the destination path),
feeds multi-file batches through the same dependency graph instead of a
blanket full run, and exposes TTY hotkeys (`a`/`f`/`r`/Enter/`q`) that are
bypassed under `CI=true` or a non-TTY stdin.

### 11.2 orchestrator.py

Builds a deterministic batch plan and runs it through a bounded worker pool,
then merges what comes back. Compatible headless unit suites are grouped, in
discovery order, into batches of at most `DEFAULT_BATCH_SIZE` (12) suites;
suites that require isolation (`ISOLATED = true` or any non-`false` value,
declared integration metadata, or every suite under `--isolate=suite`) become
singleton work items. With `--parallel` omitted the worker count is
`min(cpu_count, ceil(suites / 12))` (floor 1); `--parallel N` caps concurrent
workers at `min(cpu_count, N, suites)` (bare `--parallel` means 4), and
`--parallel 1` still lets one worker batch compatible suites. Each worker runs
one batch in one Godot process with a bounded timeout, then reads every
suite's result file. If a batch reports a retryable failure, timeout, or crash,
every suite in that batch is retried once in its own isolated process. A work
item that is already isolated (from `--isolate=suite`, `ISOLATED = true`, or
integration metadata) is never retried by the orchestrator. Dispatch follows the
deterministic batch plan; results are aggregated in discovery order regardless
of completion order.

The dispatch order is fixed: `--changed` filtering (in the command layer)
narrows the plan first — `watch/dep_graph.py` builds a static graph across
`.gd`, `.tscn`, `.tres` and root `project.godot`, and `watch/mapping.py`
selects transitively impacted suites (naming-stem fallback; global config
runs all; non-runtime ignored; unmapped runtime falls back to all) — then
`--shard K/N` selects the shard's subset of the filtered plan, then seeded
random ordering permutes the selected suites ([11.1](#111-commandpy)), and
only then does the batch planner group the selected suites (respecting
isolation declarations and `--isolate=suite`) and the worker pool dispatch
batches; `--parallel N` only caps concurrent workers. Shard
assignment is a pure round-robin over the deterministic plan order — suite
*i* (0-based) belongs to shard `(i mod N) + 1` — so selection is stable
across runs and machines and the coverage plan (built pre-shard) is
unaffected; a seed changes execution order only, never membership. An empty
shard exits cleanly with zero suites without launching Godot.

With `--exitfirst` (fail-fast), the dispatch loop stops **submitting** new
batches after the first suite whose final aggregated result is a failure or
an infrastructure error. In-flight batches finish (including any isolation
retries) and are collected; suites that were never started are recorded as
synthetic skipped entries (`not_run`) in discovery order and summarized on the
result's `fail_fast` field, which the command layer renders as
`Stopped early: fail-fast after suite <id> (K of M suites skipped)` and
publishes in the artifact index as per-suite `fail_fast: "skipped"` markers.
Skips and passes never trigger the gate — only final results do, so a suite
that passes after an in-process retry does not stop the run. Without the
flag, dispatch behavior is unchanged (all suites always run; a failure never
cancels other suites).

Per batch it writes a manifest and transient `batch-*` artifacts under the
run directory, unlinks any stale shard before the run so a crash cannot leave
last run's coverage looking current, launches one Godot process with a
bounded timeout, then reads each suite's result file. A suite whose result
file is missing or unparseable becomes an `error` test result rather than a
silent omission; interrupted batches clean up transient batch-shared files so
they cannot leak into the run directory.

`_merge_coverage_shards()` is order-independent by design, so coverage results
do not depend on suite order or on whether suites ran sequentially or through
the worker pool.

Strict orphans ride the same per-suite context as the runner environment:
when `strict_orphans` is enabled, each suite process gets
`GD_TOOLS_STRICT_ORPHANS=1`; when disabled the variable is left unset, so
the runner's default (warn-only) applies and no stale value can leak in
from the parent environment.

`DEFAULT_RUNNER_SCRIPT` pins the runner to
`res://addons/gd-tools-test/gd_tools_test_runner.gd`.

### 11.3 preflight.py

Python adapter for the single headless preflight process. Writes a preflight
manifest, launches Godot once, and reads back the enriched result.

`_bounded_output()` truncates captured process output before it enters an error
message, so a Godot process that emits megabytes of diagnostics produces a
readable error instead of a wall of text.

### 11.4 discovery.py

Finds candidate suites. This is the one place where Python reads GDScript as
**text**, and it is deliberately limited to identifying *candidates*:

- `_EXTENDS_RE` matches a suite that extends `GdToolsTest`
- `_GUT_EXTENDS_RE` detects `GutTest` suites, which are rejected with exit
  2 and the v0.6.0 removal error -- no `RuntimeMode.GUT` routing exists;
  every discovered suite is native
- `_TEST_FUNC_RE` matches `test_*` methods regardless of their parameter
  list; a method that takes parameters becomes runnable once the preflight
  resolves its parameterization declaration
- `_TAG_RE` reads a class-level `const TAGS`

A file that declares `test_*` methods but extends neither base class is a
discovery error (exit 2): the file looks like a test but the runtime cannot
run it. Helper scripts without test methods are ignored.

Anything semantic is deferred to the preflight. `NativeDiscoveryError` is a
`ConfigError`, so discovery problems exit `2` as configuration failures.

Parameterization is resolved by the preflight, not discovery: a
parameterized test method is discovered by name, and a `name[case]`
selector prefix-matches the owning method because whether the case exists
is only known after the preflight statically resolves the suite's
declaration. Discovery is textual on purpose.

### 11.5 protocol.py

Every cross-process contract, as Pydantic models: `NativeSuite`, `NativeTest`,
`NativeSuiteIntegration`, `NativeTestIntegration`, `NativeCoverage`,
`NativeManifest`, `NativePreflightResult`, `NativeTestResult`, and
`NativeRunResult`.

`_ResourcePath` validates that a path is a `res://` path with no relative
segments, so a traversal attempt is rejected at the model boundary rather than
by a later filesystem call.

`write_json_atomic()` writes via a neighbouring temporary file and
`os.replace()`, so a reader never observes a half-written result.

### 11.6 artifacts.py

Run-scoped artifact layout and retention.

`NativeArtifactLayout` is a frozen dataclass and a **pure constructor** --- it
computes paths and touches no disk, which is what lets its behaviour be tested
without filesystem setup. `mark_run_started()` is the separate function that
creates the run directory and writes the marker.

Retention recognizes a run by a marker `gd-tools` itself wrote --- either
`.gdtools-run`, written the moment a run starts, or `artifacts.json`, the
published index. Everything else under the artifact root is left alone. Both
markers are required: the run-start marker means a run that dies before
publishing is still prunable, and accepting `artifacts.json` means runs from
earlier versions are not stranded forever.

The index is published **before** older runs are pruned. If publication fails,
nothing is deleted --- losing the ability to record a run is preferable to
losing a run's evidence.

### 11.7 gd_tools_test_preflight.gd

Headless entrypoint for validation. Loads each suite script through the engine
and reads its `INTEGRATION` constant as **metadata**, so integration
declarations are never parsed from source by Python.

It resolves suite-level defaults, merges per-test overrides field by field,
validates every `res://` path and the execution mode, and confirms that the
methods listed in the manifest actually exist on the loaded script
(`_test_method_names`). Method discovery uses `get_script_method_list()` ---
the engine's own view --- rather than a text pattern.

Any validation failure produces an `error` result, which Python turns into exit
`2` naming the suite and the expected shape. Because this runs once per command
before any suite is constructed, a bad declaration costs zero test execution.

### 11.8 gd_tools_test_runner.gd

The suite executor. One manifest, one suite, one process.

Per test, the order is fixed: build integration context, `before_each`, the test
body, `after_each`, then failure evidence, then teardown. Failure evidence is
captured *before* teardown, because after teardown the scene is gone and a
screenshot would be worthless.

Hooks are all optional, checked with `has_method`, so a suite defines only what
it needs. Retries rebuild the context from scratch per attempt, so a retry
cannot inherit mutated resources or a half-torn-down scene.

`_capture_engine_diagnostics()` collects Godot errors and warnings into the
result, so an engine-level complaint becomes structured test output instead of
a line in a log nobody reads. An engine error escalates the suite to `error`,
which is exit `2`. Errors matched by the test's `expect_push_error()`
expectations are demoted out of that escalation count-aware (each matched
error consumes one expectation, compared against the same captured log);
unmatched errors and script errors still escalate, and expectations left
unmet at test end become an `expect_push_error` failure on the test.

After teardown (auto_free cleanup, integration context free, one process
frame) the runner diffs the engine orphan counter against the baseline
taken before the test body. A positive delta always lands in the test
diagnostics as `orphan_nodes_leaked` plus a `push_warning`; under
`GD_TOOLS_STRICT_ORPHANS=1` it additionally synthesizes an
`assert_no_new_orphans` failure (runner source, actual = delta, expected
`0`) and fails the test --- without demoting a test that already ended in
`error` or `timeout`. Pending
`auto_free` subtrees are excluded from the delta inside the base class, so
only genuinely untracked nodes count.

### 11.9 gd_tools_test.gd

The base class a suite extends. It provides the assertion surface and the
engine-specific waits, and nothing else --- the runner owns lifecycle and
process management.

| Group | Functions |
|-------|-----------|
| Assertions | `assert_true`, `assert_false`, `assert_eq`, `assert_ne`, `assert_null`, `assert_not_null`, `fail` |
| Comparison | `assert_gt`, `assert_gte`, `assert_lt`, `assert_lte`, `assert_between`, `assert_almost_eq` / `assert_almost_ne` (Godot math types supported, type-aware failure formatting) |
| Membership | `assert_has`, `assert_in`, `assert_not_in`, `assert_does_not_have`, `assert_has_method`, `assert_not_has_method`, `assert_is`, `assert_is_instance_of`, `assert_typeof`, `assert_empty`, `assert_not_empty`, `assert_freed` |
| Strings | `assert_string_contains`, `assert_match` |
| Mocking | `double`, `partial_double`, `spy`, `stub` (chainable `.to_return`/`.to_return_seq`/`.to_call_super`/`.to_call`/`.to_do_nothing`/`.to_fail`), `auto_free`, `assert_called` (optional expected args), `assert_not_called`, `assert_call_count`, `assert_call_arguments`, `assert_call_order`, `assert_property_is` |
| Signals | `watch_signals(obj)` (records every emission of every declared signal for the current test), `assert_signal_emitted`, `assert_signal_not_emitted`, `assert_signal_emit_count`, `assert_signal_emitted_with_args` (any-match, element-wise `"any"` wildcard), `assert_signal_emitted_after(signal, timeout)` (awaitable emit-wait) |
| Skipping | `skip_test`, `pending_test` (an alias of it), `is_skipped`, `get_skip_reason` |
| Async waits | `wait_process_frame`, `wait_physics_frames`, `wait_seconds`, `wait_for_signal(signal, timeout)` (bounded, returns whether the signal was emitted) |
| Context | `get_test_context()` |
| Cleanup helpers | `auto_free(obj)` / `autofree(obj)` (returns the target, freed LIFO at teardown; skips freed/queued/null/RefCounted targets), `add_child_auto_free(node, legible_unique_name)` / `add_child_autofree(...)` |
| Orphan checks | `get_orphan_node_count()`, `assert_no_new_orphans(message := "")`, `add_child_auto_free` pending-subtree accounting shared with the runner delta |
| Expected engine errors | `expect_push_error(pattern)` (substring, `""` matches any, count-aware), `get_captured_push_errors()` |
| Suite state | suite-scoped storage for sharing fixtures across tests |

The mocking surface (detailed in the user guide) generates a subclass of the
target script at runtime; the double records every call through a companion
`gd_tools_mock.gd` instance, stubs are matched by specificity (exact args >
wildcard > no-args default), and `assert_call_arguments` reads the recorder.
Generated double scripts exist only in memory: the coverage plan enumerates
on-disk files, so doubles never appear in plans or reports and cannot distort
per-file metrics of the real script.

`wait_for_signal` on the base class and the one on `GdToolsTestContext` share a
name but not a contract, which is worth stating because the collision is easy to
miss when reading either table alone. The base-class method is a passive
primitive: it returns whether the signal was emitted and **records nothing**,
leaving the test to decide whether a miss is a defect. The context method is
scoped to an integration context and records `integration_signal` itself. Use the
base method unless the wait is part of a scene-integration assertion.

Assertions **record** failures rather than aborting, so one test reports every
assertion that failed instead of only the first. `_gd_tools_record_failure()`
attributes a failure to user code by skipping `gd_tools_test.gd` and
`gd_tools_test_runner.gd` stack frames --- a stack trace pointing at the
framework instead of the test is not a useful failure message.

The guard that discards failures after a `skip_test()` call lives in
`_gd_tools_record_failure()` rather than in each assertion, so the skip
semantics apply to every assertion without each one having to remember the
rule.

Arguments are untyped Variants by design. GDScript rejects `expr is T` at
parse time when the static type of `expr` is provably disjoint from `T`, so a
typed assertion parameter would make the type checks themselves
uncompilable. Each assertion therefore validates its own arguments and records
a failure naming the offending position and type, which keeps a badly typed
argument a test failure rather than a GDScript error escalating the whole run.

### 11.10 gd_tools_test_context.gd

Explicit access to the scene tree and named resources for one test attempt.
Reached through `get_test_context()`.

| Method | Purpose |
|--------|---------|
| `get_scene_root()` | The instantiated primary scene |
| `find_node(relative_path)` | One node by relative path |
| `find_nodes(pattern)` | Nodes matching a name pattern |
| `get_resource(logical_name)` | A resource by its declared logical name |
| `get_integration()` | Effective resolved metadata for this test |
| `wait_for_signal(signal, timeout)` | Bounded wait |
| `capture_screenshot(path)` | Atomic capture |
| `clear()` | Release the scene and resources |

Resources are never assigned to nodes automatically. The context is a lookup
surface, not a proxy --- tests that want a node wired up wire it up
themselves, because a framework that silently mutates a scene tree makes test
setup invisible.

### 11.11 gd_tools_native_coverage.gd

Transient coverage collector for the native runner. It consumes the **same
version-1 instrumentation plan** the legacy path uses, so there is one plan
format rather than two.

Instrumentation uses precomputed source when available. When `--coverage`
plans the run, Python writes a `plan.instrumented.json` sidecar beside
`plan.json` containing the plan digest, addon and Godot versions, tracker
symbol, and per-file metadata plus instrumented source; the collector consumes
that sidecar when valid and otherwise instruments in memory through the Script
API. The tracker is reached through a static callable, so instrumented code pays
no lookup cost per hit. Hits are recorded in flat `Array[PackedInt64Array]`
tables indexed by file and line (the same storage helper the playtest path
uses), and instrumented source is built linearly with precomputed line
offsets. On completion it writes the same `coverage.json` shape the Python
reporter already consumes. The collector preloads the same shared
`res://addons/gd-tools-coverage/coverage_core.gd` as the playtest autoload
(§5.2) and delegates branch validation, operand wrapping, header scanning
(including blank-line-tolerant body-indent detection), linear tracker
injection (with each collector's own tracker symbol, `GdToolsNativeCoverage`
here), short-arm derivation, flat hit-table helpers, payload assembly, and
atomic writes to it; only hit storage, the active flag, and the omitted list
stay collector-owned. Any invalid or missing instrumentation cache fails open
to live instrumentation in memory.

A target the collector cannot instrument --- a stale plan referencing a
deleted file, a script that fails `load()`, a script that rejects tracker
injection --- is a **warning**, not an error: the collector continues past it
so the remaining targets still report, records a structured
`{file_id, path, reason, fix}` omission, and writes those under the additive
optional `omitted` key in the coverage JSON (`version` stays `1`). The stale
plan and the broken script get distinct messages, discriminated by
`FileAccess.file_exists`. The runner surfaces each omission as an
`engine_warnings` entry and in the run result's
`diagnostics.coverage_omissions` --- never as an engine error, so a partial
measurement cannot fail the native run on its own (the `--min` threshold
governs that separately). The playtest path is stricter on the Python side:
`coverage run` reconciles the same omissions against the plan, warns per
target, reports percentages of the instrumented set alongside the whole
plan, and -- when a `--min`/`--min-branch` gate is set -- refuses the
partial measurement with exit code 2 (distinct from the exit-1 percentage
threshold), still writing the report first. When a target fails to load, Godot itself prints
`SCRIPT ERROR:`/`ERROR:` lines while the collector attempts instrumentation;
the runner snapshots the log after activation and demotes exactly those
activation-window errors to warnings, so they ride the omission's evidence
channel instead of escalating the run --- while engine errors raised while
tests execute still escalate. The artifact index records the same omissions
for machine consumers.

This component is the bridge between the two halves of `gd-tools`: it is the
native runtime activating the coverage system described in Part I.

## 12. Design Decisions

### 12.1 Integration Metadata Is Read Through Godot, Never Parsed

Python reads `INTEGRATION` declarations by asking the engine for them
(`get_script_method_list()`, script constants) rather than by parsing GDScript
text. Parsing would make every formatting change, every syntax Godot adds, and
every conditional declaration a source of silent misreading. Asking the engine
cannot disagree with the engine.

The cost is one extra headless process per command, which is why validation
happens exactly once per command rather than once per suite.

### 12.2 Project Autoloads Run As In Production

The runtime installs **no test-only autoloads** and mutates no project
autoload. A suite that passes under a synthetic autoload the production build
does not have is a test that proves nothing.

This resolves in the opposite direction from the original roadmap item, which
contemplated an injectable autoload policy. The deciding argument was that
divergence between test and production autoloads is exactly the class of bug
this runtime exists to catch.

### 12.3 Windowed Execution Fails, It Does Not Fall Back

A `windowed` suite requires a real display. On a headless renderer it exits
`2` with no test executed, and never silently falls back to headless.

Automatic fallback would convert a configuration problem into a passing run
whose rendering was never exercised. Silence here is the failure mode that
matters most: the user believes they tested something they did not.

### 12.4 Per-Attempt Rebuild For Retry Isolation

Every attempt rebuilds the scene, context, and resources from scratch. A retry
that reused a mutated context would test state the first attempt had already
corrupted, and the second failure would say nothing about the code.

### 12.5 Run-Scoped Artifacts, Latest Run Only

Each run writes under `.gd-tools/artifacts/<run_id>/` with a machine-readable
index, and only the latest run is retained. The index is published before
pruning, so a failed publish never costs a run its evidence.

See [11.6](#116-artifactspy) for the retention marker rules, which exist to
make that guarantee true rather than merely intended.

### 12.6 Batched Execution by Default, Isolation as Escape Hatch

Throughput by default, isolation on demand. Compatible headless unit suites
share a bounded worker pool in deterministic batches; `--isolate=suite`,
`const ISOLATED = true`, and integration suites keep strict one-process-per-
suite isolation, and batch failures retry their suites once in isolation. See
[8.2](#82-isolation-model).

## 13. Cross-References

| Topic | Document | Section |
|-------|----------|---------|
| Coverage system architecture | This document | Part I, Sections 1-7 |
| Native runtime migration roadmap | [ROADMAP](./ROADMAP.md) | Native Runtime Transition |
| Native product decisions | [Conductor product definition](../conductor/product.md) | Section 9 |
| `gd-tools test` command reference | [User Guide](./USER_GUIDE.md) | Section 3.4 |
| Native runtime configuration keys | [User Guide](./USER_GUIDE.md) | Section 2.3 |
| Instrumentation plan and coverage data formats | This document | Sections 4.1, 4.2 |
| Runtime protocol and exit codes | This document | Sections 9, 11 |
| GUT migration guide (the bridge was removed in v0.6.0) | [gut-migration](./gut-migration.md) | Whole document |
| Snapshot subsystem | This document | Section 14 |

### Known Limitations

Stated so they are not discovered by surprise:

- **Editor integration is optional.** The CLI and native runtime stay headless
  and script-driven, while the optional bundled `gd-tools-editor` addon
  (deployed by `gd-tools init` and enabled in Godot's Project Settings →
  Plugins) provides an editor dock panel and a script-editor coverage heatmap
  (see [User Guide Section 7](./USER_GUIDE.md#7-editor-plugin)).

The GUT compatibility bridge shipped in v0.5.0 and was removed in v0.6.0:
`extends GutTest` no longer resolves, and `gd-tools test` rejects such
suites with exit 2 and migration guidance (run `gd-tools migrate`; see the
[migration guide](./gut-migration.md) and the [Native Runtime Transition
section](./ROADMAP.md#native-runtime-transition-completed-foundation)).

## 14. Snapshot Subsystem

Snapshot testing pins a value's rendered form against a committed file so
unintended changes fail the test. The feature spans the same layers as the
rest of the runtime: GDScript serialization and storage, the test-context
API, and Python-side reporting.

### Components

| Component | Role |
| --- | --- |
| `gd_tools_snapshot_serializer.gd` | Renders values deterministically: primitives, all Godot built-in math/packed-array types (`Vector*`, `Rect2*`, `AABB`, `Plane`, `Basis`, `Quaternion`, `Transform*`, `Projection`, `Color`, `RID`, `Callable`, `Signal`, `StringName`, `NodePath`, `Packed*Array`), arrays/dictionaries (sorted keys with `typeof` tie-break, 2-space indent, escaped `\r`), script objects (script-variable properties, recursive), and node trees (path + class headers, properties, children). Cycles render as `<ref>` markers via an identity (`is_same`) ancestor scan. |
| `gd_tools_snapshot_store.gd` | Reads/writes `.snap` files at `.gd-tools/snapshots/<suite>/<test>/<name>.snap`. The `# gd-tools snapshot v1` header records format version, suite, test, and name; a header mismatch or missing key is a `malformed` error, a missing file is `not_found`, and I/O errors fail closed. Writes use `store_string`, so line endings stay LF. |
| `assert_snapshot(value, name)` | `gd_tools_test.gd` API. Auto-names snapshots `<test>_<call_index>` (1-based per test). Renders via the serializer and compares to the stored file: a match passes, a first sighting auto-writes and passes, a mismatch records a failure with an LCS-based unified diff and an `--snapshot-update` hint, and read/write errors fail closed. Update mode (env `GD_TOOLS_SNAPSHOT_UPDATE=1`) rewrites mismatches instead of failing. Check mode (env `GD_TOOLS_SNAPSHOT_CHECK=1`) makes a missing snapshot a failure and never writes it; update mode wins when both are set. The Python CLI sets check mode from `--snapshot-check`, `[test].snapshot_check`, or `CI=true`. |
| `gd_tools_test_runner.gd` | Injects suite/test names into the test context per test and reports `snapshots_written`, `snapshots_updated`, and `snapshots_matched` in per-test diagnostics. |
| `test_results.py` | `build_snapshot_summary` aggregates the diagnostics into counts and detects obsolete snapshots -- stored `.snap` files under suites that ran whose owning test did not run this time. The obsolete list is suppressed on filtered runs (`--test`, `--tag`, `--changed`, paths, shards), where skipped tests' snapshots are not stale. `format_test_results` prints the `Snapshots:` line and the obsolete list. |

### Flow

1. The suite calls `assert_snapshot(value)`.
2. The serializer renders the value; the store reads the snapshot.
3. First sighting: the store writes the file, the test passes, and the path
   is reported in `snapshots_written`. In check mode (`--snapshot-check`,
   `[test].snapshot_check`, or `CI=true`) the missing snapshot instead fails
   its test and no file is written. Later runs: an equal render passes
   (`snapshots_matched`); a difference fails with a diff, or is rewritten
   under `--snapshot-update` (`snapshots_updated`), which also overrides
   check mode.
4. After the run, Python aggregates the diagnostics into the summary line and
   reports obsolete snapshots, except on filtered runs where unexecuted
   tests' snapshots are not stale; `gd-tools clean --snapshots` removes the
   directory.

Snapshots are plain files under `.gd-tools/snapshots/`; `gd-tools clean
--snapshots` removes them as a unit and `--all` subsumes it.

---

## Caching Architecture

The test and tooling pipeline uses independent, content-hash caches. All
of them follow the same conventions: they are pure optimizations that fail
open (any read or write error degrades to the uncached behavior with
unchanged exit codes and report output), keyed by SHA-256 digests (with a
fast `mtime_ns` + size validation path where noted), they report hit/miss
reasons under `--verbose` only, and they live under `.gd-tools/`.
`gd-tools clean --cache` removes the native cache/scratch directory
(`.gd-tools/native/`) and the tool caches under `.gd-tools/cache/` (the
coverage plan and instrumentation caches are removed by
`gd-tools clean --coverage`). `--no-cache` bypasses cache *reads*: lint
and format still re-analyze every file and refresh their cache entries so
the next invocation is warm, while the test stage ignores the import and
preflight caches, regenerates the coverage plan, and rebuilds the
instrumented-source cache instead of serving it.

| Cache | Module | Storage | Keyed by | Eliminates |
| --- | --- | --- | --- | --- |
| Coverage plan | `coverage/plan_generator.py` (`generate_plan_cached`) | `.gd-tools/coverage/plan.json` + `plan.meta.json` sidecar | Source file paths + hashes in the plan | AST plan generation |
| Instrumented source | `coverage/plan_generator.py` (`prepare_instrumented_cache`) | `.gd-tools/coverage/plan.instrumented.json` sidecar beside `plan.json` | Cache version, plan version + digest, addon version, Godot version, tracker symbol, per-file source hash/raw SHA-256/`mtime_ns`/size | Recomputing instrumented source in Python and loading it in collectors |
| Import freshness | `native_test/import_cache.py` (`check_import_cache` / `store_import_freshness`) | `.gd-tools/native/import-cache/state.json` + `stat-index.json` | `project.godot`, all import-relevant project files (scripts via declaration-only projection: `class_name`, `extends`, `@icon`, `tool`/`@tool`; shaders, scenes, resources, `.import` sidecars, metadata, assets, addons), Godot version; warm fast path validates `(mtime_ns, size)` from `stat-index.json` with SHA-256 fallback | The `godot --headless --import` process |
| Integration preflight | `native_test/preflight_cache.py` (`run_preflight_cached`) | `.gd-tools/native/preflight-cache/<key>.json` | Discovered suites, test-file contents, `project.godot`, Godot version, bundled addon scripts | The preflight Godot process |
| Lint results | `lint_runner.py` (`run_lint`), `tool_cache_store.py` (`ToolCacheStore`) | `.gd-tools/cache/lint/cache.sqlite3` (SQLite WAL) | Source file path, validated by content hash, lint config hash, `gdtoolkit` version; `mtime_ns` + size fast hit | Per-file `gdlint` analysis |
| Format checks | `format_runner.py` (`run_format`), `tool_cache_store.py` (`ToolCacheStore`) | `.gd-tools/cache/format/cache.sqlite3` (SQLite WAL) | Source file path, validated by content hash, formatter config hash, `gdtoolkit` version, max line length; `mtime_ns` + size fast hit | Per-file `gdformat` analysis |

The import cache is consulted first: `run_native_test_command` gates its
import step through `_ensure_project_imported()`, which computes the
composite key, validates the `stat-index.json` fast path (falling back to
SHA-256 digests), checks the freshness entry, and skips the import process
entirely on a hit. `.gd` scripts are digested through their declaration
projection, so edits that only touch function bodies or comments keep the
cache warm while declaration changes miss. Freshness is recorded only after
a successful import, so a failed or timed-out import always re-runs on the
next invocation. The preflight cache is consulted after the import step,
and the coverage plan cache plus `plan.instrumented.json` instrumentation
cache are prepared when `--coverage` is active; instrumentation-cache
validation checks header versions and each file's raw hash, `mtime_ns`, and
size, rebuilding atomically on any mismatch and failing open to live
instrumentation. A cache write race between concurrent runs is benign:
writes are atomic (JSON caches via `write_json_atomic`, tool caches via
SQLite transactions), and a lost race only means one redundant import,
preflight, plan generation, or instrumentation build.

The lint and format caches need no Godot binary. `run_lint` and
`run_format` discover `.gd` files, then open a `ToolCacheStore` backed by
one SQLite database per tool with WAL journaling, a busy timeout, a
versioned schema, path-keyed rows, and single-transaction writes. Each
entry is validated against the source content hash, tool version, and
relevant config hash (format also checks max line length); a matching
`mtime_ns` + size is the fast path that trusts the entry without
re-reading source, while content-hash/config/version checks validate
slower reads. Legacy per-file `*.json` entries are cleaned up
best-effort when the store opens. The store fails open: a corrupt,
locked, or unwritable database degrades to an empty cache without failing
the run. A cached file skips its linter/formatter call entirely; a cold
run still populates the cache so the next invocation is warm. Uncached
work uses a `ProcessPoolExecutor` only when `--jobs` > 1, at least
four files are pending, and aggregate pending source size reaches 32 KiB
(many-tiny-file batches stay in-process); otherwise it runs in-process. Opt-in warm-cache
benchmarks under `tests/performance/` measure the difference
(`GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance`).
