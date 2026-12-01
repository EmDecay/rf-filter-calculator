# Project Changelog: 3.0.0, Continued

The 3.0.0 entry of the [Project Changelog](project-changelog.md), which lists every page,
continues here.

## 3.0.0 — 2026-12-01 (continued)

### Band-pass response check up to 25% fractional bandwidth

- **Changed (breaking): the response check's range and statuses.** The fixed 10% ceiling is
  replaced by the tested range, up to 25% fractional bandwidth (`BANDPASS_TESTED_FBW_MAX`, which
  replaces `BANDPASS_EDGE_CALIBRATION_FBW_MAX`). Within it each design's own checks decide:
  `response_validation_status` is `validated` when every check passes, otherwise
  `not_confirmed`, with the failed checks in `synthesis_validation.failed_checks`
  (`single_passband`, `outer_edges`, `passband_shape`, `ripple`, `near_stopband`). Above 25% it
  is `outside_tested_range`: the passband shape is not checked, while a response above −3 dB in
  separate ranges is still reported. `outside_validated_envelope` is removed, with no alias.
  `synthesis_validation` gains `within_tested_range`; `validation_limits` is unchanged, and no
  limit is loosened.
- Designs from 10% to 25% that pass every check are now `validated`: for example a 20%
  four-resonator Bessel band-pass (shape error 0.167 dB) and the `6m` (13.1%) and `70cm`
  (11.7%) band-pass presets at 0.1 dB. The 17 not-confirmed cells of the 1–10% study keep their
  outcome, now named `not_confirmed`.
- **Fixed: the Chebyshev ripple check read low.** It measured only the sweep points inside the
  ripple band, so the band's edges (its lowest points) and its peaks fell between points: a 12%
  three-resonator design at 0.25 dB read 0.4457 dB, under its 0.45 dB limit, though the circuit
  is 0.4602 dB down at the upper edge. Both edges are now measured and every peak and trough is
  refined by golden section (the cancellation check is polled before each solve). Three 10%
  cells of the study (three and five resonators at 1 dB, seven at 0.5 dB) now miss the ripple
  limit by 0.006 to 0.021 dB, so the 1–10% study reads 103 validated, 20 not confirmed and 5
  rejected. `shared/response_refinement.py` makes `refine_extremum` public.
- Above the tested range JSON `shape_validated` and `stopband_samples_validated` are `null`
  (not checked; the measurements stay recorded), and the scope line under the table says which
  checks ran. Every band-pass `synthesis_validation` now carries `failed_checks` (empty when
  every check passed) and `within_tested_range`. A percentage just above a limit keeps the
  digits that put it there (`Fractional bandwidth 25.001% is above the 25%`), and a check's
  limit is printed in full when two decimals would round it.
- **The Response Check line explains itself.** Instead of `Not confirmed; see warnings below`,
  it lists each failed check on its own line with its measured figure and limit, for example
  `Passband shape not confirmed: shape error 0.51 dB (limit 0.30 dB)`, `Passband ripple not
  confirmed: ripple 0.46 dB (limit 0.30 dB, the requested 0.1 dB plus 0.2 dB)`, `Response just
  outside the passband not confirmed: 11.47 dB from the ideal response (limit 8.00 dB)` and
  `Single passband not confirmed: the response is above -3 dB in 2 separate ranges`. A check
  that passed is never named. Above the tested range the line reads `Not checked: passband
  shape. The bandwidth is wider than the range the calculator has tested (25%).`, on a line
  of its own. A preset's **Shape Check** uses the same lines (`Shape confirmed` when every check
  passes), so `--band 80m` band-pass reads `Mask met` with its shape and ripple lines.
- **Warnings.** One warning per failed check replaces the shared shape warning, which named the
  passband shape, ripple and near-stopband points together whichever had failed; the
  split-response warning starts with its check's text. The above-range warning starts at 25%
  and says the passband shape is not checked; the wizard's live hint names the 25% range. The
  coupling advice says when its rerun's passband shape is not checked.
- **Python API.** `bandpass/response_verification.py` gains the statuses (`VALIDATED`,
  `NOT_CONFIRMED`, `OUTSIDE_TESTED_RANGE`), the check names and `response_check_status`; the
  new module `bandpass/response_check_text.py` words each check; `bandpass/display.py` gains
  `response_check_lines`; `shared/band_presets.py` makes `header_line` public and drops
  `SHAPE_NOT_CONFIRMED_TEXT`; `input_validation` gains `fbw_tested_hint`.
- **Tests.** The band-pass matrix gains 96 cells at 15%, 20% and 25% (224 in all), each asserted
  check by check against `tests/bandpass_response_oracle.py`, which reproduces the column
  counts (15%: 9 pass, 19 miss a check, 4 rejected; 20%: 1, 26, 5; 25%: 0, 26, 6).
  `TestBandpassPresetAcceptance` covers every band-pass preset at 0.1 dB and 0.5 dB and with
  Butterworth and Bessel, plus the nine-resonator `70cm` cell whose remedies run out, asserting
  the edge gate, containment and the response check separately. The buildable acceptance
  matrix fixes its `response_check` outcomes.

### Buildability verdict

- **Added: every table, JSON and CSV result says whether the filter can be built** from the
  catalogued (sourced) parts, with one headline, first match first: "Cannot be built with
  catalogued parts", "Buildability was not checked: part selection is turned off", "Can be
  built with catalogued parts, but misses a limit", "Can be built with catalogued parts; some
  checks did not run", "Can be built with catalogued parts; every check the calculator runs
  passed". Under it, one line per cause (`Because:`), per missed limit with its value and limit
  or its count of cases (`Missed limit:`), per check that did not run with how to run it or why
  it cannot (`Not checked:`), and per assumption (`Assumes:`, never the headline). The table
  shows the block right after its header (`Verdict: …`); the wizard and web show the same bytes.
  Values only, SPICE and the response data carry none.
