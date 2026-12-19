# Testing Guide

**Last updated:** December 3, 2026
**Applies to:** RF Filter Calculator 3.1.0

## Quality gates

The repository has more than 7,000 collected pytest cases. CI requires at least 90% line
coverage and runs the complete suite on the oldest and the newest supported Python (3.11
and 3.14; see [Supported Python Versions](code-standards.md#supported-python-versions)). A
skipped test is reported as a skip; failures, lint errors, format errors, and coverage
shortfalls are not hidden.

Run the same primary gates locally. The coverage gate assumes the `web` extra is
installed; without it the web tests skip themselves and `filter_lib/web/` counts as
uncovered.

```bash
uv sync --locked --group dev --extra web
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest tests/ -m runtime_budget
uv run --locked pytest tests/ -n auto -m "not runtime_budget" \
  --cov=filter_lib \
  --cov-report=term-missing \
  --cov-fail-under=90
```

`-n auto` (pytest-xdist) runs the tests on every core: on a 14-core machine the suite takes
under two minutes instead of about ten, and on CI's four cores about a third of its serial
time. Coverage from every worker is combined. Tests marked `runtime_budget` assert
wall-clock limits on the application itself. Coverage tracing and other workers would slow
them down, so they run in their own pass, on one core and without `--cov`; every other test
runs under the coverage gate. The nine-resonator band-pass build checks scale the web's 180 s
limit by how long the machine takes for a fixed pure-Python workload (relative to the machine
its budget was measured on), so a slow CI runner does not fail them, but a slower build does:
with worker processes against the whole limit, and in one process against half of it (a
single-CPU machine about twice as slow). `--strict-markers` is on, so a misspelled marker fails collection.

For a quick count without executing tests:

```bash
uv run --locked pytest --collect-only -q
```

## Narrow-first workflow

Run the smallest relevant file or test first, then broaden when a shared contract changed:

```bash
# One file
uv run pytest tests/test_bandpass_calculations.py

# One class or test
uv run pytest tests/test_eseries_matching.py::TestRecommendationPolicy

# Related feature cluster
uv run pytest \
  tests/test_response_accuracy.py \
  tests/test_build_simulation.py \
  tests/test_build_output.py \
  tests/test_spice_export.py

# Full suite and coverage before handoff (-n auto: every core)
uv run pytest tests/ -m runtime_budget
uv run pytest tests/ -n auto -m "not runtime_budget" --cov=filter_lib --cov-report=term-missing --cov-fail-under=90
```

Do not weaken assertions or exclude code merely to restore a green gate. A numeric bug
should normally get a regression that reproduces the original values.

## What the suite covers

### Synthesis and public APIs

- Butterworth, Chebyshev, and Bessel LP/HP ladder values against published Matthaei and
  Zverev prototype tables, plus exact impedance/frequency scaling and LP/HP duality
- Each normalized prototype, evaluated as an independent ABCD ladder, against the closed-form
  Butterworth, Chebyshev equal-ripple, and Bessel-polynomial responses
  ([test_prototype_ladder_responses.py](../tests/test_prototype_ladder_responses.py))
- Pi/T topology placement and public tuple return contracts
- Chebyshev formula-based g-values over `(0, 3]` dB, including minimum-subnormal ripple
- Top-C series-coupled bandpass synthesis, end coupling, tank compensation, and custom
  tank impedance/inductance
- Public type/range validation, including bool rejection and finite-result behavior at
  floating-point extremes

### Independent bandpass verification

The bandpass tests do not rely only on synthesis internals. They build the produced
passive circuit, run a dense nodal sweep, locate the center-connected −3 dB region and
outer skirts, and compare measured center, bandwidth, shape, ripple, and stopband points.

An exhaustive 224-cell study spans:

- Butterworth and Bessel orders 2–9;
- Chebyshev odd orders 3, 5, 7, and 9;
- fractional bandwidths of 1%, 2%, 5%, 10%, 15%, 20% and 25% (the tested range) and Chebyshev
  ripples of 0.1, 0.5, 1 and 3 dB.

Each cell is judged check by check by `tests/bandpass_response_oracle.py`, an independent
sweep of the circuit: `validated`, `not_confirmed` with the checks that failed, or rejected with
its plain message; the column counts are asserted too. `TestBandpassPresetAcceptance` runs
every band-pass preset (Chebyshev 0.1 and 0.5 dB, Butterworth, Bessel) and asserts its edge
gate, its containment over the mask and its response check separately. Each result must report
its own status. `TestForcedTappedMatrix` runs the same cells with tapped ends forced: each
cell's gates are asserted against an independent verifier that builds the tapped circuit
without the product builder, each rejection is justified independently (the existence
condition recomputed by hand, a calibration failure only where the response is
ill-conditioned, or the series design's own rejection), and the column counts are asserted.

The matrix verifier shares the production netlist builder and solver, and the calibration
loop can absorb a first-order synthesis error. For both reasons, it is not the only check
on part values.
[test_bandpass_independent_circuit_accuracy.py](../tests/test_bandpass_independent_circuit_accuracy.py)
evaluates the exported components with its own ABCD cascade. It requires both −3 dB edges
within 1e-4 and the 0.01% FBW response to match closed-form Butterworth, Chebyshev, and
Bessel prototypes. It also checks exact frequency and impedance scaling and every
measured field of `synthesis_validation`.

### Physical realization

- E12/E24/E96 standard-value search and deterministic selection rule, including the
  exact 10:1 pair limit, the balanced tie-break, and correctly rounded part and pair values
- one-part preference, material two-part improvement threshold, and the sub-1 pF rule
- `--allow-sub-pf`: parser wiring, default off, table/CSV/JSON/build/SPICE agreement with the
  option on and off, every rejection, and the design-layer rule
  ([test_sub_pf_selection.py](../tests/test_sub_pf_selection.py))
- toroid primary-source eligibility, frequency guidance, integer-turn error, winding
  capacity, deterministic ranking, and empty-candidate behavior
- part resolution ([test_part_resolution.py](../tests/test_part_resolution.py)): one
  suggestion record for every kind in the fixed order, the sourced reasons a kind has no part,
  which part "best" shows and the build uses for each `--build-inductors` value, capacitor
  choices keyed by circuit name, cancellation of synthesis and part resolution, and an AST
  check that only `design/part_resolution.py` calls a part selection function
- the 3.0.0 renames ([test_option_migration.py](../tests/test_option_migration.py)): each
  row of the migration table keeps its old behaviour under the new name, the old name is
  refused or absent (including `--sim-matched`, whose `test_matched_simulation.py` was
  removed with it), and no removed spelling remains in the package
- the same parts on every surface ([test_part_parity.py](../tests/test_part_parity.py)): for a
  tight capacitor grade and a forced inductor kind, with the build on and off, the CLI, the web
  page and downloads, and the wizard's saved files agree byte for byte or refuse with the
  shared reason; both sourced exclusion texts reach every surface for a VHF design
- truthful fallbacks ("calculated value used", with the reason) when a standard part or an
  inductor suggestion is unavailable
- band-pass tank trimmers: the packaged trimmer table against the evidence page, its Knowles
  appendix and its source index ([test_trimmer_data.py](../tests/test_trimmer_data.py)); each tank's need recomputed
  from the branch formulas, the end coupling's effective shunt and its interior maximum, the
  trimmer's range under its series inductance (BFC280820109 at 29, 146 and 440 MHz), sourced and
  conditional needs, ranking and the no-fit message
  ([test_tank_trimmers.py](../tests/test_tank_trimmers.py)); the tuned chosen-parts build and deck
  (susceptance residual near zero, also with an inductor Q of 1, the deck checked with its own
  nodal reduction), every case's untuned and tuned records, the out-of-range flag and
  cancellation between a case's two measurements
  ([test_tank_tuning.py](../tests/test_tank_tuning.py))
- coupling advice ([test_coupling_advice.py](../tests/test_coupling_advice.py)): the 2 m
  band-pass's 21 nH advice with direct couplers, the part its rerun builds and its CLI rerun as
  printed, the 21.06 nH estimate missing the floor, when no advice applies (a T that fits needs
  none; one that leaves a tank unfitted still triggers it), a trial with parts not in the
  sourced data, the no-candidate and search-budget messages, and cancellation between trials
- capacitor-T couplers: every candidate's worst case and tank loading, the end-tank filter and
  the cut as the only drops, and whole chains (four couplers, 430–440 MHz, a forced T above
  5 pF) against an independent oracle with no arm ceiling and no cut, scored at all 16 corners
  ([test_coupler_tee.py](../tests/test_coupler_tee.py),
  [coupler_tee_oracle.py](../tests/coupler_tee_oracle.py), which also fixes the matrix cells'
  couplers); the joint search against whole-chain enumeration, both objective regimes, the
  lower-position rule, unfittable tanks, the state bound and cancellation
  ([test_coupler_chain.py](../tests/test_coupler_chain.py)); the web control against the CLI
  ([test_web_coupler_parts_option.py](../tests/test_web_coupler_parts_option.py))
- tapped end coupling: the divider rule, its existence test at, below and above equality, the
  distinct refusal messages, `auto` from the calibrated series design and its fallbacks, the
  calibration count, and the same tapped design for every part policy
  ([test_tapped_end_divider.py](../tests/test_tapped_end_divider.py)); each pair's external-Q
  worst case, its loading and the candidate rule against an independent oracle that keeps every
  catalogued pair and scores all four corners, the worked examples, and a tapped end with no
  pair ([test_tapped_end_selection.py](../tests/test_tapped_end_selection.py),
  [tapped_end_oracle.py](../tests/tapped_end_oracle.py), which also fixes the matrix cells'
  ends and couplers, chosen together); the chain search with ends
  ([test_coupler_chain.py](../tests/test_coupler_chain.py)); the web control against the CLI on
  every output and download, and a ladder request carrying it refused
  ([test_web_end_coupling_option.py](../tests/test_web_end_coupling_option.py))
- adjustable coupling: the coupling and end targets (the lossy end counterexample), closed form
  against numeric, either direction of travel with losses, clamps and the reach threshold just
  inside and outside ([test_coupling_tuning.py](../tests/test_coupling_tuning.py)); sizing
  over every corner, the aligned loadings and the fallbacks
  ([test_adjustable_parts.py](../tests/test_adjustable_parts.py)); Z on hand-built measurements
  ([test_build_limits.py](../tests/test_build_limits.py)); the coupling-limited and end-limited
  cells against an independent definition and Z
  ([adjustable_cell_definitions.py](../tests/adjustable_cell_definitions.py),
  [test_adjustable_coupling_cells.py](../tests/test_adjustable_coupling_cells.py)); the tuning
  order, nominal settings and SPICE deck ([test_tank_tuning.py](../tests/test_tank_tuning.py))

### Circuit and build analysis

- exact and nominal named circuit construction
- unequal source/load transducer power gain
- scale-normalized nodal solution across normal, extreme, and subnormal impedances; the
  high-precision fallback's branch magnitudes against a 50-digit reference
  ([test_circuit_decimal_fallback_precision.py](../tests/test_circuit_decimal_fallback_precision.py))
- accepted component-Q and port-resistance ranges: inclusive bounds, rejection beyond them,
  and analysis runtime at each bound
  ([test_physical_input_limits.py](../tests/test_physical_input_limits.py))
- category-aware LP/HP cutoff and BP center/bandwidth measurements
- Q-derived series loss at an explicit reference frequency
- fixed tolerance cases and repeatable seeded extra random cases
- build-output truthfulness: actual physical elements, fallback disclosure, loss model,
  generated case counts, and limits printed once and only where they apply (JSON keeps every
  entry)
- bandpass circuit-name mapping to table names and the SPICE `* names:` comment
  ([test_circuit_display_names.py](../tests/test_circuit_display_names.py))

### Output contracts

- table wording for calculated, estimated, and simulated quantities
- strict JSON rejection of non-finite values and stable machine-field semantics
- rectangular quoted CSV, including warning text containing commas
- exact and nominal-build generic SPICE topology/value consistency
- analytic LP/HP and nodal BP response-data schemas
- CLI rejection of accepted-but-ignored or contradictory flags
- JSON, CSV, quiet, raw, and table output carrying the calculation API's values for the same
  design ([test_output_value_agreement.py](../tests/test_output_value_agreement.py))
- a build's tolerance cases measured in worker processes equal the cases measured in one
  process (a ladder with random cases, capacitor Ts, tapped ends, both adjustable options, a
  preset's measured band, stated Q), seeded numerical results and case order stay identical
  across serial execution and different batch sizes, the worker count follows its threshold,
  actual concurrent builds contend for one CPU-sized process budget and hand it off, submissions
  stay ordered in batches of at most two cases per worker, cancellation stops further case
  production and every worker, and the budget is reusable after cancellation or a case error
  ([test_parallel_build_cases.py](../tests/test_parallel_build_cases.py)). Every other test
  measures cases in one process (an autouse fixture in `tests/conftest.py`): the suite already
  runs on every core, and a test that patches a function a case calls must see the patch
- no document ends with a blank line, so every surface ends it alike: the CLI with the one
  line feed `print` adds, the web and wizard with none
  ([test_design_render_and_export.py](../tests/test_design_render_and_export.py),
  [test_wizard_cli_parity.py](../tests/test_wizard_cli_parity.py), whose helper removes only
  that one line feed)
- an option given as its default (every `auto`, `--capacitor-grade standard`,
  `--inductor-suggestions best`, and `--build-inductors calculated` where nothing builds the
  parts) prints what the command prints without it, also where the option cannot apply, while
  any other choice is still refused there and `calculated` still applies to a build or
  chosen-parts deck ([test_cli_explicit_defaults.py](../tests/test_cli_explicit_defaults.py))
- a representative grid that touches every CLI option for each filter kind: valid commands
  exit 0 with well-formed output, and invalid or extreme input exits 1 or 2 with a one-line
  message and no traceback ([test_cli_input_robustness.py](../tests/test_cli_input_robustness.py))
- the table's two levels: for every command of
  [summary_output_cases.py](../tests/summary_output_cases.py), whose full report must still show
  the states it is there for, the summary prints the verdict's causes and missed limits word for
  word and counts its other lines, every band-pass design warning and one row per part, and
  reuses the full report's blocks unchanged; each part state and build row has a literal case
  ([test_summary_output.py](../tests/test_summary_output.py)). `--detail` is parsed on the
  three filter subcommands and defaults to the summary; `--detail full` is refused wherever no table is
  printed (`--format json|csv|spice`, `--quiet`, `--plot-data`, `--explain`) and `--detail
  summary` never is ([test_cli_detail_option.py](../tests/test_cli_detail_option.py))
- the buildability verdict's truth table: every headline, precedence, the per-document lines
  (raw table, CSV hint) and an unknown part state raising
  ([test_buildability_verdict.py](../tests/test_buildability_verdict.py)), and the wording
  checklist of `docs/code-standards.md` over every verdict text
  ([test_buildability_wording.py](../tests/test_buildability_wording.py)); the buildable
  acceptance matrix asserts each cell's verdict, fixed from
  [buildability_oracle.py](../tests/buildability_oracle.py)
- every `uv run filter-calc` example in the README and `docs/` runs cleanly as written
  ([test_cli_documented_examples.py](../tests/test_cli_documented_examples.py)). A new or
  edited example must stay runnable; syntax templates with `<...>` or `[...]` are skipped,
  and so are `wizard` and `web` lines, which never return.
- every relative link in the README, `CLAUDE.md` and `docs/` names an existing file or folder,
  and every anchor of a page a heading of that page under GitHub's slug rule
  ([test_docs_links.py](../tests/test_docs_links.py)).

SPICE tests verify the generated generic deck structurally and numerically against the
internal named circuit. An external simulator is not a test-suite dependency.

### Buildable acceptance matrix

- [test_buildable_matrix_acceptance.py](../tests/test_buildable_matrix_acceptance.py) runs the
  87 cells of the buildable VHF/UHF matrix through `filter-calc` and asserts every outcome
  committed in `tests/fixtures/buildable_matrix_expectations.json`: each cell's parts,
  inductor suggestions, response check, preset design, couplers, ends, loss, build record and
  verdict (headline, each line's code and parts). Each outcome was fixed before the code that
  produces it, from an independent oracle named in the fixture's `oracles`:
  [inductor_screen_oracle.py](../tests/inductor_screen_oracle.py),
  [capacitor_interval_oracle.py](../tests/capacitor_interval_oracle.py),
  [band_preset_oracle.py](../tests/band_preset_oracle.py),
  [bandpass_response_oracle.py](../tests/bandpass_response_oracle.py),
  [coupler_tee_oracle.py](../tests/coupler_tee_oracle.py),
  [tapped_end_oracle.py](../tests/tapped_end_oracle.py),
  [bandpass_loss_oracle.py](../tests/bandpass_loss_oracle.py) (an ABCD cascade),
  [build_limits_oracle.py](../tests/build_limits_oracle.py) (every build case rebuilt) and
  [buildability_oracle.py](../tests/buildability_oracle.py) (the truth table).
- The named successes and failures are tests of their own, named after their feature
  (`test_s1_…` to `test_f5_…`); each asserts the feature itself, so an honest fallback does not
  pass. Two sweeps assert that every band-pass coupler shows catalogued parts or names the failed
  limit (no bare `Use: none`) and that every inductor gets a suggestion or the failed limit.
- Loss figures and the stated-Q rows ([test_bandpass_loss_requirements.py](../tests/test_bandpass_loss_requirements.py)),
  band presets ([test_band_preset_bandpass.py](../tests/test_band_preset_bandpass.py),
  [test_band_presets_data.py](../tests/test_band_presets_data.py)), and the nine-resonator
  budgets with cancellation on the T, tapped, adjustable and preset-build paths
  ([test_design_runtime_budget.py](../tests/test_design_runtime_budget.py), `runtime_budget`).
- One design per newer path (a band preset, a capacitor T, tapped ends, both adjustable options,
  stated inductor Q) gives the same JSON, CSV, chosen-parts deck and table from the CLI, the web
  and the wizard's saved files
  ([test_new_paths_document_parity.py](../tests/test_new_paths_document_parity.py)).
- The HF baseline corpus is pinned by its SHA-256, and its smallest coupler, end and chosen part
  stay above the 1 pF rules ([test_hf_baseline.py](../tests/test_hf_baseline.py)).

### Response accuracy regressions

[test_response_accuracy.py](../tests/test_response_accuracy.py) uses a separate cascaded
ABCD two-port calculation to check the produced circuit, including explicit series loss and
unequal ports. It covers missed requested-edge loss, narrow-band literal −3 dB crossings,
disconnected tolerance responses, the named local peak, finite refinement budgets, and the
actual sampling prescribed by SPICE exports. It also preserves the distinction between
calibration validity, harmonic rejection, and Cohn approximation agreement.

Use this file first for changes to response measurement. The synthesis support matrix remains
in its existing verification tests; improving measurement must not silently relax that matrix.
Numerical comparisons are simulations, not measured hardware or an external-SPICE run.

### Wizard and lifecycle

- parameter validation and state propagation
- category forms, output/build controls, and help labels
- real Textual pilot navigation where event-loop behavior matters, including mounted keyboard
  journeys through each design screen
  ([test_wizard_design_screen_journeys.py](../tests/test_wizard_design_screen_journeys.py)).
  These prove widget ids, default selections, and focus chains that the direct-handler tests
  stub out.
- wizard tables, component exports, response sidecars, and build-simulation JSON equal the CLI
  output for the same design, with every field moved off its default so a dropped or
  swapped field fails ([test_wizard_cli_parity.py](../tests/test_wizard_cli_parity.py))
- wizard labels, choice order, and defaults equal the web form's
  ([test_wizard_web_alignment.py](../tests/test_wizard_web_alignment.py)); disabled controls
  show the shared reason in mounted journeys
  ([test_wizard_output_option_journeys.py](../tests/test_wizard_output_option_journeys.py))
- designs the forms accept but the math cannot realize become visible error outcomes
  ([test_wizard_failure_surfacing.py](../tests/test_wizard_failure_surfacing.py))
- the results screen opens each new result on the summary, `F` or a button switches to the full
  report of the same calculation, and **Text (as shown)** saves the level on screen
  ([test_wizard_full_report.py](../tests/test_wizard_full_report.py))
- calculation revisioning: stale, cancelled, or popped-screen workers cannot publish
- failure clearing, pending-save blocking, component export preselection, and independent
  response sidecars

### Design service and web UI

- the shared request, synthesis, rendering, and export path equals the calculators and live
  CLI output ([test_design_service.py](../tests/test_design_service.py),
  [test_design_render_and_export.py](../tests/test_design_render_and_export.py))
- every web document, download, and result text is byte-identical to live CLI output for
  designs with every field off its default
  ([test_web_equivalence.py](../tests/test_web_equivalence.py))
- a table result shows the summary, then the plot, then a closed **Full report** section with
  what `--detail full` prints, both from one design and byte-identical to the CLI
  ([test_web_full_report.py](../tests/test_web_full_report.py))
- invalid web input returns 400 with the CLI's message, escaped in HTML
  ([test_web_errors.py](../tests/test_web_errors.py))
- web build parsing and HTTP integration refuse more than 1,000 random cases, more than 2,001
  frequency points, or more than 500,000 cases × points before calculation submission; they
  accept 1,000 × 500 and 0 × 2,001, and the documented web limits are checked against the
  implementation constants ([test_web_form_parsing.py](../tests/test_web_form_parsing.py),
  [test_web_errors.py](../tests/test_web_errors.py))
- the CLI and wizard parsers retain their offline maxima of 10,000 cases and 5,001 points
  ([test_cli_build_analysis.py](../tests/test_cli_build_analysis.py),
  [test_wizard_output_options.py](../tests/test_wizard_output_options.py))
- timeouts return 503, stop the build simulation, release the reusable child-worker budget,
  queue excess requests, and leave no pool threads; exports write no files
  ([test_web_execution.py](../tests/test_web_execution.py))
- cross-site submissions and foreign `Host` names are refused before any work runs
  ([test_web_request_guard.py](../tests/test_web_request_guard.py))
- the SVG plot draws exactly the response-data samples
  ([test_web_svg_plot.py](../tests/test_web_svg_plot.py))
- **Allow capacitors below 1 pF** parsing, its shared message on every route, and table, JSON,
  CSV, and chosen-parts SPICE byte-identical to `--allow-sub-pf`
  ([test_web_sub_pf_option.py](../tests/test_web_sub_pf_option.py))
- the shared applicability rule accepts exactly the option combinations the CLI accepts
  ([test_design_option_applicability.py](../tests/test_design_option_applicability.py)); the
  page disables the same controls, downloads post the result's own inputs, and visible values
  of disabled controls reach only the downloads that can use them, byte-identical to the CLI
  ([test_web_option_alignment.py](../tests/test_web_option_alignment.py))
- pages, form parsing, `filter-calc web`, and importing the CLI without FastAPI
  (`test_web_pages.py`, `test_web_form_parsing.py`, `test_web_cmd.py`,
  `test_web_optional_import.py`)

Web tests call `pytest.importorskip("fastapi")` and share `tests/web_helpers.py`; CLI
comparisons go through `tests/cli_parity_helpers.py`. A browser is not a test dependency.
Tests that call a formatter or the build directly with a hand-made result resolve its parts
with `tests/parts_helpers.py::parts_for`, the same function `design()` uses.

### Packaging and CI

- dynamic version and project metadata
- wheel/sdist contents, including `toroid_core_data.json`, `styles.tcss`, and the web
  templates and static files
- the web dependencies stay an optional extra, and an installed wheel without it prints the
  `filter-calc web` install hint
- installed-wheel CLI/API smoke checks from an isolated environment
- locked dependency resolution

## Coverage reports

Terminal report:

```bash
uv run pytest tests/ --cov=filter_lib --cov-report=term-missing
```

JSON report for analysis:

```bash
uv run pytest tests/ \
  --cov=filter_lib \
  --cov-report=json:/tmp/rf-filter-coverage.json
```

HTML report:

```bash
uv run pytest tests/ --cov=filter_lib --cov-report=html
open htmlcov/index.html       # macOS
```

The project targets useful branch and contract coverage, not an artificial 100% number.
New code should keep the repository above the enforced floor and should directly exercise
its meaningful success and failure paths.

## Multi-version checks

CI runs the suite on the oldest and the newest supported Python. The releases in between
are supported but not tested separately; to check one, or to reproduce a CI failure, run the
suite on that interpreter locally. `uv run --python X.Y` rebuilds the project's `.venv` for
that interpreter (uv downloads it if needed), and syncs only what the command asks for, so
pass `--extra web` (or the web tests skip) and point `UV_PROJECT_ENVIRONMENT` at a directory
outside the repository to keep your main environment intact:

```bash
UV_PROJECT_ENVIRONMENT=/tmp/rf-filter-py311 uv run --python 3.11 --locked --extra web pytest tests/
UV_PROJECT_ENVIRONMENT=/tmp/rf-filter-py314 uv run --python 3.14 --locked --extra web pytest tests/
```

Do not update the lock file during a verification-only run. Use `uv lock --check` to
confirm it matches `pyproject.toml`.

## Distribution verification

```bash
uv build
RF_FILTER_DIST_DIR="$PWD/dist" uv run pytest tests/test_packaging.py
python tests/wheel_smoke.py dist/*.whl
```

The smoke script installs the wheel into a temporary isolated environment and exercises
the installed command and package data rather than importing the source checkout.

## Adding tests

- Name files `test_<behavior>.py` and tests `test_<observable_contract>`.
- Prefer reference values, identities, or independently computed expectations over
  repeating the implementation formula.
- Parameterize boundary families instead of copying nearly identical tests.
- Assert both the result and the claim: status fields, warnings, units, and output labels
  are part of an engineering calculator's correctness.
- For randomized screening, always supply a fixed seed and assert repeatability; do not
  describe bounded samples as yield or Monte Carlo statistics.
- Keep fixtures small and real. Avoid mocks where a fast deterministic calculation can be
  exercised directly.
- `pytest.approx(x, rel=r)` still applies a default absolute tolerance of 1e-12, which
  swamps the relative check for picofarad, nanohenry, and near-zero values. Pass
  `rel=..., abs=0` for small magnitudes. Passing `abs` alone disables `rel` entirely.
- Install class-level stubs, such as a wizard screen's `app` property, with `monkeypatch` so
  they are undone. A leaked stub makes later tests pass or fail depending on order.
- Mutation spot-check a new test group by breaking the code under test once. Run with
  `PYTHONDONTWRITEBYTECODE=1` and clear `__pycache__` afterward; a same-size edit restored
  within one second can otherwise reuse a stale `.pyc`.

## CI workflow

`.github/workflows/ci.yml` contains these jobs, all but the last in parallel:

1. **Ruff quality** — lint and format check on the newest supported Python.
2. **Runtime budgets** (3.11 and 3.14, one job each) — the tests marked `runtime_budget`
   (build-analysis, calibration, and extreme-input runtime checks), alone on their runner and
   without coverage instrumentation, so their wall-clock limits measure application runtime.
3. **Test shards** (3.11 and 3.14, two shards each) — the rest of the suite with the `web`
   extra, `-n auto -m "not runtime_budget" --shard K/2`. `--shard K/N` (`tests/conftest.py`)
   keeps the tests whose id's CRC-32 falls in shard K, so every machine agrees, every test
   runs in exactly one shard (`tests/test_suite_shards.py`), and the shards are about the same
   size. The 3.14 shards record coverage (`COVERAGE_FILE=coverage-shard-K.data`) and upload it.
4. **Coverage** — combines the two 3.14 shards' data (`coverage combine`) and enforces the 90%
   gate.

A runner has four cores, each about four times slower than a recent laptop's, and its speed
varies about twofold between runs. Before the split, each test job ran the budget step (7 to
17 minutes) and then the whole suite (up to 30 minutes) and took up to 48 of its 60 minutes
(December 2026); a shard has a 45-minute limit and a budget job 30.
5. **Build and smoke distributions** — build, inspect, install, smoke, and upload
   artifacts after the other jobs pass. The smoke test installs the wheel without the `web`
   extra, so it also proves the core install: the CLI and wizard work, and `filter-calc web`
   prints the install hint and exits with status 1.

Why only two Python versions: the code is pure Python, so version breakage comes from the
oldest release (a missing standard-library feature) or the newest (a behavior change). The
earlier matrix ran the coverage suite on 3.10 through 3.13 plus a separate core-install job,
about 23 minutes per run, and every failure it caught was on the oldest version, the
newest, or all of them. The full policy is in
[Supported Python Versions](code-standards.md#supported-python-versions).

Locally the whole suite runs in one pass (`-n auto`); `--shard` is for CI.

Why coverage runs once, on the newest version: line coverage measures the code, not the
interpreter, so measuring it on every version repeats the same result. On Python 3.12 and
later, coverage.py can trace through `sys.monitoring`, which costs far less than its older
tracer; `[tool.coverage.run] core = "sysmon"` in `pyproject.toml` makes that explicit, so a
conflicting setting fails loudly instead of quietly slowing the job. Under the older tracer,
each coverage job took 11 to 19 minutes, against about 5 minutes for the suite without
coverage. A separate core-install job is unnecessary because
`tests/test_web_optional_import.py` blocks the web packages inside the normal suite, and the
wheel smoke test checks a real install without them.

The workflow uses read-only repository permissions and cancels an older in-progress run
for the same ref. Third-party actions are pinned to full commit SHAs, with the release
in a trailing comment; when updating an action, change the SHA and the comment together. It performs CI and artifact upload; it does not deploy a release.

## Troubleshooting

- If imports resolve to the wrong checkout, use `uv run python -c 'import filter_lib; print(filter_lib.__file__)'`.
- If coverage is unexpectedly low, confirm the command includes `--cov=filter_lib` and
  that tests are not being run from an installed copy outside the checkout.
- If a failure appears only under one Python version, reproduce with `uv run --python X.Y
  --locked ...` before changing compatibility code.
- If a Textual pilot hangs, run the single pilot with `-vv -s` and inspect worker
  completion/state revisioning; do not replace it with arbitrary sleeps.
