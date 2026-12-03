# Codebase Summary

**Last updated:** December 3, 2026
**Version:** 3.1.0

RF Filter Calculator is a Python 3.11+ command-line, Textual TUI, and local web application for
synthesizing lowpass, highpass, and coupled-resonator bandpass LC filters. The current
design explicitly separates calculated values, selected physical parts, estimated loss,
and simulated build behavior.

## Current status

- More than 10,000 collected pytest cases
- 90% minimum coverage enforced in CI
- Ruff lint and format gates
- Full suite on the oldest and newest supported Python (3.11 and 3.14)
- Wheel and source-distribution inspection plus installed-wheel smoke test
- One required runtime dependency, Textual; the optional `web` extra adds FastAPI, uvicorn,
  Jinja2, and python-multipart for the browser UI

## Entry points

- Installed command: `filter-calc` → `filter_lib.cli:main`
- Source shim: `filter-calc.py`
- No arguments: launches `filter_lib.wizard.FilterWizardApp`
- `filter-calc web`: `filter_lib/cli/web_cmd.py` serves `filter_lib.web.create_app` with
  uvicorn
- Version: dynamically read from `filter_lib.__version__`

## Package layout

```text
filter_lib/
├── cli/            argparse setup, category handlers, mode validation, web launcher
├── design/         shared request → synthesis → part resolution → build → render/export
├── lowpass/        LP public calculations, transfer, and display facades
├── highpass/       HP public calculations, transfer, and display facades
├── bandpass/       calibrated Top-C synthesis and independent verification
├── shared/         realization, solver, build analysis, outputs, parsing, plots
├── wizard/         Textual screens, state, calculation workers, exports
└── web/            FastAPI app, form parsing, bounded execution, SVG plot, templates
```

### Design service

`filter_lib/design/` is the orchestration every surface calls; see
[system-architecture.md](system-architecture.md#shared-design-service) for why.

- `design_request.py` — `DesignRequest` (synthesis inputs; the part policy: `eseries`,
  `allow_sub_pf`, `capacitor_grade`, `capacitor_tolerance_pct`, `stray_capacitance_f`,
  `coupler_parts`, `inductor_suggestions`, `build_inductors`; the build settings `realization` and the
  `run_build_analysis` switch) and the cross-field rules every surface enforces. `band` names a
  band preset, one complete frequency method: with it every frequency field is `None`, and
  synthesis derives its targets without writing them back. `end_coupling` (band-pass `auto`,
  `series` or `tapped`) is a design input, not part policy: it changes the calculated design,
  needs no E-series and applies to every output
- `design_result.py` — `DesignResult`: the request, the result dict, the resolved `parts`
  (`ResolvedParts`; `match_policy` is a property of it), the optional build analysis, the
  band-pass `coupling_advice`, the band-pass `loss` figures with the parts and the verdict's
  `findings`; only `design()` builds one
- `buildability.py` — the buildability verdict: `collect_findings` (called by `design()` after
  the build) reads the parts, the calculated design's checks and the build into ordered
  `Finding`s (because, missed limit, not checked, assumes; one line per cause, its parts
  merged); `buildability_verdict(outcome, options)` adds the document's own lines (the CSV
  hint, a raw table without a build) and picks the headline by precedence. The band-pass loss
  limit (1.5 dB) reads the build's loss when the build gave every resonator a Q (an entered
  inductor Q, a resonator Q, or each coil's stated Q; a build that cannot settle it is "not
  checked", never replaced by the rows), else the stated-Q rows of `DesignResult.loss`; the
  build lines come from each case's single
  classification in `shared/build_limits.py`. It never selects a part, and an unknown part
  state raises
- `buildability_text.py` — every headline, line and hint of the verdict (`HEADLINES`, the
  `*_LINE` constants and `*_line` builders, `control_hint`)
- `coupling_advice.py` — `advise_coupling`: when a band-pass coupling capacitor has no part of
  1 pF or more available (a capacitor T counts when its tanks keep a demonstrated fit), the tank
  inductance closest to the design's whose rerun gives every coupler catalogued parts and has
  a qualifying inductor suggestion, naming the part the rerun's build uses, if any; each trial
  reruns `synthesize` and `resolve_parts` with the printed value read back and every option
  kept (with suggestions off, a second `resolve_parts` with them on checks that one qualifies)
  (at most
  `MAX_COUPLING_ADVICE_TRIALS`, polling `should_cancel` between them); the trials spend the
  design's calibration budget and the search stops, saying so, when it runs out