- **What it reads, available now:** capacitors with no part (below 1 pF without
  `--allow-sub-pf`, below 0.5 pF ever), a chosen part that is not in the sourced data (such as
  E96 0.50 + 1.02 pF), a capacitor whose tolerance cannot be given, a band-pass tank that no
  trimmer fits (with the plain choice the build then uses judged too) or whose fit is not
  demonstrated, an inductor with no qualifying part, and a forced `--build-inductors` kind
  without a part (the line says whether Auto has another kind's part); `--no-match`, `--raw`
  without a build, `--inductor-suggestions none` and `--build-inductors calculated` turn
  selection off, each named when several are; each failed response check and a preset's
  missed mask (a mask check stopped by the calculation limit gives its own reason); with
  `--sim-build`, a split passband (the response above its half-power level, 3 dB below the
  case's reference peak, in separate ranges, each case after retuning its trimmers) and a
  trimmer that cannot reach its setting. A split counts when the measurement converged or its
  last two refinement passes both found it (JSON `separate_ranges_held` on every build
  measurement); any other case that did not converge, or whose split is shown only with
  frequencies beyond the qualified range, is "Not checked". A build
  adds one "Not checked" line for the build limits not assessed yet (band-edge or cutoff
  displacement, a preset's band per case, band-pass loss), so no result reaches the last
  headline yet. Toroid windings, every trimmer's assumed series inductance
  and the assumed tolerances a trimmer fit rests on are listed as assumptions. An unknown part,
  response-check or mask state raises instead of passing.
- **JSON** gains a last key, `buildability`: `headline` (`cannot_be_built`,
  `not_checked_selection_off`, `misses_a_limit`, `some_checks_not_run`,
  `every_check_passed`), `headline_text` and `lines` (`kind`, `code`, `parts`, `text`).
  **CSV** gains three trailing columns, `Buildability`, `BuildabilityDesignLines` and
  `BuildabilityPartLines` (lines joined by ` | `); CSV, which cannot carry the build, says to
  choose Table or JSON for "Format" (`--format`) with `--sim-build` instead, with or without
  standard values.
- **Python API.** New modules `design/buildability.py` (`collect_findings`,
  `buildability_verdict`, `Finding`, `Verdict`), `design/buildability_text.py` and
  `shared/buildability_display.py`; `DesignResult.findings`; the formatters take `verdict=`.
  `design/render_options.py` holds the control labels other texts name (`FORMAT_OPTION_LABEL`,
  `ESERIES_OPTION_LABEL`, `RAW_UNITS_LABEL`, `BUILD_OPTION_LABEL`, which moves from the
  wizard), the flags gain constants (`FORMAT_FLAG`, `RAW_FLAG`, `NO_MATCH_FLAG`,
  `SIM_BUILD_FLAG`), `shared/eseries.py` gains `BELOW_FLOOR_STATUS` and
  `shared/toroid_selection.py` `SCREENED_CANDIDATE_STATUS`.
- **Tests.** `tests/test_buildability_verdict.py` (the truth table) and
  `tests/test_buildability_wording.py` (the wording checklist of `docs/code-standards.md` over
  every text). The buildable acceptance matrix fixes every cell's verdict, from the truth table
  applied to its other outcomes (`tests/buildability_oracle.py`; the tanks without a trimmer
  fit are checked against the tank sizing), and each build cell's split passbands, splits
  beyond the qualified range, trimmer clamps and unresolved cases; HP 450 MHz n = 9 T reports
  its split passband (18 of 21 cases).

### Capacitor-T couplers between resonators

- **Added `--coupler-parts auto|direct|tee`** (band-pass only; wizard and web **Coupler
  parts**: Auto, Direct part, Capacitor T, in the output options after the capacitor choices;
  web field `coupler_parts`). `auto`, the default, builds a coupler between resonators (Cs12 …)
  below 1 pF as a capacitor T and a larger one as its direct part; `direct` is the previous
  behaviour (one capacitor or a parallel pair; below 1 pF only with `--allow-sub-pf`, never
  below 0.5 pF); `tee` always builds a T. The end couplers are not affected. It follows the
  capacitor choices' rule: refused with `--no-match`, `-q`, `--raw` without the build,
  `--plot-data`, `--explain` and the calculated-values SPICE deck (disabled there in the wizard
  and web). Only band-pass has it: the web refuses the field on a ladder form, and a ladder
  `DesignRequest` with another choice than Auto is refused.
- **A capacitor T** is two equal arms (`CK<i>A`, `CK<i>B`) through a junction and a shunt
  (`CK<i>G`) to ground, each a catalogued single part of 1 pF or more (the shunt up to 10 nF),
  with the assumed junction stray `CSTRAY_CK<i>G` (the entered `--stray-capacitance`). Its Π
  equivalent (the Y–Δ transformation, [KENNELLY-1899](component-data-sources-band-edges.md#design-citations))
  is exact for ideal parts, so the calculated design does not change. Each T is scored by its
  exact worst case over both arms' and the shunt's tolerance ends and the stray from 0 to the
  entered value. Arms run from above twice the target to `max(10 pF, 4·Cs, 4·R)`, R the larger
  room of the two tanks beside it (owner decision PD22). Beside an end tank a candidate that
  cannot fit it is dropped; no candidate is dropped for being beaten in error and loading, since
  it can still win on the total shunt and the values. At most 48 are kept, an even spread along
  loading against error.
- **Chosen together with the tanks.** A T loads each tank beside it with its whole diagonal
  term over its corners, and tank sizing counts it. The couplers of a design are chosen
  jointly: every tank must keep a trimmer fit and no part may be held at its calculated value;
  then the fewest couplers built other than asked, the lower position, and the smallest worst
  case (leximin when no choice keeps every coupler within 10%), total shunt and values. A T
  that would leave a tank without a fit falls back to the direct part (in Auto, a fine-step part
  with `--allow-sub-pf`), and so does a T asked for a coupler no catalogued arm can exceed twice
  (above 5 nF). When no choice fits every tank, the search runs again without the end-tank
  filter (sound only while every tank must fit); if still none fits, every coupler keeps what
  was asked.
- **A tank beside a T without its trimmer.** A T adds more to each tank beside it than the
  calculated coupler (its part to ground), so the tank's plain part is chosen for its net value,
  the calculated value less that excess (R1: Cp1 and Cp3 9.10 pF, Cp2 3.00 pF). The table's
  `No trimmer:` line shows it with a note giving the net value; a tank with no trimmer fit is
  built and judged with it, and when nothing is left the build uses the calculated value's
  part and warns that the tank is not tuned. JSON `tank_trimmers.tanks[]` gains
  `plain_part_beside_tees` (`net_farads`, `parts_f`; `null` without a T), and the tank's CSV
  standard-value columns show the net part too (R1 Cp1 `9.10 pF`); JSON `standard_match` keeps
  the choice for the calculated value.
- **Outputs.** The table's diagram draws each T where the table shows chosen parts (not with
  `--raw`); its standard-values row gives the arms, the shunt, the coupling before and with the
  junction stray and the worst case, under a note that explains the T, and a fallback adds a
  note naming the tank. The build lists each T under
  `Parts used:` and varies each of its parts by its own tolerance (substitution method
  `capacitor_tee`); the chosen-parts SPICE deck writes it on a junction node numbered after the
  port nodes (`* names: … CK1A,CK1B,CK1G=Cs12 …`, with `* capacitor T:` and `* stray:`
  comments). JSON adds `coupler_parts` to each coupler between resonators with standard values
  (`mode`, `asked`, `used`, `worst_case_pct`, `limit_pct`, `tee` with `arm`, `shunt`,
  `junction_stray_farads`, `coupling_before_stray_farads`, `coupling_with_stray_farads` and
  `tank_loading_farads`, `fallback_tanks`, `tee_possible` (false in any mode when no catalogued
  arm is more than twice the coupler), `tanks_beside_fit` (every tank beside it has a
  demonstrated fit: no part in its need held at its calculated value),
  `kept_as_asked_without_fit`, `tee_candidates_considered`, `tee_candidates_cut`); CSV adds
  `CouplerParts`, `CouplerArmPF`, `CouplerShuntPF`, `CouplerBeforeStrayPF`,
  `CouplerWithStrayPF`, `CouplerWorstCasePct` and `CouplerFallbackTanks` before the verdict
  columns, and a T's row gives `RecommendedStdKind` `tee`, the T in `RecommendedStdValues` and
  `RecommendationReason` `capacitor_tee`.
- **Verdict.** A new missed limit, `coupler_error`: every coupler between resonators with parts,
  a T or a direct part (owner decision PD23), whose worst case is above 10% ("Missed limit:
  couplers Cs12, Cs23 may each be off by up to 14.5% (limit 10%), …"; more decimals when one
  would print the limit itself). A new assumption, `coupler_fallback`, when a T was asked but
  the direct part is used. `bp ch top -f 144MHz -b
  5MHz -n 3 -r 0.1` now reads "Can be built with catalogued parts, but misses a limit" instead
  of "Cannot be built with catalogued parts". In the buildable acceptance matrix 20 cells build
  Ts, 16 cells move from "Cannot be built" to "misses a limit", and the 6 m, 30 m, 17 m and
  2 m Bessel band-pass presets, whose direct couplers miss the limit, move from "some checks
  did not run" to "misses a limit".
- **Coupling advice (breaking JSON key).** A T whose tanks keep a demonstrated trimmer fit
  counts as having parts, so a design whose small couplers are all Ts gets no advice; the opening line is
  labelled "Part availability". A trial works only when every coupling capacitor gets
  catalogued parts (an E96 value that is not made does not count) and the rerun's tank inductor
  has a qualifying suggestion; the advice names the part the rerun's build uses for its tanks,
  when it uses one (2 m
  with direct parts: the air coil B07TFLC, where it named the chip LQW15AN21NG80D), and each
  rerun coupler's worst case (owner decision PD19). In JSON each trial's
  `suggestion_supplies_value` is now `inductor_suggestion_qualifies`, beside
  `parts_not_in_sourced_data`, `coupler_worst_case_pct` and the rerun's
  `response_validation_status`, and each advised coupling capacitor gains `built_as` and
  `worst_case_pct`.
- **Python API.** New modules `shared/coupler_tee.py`, `shared/coupler_chain.py`,
  `bandpass/coupler_display.py` and `design/coupler_option_inputs.py`. `DesignRequest` gains
  `coupler_parts`; `ResolvedParts` gains `couplers`, `coupler()`, `tee()`, `coupler_parts()`,
  `tank_plain` and `tank_plain_choice()` (`CouplerRealization`, `CouplerParts`,
  `TankPlainChoice`); `resolve_parts_for` gains `coupler_parts=`;
  `shared/tank_trimmers.py` gains `TankFitModel`, `tank_sizing_conditions`,
  `direct_coupler_loading` and `size_tanks(…, tees=)`; `design/part_resolution.py` gains
  `tank_fit_model`; `option_applicability` gains `COUPLER_PARTS`; `CouplingAdvice.couplers` holds
  `AdvisedCoupler`s; `stray_limitation` gains `tees=`.
- **Tests.** `tests/coupler_tee_oracle.py` (every catalogued T with no arm ceiling and no cut,
  scored at all 16 corners) fixes each band-pass matrix cell's couplers and checks
  `tests/test_coupler_tee.py`; `tests/test_coupler_chain.py` checks the joint search against
  whole-chain enumeration; `tests/test_web_coupler_parts_option.py` checks the web control
  against the CLI. The HF baseline is unchanged; its tank-sizing counterfactual now also turns
  off the coupler search's tank fits.

### Tapped end coupling

- **Added `--end-coupling auto|series|tapped`** (band-pass only; wizard and web **End
  coupling**: Auto, Series capacitor, Tapped capacitors, under *Passband* after the impedance;
  web field `end_coupling`). It changes the calculated design, so it is a design input: it
  needs no E-series, applies to every output (table, values only, raw, JSON, CSV, both SPICE
  decks, response data) and every web download, is never disabled, and is refused with
  `--explain`. The ladder commands have no such flag, a web ladder request that carries the
  field is refused (Auto included), and a ladder `DesignRequest` with another choice than Auto
  is refused.
- **A tapped end** connects its port to a tap node: `Ce_in1` (`CIN1`) runs from the tap to
  `Cp1` and `Ce_in2` (`CIN2`) from the tap to ground (`Ce_out1`, `Ce_out2`; `COUT1`, `COUT2`
  at the output); the port node is the tap. Its values come from the divider rule: the end
  network supplies half the end node's capacitance and the external Q, in closed form, under
  a strict existence test of three conditions; a tap needs a tank impedance below about
  R·Qe/4 ([filter theory](filter-theory.md#tapped-capacitor-end-coupling-bandpass);
  the principle [QEX-CRAWFORD-2018](component-data-sources-band-edges.md#design-citations), the
  loaded tap [UCSB-ECE145B-RESONATORS](component-data-sources-band-edges.md#design-citations)).
  For 430–440 MHz (Chebyshev 0.1 dB, three resonators) that is 4.1747 pF and 27.989 pF, with
  3.548 pF left in each end tank, where the series design needs 0.934 pF.
- **Calibration.** The divider is solved at every calibration trial, with each end's kind
  frozen. `auto` calibrates the series design first; an end whose calibrated series capacitor
  is below 1 pF is tapped (a design constant, plan decision PD8), and only then is the design
  calibrated again, from the series design's solution: two of the design's 40 calibrations,
  where a series design costs one. When the tapped design has no exact solution, does not
  converge or meets the calculation limit, `auto` keeps the series design and warns ("Tapped
  end coupling was not used, although a series end capacitor is below 1 pF: … The ends use
  series capacitors."). A forced `tapped` with no exact design is refused ("No exact
  tapped-end design exists for this filter: …", naming the condition that fails and what to
  change); a solver failure has its own message ("Could not calibrate this design with tapped
  end coupling: …"). `--no-match` and every E-series give the same tapped design, and a
  band-pass preset decides its ends the same way.
- **Chosen parts.** A tapped end is a pair of catalogued single parts of the selected series,
  1 pF to 10 nF. Every pair is a candidate unless its loading can reach the end tank's room
  (no trimmer could then fit it); past 48, the even-spread cut of the T candidates keeps the
  trade-off of loading against error. Each pair is scored by the exact
  worst case of the external Q implied by the conductance the port delivers, with lossless
  parts at either end of their tolerance; a series end is scored the same way. The ends join
  the joint coupler search as its first and last positions: when some feasible choice passes
  every limit, the smallest worst end error wins first, then the smallest worst coupler error,
  then the total shunt and the values; otherwise leximin over all errors. No series part
  replaces a tapped end that has no catalogued pair: it holds its calculated values, the build
  simulates them in every case and says so, and the Ts elsewhere are kept.
- **Tank sizing.** A tapped end, both parts and the port, is one branch of its end tank,
  bounded over both parts' tolerances, including its lowest point (`a + b = 1/(ωR)` without
  loss) when it lies inside.
- **Outputs.** The table adds an `End Coupling:` header line when an end is tapped, draws the
  tap, lists `Ce_in1`, `Ce_in2`, … in the coupling table, names both parts on the External Q
  lines, adds a topology note that tapped ends change the far stopband, and gives the pair in
  the standard values under a note (`3.30 pF (the tapped pair: Ce_in1 3.30 pF and Ce_in2
  22.00 pF; external Q worst case ±27.0%)`). JSON adds the top-level `end_coupling`
  (`requested`, `input`, `output`, `series_reference_f`, `series_kept_reason`) and, with
  standard values, `end_parts` on each end row (`end`, `kind`, `worst_case_pct`, `limit_pct`;
  for a tapped end `part`, `pair` with `to_tank`, `to_ground` and `tank_loading_farads`,
  `no_catalogued_pair`, `tank_beside_fits`, `kept_without_fit`,
  `pair_candidates_considered`, `pair_candidates_cut`). In CSV a tapped row's
  `RecommendedStd*` columns give its part of the pair (`RecommendedStdKind` `tapped`, reason
  `tapped_end`), and every end row now fills `CouplerParts` (`series` or `tapped`) and
  `CouplerWorstCasePct`. The chosen-parts SPICE deck writes `* part used: CIN1 E24 part of a
  tapped pair …`; the build JSON method is `tapped_end_part`, or `tapped_end_calculated` with
  status `no_catalogued_pair`.
- **Verdict.** A new missed limit, `end_error`: every end with parts, series or tapped (owner
  decision PD24), whose external Q worst case is above 20% ("Missed limit: the external Q set
  by Ce_in1, Ce_in2 may be off by up to 27.0% (limit 20%), …"). A new cause,
  `no_tapped_pair`, for a tapped end with no catalogued pair, which suggests a lower
  "Resonator impedance". In the buildable acceptance matrix four cells tap (222–223, 430–440
  and 432–434 MHz, and the 28 MHz, 500 Hz stress design) and move from "Cannot be built with
  catalogued parts" to "misses a limit"; eight cells with series ends, among them the 1.25 m
  and 70 cm band-pass presets and the nine-resonator 2 m preset, gain an end-limit line.
- **Coupling advice.** A tapped end counts as having parts when it has a catalogued pair and
  its end tank keeps a demonstrated fit; one without a pair triggers the advice. The advice
  gives each end's worst case too (`Ce_in, Ce_out: 4.30 pF, worst case ±14.3%`).
- **Breaking.** Under the default `auto`, a band-pass design whose series end capacitor would
  be below 1 pF now has tapped ends, so its calculated values and every output change; use
  `--end-coupling series` for the previous design. A series end whose worst case is above
  20% now misses a limit.
- **Python API.** New modules `shared/end_coupling.py`, `shared/tapped_end_parts.py`,
  `bandpass/tapped_end.py`, `bandpass/end_display.py` and
  `design/end_coupling_option_inputs.py`. `DesignRequest` gains `end_coupling`;
  `calculate_bandpass_filter` and `calculate_bandpass_preset` gain `end_coupling=`, and a
  result with a tapped end has `c_tap_in`/`c_tap_out` beside `c_end_in`/`c_end_out` (a series
  result's keys are unchanged) and an `end_coupling` record; `ResolvedParts` gains `ends`,
  `end()` and `tapped_end()` (`EndRealization`); `select_chain` gains `ends=`; `size_tanks`
  gains `ends=` (`EndLoading`); `top_c_calibration` gains `TappedEndInfeasible`.
- **Tests.** `tests/tapped_end_oracle.py` (the divider by hand, every catalogued pair with no
  cut scored at all four corners, the ends chosen with the couplers by the spec section 9
  rules) fixes each band-pass matrix cell's ends and couplers; `tests/test_tapped_end_divider.py`
  and `tests/test_tapped_end_selection.py` check the divider, its existence test and the
  selection against it; the 224-cell matrix runs again with tapped ends forced, checked against
  an independent verifier that builds the tapped circuit itself;
  `tests/test_web_end_coupling_option.py` checks the web control against the CLI. The HF
  baseline is unchanged: no recorded HF design taps.

### Adjustable coupling

- **Added `--coupler-parts adjustable-tee`** (wizard and web **Coupler parts**: Adjustable
  capacitor T; web `coupler_parts=adjustable-tee`). Every coupler between resonators is a
  capacitor T with equal catalogued arms and a part to ground that is a catalogued fixed part
  plus a trimmer, or the trimmer alone (`CK<i>A`, `CK<i>B`, `CK<i>G` if any, `CTRIM_CK<i>`,
  "Cs12 trimmer"). Alignment sets the trimmer so the T's transfer susceptance, with its
  junction eliminated, equals the calculated coupler's at the tank frequency; with losses only
  the susceptance is set and the transfer conductance left over is reported. It follows the
  capacitor choices' applicability rule, like `tee`, and adds n − 1 trimmers.
- **Added `--end-coupling adjustable-tapped`** (wizard and web **End coupling**: Adjustable
  tapped capacitors; web `end_coupling=adjustable-tapped`). It forces the tapped design (the
  same calculated values as `tapped`; JSON `end_coupling.requested` is `adjustable-tapped`) and
  builds each end's part to ground as a catalogued fixed part plus a trimmer, or the trimmer
  alone (`CIN2` if any, `CTRIM_CIN`, "Ce_in trimmer"); the part to the tank is one catalogued
  part. Alignment sets the loading the port takes from the end tank,
  `|Ya/(Ya + Yb + 1/R)|²/R`, not the end's total conductance, which with part losses also
  counts the power the end's parts dissipate (at 435 MHz with C1 4.18 pF, capacitor Q 100 and
  C2 35.107 pF the total is 0.32051 mS, the port's 0.21803 mS: aligning the total would leave
  the external Q 47% high). It adds two trimmers.
- **Sizing.** A trimmer fits when its guaranteed range at the tank frequency, under its series
  inductance (so every fit is conditional), holds the knob's whole travel over every corner of
  the other parts: the arms, the fixed part and the junction stray for a T; the part to the
  tank and the fixed part for an end. Its worst case is then 0%. The adjustable options join
  the joint coupler search first, with fixed Ts and the direct part (or fixed tapped pairs) as
  substitutes; the tanks are sized with each aligned T's and end's loading over its corners. A
  substitute adds an `Assumes:` line (`adjustable_tee_fallback`, `adjustable_end_fallback`); a
  coupler's also adds a row note. JSON `end_parts.adjustable_asked_but_not_used` marks any end
  asked as adjustable and not built so. An adjustable end with no catalogued pair either holds
  its calculated values and gets only the `no_tapped_pair` cause.
- **Build simulation.** Each case sets every coupling trimmer, then every end trimmer, then
  tunes the tanks, in one ideal pass (`tank_tuning.TuningPlan` gains `couplers` and `ends`
  stages; the nominal case, every tolerance case and the chosen-parts SPICE deck use the same
  settings). A coupling or end trimmer counts as reached when `|value − target|/target` is at
  most 1e-9 or `|value − target|` is within its target's absolute allowance (1e-18 S for a
  transfer susceptance and for a port's loading); otherwise it is clamped at a stop and the
  case counts as one with a trimmer that could not reach its setting. Each coupling or end entry of `tuning.settings` and
  `trimmer.nominal_setting` adds `role`, `target_s`, `achieved_s`, `residual` and
  `leftover_conductance_s`; tank entries are unchanged. A new model-limit line says the
  simulated alignment is ideal. Build methods `adjustable_capacitor_tee` and
  `adjustable_tapped_end_part`; the SPICE deck writes `LTRIM_CK<i>`, `LTRIM_CIN`, `LTRIM_COUT`
  in series with the trimmers and maps `CK1A,CK1B,CTRIM_CK1=Cs12`, `CIN2+CTRIM_CIN=Ce_in2`.
- **Outputs.** The standard-values rows give the adjustable T (`Use: adjustable capacitor T,
  1.60 pF arms, trimmer alone to ground (trimmer KP4HV); alignment sets the coupling (see
  Adjustable Coupling)`) and the adjustable end's parts under a new note, and a new table
  section, **Adjustable Coupling**, follows Tank Trimmers. JSON adds `coupler_parts.adjustable`
  (`arm`, `shunt`, `tank_loading_farads`) and `end_parts.adjustable` (`to_tank`, `to_ground`,
  `port_loading_target_s`, `tank_loading_farads`) only for adjustable parts; other records do
  not change. CSV gives `RecommendedStdKind` `adjustable-tee` or `adjustable-tapped` (reason
  `adjustable_capacitor_tee` or `adjustable_tapped_end`) and fills the trimmer columns
  (`TankFixedParts` … `TrimmerFit`) on those rows.
- **Verdict offers.** When a coupler between resonators misses the 10% limit and part
  resolution finds an adjustable T for every coupler with every tank keeping a fit, the
  coupler line ends "An adjustable capacitor T would let alignment set the coupling, with 2
  more trimmers, when "Coupler parts" is Adjustable capacitor T (--coupler-parts
  adjustable-tee)."; when an end misses the 20% limit or a tapped end has no catalogued pair
  and an adjustable end fits both ends, the end line ends "An adjustable tapped end would let
  alignment set the input and output loading, with two more trimmers, when "End coupling" is
  Adjustable tapped capacitors (--end-coupling adjustable-tapped)." A series-end design's
  offer uses the divider rule at its tank frequency and external Q; the option then
  calibrates the tapped design itself. The offers are searched once per design, never inside
  a coupling advice trial. Default outputs whose verdict misses either limit now end that line
  with the offer (R1, the 2 m preset, 430–440 MHz).
- **Extra random tolerance cases (behaviour change).** Each part now draws from its own
  generator seeded with the seed and the part's name, so a given `--seed` gives different
  extra random cases than before, and two builds of one design (fixed and adjustable) give
  every part they share the same draw. `run_screening_cases` gains `hold=` (parts held at
  nominal). The HF baseline records no random cases and is unchanged.
- **Measured outcomes** (owner decisions PD26 and PD27). Of the 26 coupling-limited cells of
  the buildable acceptance matrix (each judged from its fixed-T build), 21 meet the build limit
  Z (10% of the reference bandwidth) in every case with `adjustable-tee`; R1 (144 MHz, 5 MHz)
  meets it in all 27 cases. The 70 cm preset and 430–440 MHz miss Z even at nominal values
  (bandwidth 12.3% and 11.6% narrow): each trimmer's assumed 10 nH series inductance raises the
  tank capacitance with frequency, so a single-frequency alignment narrows a UHF passband.
  432–434 MHz misses only in the all-low case and the 10 m preset (with and without its build)
  only in the all-high case. The nine-resonator 2 m preset meets Z in all 99 cases with
  `adjustable-tapped` alone; it, R3 and 60 MHz 1% are limited both ways and meet Z in every case
  with both options (R3 and 60 MHz 1% miss one case with the end option alone, because their
  fixed Ts still spread the coupling).
- **Python API.** New modules `shared/coupling_tuning.py` (the coupling and end targets, the
  knob helpers moved from `tank_tuning.py`, closed-form and numeric knob solves),
  `shared/adjustable_parts.py` (the adjustable T and end candidates and their sizing) and
  `shared/build_limits.py` (the band-pass Z measurement of a build case: an edge moved, or the
  bandwidth off, by more than 10% of the reference bandwidth; a split passband or a clamped
  trimmer misses; an unusable measurement is not checked; not yet read by the verdict). `TrimmerSetting` gains
  `role`, `residual`, `target_s`, `achieved_s` and `leftover_conductance_s`;
  `CouplerRealization` and `EndRealization` gain `adjustable` (`EndRealization` also `asked`
  and `substituted`); `ResolvedParts` gains `offers`, `adjustable_tee()` and
  `adjustable_end()`; `resolve_parts_for` gains `end_coupling=` and `offers=`; `tune` and
  `realize_nominal_build` gain `should_cancel=`; `end_coupling.py` gains
  `synthesis_end_coupling`; `coupling_tuning.py` holds `ALIGNMENT_GUIDE`.
- **Tests.** `tests/test_coupling_tuning.py` (targets, including the lossy end
  counterexample, closed form against numeric, clamps and residuals),
  `tests/test_adjustable_parts.py`, `tests/test_build_limits.py` and
  `tests/test_adjustable_coupling_cells.py` with `tests/adjustable_cell_definitions.py` (the
  coupling-limited and end-limited cells classified independently, each judged against Z on
  one common perturbation set).
- **Docs.** [Aligning adjustable couplers and ends](tips-and-best-practices.md#aligning-adjustable-couplers-and-ends),
  sourced from the alignment guide on the evidence page ([DISHAL-1951, HAGENSEN-MWJ](component-data-sources-band-edges.md#design-citations)).

### Band-pass loss and the build-level verdict

- **Added: the band-pass loss block.** After the insertion-loss comparison every band-pass
  table prints `Resonator Qu needed for added loss at f₀: 556 for 1 dB, 277 for 2 dB, 184 for
  3 dB` (the 144 MHz, 5 MHz design): the uniform resonator Qu, as one series resistance per tank
  inductor at f₀, that gives that added loss in the calculated circuit, solved by bisection in
  log Qu over 1 to 1e9 once the loss is seen to fall at every step of a 10-per-decade grid,
  to within 0.001 dB, and rounded up; otherwise `unavailable` with the reason. Then `With each
  suggested coil at its stated minimum Q (capacitors lossless):` and one row per distinct
  suggested coil, naming the part, its inductors, its stated minimum Q, the maker's test
  frequency and the model frequency (`…; the part's Q at f₀ is not stated` when they differ); a
  toroid winding's row says its maker states no Q. JSON adds `qu_needed` and `stated_q_loss`.
  The chip and air-coil caveat now reads `Not checked: Q in part selection (the maker's minimum
  Q is shown; it does not affect which part is chosen), …`.
- **Added: the 1.5 dB loss limit** in the band-pass verdict (ladder loss is not judged). The
  build's own loss decides when the build gave every resonator a Q (an entered `--inductor-q`,
  a build resonator Q, the design's resonator Q model from `--qu`/`--ql`/`--qc`, or
  `--inductor-q stated` with every coil rated): the highest loss at a case's reference peak,
  over the cases whose measurement converged with that peak where the chosen parts are
  qualified; with none, "Not checked: the loss in the build simulation. …", never the coils
  instead. Otherwise (also with `--capacitor-q` alone, which leaves the coils lossless) the
  worst stated-Q row decides. The missed line names the part, its stated Q and where it is
  stated, the Qu the model needs to stay within the limit, and that distributed resonators
  (helical, cavity) are a possibility outside the calculator; a coil with no stated Q, no part,
  or a stated Q outside 0.01 to 1e9 gives its own "Not checked" line. Default
  outputs can now miss this limit: the 2 m preset gives 4.14 dB with the 1812SMS-56NGLC air
  coil at its stated Q of 100.
- **Added `--inductor-q stated`** (wizard and web: **Inductor Q from**, "Each part's stated
  minimum Q", beside **Inductor Q**; web field `build_inductor_q_mode`, `entered` or `stated`).
  Each chip inductor or air-core coil the build uses gets its maker's stated minimum Q as the
  series resistance of its inductance at the frequency where the Q values apply; a toroid
  winding, a calculated value or a stated Q outside 0.01 to 1e9 stays lossless, with the
  reason. It applies where a numeric inductor Q does (`--sim-build`, the chosen-parts SPICE
  deck), is refused with a number or with `--qu`/`--ql`/`--qc`, and combines with
  `--capacitor-q` and `--loss-reference-frequency`; tank sizing never changes with it. Build
  JSON adds `build_model.inductor_q_mode` and `inductor_q_by_part` (each inductor's Q, its
  source and any lossless reason); `effective_loss_model.source` is `stated_minimum_q`.
- **Changed: the web's SPICE – chosen parts download reads the build fields it uses** (part Q,
  **Inductor Q from**, the Q frequency, the simulation resistances and **Inductors in the
  build**) whether or not **Simulate the built filter** is ticked, as `--format spice` takes those
  flags; those fields stay shown when the build is unticked, and the build's own tolerance-run
  fields (inductor tolerance, extra random cases, seed, frequency points) show only with it.
  The page itself still reads the build fields only while the build is ticked.
- **Changed: the CLI refuses resonator Q with part Q in the shared words** the wizard, web and
  `DesignRequest` use, naming both the controls and the flags.
- **Changed: the build-level verdict judges every tolerance case** (every filter type). The
  "build simulation does not assess these limits yet" line is removed, so a build can reach
  the last headline (`lp ch pi 30MHz -n 5 -r 0.1 -e E24 --sim-build`). Each case, after
  retuning its trimmers, is classified exactly once: a failure (a clamped trimmer, a split
  passband within the qualified frequencies, the passband moved by more than Z, a preset's band
  below the case's reference peak less the passband limit), else not checked (measurement not
  converged, a split shown only beyond the qualified frequencies, a landmark at the sweep's end,
  not found or outside the qualified range, a band that could not be judged or was not
  measured), else met. Z is 10% of the reference: band-pass, either −3 dB edge or the bandwidth
  against the design's own edges; ladders of every type, presets and entered cutoffs alike, the
  case's −3 dB cutoff against the calculated design's own −3 dB cutoff as the build measures it
  (JSON `simulated.measurement.cutoff_hz`; owner decision PD28: a Chebyshev ripple edge is no
  stable landmark once tolerances and coil losses act). A preset's band is judged over the
  sourced band in each built case, with no allowance (the exact design's mask check keeps its
  0.001 dB). The lines count cases and name the limiting
  case ("with every part at the low end of its tolerance"); the unresolved-cases line now says
  the measurement settles neither the split nor the movement. Build JSON adds each case's
  `limits` (status, failures, not-checked codes, `z`, the `mask` record with the band's lowest
  gain and its lowest interior minimum, `interior_minimum_gain_db`) and
  `tolerance_analysis.build_limits` (counts and limiting cases). HP 450 MHz n = 9 T now also
  misses Z in one case besides its 18 split cases.
- **Python API.** New modules `bandpass/loss_display.py` (the loss block and
  `stated_q_loss`) and `design/inductor_q_option_inputs.py` (the "Inductor Q from" label,
  choices and help); `model_diagnostics.py` gains `qu_needed`, `loss_figures`,
  `stated_q_scenarios`, `LossFigures`, `LossScenario` and `LOSS_LIMIT_DB`;
  `DesignResult.loss`; `BuildConfig.inductor_q_mode` with `STATED_INDUCTOR_Q`; `LossModel`
  gains `inductor_q_mode`, `inductor_qs` and `inductor_q_for`, and `loss_model` takes `parts=`;
  `build_limits.py` gains the ladder Z, `case_mask`, `case_limits` and `build_limits`;
  `MaskMeasurement` and `ScreeningCase.mask`. The verdict texts `loss_limit_line`,
  `build_loss_limit_line`, `build_loss_not_checked_line`, `loss_not_stated_line`,
  `loss_no_part_line`, `loss_unavailable_line`, `passband_moved_line`,
  `landmark_not_measured_line`, `built_mask_missed_line` and `built_mask_not_checked_line`
  replace `build_limits_line`.
- **Tests.** `tests/test_bandpass_loss_requirements.py` (the Qu solve, scenario rows and
  which figure decides, against the independent circuit of `tests/bandpass_loss_oracle.py`),
  `tests/build_limits_oracle.py` (each build case rebuilt and judged with its own landmark
  searches) with `tests/test_build_limits.py` (Z for ladders and band-pass, the per-case mask,
  the classification), `tests/test_web_stated_inductor_q.py` and
  `tests/test_wizard_stated_inductor_q.py`; the buildable acceptance matrix fixes each cell's
  build-level counts.

### Changed

Wording now follows the terms used in the ARRL Handbook (102nd edition, chapter 10) and common
RF practice. Flags, choice values, JSON keys, and CSV columns are unchanged.

- Band-pass resonator Q: the inductor and capacitor Q fields are labeled **Resonator inductor
  Q** and **Resonator capacitor Q** instead of "Inductor QL" and "Capacitor QC", because filter
  texts use QL for loaded Q. The table prints `Your Qu: 130.4 (from inductor Q 150 and
  capacitor Q 1000 at f₀)`, help and docs write `1/Qu = 1/(inductor Q) + 1/(capacitor Q)`,
  `--ql`/`--qc` show `Q` as their value name, and errors name the fields in words (for example
  `Resonator inductor Q must be between 0.01 and 1e9`).
- The band-pass loss block is headed **Insertion loss at f₀** (was "Added loss at f₀"), and the
  Qu help says "insertion-loss estimate" on every surface. With equal source and load, the
  build simulation adds the line "Source and load are equal, so each gain in dB is the
  negative of the insertion loss." Transducer gain stays the reported quantity, since it is
  the correct one when the simulation source and load differ.
- Low-pass and high-pass `-n` is called the **order** (the number of inductors and
  capacitors), matching the table's `Order:` line: help, the wizard and web labels, and the
  errors `Order must be from 2 to 9` and `Chebyshev needs an odd order (3, 5, 7, or 9) …`.
- The CLI calls Butterworth, Chebyshev, and Bessel the **response type** everywhere: the usage
  line shows `RESPONSE` instead of `FILTER_TYPE`, and `--explain` and the related errors say
  "response type". "Filter type" now means only low-pass, high-pass, or band-pass.
- Band-pass coupling is **top-coupled** instead of "Top-C" in the table (`Coupling:
  Top-coupled (series capacitors)`), the rejection note, the wizard and web, and the help.
- Giving resonator Q with part Q is refused on every surface (CLI, wizard, web and
  `DesignRequest`) with one message that names both the controls and the flags: "Use either
  resonator Q ("Qu", "Resonator inductor Q", "Resonator capacitor Q"; --qu, --ql, --qc) or part
  Q ("Inductor Q", "Capacitor Q"; --inductor-q, --capacitor-q), not both".
- Filter theory lists the ARRL Handbook names for each ladder: low-pass Pi is capacitor-input
  and T is inductor-input; high-pass T is capacitor-input and Pi is inductor-input.
- **An option given as its default is the option left out.** Every `auto`
  (`--coupler-parts`, `--end-coupling`, `--build-inductors`), `--capacitor-grade standard`,
  `--inductor-suggestions best`, and `--build-inductors calculated` where no build or
  chosen-parts deck runs are no longer refused where the option cannot apply (with
  `--no-match`, `-q`, `--raw` without a build, `--plot-data`, `--explain`, the calculated-values
  SPICE deck, or a build option without `--sim-build`): the command prints what it prints
  without the option, as the wizard and web UI treat those choices. Any other choice is still
  refused there, and `calculated` still applies wherever a build or a chosen-parts deck runs.
- **Large builds measure their tolerance cases in worker processes.** With 24 or more cases
  and more than one CPU, the build simulation measures its cases in worker processes, one per
  CPU, and gives the same output. A nine-resonator band-pass with 100 extra random cases took
  83 s in one process and 7 s with 14 workers (22 s with 4). A cancel stops the workers at once.
- **The web UI waits up to 180 s for a calculation** (was 60 s). That nine-resonator build took
  longer than 60 s in one process on a recent laptop, so the page stopped it; 180 s also covers
  a single-CPU machine about twice as slow.

### Fixed

- **Every interface ends a document alike.** A table no longer ends with blank lines. The CLI
  prints it followed by one line feed, as it prints every other format; it used to add two
  blank lines after a table, and it left three blank lines before the build simulation, which
  now follows the table after one. The web page shows the same text and the wizard shows it
  without trailing blank lines (a band-pass table ended with three line feeds on the CLI, two
  on the web and one in the wizard), and the wizard's saved text file now ends with one line
  feed, like its other saved files and the CLI's output. `RenderOptions.trailing_blank` is
  removed from the Python API.
- **Band-pass build measurements are taken from the true peak nearest the center.** The
  refinement adds the exact center frequency next to the sweep's middle point, one rounding
  step away; on a slope the two could have equal gains and pass for a flat peak, and at the
  bottom of a dip the solver's wobble could too, so the −3 dB edges were measured from the
  gain at the center instead of the peak. A peak now needs a prominence of at least the
  0.001 dB gain tolerance (`PEAK_PROMINENCE_DB`), and an evaluation inside a reported range
  above −3 dB that falls below the threshold (a dip the grid missed) splits the range and
  keeps the measurement from counting as converged. The build table prints band-pass centers
  and edges with the digits the design header uses for its edges, so narrow bands show
  distinct edges. Detuned tolerance cases and
  chosen-parts builds change most: for `bp bs top -f 21.2MHz -b 500kHz -n 3 --sim-build
  --eseries E96` the chosen-parts −3 dB bandwidth is 507.0 kHz, not 676.4 kHz; the ideal values
  move by tens of hertz. In the HF baseline this is permitted change (f), listed for the six band-pass builds.
- **`POST /api/design/<category>` now returns the Design JSON download's bytes.** It used to
  read the posted fields directly, ignoring the `visible.<name>` values the page sends for a
  disabled control, so the same fields could give two different JSON documents: Values only
  with Standard capacitor values "None" gave a document with E24 values from the API and one
  without standard values (`--format json --no-match`) from the download. The API now builds
  its inputs with the download's `download_fields(..., "json")` and renders through the same
  `routes_export.document_body`, so both addresses give identical bytes and the same
  refusals. Display-only fields (Format, Raw units, Text plot, the table-only inductor detail)
  stay ignored, not refused: they cannot change the JSON, and refusing them would break
  scripts that post the page's own form.

- **A tapped end with no catalogued pair is reported as a calculated value in every build
  output.** Its parts were held at their calculated values (correctly), but the JSON's
  `nominal_build.calculated_exact_fallback_elements` left `CIN1`, `CIN2`, `COUT1` and `COUT2`
  out, the build header undercounted the calculated values used, and the table's Parts used rows
  labelled the calculated values with the E-series. They now read `calculated value used (no
  catalogued tapped pair; no part chosen)`; every report reads one set of methods
  (`component_realization.CALCULATED_VALUE_METHODS`).
- **An adjustable T whose trimmer stops at the end of its range states the coupling it
  reaches.** Its JSON `nominal_value_si` gave the calculated coupler; it is now the coupling
  the clamped trimmer achieves. An aligned T is unchanged.
- **`DesignRequest` refuses a part Q with a resonator Q.** An inductor or capacitor Q in the
  build settings together with `qu`, `ql` or `qc` was accepted by the Python API, although the
  CLI, web and wizard refuse it; the request now raises the same message.
- **Coupling advice with inductor suggestions off names the rerun's own build.** The advice still
  checks that a built-in suggestion supplies the value, but its couplers and its build (the
  calculated inductance, no part) are now those of a rerun with the same options.
- **The shape line above 25 % fractional bandwidth says "tested", not "validated":** `Not
  checked: passband shape. The bandwidth is wider than the range the calculator has tested
  (25%).`
- `model_diagnostics.added_center_loss_db` checks its Qu against the published range
  (`require_component_q`).
- **Help text.** The wizard and web "Coupler parts" help now explains Adjustable capacitor T
  and points to the alignment guide, as the CLI help does; the `--stray-capacitance` help and
  the wizard and web "Stray capacitance per extra part" help say the value is also a capacitor
  T's junction stray.

### Python support and CI

- **CI runs the runtime budgets and two halves of each version's suite in parallel.** The
  runtime-budget tests run in a job of their own per Python version, and each version's
  suite is split into two shards (`--shard K/N`, every test placed by a CRC-32 of its id); a
  job combines the 3.14 shards' coverage and applies the 90% gate. Each test job had grown to
  45–48 of its 60 minutes.
- **Python 3.10 is no longer supported.** It reached end of life in October 2026. The
  package now requires Python 3.11 or later (`requires-python = ">=3.11"`). The documented
  `uv sync` install is unaffected on a system whose Python is 3.10, because uv downloads a
  supported interpreter automatically. Python 3.14 is now supported and listed in the
  classifiers, so the supported releases are 3.11 through 3.14. Python 3.15 will be added
  once the locked dependencies ship wheels for it.
- A written policy decides which releases are supported: every CPython release that has not
  reached end of life and that the locked dependencies support. See
  [Supported Python Versions](code-standards.md#supported-python-versions).
  `tests/test_packaging.py` checks that `requires-python`, the classifiers, the Ruff target,
  and the CI Python versions agree.
- CI runs the full suite on the oldest (3.11) and newest (3.14) supported Python instead of
  3.10 through 3.13, and measures coverage once, on 3.14, with coverage.py's low-overhead
  `sys.monitoring` core. The core-install job is gone: `tests/test_web_optional_import.py`
  and the installed-wheel smoke test, which installs without the `web` extra, already cover
  it. The old pipeline took about 23 minutes per run.
- The test jobs run the suite on every core of the runner with pytest-xdist (`-n auto`, a new
  development dependency); the wall-clock budget tests (`-m runtime_budget`) still run alone,
  first. Each test job's limit is 60 minutes (it was 40, and the jobs had reached 33 minutes on
  one core). Locally the suite takes under two minutes on 14 cores instead of about ten.
- Ruff targets Python 3.11, and the development group no longer needs `tomli`.

### Documentation

- New [Component Data Sources](component-data-sources.md) page: the primary-sourced part data
  and coverage evidence for the planned VHF/UHF part suggestions. It records the Murata
  GRM1885C1H…A01 C0G tolerance grades and the values that series makes, chip inductors with
  guaranteed tolerance, minimum SRF and minimum Q, trimmer families with guaranteed ranges,
  and why VHF iron-powder toroids and few-turn air-core coils are not offered (no published
  self-resonance basis, and no self-capacitance model validated for 2–6 turns). The
  [VHF Toroid Core Data](component-data-sources-toroid-cores.md) appendix records each
  toroid datasheet examined. No calculator output changes.
- Two more evidence appendices, whose rows the packaged inductor catalog and the band presets
  now use:
  - [Inductor Family Data](component-data-sources-inductor-families.md): wirewound chip
    inductors below 10 nH and above 100 nH (including absolute-nH tolerance codes) and
    Coilcraft catalog air-core coils, part by part, with go or no-go per family and the
    screen results for the buildable VHF/UHF acceptance designs;
  - [Band Edges, Policy References and Design Citations](component-data-sources-band-edges.md):
    the U.S. amateur band edges from 47 CFR 97.301 and 97.303(h), the published filter
    specifications behind the buildability thresholds, and the Y–Δ, capacitive-transformation
    and alignment references.

  The main page adds the Murata 0.5–0.9 pF fine-step reference sheets in both grades and
  re-confirms that no value below 0.5 pF is sourced. No calculator output changes.
- The [User Guide](user-guide.md), [Sample Output](sample-output.md) and this changelog are split
  into topic pages of at most 800 lines each. Each keeps its file name as the entry page, which
  lists its pages; the 3.0.0 entry continues on this page, and the entries before 3.0.0 are in
  [2.3.0 and Earlier](project-changelog-2.x.md).
- New `tests/test_docs_links.py`: every relative link in `README.md`, `CLAUDE.md` and
  `docs/*.md` must name an existing file or folder, and every anchor of a page, same-page ones
  included, a heading of that page under GitHub's slug rule.
- The executed examples each newer feature needs (the band presets, the 2 m band-pass with auto
  and adjustable Ts, the 70 cm band-pass with auto and adjustable tapped ends, stated inductor Q)
  are pinned by `REQUIRED_EXAMPLES` in `tests/test_cli_documented_examples.py`.
- The buildable VHF/UHF acceptance matrix is complete: `tests/test_buildable_matrix_acceptance.py`
  asserts every outcome of its 87 cells, each named success and failure as a test of its own; one
  design per newer path is compared byte for byte across the CLI, the web and the wizard
  (`tests/test_new_paths_document_parity.py`); and the HF baseline corpus is pinned by its SHA-256.
