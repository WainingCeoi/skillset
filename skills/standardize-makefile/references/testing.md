# Run tests through one Make target

## Suite selection and preparation

With no filters, `make test` runs all existing suites once in non-watch mode.
Discover the commands from manifests, fixtures and CI. Preserve behavioral tests
alongside static checks. Use the project's test framework and existing suites.

Route local and CI checks through `make test`. Where both suites exist, expose
`TEST_SUITE=all|backend|frontend` with `all` as the default. Keep each suite's required
checks, including lint, types and builds, and run shared checks once in a full run.
When consolidating commands, migrate callers of `test-backend`, `test-frontend` and
equivalent targets to the selector before removing them.

Report genuinely absent suites and leave them out. Fail if an expected suite
cannot be discovered, selects zero tests or lacks required dependencies. If the
project has no tests, say so and return nonzero.

Use prepared dependencies and pinned tools. If any are missing, point to the
documented setup path or `make dev`. Never invoke `make init`, silently install
packages or download models during testing.

Route `BACKEND_TEST_ARGS` and `FRONTEND_TEST_ARGS` to their respective runners.
Reject unknown suites and arguments for an unselected suite. Filtering one side of
`all` still runs the other side. Label filtered and single-suite runs as partial.
Preserve compatible selector names, document quoting and pass argument lists without
shell `eval`. Keep scheduling, reporting and isolation flags under the runner's control.
For example, `make test TEST_SUITE=backend TEST_WORKERS=2 BACKEND_TEST_ARGS='-k "upload or search"'`
selects a partial pytest run with two workers.

## Share work across workers

Run independent backend and frontend suites concurrently by default when resources
permit. Give the frontend its own runner and progress row. In CI, separate frontend
and backend jobs can call the same target with the corresponding `TEST_SUITE`.

1. Apply native discovery and filters to **all** eligible backend cases. Feed them
   into one shared queue. New tests enter through discovery without a category list.
   Give available workers more cases as they finish, using the smallest safe unit.
   Preserve fixture groups only where cases must run together. Isolate conflicting
   state first and run genuinely exclusive cases serially exactly once.
2. Use the runner's dynamic scheduler. For pytest-xdist versions that support
   these flags, pass the resolved count and selectors to one invocation.

   ```sh
   python -m pytest -n "$workers" --dist load --maxschedchunk=1 --max-worker-restart=0 "$@"
   ```

   Keep the project's reporting options. Here `workers` is the resolved integer
   and `"$@"` contains validated selectors. Let xdist collect on each worker and
   check ordered IDs before dispatch. Use `pytest_xdist_node_collection_finished`
   to receive each list and save one copy of the agreed selection. In serial mode
   use `pytest_collection_finish`. Avoid a redundant `--collect-only` run.
3. Replace fixed directory assignments, hand-maintained file lists and redundant
   CI shards with this queue. Remove obsolete shard options and helpers after
   migrating callers. Preserve CI matrices that cover distinct environments.
   Keep the native scheduling unit for other runners, such as a test file.

Collection may overlap independent service startup when imports are safe. Check
readiness before dispatching dependent tests. A failed prerequisite fails the run.

## Choose the worker count

Let the runner distinguish an unset `TEST_WORKERS` from explicit `auto`. Avoid
`TEST_WORKERS ?= auto` in Make. Document the affected suites and settings in
`make help`.

| `TEST_WORKERS` | Behavior |
| --- | --- |
| Unset | Default to **6 backend workers locally** and **3 in CI**, capped by safe capacity. Leave room for the independent frontend runner. |
| `auto` | Compute the pool size at startup from available capacity. It can be smaller or larger than the default. |
| Positive integer | Request that many workers for a capable suite. Report any safety cap and its reason. |
| `0` | Run suites one after the other, with parallelism disabled inside each runner. |

Budget both suites and their services together. Take the smallest of effective
CPU capacity (including affinity and container quotas), memory slots after reserves
based on measured cost per worker, and available isolated resources such as database
connections. Cap automatic counts by the amount of work if known before launch.
Runners that discover cases after startup may leave some workers idle on small
selections. Run suites sequentially if only one fits. If a required memory reserve
cannot be measured or maintained, stop safely and fail.