- `design_service.py` — `design(request, should_cancel=None)` and `synthesize()`;
  synthesis, part resolution and the build poll `should_cancel` and stop with
  `DesignCancelled`. `design()` makes the design's one `CalibrationBudget`
  (`shared/calibration_budget.py`) and passes it to synthesis and the advice
- `preset_targets.py` — a band preset's ladder cutoff (`ladder_cutoff_hz`: the Butterworth and
  Bessel level ratio, the Chebyshev ripple edge), the ladder mask check
  (`ladder_mask_containment`) and the band-pass starting estimate (`prototype_half_power_fbw`)
- `part_resolution.py` — `resolve_parts` (from a request) and `resolve_parts_for` (explicit
  settings, for a hand-made result) choose every capacitor and each inductor's suggestions
  and build part once; `resolve_match_policy` is the one place a request's part policy becomes
  a `MatchPolicy`. For band-pass with standard values it chooses the couplers between
  resonators and the ends together (`_resolve_couplers`: T candidates, tapped pairs and the
  joint chain search, judged by `tank_fit_model`) before it sizes the tanks with the chosen
  Ts' and tapped ends' loading. The only caller of a part selection function
- `inductor_option_inputs.py` — wizard and web labels, choices, and help for **Inductor
  suggestions (table detail)** and **Inductors in the build**
- `coupler_option_inputs.py` — the label, choices and help of **Coupler parts**
  (`--coupler-parts`) for the CLI, wizard and web, and its band-pass-only message
- `end_coupling_option_inputs.py` — the same for **End coupling** (`--end-coupling`)
- `capacitor_policy_inputs.py` — wizard and web labels, help, and field parsers for the
  capacitor grade, tolerance override, and stray
- `render_options.py`, `render.py` — `RenderOptions` and `render_lines` for table, quiet,
  JSON, and CSV (each with its verdict, values only without one); shared surface messages such
  as `BUILD_NEEDS_ESERIES_MESSAGE` and the control labels other texts name
  (`ESERIES_OPTION_LABEL`, `RAW_UNITS_LABEL`, `BUILD_OPTION_LABEL`). `RenderOptions.detail`
  (last field) picks the table's level, the summary or the full report, and `full_report()`
  gives a table's full-report options; `render.MORE_DETAIL_LINE` ends the summary, and
  `render.BUILD_TARGET_NOTE` is the wizard's line before a build at both levels
- `export.py` — `export_spice`, `export_response_data`, and `response_series`
- `option_applicability.py` — the one rule for which output and build options apply to a set of
  choices (`inapplicable_options`, `option_reason`, `require_applicable`) and which a
  download or saved file uses (`document_options`, `DOCUMENT_FORMATS`, `document_reason`,
  `RESPONSE_DOCUMENTS`), with the reasons the wizard and web show next to a disabled control
- `q_reference_frequency.py` — label, help, and parser for the build simulation's
  "Frequency at which the Q values apply", shared by the wizard and web
- `inductor_q_option_inputs.py` — the label, choices and help of **Inductor Q from**, the
  wizard and web control beside **Inductor Q** that the CLI spells `--inductor-q stated`

The CLI maps its flags in `cli/design_output_args.py`; the wizard maps `FilterState` in
`FilterState.to_design_request` and `to_render_options` (`wizard/state_design_inputs.py`).

### Web UI

- `app.py` — app factory, lifespan-owned calculation pool, error handlers, headers
- `form_parsing.py`, `build_form_parsing.py`, `form_values.py` — form fields to request,
  options, and build configuration; refuses an option the shared rule disables
- `option_states.py` — the shared applicability rule tabulated for the page's script
- `download_inputs.py` — `download_fields`: the result's snapshot plus each disabled
  control's visible value that applies to the download