Report requested and effective counts. A fixed pool such as pytest-xdist varies
the number of **busy** workers as cases finish. For runners with native live
resizing, let `auto` grow within budget while work is waiting and retire idle
workers as demand or headroom falls. Never interrupt or replay a case to resize.

Reject invalid values. Keep serial-only suites serial and say so. When none of the
selected suites can parallelize, accept `auto`, `0` and `1` as serial and reject
larger counts. Reuse the installed runner without adding a parallel framework.

## Isolate mutable state

Each invocation has a private run directory. Establish isolation before application
imports or configuration loading can capture inherited settings. Give concurrent
workers distinct databases or equivalent storage, output paths, caches, and ports as
needed. Never share mutable fixtures with development or production.

Start database services only for suites that actually use them. PostgreSQL integration
tests use real isolated PostgreSQL, with temporary clusters or an existing equivalently
isolated fixture, created lazily when practical. Reuse the project's configured database
type and shared test helpers; do not substitute SQLite or mock database behavior to make
integration tests easier. A SQLite project can isolate files; a database-free project
requires no database provisioning at all.

Override inherited connection URLs and production/tenant paths before tests load the
app. Use synthetic accounts and data. Keep external paid calls, company email, and
production integrations out of ordinary `make test`; reuse fake external boundaries
and keep explicitly authorized live-integration tests behind their existing opt-in path.

## Show live progress

In an interactive terminal update one row per selected suite in place. Show
collection and elapsed time until the total is known, then draw a 20-cell progress
bar with completed and total units. Append worker activity and any failure count.
Keep verbose output in the run logs.

```text
backend  [############--------] 324/520  ●●●○●● 5/6
frontend [################----] 16/20 files · 97 tests
```

Use a stable position per worker. Fill its dot (`●`) from setup through teardown
and clear it (`○`) when idle. The example shows five busy workers out of six.
Count a case once at its terminal outcome. Keep file counts separate from test
counts. On narrow terminals keep the counts and drop dots or shorten the bar.
Omit activity when worker events are unavailable. Never infer it from completed
counts or queue assignments.

With pytest-xdist, capture `pytest_runtest_logstart` on the worker to associate
the start with its worker ID. The controller's start hook lacks that ID. Use the
teardown report to clear the slot. Give one process control of terminal output
and count reports from one source to avoid counting forwarded events twice.

In CI print a fresh line with elapsed time and available worker activity every
10 seconds and at completion. Avoid cursor control in redirected logs. End with
per-suite outcomes, elapsed wall time, failures and the path to detailed logs.

## Verify completeness

Use the pre-dispatch selection and final reports to establish success independently
of progress. Reconcile identities at the runner's granularity, including parameterized
case IDs or selected frontend files. Require exactly one final outcome per selected
item under the existing retry policy. Fail on missing, extra, duplicate, incomplete
or corrupt results, collection errors, worker crashes and teardown failures. Keep
the project's CI skip policy and distinguish filtered cases from unexpected skips.
Reuse native guarantees and reports wherever they already provide these checks.

## Exit status, cleanup, and evidence

Attempt both suites when feasible, even if one reports test failures, then aggregate
their outcomes. An interruption or unsafe shared prerequisite can stop the run, but
must not be reported as success. Do not allow a later successful suite to overwrite an
earlier failure. Tests, runner errors, and failure to stop owned data services all make
the top-level command return nonzero.

Handle normal completion, failure, and Ctrl+C by stopping and reaping owned processes
and databases only. Do not stop another developer's server by port or process name.
Keep diagnostics in a Git-ignored or temporary run directory. Preserve the
project's CI report formats. Include the effective worker count and dispatch
mode so failures can be reproduced.

## Verify the implementation

In a disposable checkout, compare the same selection with the defaults, explicit
`TEST_WORKERS=2` and `TEST_WORKERS=0` where supported. Check identities as well as
counts. With uneven test durations, confirm a free worker picks up more work while
another is busy. Check the CI default, the resource decision for `auto`, live and
redirected output, and failure propagation through `make test`. Use existing tests
and follow the project's approval rules for any test changes.