- `execution.py` — bounded pool with timeout and cancellation
- `request_guard.py` — same-origin and Host check applied to every request
- `routes_pages.py`, `routes_design.py`, `routes_export.py` — page, design, and download
  routes; a table result renders both levels from one outcome (`full_report` beside
  `output`, shown in a closed **Full report** section)
- `svg_plot.py` — SVG response chart
- `templates/`, `static/` — Jinja2 partials, tokens and stylesheet, vendored HTMX with its
  license

### Lowpass and highpass

Lowpass calculation functions return `(capacitors, inductors, order)` and highpass ones
`(inductors, capacitors, order)`. Shared
strategy modules provide prototype scaling and analytic magnitude responses. Supported
topologies are Pi and T; supported response types are Butterworth, Chebyshev, and Bessel.

Chebyshev g-values are computed from formula for ripple in `(0, 3]` dB. With equal source
and load terminations, Chebyshev order must be odd. The LP/HP cutoff is its ripple-band
edge, while the −3 dB crossing lies beyond it.

### Bandpass

Bandpass supports Top-C series coupling only. The engine:

1. computes the prototype and initial coupling values;
2. calibrates tank frequency and synthesis fractional bandwidth against a passive nodal
   circuit;
3. independently verifies both −3 dB skirts and response shape;
4. returns requested, internal-synthesis, Q-model, and validation metadata.

`bandpass/response_verification.py` decides the response check: up to
`BANDPASS_TESTED_FBW_MAX` (25% FBW) the design's own checks give `validated`, or
`not_confirmed` with `failed_checks` (`single_passband`, `outer_edges`, `passband_shape`,
`ripple`, `near_stopband`); above it the status is `outside_tested_range` and only the checks
that observe the circuit directly (one passband, its outer edges) are judged.
`bandpass/response_check_text.py` words each failed check from its own measurement; the table
header (`display.response_check_lines`) and the warnings use it.

`bandpass/model_diagnostics.py` owns the loss figures of the calculated circuit under one
uniform-Qu model (one series resistance per tank inductor at f₀): the Cohn comparison, the Qu
needed for 1, 2 and 3 dB of added loss (`qu_needed`, a checked bisection), the stated-Q scenario
rows and the Qu for the loss limit (`loss_figures`, from the parts, stored on
`DesignResult.loss`). `bandpass/loss_display.py` renders the table lines and JSON
`stated_q_loss`.

`bandpass/display.py::format_table_lines` renders the band-pass full report and
`bandpass/summary_display.py::format_summary_lines` its summary: the same header rows,
verdict, warnings and topology, then one parts-list row per capacitor and one for the
resonator inductors, each capacitor's use text from `display.capacitor_use` (shared with the
full report's `Use:` lines), then the loss at f₀ (`loss_summary_text`), the rejection at the
harmonics (`rejection_summary_text`) and the coupling advice (`advice_summary_text`).

Each end is a series capacitor or a tapped divider (`--end-coupling`;
`shared/end_coupling.py` holds the choices, the 1 pF `auto` threshold and the one reader of a
result's end capacitors, `end_capacitor_items`). `bandpass/tapped_end.py` is the divider rule,
its existence test and its messages; synthesis solves it at every calibration trial with
each end's kind frozen. `bandpass_design._calibrate_ends` decides: `series` and `tapped` freeze
both ends, `auto` calibrates the series design and calibrates again with tapped ends only where
its end capacitor is below 1 pF, keeping the series design (with a warning) when the tapped one
fails. A tapped result carries `c_tap_in`/`c_tap_out` beside `c_end_in`/`c_end_out`, and every
band-pass result an `end_coupling` record.

A band preset takes its own path, `bandpass_design.calculate_bandpass_preset`: it calibrates the
outward crossings of the passband limit onto the preset's mask, checks the lowest gain over the
whole mask, and on a miss tries the bounded remedies of `bandpass/preset_containment.py` (edge
headroom, then a smaller internal ripple for Chebyshev), each trial one calibration from the
design's budget. The result's `band_preset` record carries the mask check and the remedy; the
response check still reports the shape.

The 224-cell support study (1% to 25% FBW) and the band-pass preset cells are encoded in tests
(`tests/test_netlist_simulation.py`, judged by `tests/bandpass_response_oracle.py`), but every
generated design carries its own `response_validation_status`. Bessel's flat-delay property applies only to the
lowpass prototype; transformed HP/BP phase is not claimed without external verification.

## Physical-part realization

`shared/eseries.py` supports E12, E24, and E96 standard capacitor values. The series name
gives values per decade, not tolerance. Each capacitor gets one choice by its worst case
within tolerance (`shared/capacitor_choice.py`): the single part or parallel pair whose
interval (nominal ± tolerance, plus the assumed stray for a pair) ends closest to the target,
a pair only when it is at least 0.5 percentage points better. Tolerances come from the sourced
grade table (`shared/capacitor_grades.py`, `capacitor_grade_data.json`); a value the table
does not list keeps the nominal rule (single within 1%, else a pair) and is marked
`tolerance_not_sourced`. Both rules choose from `eseries.capacitor_candidates`: the series from
1 pF up and the sourced fine steps 0.5–0.9 pF below it. Below 1 pF no part is chosen unless
`DesignRequest.allow_sub_pf` (`--allow-sub-pf`, wizard/web **Allow capacitors below 1 pF**) is
set; the warning names that option. Below 0.5 pF no part is chosen at all
(`below_smallest_sourced_value`). A value without a sourced part varies by the larger of its
grade floor and the assumed percentage (`capacitor_choice.capacitor_tolerance_pf`); when the
floor is at least the value its tolerance is unavailable (`ESeriesMatch.tolerance_unavailable`)
and the build holds it fixed.

Inductors are not E-series matched. Each inductor gets inductor suggestions
(`shared/inductor_suggestion.py`): one record for every kind, listed in the fixed order
toroid, air coil, chip, each with an error budget, or the limit that failed for that kind.
Toroid windings come from primary-sourced T25-6, T50-2, and T68-2 entries
(`toroid_selection.suggest_toroids`); other vendored legacy records remain inspectable but
are not eligible. Selection checks frequency guidance, whole-turn error within the `A_L`
tolerance, and winding capacity; it does not check RF Q, SRF, core loss, saturation,
heating, or power. Chip inductors and catalog air-core coils come from the packaged sourced
catalog (`chip_inductor_data.json`, schema 2: each family names its kind and each tolerance
code its unit, percent or nH; `chip_selection.suggest_catalog_parts(kind, …)`), screened by
`srf_screen.py` over the design's check window for SRF drift and a henry-based worst case
against the target, an absolute code compared exactly. VHF toroids and hand-wound air coils
carry the exclusion texts worded in [component-data-sources.md](component-data-sources.md);
the hand-wound text appears only when no catalog air coil is packaged.

`design/part_resolution.py` resolves all of it once per design into
`shared/resolved_parts.py::ResolvedParts` (keyed by circuit element name: `C1`/`L1`, band-pass
`CT1`/`LT1`/`CK1`/`CIN`/`COUT`, a tapped end's parts `CIN1`/`CIN2`), including the part the
build uses for each inductor
(`--build-inductors`). Every output, both SPICE decks and the build read it.

A band-pass design with standard values also sizes each tank as a fixed part plus a sourced
trimmer (`ResolvedParts.tanks`): `shared/tank_trimmers.py` (`size_tanks`: the need from every
branch at the node at its extreme corners, `trimmer_range_f` under the trimmer's series
inductance, the ranked splits), `shared/tank_susceptance.py` (a tank node's driving-point
admittance with the other tank nodes shorted and the ports at their resistance),
`shared/trimmer_data.py` + `trimmer_data.json` (the evidence page's per-part trimmer table and
the Knowles appendix, `component-data-sources-knowles-trimmers.md`) and
`bandpass/trimmer_display.py` (the Tank Trimmers and Coupling Advice sections, the JSON objects
and CSV columns).

Before the tanks are sized, each coupler between resonators is built as its direct part or a
capacitor T (`--coupler-parts`): `shared/coupler_tee.py` (T candidates, their exact worst case
and tank loading, the end-tank filter and the cut, `tee_parts_text`),
`shared/coupler_chain.py` (`select_chain`, the joint choice over the chain of couplers so every
tank keeps a fit), `shared/tank_trimmers.py::TankFitModel` (the exact fit test the search asks,
built from the same sizing) and `bandpass/coupler_display.py` (the T's standard-values lines
and notes, the JSON `coupler_parts` object and the `Coupler*` CSV columns). `ResolvedParts`
holds the result: `couplers` (`CouplerRealization`), which the outputs and the verdict read;
`tank_plain_choice()` (`TankPlainChoice`), a tank beside a T's plain part for its value net of
what the T adds; and `coupler_parts()`, which parts a coupler has, whether they are catalogued
and whether its tanks fit, for the coupling advice.

The ends join the same search as its first and last positions: `shared/tapped_end_parts.py`
lists a tapped end's catalogued pairs with the exact worst case of the external Q they give
and their loading of the end tank, and scores a series end's plain choice the same way (the
20% end limit, plan decision PD24). `ResolvedParts.ends` (`EndRealization`; `end()`,
`tapped_end()`) holds each end's kind, its pair or none, and its worst case;
`bandpass/end_display.py` renders a tapped end's standard-values lines, the JSON `end_parts`
object and the end rows' CSV columns. Tank sizing takes a tapped end's loading as one branch
(`size_tanks(…, ends=)`, `EndLoading`).

`--coupler-parts adjustable-tee` and `--end-coupling adjustable-tapped` put a trimmer in a T's
or a tapped end's part to ground: `shared/adjustable_parts.py` lists each coupler's adjustable
Ts and each end's adjustable ends, sized so the trimmer's range holds its whole travel over
every corner of the other parts, and they join the same search first, with the fixed options as
substitutes (`CouplerRealization.adjustable`, `EndRealization.adjustable`;
`ResolvedParts.adjustable_tee()`, `adjustable_end()`). When a coupler or end misses its limit,
`part_resolution._adjustable_offers` searches, once per design and never in a coupling-advice
trial, whether an adjustable option fits (`ResolvedParts.offers`), which the verdict offers.
`bandpass/trimmer_display.py` renders the Adjustable Coupling section and the trimmer
records, `bandpass/coupler_display.py` and `bandpass/end_display.py` the rows.

## Build simulation

`--sim-build` (user-facing name: build simulation) creates a named circuit from the chosen
parts in `DesignResult.parts`: standard capacitors, the inductor suggestion each inductor's
`--build-inductors` choice picks, and explicit exact-value fallbacks ("calculated value
used", with the reason). Optional inputs add:

- separate simulation source and load resistances;
- capacitor and inductor tolerances;
- inductor/capacitor Q at the frequency where the Q values apply (or each built inductor's
  stated minimum Q);
- fixed tolerance cases (all low, all high, each part low and high alone);
- repeatable extra random tolerance cases;
- the initial number of frequency points, with bounded automatic measurement refinement.

A band-pass tank with a trimmer is its fixed part, the assumed stray and the trimmer
(`CTRIM_CT<i>`, carrying its series inductance). `shared/tank_tuning.py` sets each trimmer so
its node's susceptance matches the calculated design's at the tank frequency, in the nominal
build (and so the chosen-parts deck) and again in every tolerance case, which keeps both its
untuned and its tuned response (`ScreeningCase.tuning`; `BuildAnalysisResult.tuned_metric_summaries`).
A coupler built as a capacitor T is its arms `CK<i>A`, `CK<i>B` and shunt `CK<i>G` on a new
junction node, with the fixed junction stray `CSTRAY_CK<i>G`
(`component_realization.realize_coupler_tee`). A tapped end is its two parts `CIN1`/`CIN2`
(`COUT1`/`COUT2`) with the port at the tap (`component_realization.realize_tapped_part`); with
no catalogued pair it holds the calculated values in every case. An adjustable T or end adds
its trimmer `CTRIM_CK<i>` or `CTRIM_CIN`/`CTRIM_COUT` (`realize_adjustable_tee`,
`realize_adjustable_end_part`); `shared/coupling_tuning.py` holds their targets (a T's transfer
susceptance, the port-delivered loading of an end) and knob solves, and
`tank_tuning.tune` sets the coupling knobs, then the end knobs, then the tanks
(`TuningPlan.couplers`, `ends`, `trimmers`), recording each `TrimmerSetting`'s `role` and
residual. Each part's extra random draws come from its own generator, seeded with the seed and
its name, drawn as each case is asked for (`tolerance_screening.iter_case_factors`), and
`run_screening_cases(…, hold=)` holds named
parts at nominal. `shared/build_limits.py` judges every case once, after retuning: against Z
(10% of the reference: a band-pass design's edges and bandwidth, a ladder's calculated design's
own −3 dB cutoff as the build measures it, `BuildAnalysisResult.calculated`), a split passband,
a clamped trimmer and, with a band preset, the sourced band against the case's reference peak
(no allowance); each case is a failure, not checked or met, and the verdict and the build JSON
(`limits`, `build_limits`) read that classification. `shared/build_response.py` measures, per
case, the preset band's edge gains, its refined minimum and its lowest interior minimum
(`measure_mask`, `band_minimum`). With
`--inductor-q stated`, `build_loss_models.stated_inductor_qs` gives each inductor its build
pick's stated minimum Q, or the reason it stays lossless.

The AC nodal solver reports transducer power gain and uses scale-normalized log-polar
admittances. LP/HP output reports a category-appropriate cutoff; BP reports lower and
upper edges, center, and bandwidth. Tolerance cases show spread; they are not yield,
probability, guaranteed worst case, or measured performance. Bandpass text uses the table
part names via `circuit_display_names.py`; SPICE and JSON keep `CT1`/`LT1`/`CK1`/`CIN`/`COUT`.

Response accuracy owners are [build_response.py](../filter_lib/shared/build_response.py),
[response_refinement.py](../filter_lib/shared/response_refinement.py), and
[model_diagnostics.py](../filter_lib/bandpass/model_diagnostics.py). The
[user guide](user-guide.md#interpreting-response-measurements) explains convergence, region
selection and model-comparison limits; [accuracy tests](../tests/test_response_accuracy.py)
provide independent circuit evidence.

## Output surfaces

| Surface | Notes |
|---|---|
| Table | Two levels (`--detail`): the summary (default; header, verdict with counts, warnings, circuit, one row per part, optional plot and build summary) or the full report (every verdict line, component tables, standard-value choices and rules, part details, the whole build simulation) |
| JSON | Strict finite JSON with explicit requested/calculated/nominal/simulated semantics |
| CSV | Quoted rectangular component rows; each inductor's best suggestion (`InductorKind`, part, SRF basis, `InductorBudget*` and the `Toroid*` columns) |
| SPICE | Generic deck (`exact` calculated values or `nominal-build` chosen parts) from the shared named circuit; BP decks add a `* names:` map |
| Plot data | Shared JSON/CSV response schema; analytic LP/HP, nodal BP |
| Wizard save | Component export plus independent optional response-data sidecar |
| Web UI | The CLI's text in the page (a table's summary, then its full report in a closed section), optional SVG response graph, and downloads byte-identical to the CLI |

Unsupported option/output combinations are rejected by the CLI rather than silently ignored.
Examples include E-series flags (and `--allow-sub-pf`, `--coupler-parts`) with
raw/quiet/plot-data/exact-SPICE output, `--inductor-suggestions full`/`compact` and `--detail full` outside table mode, and `--build-inductors`
without a build or chosen-parts deck. The wizard and web disable the matching
controls, with the reason, from `design/option_applicability.py`. `--end-coupling` changes the
calculated design, so every output accepts it; only `--explain` refuses it.

## Important shared modules

### Input and output

- `parsing.py` — frequency, impedance, and inductance parsing
- `cli_argument_parsers.py`, `cli_*_validation.py` — reusable CLI contracts
- `formatting.py` — finite SI/scientific rendering
- `strict_json.py` — non-finite-tree rejection and JSON serialization
- `display_common.py`, `lp_hp_display.py` — common table/JSON/CSV presentation; the LP/HP
  full report (`render_results_lines`) and summary (`render_summary_lines`)
- `report_detail.py` — the table's levels: `DETAILS`, `DEFAULT_DETAIL` (`summary`),
  `DETAIL_FLAG`, the labels `FULL_REPORT_LABEL` and `SUMMARY_LABEL`, and the `--detail` help
- `summary_display.py` — the summary's parts list shared by every category: `PartRow`, the
  heading, the calculated-value column, and each inductor's use text (the part the build used,
  or the calculated value)
- `build_output_formatting.py` — the build simulation block at each level:
  `format_build_analysis_block` (full report) and `format_build_summary_block` (the ideal and
  chosen-parts rows, the calculated-value fallback note and the tolerance spread)
- `buildability_display.py` — the buildability verdict as the table block after the header
  (`Verdict:`), the JSON `buildability` object and the three trailing CSV columns
  (`VERDICT_CSV_HEADER`)
- `display_helpers.py` — shared `SECTION_RULE`, E-series section heading/note, and `Use:` rows
- `inductor_display.py` — the Inductor Suggestions table section (every kind, the error budget
  line, the reasons a kind has none), the `inductor_suggestions` JSON object, and the CSV
  columns; shared by every surface
- `toroid_display.py` — the toroid-specific title, detail lines, preamble, JSON build record and
  CSV columns
- `chip_display.py` — a catalog part's (chip inductor's or catalog air coil's) title, detail
  lines, preamble, JSON build record and CSV columns (`Chip…`, `AirCoil…`)
- `circuit_display_names.py` — maps bandpass circuit names to table names (CT1→Cp1, CK1→Cs12,
  CIN→Ce_in, CIN1→Ce_in1) for readable text and the SPICE `* names:` comment
- `band_presets.py` + `band_presets.json` — the band presets: the packaged band edges and their
  sources (checked against `docs/component-data-sources-band-edges.md`), the mask and
  passband-limit rule, the mask-check record, the header lines, the CLI help and the wizard and
  web choices. No code names a band; a preset, and a rule such as the 60 m allocation, is data
- `response_export.py` — standalone response schema

### Mathematics and circuits

- `lp_hp_base_calculations.py` — shared ladder denormalization
- `chebyshev_g_calculator.py` — formula-based prototypes
- `numeric.py` — log-domain finite-result helpers
- `physical_input_limits.py` — accepted component-Q, port-resistance and stray-capacitance
  ranges, with the reasons for them
- `packaged_data.py` — the one loader for packaged JSON data files (schema version,
  non-finite numbers) and their field guards (HTTPS URLs, guarantee types, printable text)
- `circuit_model.py`, `circuit_builders.py` — named passive networks; each element carries its
  own tolerance and a `fixed` flag for assumed parasitics
- `branch_admittance.py`, `nodal_solver.py`, `decimal_nodal_solver.py` — stable AC solver
  and its high-precision fallback
- `response_measurement.py` — cutoff/passband measurements
- `response_refinement.py` — mesh refinement of a response; for band presets also
  `outward_crossings` (the outermost crossings of a level, each checked by
  `slope_falls_outward`) and `refine_minimum` (the lowest gain over a band, every local minimum
  refined)
- `calibration_budget.py` — `CalibrationBudget`: the 40 band-pass calibrations a design may run,
  shared by its preset remedies and its coupling advice; `CalibrationLimitReached` is its own
  outcome, never a solver failure

### Realization and analysis

- `component_realization.py`, `nominal_realization.py` — chosen parts with their own
  tolerances, the fixed `CSTRAY_<part>` stray across each pair, and each catalog part's `L0`
  with its fixed `CSELF_<inductor>` self-capacitance
- `capacitor_grades.py`, `capacitor_choice.py` — the sourced grade table and the worst-case
  capacitor choice
- `inductor_suggestion.py` — the suggestion record for every kind (`InductorSuggestion`,
  `KindSuggestions`, `ErrorBudget`), the kind order, option values, exclusion texts, and CLI help
- `resolved_parts.py` — `ResolvedParts`, `InductorParts`, `CouplerRealization`,
  `EndRealization` and `CouplerParts`, the parts every output reads
- `coupler_tee.py`, `coupler_chain.py`, `tapped_end_parts.py` — capacitor-T coupler candidates,
  tapped-end pairs and the end limit, and the joint choice of couplers and ends (see
  [Physical-part realization](#physical-part-realization))
- `adjustable_parts.py` — adjustable-T and adjustable-end candidates and their sizing
- `coupling_tuning.py` — the coupling and end targets, the knob helpers the tank tuner shares,
  and the closed-form and numeric knob solves
- `end_coupling.py` — the `--end-coupling` choices and the readers of a result's end
  capacitors and their kinds
- `toroid_core_data.py`, `toroid_inductance.py`, `toroid_selection.py`, `toroid_wire.py`
- `srf_screen.py` — the SRF screen every kind with a checked SRF uses: part model (`L0`,
  `C_self`), check window, drift and henry-based budget, allowance range, qualified range
- `chip_inductor_data.py`, `chip_selection.py` — the packaged catalog of chip inductors and
  catalog air-core coils, and its one selector for both kinds
- `cancellation.py` — `DesignCancelled` and the cancellation check that synthesis, part
  resolution and the build poll
- `build_loss_models.py`, `tolerance_screening.py`, `build_analysis.py`
- `tank_tuning.py` — the ordered tuning plan (coupling knobs, end knobs, tanks) and the tank
  trimmer solve
- `build_limits.py` — every build case against the build limits (Z, the preset band per
  case), classified once
- `build_output*.py`, `spice_export.py`

## Wizard structure

The wizard uses independent Textual screens:

```text
Welcome → Lowpass/Highpass/Bandpass form → Output options → Results
```

The lowpass and highpass forms are one `screens/ladder.py::LadderScreen`; each subclass sets
only its title, Bessel and topology labels, and default topology.

`FilterState` is the single state owner and holds each control's visible value;
`state_design_inputs.py` (`DesignInputsMixin`) decides from the shared rule what the result and
each saved file use. Calculation workers publish through revisioned outcomes so an
older/cancelled worker cannot replace a newer result. Results are not exportable while pending
or after failure. Component format selection and response-data sidecar selection are separate.
A table result carries both levels (`output_text`, `full_output_text`); the Results screen
opens on the summary, and `F` or its detail button switches level (`screens/results.py`).


## Package and repository files

- `pyproject.toml` — setuptools build, dynamic version, dependency and tool settings
- `uv.lock` — locked resolution
- `.github/workflows/ci.yml` — Ruff quality, oldest/newest Python test jobs, packaging/smoke job
- `filter_lib/shared/toroid_core_data.json` — packaged toroid data
- `filter_lib/shared/capacitor_grade_data.json` — packaged capacitor grade table (evidence in
  `docs/component-data-sources.md`)
- `filter_lib/shared/chip_inductor_data.json` — packaged inductor catalog (the evidence page's
  "Recommended catalog" and the catalog rows of its inductor-family appendix)
- `filter_lib/shared/band_presets.json` — packaged band presets (the band table and source index
  of `docs/component-data-sources-band-edges.md`, `tests/test_band_presets_data.py`)
- `tests/band_preset_oracle.py` — an independent design and check of preset filters; the preset
  cells of `tests/fixtures/buildable_matrix_expectations.json` take their expected outcomes
  from it
- `tests/bandpass_loss_oracle.py` — an independent circuit for the band-pass Qu needed and the
  stated-Q rows; `tests/build_limits_oracle.py` — each build case rebuilt and judged against
  the build limits with its own landmark searches
- `filter_lib/wizard/styles.tcss` — packaged wizard stylesheet
- `filter_lib/web/templates/`, `filter_lib/web/static/` — packaged web templates and assets
- `tests/wheel_smoke.py` — isolated installed-wheel smoke check
- `tests/fixtures/hf_baseline.json`, `tests/fixtures/hf_baseline_allowed_changes.json` — the HF
  baseline corpus and its list of permitted changes (`tests/hf_baseline_tool.py`)
- `plans/` — ignored implementation work records when a broad change needs a plan

## Engineering boundaries

- Numerical representability is not physical buildability.
- Ideal responses omit layout, package parasitics, transmission-line effects, and
  component self-resonance.
- Q-based loss uses a stated-frequency constant series-resistance model.
- Inductor suggestions are buildable options, not RF/power suitability claims.
- Generic SPICE decks need simulator- and component-model-specific refinement for final
  hardware prediction.
- A VNA measurement of the assembled filter remains the acceptance test.

See [system-architecture.md](system-architecture.md) for data flow,
[testing.md](testing.md) for gates, and
[caveats-and-known-issues.md](caveats-and-known-issues.md) for practical limitations.
