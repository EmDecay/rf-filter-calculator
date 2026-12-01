# Project Changelog

## Unreleased — 3.0.0 (Worst-Case Capacitor Choice, Inductor Suggestions, Chip Inductors, Band-Pass Trimmers, Band Presets, Industry-Standard Filter Terms)

The next release is 3.0.0: it removes and renames public names (listed below) without
compatibility aliases.

### Capacitors chosen by their worst case within tolerance

- **Changed (breaking): how standard capacitors are chosen.** Each capacitor now gets the
  single part or parallel pair whose worst case is closest to the calculated value: each
  candidate covers nominal − tolerance to nominal + tolerance, plus, for a pair, an assumed
  stray across its second part; its score is the larger distance to either end. The best single
  and best pair come from an exhaustive search over the values listed for a sourced C0G series
  (Murata GRM1885C1H…A01; [component-data-sources.md](component-data-sources.md)), in exact
  arithmetic; a pair wins only by at least 0.5 percentage points, ties go to the single part,
  then the smaller ratio, then the lower value. The **1% single-part shortcut is removed** for
  these capacitors. For 13.4744 pF the choice is 4.3 ∥ 9.1 pF (worst case 0.8756 pF) with the
  standard grade and 2.4 ∥ 11 pF (0.4456 pF) with the tight grade.
- A value the sourced table does not list (most E96 values, and parts above 10 nF) keeps the old
  nominal rule and is labelled **tolerance not sourced** (status `tolerance_not_sourced`,
  `tolerance_basis: "assumed"`, a table note, and an assumed ±5% in the build simulation).
- **Added `--capacitor-grade standard|tight`** (wizard and web **Capacitor grade**): standard is
  the manufacturer's standard tolerance code (±0.1/±0.25/±0.5 pF below 10 pF, ±5% from 10 pF),
  tight one step tighter (±0.05/±0.1/±0.25 pF, ±2% to 910 pF, ±5% from 1 nF).
- **Changed (breaking): `--capacitor-tolerance`** is now an optional matching override with no
  default, used by every output that chooses standard values (not only `--sim-build`): each part
  uses the larger of that percentage and its grade's tolerance, so it can only loosen the
  grade. It joins the E-series options: refused with `--no-match`, `--quiet`, `--raw` without
  `--sim-build`, `--plot-data`, `--explain` and an exact SPICE deck. The wizard and web field
  moved out of the build section, is labelled **Capacitor tolerance (±%)** and is blank by
  default.
- **Added `--stray-capacitance`** (wizard and web **Stray capacitance per extra part**, blank =
  0.2 pF): the assumed stray across the second part of a pair, 0 to 10 pF, labelled an
  assumption because no source gives a pad-to-pad value.
- The table's E-series section, JSON `standard_match.policy` and CSV `RecommendationPolicy`
  state the rule, the grade with its tolerances, any override and the stray. JSON
  `standard_match` gains `tolerance_basis`; `policy` loses `prefer_single_within_pct` and gains
  `rule`, `capacitor_series`, `capacitor_grade`, `grade_tolerances`, `tolerance_override_pct`,
  `assumed_tolerance_pct_when_not_sourced`, `stray_capacitance_f` and
  `stray_capacitance_basis`. New `reason` values: `single_worst_case_is_best`,
  `parallel_worst_case_materially_better`,
  `parallel_worst_case_improvement_below_policy_threshold`.
- **Build simulation and chosen-parts SPICE:** each part varies by its own tolerance (a
  capacitor by its grade's or the larger override; `--inductor-tolerance` for inductors, now
  optional with 10% for toroid windings and calculated values), and each pair gets its stray as
  a fixed capacitor `CSTRAY_<part>` across the same terminals, never varied in the tolerance
  cases. JSON `tolerance_analysis` replaces `capacitor_tolerance_pct` with `tolerance_source`,
  `capacitor_grade` and `capacitor_tolerance_override_pct`; each `circuit_elements` entry gains
  `tolerance_fraction` and `fixed`, and each substitution `stray_capacitance_f`. Making a SPICE
  deck never runs the tolerance cases.
- The **SPICE – calculated values** and **Response data** web downloads leave out every
  standard-capacitor option (E-series, grade, tolerance, stray, sub-pF), as the CLI refuses them
  with an exact deck and with `--plot-data`. The wizard's response file always reuses the
  result shown.
- A choice labelled "tolerance not sourced" gives each part its own tolerance: a part not in
  the table gets the assumed 5% (or the override), a listed part keeps its grade's. CSV
  `RecommendationPolicy` gives the grade's tolerances (`grade-tolerance=…`), the
  `part-tolerance=larger-of-grade-and-override` rule and `not-sourced-tolerance=5%(assumed)`;
  the chosen-parts deck's
  `* part used:` comment adds `tolerance-not-sourced=5%-assumed` for such a choice.
- **HF output changes**, each checked against a committed baseline of 45 HF designs
  (`tests/test_hf_baseline.py`): (a) capacitor choices the worst-case rule changes (41 of 213
  E12 and 66 of 213 E24 choices in the corpus; 196 E96 choices keep their parts and become
  "tolerance not sourced"); (c) build-simulation numbers shifted by the stray across each pair;
  (e) tolerance cases that use each part's own tolerance (parts below 10 pF now vary by their
  pF tolerance instead of 5%). Calculated values, toroid suggestions, response checks and the
  exact SPICE deck are unchanged.

### Small capacitors: fine steps, a 0.5 pF limit and tolerance floors

- **Changed: capacitors below 1 pF.** With `--allow-sub-pf` (**Allow capacitors below 1 pF**)
  every E-series now chooses from the sourced fine steps 0.5–0.9 pF below 1 pF, as singles and
  as pair members, so those choices have a sourced tolerance (the 5 GHz low-pass's 636.62 fF
  gets 0.6 pF ±0.1 pF instead of an unsourced 75 fF ∥ 560 fF). The table labels such a part a
  "fine-step value". E96 1.52 pF gets 0.50 ∥ 1.02 pF, still "tolerance not sourced" because
  1.02 pF is not made.
- **Changed: no part below 0.5 pF.** Below the smallest sourced value no capacitor gets a part,
  even with `--allow-sub-pf`: status `below_smallest_sourced_value`, `Use: none (below 0.5 pF;
  see warning)`, and a warning naming "below the smallest sourced value (0.5 pF)".
- **Changed: tolerance of a value without a sourced part.** A part the table does not list, and
  a calculated value used without a part (in the build simulation and the band-pass tank
  sizing), now varies by the larger of its grade floor (the grade's tolerance for its value
  range: ±0.1, ±0.25 and ±0.5 pF below 10 pF on the standard grade, the looser between ranges)
  and 5% or the entered `--capacitor-tolerance`; an explicit 0 is the floor alone. An E96
  1.02 pF part is ±0.25 pF, not ±0.051 pF. Four HF baseline builds change by this (kind g).
- **Added: tolerance unavailable.** When the floor is at least the value (a calculated 0.0013 pF
  coupler against ±0.1 pF), the capacitor's warning says so, the build keeps it fixed in every
  tolerance case (JSON `circuit_elements[].fixed_reason`) instead of failing, and a tank whose
  need holds it fixed is "Not a demonstrated fit" (JSON `need_basis: "not_demonstrated"`,
  `held_fixed`, `fits: false` and each split's `fit: "not_demonstrated"`; CSV `TrimmerFit`). A
  tank capacitor below 0.5 pF gets no trimmer either (JSON `reason_none`). No simulated element
  varies by its whole value or more, even at a tolerance just below 100%.
- JSON `standard_match` gains each part's `tolerance_farads`, `fallback_tolerance_farads` and
  `tolerance_unavailable`; `policy` gains `grade_floors` and `smallest_sourced_capacitance_f`
  (`assumed_tolerance_pct_when_not_sourced` keeps its name and meaning). The CSV policy gains
  `not-sourced-floor=` and states `minimum-cap=0.5pF` with sub-pF parts allowed (it said
  `disabled`). The table's E-series section states the floors; the not-sourced note and the
  chosen-parts SPICE comment state each part's assumed tolerance (`±0.5 pF`, not `5%`).

### Wider inductor coverage: chips from 1.3 nH to 8.2 µH and catalog air-core coils

- **Added: catalog air-core coils.** The air-coil kind now offers 115 Coilcraft parts (Micro
  Spring 0906 and 1606, Mini Spring AxxT and BxxT, Low Profile Mini Spring 1508 and 2508, Midi
  Spring 1812SMS, Maxi Spring 132-xxSM; 1.65 to 538 nH), each with a guaranteed tolerance,
  minimum SRF and minimum Q, screened, ranked and built exactly like chip inductors. Where one
  qualifies it comes before the chip in the fixed kind order, so it is the default pick: the
  2 m band-pass `bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5` now builds the 1812SMS-56NGLC, and
  its tank splits change with it. Hand-wound coils stay unoffered; the reworded exclusion
  ("Hand-wound air-core coils are not offered: …") appears only when no catalog coil is
  packaged, and a catalog coil that misses a limit says which ("No catalog air-core coil
  qualifies: …").
- **Added: chip inductors below 10 nH and above 100 nH.** Coilcraft 0603CS (1.6–9.5 and
  110–390 nH) and 1008CS (120 nH to 8.2 µH), Murata LQW18AN_00 and LQW18AN_80 (2.2–9.9 and
  110–470 nH) and LQW15AN_80 (1.3–9.9 nH): 753 chip variants in all (259 before), including the
  Coilcraft 1 % (F) codes the datasheets list. Every hand-entered design of the buildable
  VHF/UHF acceptance matrix but one (the 450 MHz ninth-order T high-pass at 200 Ω) now gets a
  part for every inductor, and HF designs below a toroid core's range (1.8 and 1.9 MHz) or
  between the old chip values get 1008CS chips or Maxi Spring coils.
- **Added: tolerance codes in nanohenries.** Murata's ±0.1, ±0.2 and ±0.5 nH codes (B, C, D)
  are kept exactly and screened as that deviation, so a part exactly at a limit is within it;
  the table shows the maker's code (`5.00 nH ±0.1 nH at 100 MHz`). The error budget, JSON
  `tolerance_pct` and the CSV tolerance columns give it in percent of the catalog value (±0.1 nH
  on 5 nH is 2%). A catalog part's JSON `build` adds `tolerance_code`, `tolerance_value` and
  `tolerance_unit` (`%` or `nH`); `package` is `null` for an air coil.
- **Changed: CSV columns.** The 16 `AirCoil…` columns follow the `Chip…` ones and carry the same
  fields for a catalog air coil; the earlier columns keep their places.
- **Changed: the toroid no-part reason** gives the rated range of each built-in mix: "No
  built-in toroid core is rated for 146 MHz: mix 2 cores are rated from 2 MHz to 30 MHz and mix
  6 cores from 10 MHz to 50 MHz." The VHF exclusion still follows above 50 MHz.
- **Changed: the coupling advice** also tries the catalog air coils' values; the HF tank example
  at 7.1 MHz is now advised 491 nH from the 132-19SMGLD.
- Build, SPICE and help texts that said "chip inductor" for a part with a checked SRF now name
  both catalog kinds ("each chip inductor and air-core coil", `--inductor-tolerance` help:
  "each chip inductor's or air-core coil's own guaranteed tolerance").
- **Packaged data:** `chip_inductor_data.json` is schema 2: each family names its kind (`chip`
  or `air-coil`) and each tolerance code its value and unit (`pct` or `nh`); the loader refuses
  any other unit, an nH code at or above a part's inductance, and booleans, non-finite or
  oversized numbers. The rows match the evidence page and its inductor-family appendix one for
  one, and the product screen reproduces the appendix's per-variant results.
- **Python API (breaking):** `chip_selection.suggest_chips` and `qualifying_chips` become
  `suggest_catalog_parts(kind, …)` and `qualifying_parts(kind, …)`;
  `no_qualifying_chip_reason` becomes `no_qualifying_part_reason(kind, …)`;
  `chip_inductor_data.chip_parts` becomes `catalog_parts(kind=None)` and `catalog_range_h`
  takes the kind; `ChipPart`, `ChipFamily`, `ChipSource` and `ChipSuggestion` become
  `CatalogPart`, `CatalogFamily`, `CatalogSource` and `CatalogSuggestion`;
  `CHIP_NOT_ASSESSED_WARNING`, `CHIP_STATUS`, `CHIP_MODEL_BASIS`, `CHIP_MODEL_LINE` and
  `CHIP_Q_LIMITATION` become `CATALOG_…`; `screen_part` and `allowance_range` take an optional
  exact `tolerance_h`.
- HF baseline: 25 allow-list entries in 8 designs change by the new parts (kind b, with c for
  the self-capacitance), each proved by re-recording with the catalog before these families
  (`record_without_new_inductors`); no tank split moves.

### Python API (breaking)

- `DesignRequest` is the one carrier of the part policy and build settings: it gains
  `eseries`, `capacitor_grade`, `capacitor_tolerance_pct`, `stray_capacitance_f`,
  `realization` (a `BuildConfig`) and `run_build_analysis`, and loses `build`. `design()`
  resolves one `MatchPolicy` and returns a `DesignResult` holding the `request` and the
  resolved parts (`match_policy` is a property); `DesignResult` loses its `allow_sub_pf`
  field (now a property).
- Removed: `with_build_analysis`, `apply_sub_pf_policy`, `BuildConfig.eseries`,
  `BuildConfig.match_policy`, `BuildConfig.capacitor_tolerance_pct`,
  `MatchPolicy.prefer_single_within_pct`, `RenderOptions.eseries` and
  `RenderOptions.validate_for_sub_pf`. `export_spice(outcome, realization)` takes no config;
  `analyze_build`, `realize_nominal_build` and `export_spice_deck` take `parts=` (see
  [below](#inductor-suggestions-and-parts-resolved-once-breaking)).
  `BuildConfig.inductor_tolerance_pct` defaults to `None`.
- `CircuitElement` gains `tolerance` and `fixed`, and refuses a name whose first letter is not
  its kind.

### Inductor suggestions and parts resolved once (breaking)

Every chosen part, standard capacitors and inductor suggestions alike, is resolved once in
`design()` and read by the table, JSON, CSV, both SPICE decks, the build simulation, and the
wizard and web documents, so they cannot disagree. The toroid-only options and names become
generic inductor-suggestion names, without aliases. **This change leaves HF values unchanged**:
the HF baseline corpus (`tests/test_hf_baseline.py`) matches with no new allowed change;
only labels changed.

| 2.x | 3.0.0 |
|---|---|
| `--sim-matched`, `shared/matched_simulation.py` | removed; use `--sim-build` |
| `--no-toroids` | `--inductor-suggestions none` (hides suggestions everywhere; build and chosen-parts SPICE use calculated inductances) |
| `--no-toroid-build` | `--build-inductors calculated` (suggestions stay visible; build and SPICE use calculated inductances) |
| `--toroid-full` / `--toroid-compact` | `--inductor-suggestions full` / `compact` (table detail only; JSON and CSV unaffected) |
| `BuildConfig.use_toroid_candidates` | `DesignRequest.build_inductors` |
| `RenderOptions.include_toroids`/`toroid_full`/`toroid_compact`, `OutputChoices.include_toroids` | `DesignRequest.inductor_suggestions`; `OutputChoices.inductor_detail` |
| `option_applicability.TOROID_DETAIL`/`TOROID_BUILD` | `INDUCTOR_DETAIL`/`BUILD_INDUCTORS` |
| Web `toroids`, `toroid_build`, `no_toroid_build`, `simulate_toroid_windings` | `inductor_suggestions`, `build_inductors` |
| Wizard `FilterState.toroid_detail` | `inductor_detail`, plus `build_inductors` |
| JSON `toroid_recommendations`, `resonator_toroid_recommendations`, `resonator_toroid_candidates` | per-inductor `inductor_suggestions` |
| Build JSON `toroid_candidate_screen_enabled`, `verified_toroid_candidate_used`, `verified_toroid_elements`, `uses_verified_toroid_candidates` | `build_inductor_choice`, `suggested_inductors_used`, `suggested_inductor_elements` |
| Method `verified_toroid_integer_turns`; status `candidate_screen_disabled`, `calculated_exact_value_toroid_selection_disabled` | method `suggested_inductor` with `inductor_kind`; status `suggestions_not_used` |

- **Added `--inductor-suggestions {best,full,compact,none}`** (default `best`; wizard and web
  **Inductor suggestions (table detail)**): `best` shows the part the build uses, else the
  first in the fixed order toroid, air coil, chip; `full` up to three per kind and why a kind
  has none; `compact` the best on one line; `none` leaves them out of every output. `full`
  and `compact` need table output; JSON always lists up to three per kind and CSV the best.
- **Added `--build-inductors {auto,toroid,air-coil,chip,calculated}`** (default `auto`; wizard
  and web **Inductors in the build**, which the web page reads only while **Simulate the built
  filter** is ticked and the SPICE – chosen parts download always reads): what `--sim-build`
  and the chosen-parts deck use for each inductor. It
  needs `--sim-build` or `--format spice` and is refused with an exact deck (the web's
  SPICE – calculated values and response-data downloads leave it out). A forced kind
  without a part simulates the calculated value and says why; a forced kind with
  `--inductor-suggestions none` is refused, and the wizard and web disable only the forced
  kinds then.
- **`--version` reports the running code's version** (`filter_lib.__version__`, the literal
  packaging reads) instead of installed metadata, which an editable checkout keeps at the
  version it was installed at.
- **Output text.** The table section "Toroid Winding Suggestions (iron-powder T-series)" is now
  **Inductor Suggestions**; toroid details follow "Toroid windings (iron-powder T-series):",
  titles read `1. Toroid winding T68-2`, and each detailed suggestion ends with an error budget
  line (`Error budget: -0.25% nominal, ±4.99% tolerance, SRF drift not checked`, every term in percent of the target, so a toroid's ±5% A_L tolerance of the achieved inductance is restated against the target). An inductor with
  no suggestion shows `No inductor suggestion qualifies:` and one reason per kind, worded as in
  [component-data-sources.md](component-data-sources.md): "No suitable toroid core in the
  built-in list. …" or, above every core's range, the VHF toroid exclusion; the air-core coil
  exclusion; and the limit a chip inductor failed ([below](#chip-inductor-suggestions-srf-screen-and-self-capacitance)). The table
  footnote reads "…; see Inductor Suggestions." or "…; use the calculated value." Build
  fallbacks say "no inductor suggestion used" or "inductor suggestions not used", and the
  chosen-parts deck writes `part=T50-2` where it wrote `core=T50-2`.
- **JSON and CSV.** Each inductor component, band-pass resonators included, carries an
  `inductor_suggestions` object (`best`, and `kinds` with each kind's `suggestions` and
  `reason_none`); a suggestion gives its kind, rank, part name, status, target and achieved
  inductance, tolerance, SRF basis, error budget, source, `build` details, and warnings. The
  toroid `build` record drops `rank`, `candidate_status` (now the suggestion's `status`), and
  the deprecated `q_dc_upper_bound`. Build substitutions gain `inductor_kind` and `part_name`.
  CSV gains the generic columns `InductorKind`, `InductorPart`, `InductorSRFBasis`, `InductorBudgetNominalPct`, `InductorBudgetTolerancePct`, `InductorBudgetSRFDriftLowPct` and `InductorBudgetSRFDriftHighPct` columns (the best suggestion's error budget in percent of the
  target) before the `Toroid*` columns.
- **Web timeout.** The 60-second limit now also stops a band-pass calibration (before its next
  circuit evaluation) and part resolution (before its next part), not only the build
  simulation; a ladder synthesis is one closed-form step, checked before it starts.
- **Python API.** `DesignRequest` gains `inductor_suggestions` and `build_inductors`;
  `DesignResult` gains `parts` (`ResolvedParts`, `shared/resolved_parts.py`), resolved by
  `design/part_resolution.py`, the only caller of a part selection function. Formatters take
  `ResolvedParts` instead of `eseries`, `include_toroids`, `match_policy`, or `matched_sim`
  (for example `lowpass.display.format_json(result, parts, build_analysis=None)`), keyed by
  circuit element name (`C1`, `L1`; band-pass `CT1`, `LT1`, `CK1`, `CIN`, `COUT`).
  `realize_nominal_build`, `analyze_build`, `measure_calculated_and_nominal`, and
  `export_spice_deck` take `parts=`. `RenderOptions` loses `include_toroids`, `toroid_full`,
  and `toroid_compact`; `BuildConfig.use_toroid_candidates` is removed; the `display_results`
  print functions and `display_results_for_config` are removed (use `design()` and
  `render_lines`). `shared/inductor_suggestion.py` holds the one suggestion record for every
  kind and `shared/inductor_display.py` the shared section, JSON, and CSV;
  `toroid_selection.suggest_toroids` returns `KindSuggestions`, and `toroid_display.py` keeps
  only the toroid-specific pieces. `DesignCancelled` (`filter_lib.design`) is raised by
  synthesis, part resolution, and the build when `design(should_cancel=…)` reports true;
  `BuildAnalysisCancelled` is now its subclass, `synthesize()` takes `should_cancel`, and
  `BuildAnalysisResult` gains `build_inductors`.

### Chip inductor suggestions, SRF screen and self-capacitance

- **Added chip inductor suggestions.** A packaged, sourced catalog
  (`filter_lib/shared/chip_inductor_data.json`, the "Recommended catalog" of
  [component-data-sources.md](component-data-sources.md)) lists 259 orderable wirewound parts
  from Coilcraft 0603CS and Murata LQW18AN_00, LQW18AN_80 and LQW15AN_80, 10 nH to 100 nH, each
  with its guaranteed tolerance, minimum SRF and minimum Q. Every inductor of every design is
  screened against it; up to three qualifying parts are listed by the smallest worst case, then
  part number, with the maker, family, package and part number (the guarantees belong to the
  exact part). The minimum Q is shown and never used for ranking. Every inductor of the four
  VHF/UHF acceptance designs now has a chip inductor (146, 222 and 440 MHz low-pass, and the
  146 MHz band-pass as designed and with `--tank-inductance 20nH` or `21nH`).
- **Added the SRF screen** (`filter_lib/shared/srf_screen.py`). A part is `L0` in parallel with
  `C_self`, `L0 = L_m (1 − (f_m/SRF)²)` and `C_self = 1/((2π·SRF)²·L0)` from the minimum SRF, so
  it reproduces its catalog value at its test frequency. Over the check window (low-pass DC to
  the cutoff, band-pass DC to the upper −3 dB edge, high-pass the cutoff to twice the cutoff) its
  drift must stay within ±5% (`DRIFT_ALLOWANCE_PCT`), and at both tolerance ends, both window
  ends and both SRF limits (the minimum, and no drift) its inductance within ±10% of the target
  (`DESIGN_ALLOWANCE_PCT`), combined in henries, so 5% plus 5% is 10.25% and fails. The limits
  are compared exactly: a part exactly at a limit is within it. Qualification always uses the
  maker's guaranteed tolerance.
- **Output.** Chip suggestions print their rating, the inductance at the top of the window and
  the self-capacitance (both at the minimum SRF), the frequencies where the part stays within
  its allowances, the source with its page, the error budget, and a `Worst case:` line with the
  ±10% allowance; a preamble states what is checked and what is not (Q, current rating,
  heating, power handling, the SRF once mounted on a board). A kind with no part says "No chip
  inductor qualifies: …", naming the allowance, the drift limit or either, and the frequencies
  checked. JSON suggestions gain `error_budget.worst_case_pct` and `allowance_range_hz` (each end
  rounded inward so it passes the exact screen; printed ranges round inward too), and a chip's
  `build` record its catalog data, model (`l0_henries`, `self_capacitance_farads`), window,
  drift (`drift_at_minimum_srf_pct` at the window's ends, `drift_range_pct` including no
  drift), worst case, allowances and source with SHA-256; CSV gains `ChipManufacturer`,
  `ChipTolerancePct`, `ChipLTest_MHz`, `ChipSRFMin_MHz`, `ChipQMin`, `ChipQTest_MHz`,
  `ChipAchievedL_nH`, `ChipAchievedLAt_MHz`, `ChipSelfCapacitance_fF`, `ChipAllowanceLow_MHz`,
  `ChipAllowanceHigh_MHz`, `ChipSourceURL`, `ChipDriftAllowancePct`, `ChipDesignAllowancePct`,
  `ChipModelBasis` and `ChipWarnings` after the `Toroid*` columns; the chip build record and
  the table preamble give the same model basis. The compact line names the maker.
- **Build simulation and chosen-parts SPICE.** `--build-inductors chip` (and `auto` where no
  toroid qualifies) now builds real parts: each chip inductor is its `L0` with a fixed capacitor
  `CSELF_<inductor>` across it (`L1 self-capacitance`), the same in the build and the deck and
  never varied in the tolerance cases; the deck adds a `* self-capacitance:` comment and
  `self-capacitance=` on the part's `* part used:` line. Without `--inductor-tolerance` each chip
  inductor's tolerance cases use its own guaranteed tolerance (`each chip inductor at its own
  tolerance (±2%)`); toroid windings and calculated values keep 10%. New model limits say the
  self-capacitance is an upper bound from the maker's fixture and that the tolerance cases are
  stress cases of the fixed branch, and the "leaves out" limit names capacitor ESL and package
  parasitics. The build states its **qualified range** (where every chip inductor it uses
  stays within its allowances) and labels every chosen-parts figure that rests on a frequency
  outside it (an edge or cutoff and the center and bandwidth from it, the reference peak, the
  peak gain's frequency, another range above −3 dB) "predicted with the parasitic model, not
  qualified"; ideal values never are. A high-pass build with chip inductors ends its passband at
  the top of that range (never below twice the cutoff) and takes its peak and half-power
  threshold only inside it; a cutoff crossing below it is still reported, labelled. Edges
  measured from a peak outside the range are labelled too. Builds with toroid windings or
  calculated values keep every figure (apart from the band-pass fix under Fixed) and their table
  text; their JSON gains the new keys below: `null`, empty or `false` qualification fields, the
  `model` string, the measured `peak_frequency_hz`, and the 10% fallback tolerance. An entered inductor Q applies to a
  chip's inductance alone, which the model limits state, and the qualified range is then said
  to be the lossless part model's. JSON `nominal_build` gains
  `qualified_range_hz`, `passband_top_hz` and `peak_range_hz`, each measurement `model` (`ideal`
  or `chosen_parts`), `peak_frequency_hz` and, for the chosen parts, `outside_qualified_range`
  (keys of the figures outside it: `open_half_power_region` for a range left open at the
  sweep's end, `half_power_regions` for another range); each spread summary gains `outside_qualified_range`; substitutions gain `self_capacitance_f`,
  `tolerance_pct` and `own_tolerance`. **Changed (breaking):**
  `tolerance_analysis.inductor_tolerance_pct` is the entered tolerance (`null` when none was
  entered, when each chip uses its own) and `inductor_fallback_tolerance_pct` gives the 10% for
  toroid windings and calculated values.
- **HF designs.** Chip inductors change one HF baseline design: in
  `hp ch pi 28MHz -n 9 -r 0.5`, L2–L4 (104–107 nH), which had no toroid, now build as
  LQW18ANR10G00D chip inductors with their self-capacitance (permitted kinds b and c) in its
  chosen-parts deck. Every other HF toroid pick and deck is unchanged. Separately, the six HF
  band-pass builds change by the reference-peak fix (permitted kind f; see Fixed).
- **Python API.** New modules `shared/srf_screen.py`, `shared/chip_inductor_data.py`,
  `shared/chip_selection.py` and `shared/chip_display.py`. `InductorSuggestion` gains
  `part_model` and `allowance_range_hz` (given exactly when the SRF is checked), `ErrorBudget`
  gains `worst_case_pct`, `ResolvedParts` gains `check_window` and `qualified_range_hz()`,
  `BuildAnalysisResult` gains `qualified_range_hz`, `passband_top_hz` and `peak_range_hz`,
  `CircuitMeasurement` gains `peak_frequency_hz` and `outside_range`, `ComponentSubstitution`
  gains `self_capacitance_f`, `tolerance_pct` and `own_tolerance`, `measure_circuit` takes
  `passband_top_hz` and `peak_range_hz`, and `refine_response` takes `peak_range`. A hand-made
  band-pass result without `f_high` gets it from `f0` and `bw`. `inductor_suggestion.CHIP_NOT_AVAILABLE` is
  removed.

### Band-pass coupling advice and tank trimmers

- **Added coupling advice.** When a band-pass coupling capacitor (Cs or Ce) gets no standard
  part of 1 pF or more, the table adds a **Coupling Advice** section and JSON a
  `coupling_advice` object (`null` otherwise): the tank inductance closest to the design's that
  a built-in suggestion supplies (a chip catalog value or a verified toroid winding) and that
  gives every coupling capacitor such a part, printed as the rerun setting
  (`--tank-inductance 21nH` for `bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5`). Each of at most 8
  trials recalculates the design with the printed value read back, so the advice states what the
  rerun gives (every coupler's part and the inductor that supplies the value); when none works,
  it says so. CSV, values-only and SPICE leave it out.
- **Added tank trimmers.** Every band-pass tank with standard values is sized as a fixed
  standard part plus a sourced trimmer (table **Tank Trimmers**, JSON `tank_trimmers`, CSV
  `TankFixedParts`, `TrimmerPart`, `TrimmerRequiredMinPF`, `TrimmerRequiredMaxPF`,
  `TrimmerRangeMinPF`, `TrimmerRangeMaxPF`, `TrimmerSeriesInductanceNH`,
  `TrimmerSeriesInductanceBasis`, `TrimmerFit` (always `conditional_on_series_inductance`, or
  `no_fit`), `TankNeedMinPF`, `TankNeedMaxPF`, `TankNeedBasis` and `TankNeedAssumptions` on the
  tank rows). At the calibrated tank frequency, the fixed part and trimmer
  together must cover what the tank needs with every other part at its node at either end of its
  tolerance: the inductor (a chip inductor at both tolerance ends, at its minimum SRF and with no
  drift; the inductor's first suggestion, whatever the build uses), the coupling capacitors, and the end capacitors
  through the design's source and load impedance, using the end coupling's effective shunt
  `Ce/(1 + (ωRCe)²)` at both ends and at its maximum `Ce = 1/(ωR)`, with the loss of the
  design's resonator Q. The build's own ports, Q, inductor tolerance and inductor choice never
  change the split, so every output of a design lists the same trimmer; the build simulates it
  under those settings and flags what it cannot reach. The need is **conditional** (and names each
  assumption) when a tolerance in it is assumed: a toroid winding, a calculated inductor, an
  unsourced capacitor, or a coupler with no chosen part. A trimmer's range is guaranteed only at
  its maker's measurement frequency; at the tank frequency its series inductance (the bound from
  Vishay's minimum SRF at Cmax, else an assumed 10 nH) raises it, so the range relied on runs
  from the raised minimum to the unraised maximum and **every fit is conditional on that
  inductance**. Splits rank by the smallest trimmer range, then the best-centred fixed part, then
  fewer parts; when none fits, the output names what the tank needs. With a fit, the tank's
  standard-value `Use:` line names the split and a `No trimmer:` line gives the plain choice
  (JSON `standard_match` and CSV `RecommendedStd*` keep the plain choice). The trimmers are the
  evidence page's per-part tables, packaged as `filter_lib/shared/trimmer_data.json` (Vishay BFC2
  808, Exxelia AT 0300/1300 R2, AT 03HV, AT 9402G, AT 9410G and AT 23XXG, Suntan TSC3S, and the
  Knowles Voltronics S, H, TF, TM, TP, QM, QP, K and K_HV lines listed part by part in
  `docs/component-data-sources-knowles-trimmers.md`; 182 ranges, 354 part numbers).
- **Build simulation and chosen-parts SPICE.** A tank with a fitting trimmer is built as its
  fixed part(s), a fixed `CSTRAY_CT<i>` (the assumed stray for each extra part) and a fixed
  trimmer `CTRIM_CT<i>` with its series inductance, written to the deck as `LTRIM_CT<i>` in
  series. The nominal build sets each trimmer so that its tank node's susceptance (with every
  built branch, its Q and the ports) matches the calculated design's at the tank frequency, and
  the deck holds those settings. Every tolerance case is measured with the trimmers at the
  nominal settings (the untuned response, `measurement`) and again after retuning each trimmer
  within its range (`tuning`: each setting with `in_range`, and the tuned measurement); the
  table prints both spreads and says whether any trimmer ran out of range (JSON
  `trimmer_out_of_range_cases`, `trimmers_retuned_in_each_case`, `tuned_metric_summaries`). A
  model limit says retuning restores each tank's resonance, not the coupling or external Q.
  Substitutions gain `trimmer`; circuit elements gain `series_inductance_h`. The deck's
  `* part used:` line gives each trimmer's `required` value and `in-range`, and a tank whose
  trimmer cannot reach is said not to be tuned. JSON `tank_trimmers.sized_for_inductor` names
  the inductor the tanks are sized for, and `coupling_advice.advised.remove_options` every
  spelling of the options a rerun must drop (`--resonator-impedance`, `--tank-impedance`).
  The advice search jumps past the inductance a too-low value names and tries the value
  above the estimate before going down. The 2 m band-pass's
  chosen parts now come out at 146.0002 MHz with a −2.76 dB lowest passband gain (untrimmed:
  143.93 MHz, −23.68 dB).
- **HF designs.** The trimmer split applies on all bands (permitted kind d). Eight of the nine
  HF baseline band-pass designs get a trimmer on at least one tank (3.6 to 28.5 MHz; their
  chosen-parts decks and builds change), mostly the wide-range Knowles Voltronics piston
  trimmers; at 1.9 MHz a tank with a toroid winding at ±10% needs more span than any packaged
  trimmer, so it keeps its standard-value part. The baseline tool proves kind (d) by recording
  each design again with tank sizing switched off.
- **Python API.** New modules `shared/trimmer_data.py`, `shared/tank_susceptance.py`,
  `shared/tank_trimmers.py`, `shared/tank_tuning.py`, `bandpass/trimmer_display.py` and
  `design/coupling_advice.py`. `DesignResult` gains `coupling_advice`; `ResolvedParts` gains
  `tanks` and `tank()`; `CircuitElement` gains
  `series_inductance_h` (a capacitor's, simulated in its own branch; solver branches gain an
  optional sixth field); `ScreeningCase` gains `tuning`; `NominalRealization` gains `tuning`
  and `trimmer_settings`; `BuildAnalysisResult` gains `tuned_metric_summaries`, `has_trimmers`
  and `out_of_range_cases()`; `build_loss_models.loss_model` is the one Q rule for sizing and
  realization. `capacitor_choice._best_pair` is now `best_pair` and takes the stray in pF.
- **Speed.** The AC solver computes lossless parts' admittances and stamps the nodal matrix
  inline and skips zero entries when choosing a pivot, and tank sizing searches each
  fixed-part window once per design. Every result is unchanged bit for bit; the nine-resonator
  2 m build with 601 points and 100 random cases runs in about 24 s instead of 34 s.

### U.S. amateur band presets

- **Added `--band <name>`** on `lowpass`, `highpass` and `bandpass`: `160m`, `80m`, `60m`,
  `40m`, `30m`, `20m`, `17m`, `15m`, `12m`, `10m`, `6m`, `2m`, `1.25m` and `70cm`, the U.S.
  (FCC Part 97) amateur allocations of 47 CFR 97.301 and 97.303(h). `80m` combines the 80 m and
  75 m rows; `60m` is the FCC's 5330.5–5406.4 kHz band, and its 5351.5–5366.5 kHz segment and
  four channels are recorded as its allocation (header **Allocation** line). The edges are
  packaged as `filter_lib/shared/band_presets.json` and checked against the
  [band-edge evidence page](component-data-sources-band-edges.md). A preset keeps its **mask**,
  the band plus 10% of its width on each side, inside the passband: every frequency of the mask
  loses at most the **passband limit** (the ripple for Chebyshev, 0.5 dB for Butterworth and
  Bessel, with a 0.001 dB allowance) in the calculated design (exact values, lossless, equal
  source and load).
- **Ladders.** Chebyshev puts its ripple edge on the mask edge; Butterworth and Bessel put the
  −3 dB cutoff beyond it, so the mask edge loses exactly the limit (`lp bw pi --band 70cm -n 5`:
  559.056 MHz). The header adds **Band Preset**, **Mask**, **Passband Limit** and **Mask Check**
  lines and prints the calculated cutoff to six digits. The `-n` range and Chebyshev's odd
  orders still apply.
- **Band-pass.** The crossings of the passband limit are calibrated onto the mask edges and
  containment is checked over the whole mask. On a miss, two bounded remedies run in order:
  edge headroom (the target span widened 5% at a time, up to 40%), then, for Chebyshev only, a
  smaller internal ripple (2.5% of the requested ripple at a time, down to 75%), each shown on
  its own header line (**Edge Headroom**, **Internal Ripple**). The Response Check line becomes
  two results: **Mask Check** (`Mask met`, `Mask missed (by X dB at F)` with the closest trial
  kept, or `Not checked: the calculation limit (40 calibrations per design) was reached first`)
  and **Shape Check** (`Shape confirmed`, or each failed check of the response check on its own
  line, with its limits unchanged; see *Band-pass response check up to 25% fractional
  bandwidth* below). With 3 resonators at 0.1 dB `80m` and `160m` show `Mask met` with their
  passband shape and ripple not confirmed; with 9 resonators at 0.1 dB both miss the mask.
  The printed −3 dB edges, center and bandwidth are the calculated design's half-power points.
  A starting estimate the input checks refuse gets a plain message that suggests a larger ripple
  or more resonators (`bp ch top --band 80m -n 3 -r 0.000001`: an estimated −3 dB bandwidth of
  129.66% of the center).
- **One frequency method.** A preset is refused beside `-f/--frequency/--freq`,
  `-b/--bandwidth`, `--fl`, `--fh` or the ladder `FREQUENCY` argument ("Give either a band
  preset or frequencies, not both: the preset sets the frequencies itself"), and with
  `--explain`.
- **Changed (breaking): `--band` no longer abbreviates `--bandwidth`.** `bp … -f 144MHz --band
  5MHz` used to be read as `--bandwidth 5MHz`; `--band` is now the preset option, so that
  command is refused. `-b/--bandwidth` is unchanged.
- **JSON** gains a `band_preset` object (absent without a preset): `name`, `label`, `rule`,
  `source` (`id`, `url`, `revision`, `retrieved`, `sha256`), `band_hz`, `mask_hz`,
  `passband_limit_db`, `passband_reference_db`, `allocation` (`segments_hz`,
  `channel_centers_hz`, `max_emission_width_hz`, or `null`) and `containment` (`status`
  `mask_met`, `mask_missed` or `not_checked`, `min_gain_db`, `min_gain_frequency_hz`,
  `deficit_db`, `reason`). Ladders add `cutoff_hz`; band-pass adds `internal_ripple_db`,
  `estimated_half_power_fbw`, `remedy` (`kind` `none`, `edge_headroom` or `internal_ripple`,
  `step`, `widening`, `targets_hz`), `calibrations` and `half_power_hz`, and its
  `requested_parameters.frequency_specification` is `band_preset` (with `band`, `band_hz`,
  `mask_hz` and `passband_limit_db`). CSV and SPICE gain no fields; their values are the
  preset design's.
- **Wizard and web.** A **Band preset** choice lists **Custom** first (the default) and then
  each preset as `2m (144 MHz to 148 MHz)`; choosing a preset hides the frequency fields. The
  web field is `band` (`custom` for none); with a preset only that field is read, also by
  `POST /api/design/<category>`.
- **One calculation budget per design.** `design()` makes one `CalibrationBudget` of 40
  calibrations, shared by a preset's remedies and the coupling advice reruns (a rerun of a
  preset design runs its remedies again). When it runs out, the advice search stops and says
  "The search stopped at the calculation limit (40 calibrations per design), so it did not try
  every value it would have."; inside a remedy search it makes the mask check "not checked",
  never "mask missed".
- **Python API.** New modules `shared/band_presets.py`, `shared/calibration_budget.py`,
  `design/preset_targets.py` and `bandpass/preset_containment.py`, and
  `bandpass_design.calculate_bandpass_preset`; `response_refinement` gains `outward_crossings`,
  `refine_minimum` and `slope_falls_outward`. `DesignRequest` gains `band`, and its
  `frequency_hz` is `None` with a preset; `synthesize()` and `advise_coupling()` take
  `budget=`; `CouplingAdvice` gains `stopped_at_limit`; `fbw_untested_warning` takes
  `preset=`.
- **Tests.** `tests/band_preset_oracle.py` designs and checks preset filters independently of
  the product's preset code and gives the preset cells of the buildable acceptance matrix their
  expected outcomes; `tests/test_design_runtime_budget.py` (`runtime_budget`) holds the costliest
  preset, a nine-resonator `70cm` band-pass at 0.1 dB that misses its mask after both remedies
  and spends the whole budget in its advice, inside the web's time limit.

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
  shape. The bandwidth is wider than the range the calculator has validated (25%).`, on a line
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

### Fixed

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

### Python support and CI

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

## 2.3.0 — 2026-10-08 — Plain-Language Output and Aligned Interfaces

### Added

- **`--allow-sub-pf`** on `lowpass`, `highpass`, and `bandpass`, and the matching **Allow
  capacitors below 1 pF** option in the wizard and web UI. It lets the calculator choose
  standard values below 1 pF in the table, CSV, JSON, `--sim-build`, and the `nominal-build`
  SPICE deck. Without it, the warning now says to choose the part manually or turn the option
  on, instead of pointing to an "expert override" that no surface offered. It needs an E-series
  and is refused with `--no-match`, `--quiet`, `--raw` without `--sim-build`, `--explain`,
  `--plot-data`, `--spice-realization exact`, and `--sim-matched`.
- Bandpass SPICE decks carry a `* names:` comment mapping SPICE element names to the table
  names (`CT1=Cp1 … CK1=Cs12 … CIN=Ce_in COUT=Ce_out`).
- `--frequency` and `--freq` are accepted by `lowpass`, `highpass`, and `bandpass` (before, LP/HP
  had only `--freq` and band-pass only `--frequency`).
- `--spice-realization` accepts `calculated` (= `exact`) and `chosen-parts` (= `nominal-build`),
  the names the web UI uses. The deck and its comments are byte-identical to the old spellings.
- One shared rule, `filter_lib.design.option_applicability`, decides which output and build
  options apply to the chosen output. The wizard and the web UI disable an option that cannot
  apply, with a one-line reason under it, instead of ignoring it (web) or refusing the
  submission (wizard). The rule is tested against every combination the CLI accepts or refuses.
- Wizard: band-pass *Specify the band by* Center and width or Band edges (`--fl`/`--fh`); Qu,
  QL, and QC on the band-pass screen (`--qu`/`--ql`/`--qc`); **Frequency at which the Q values
  apply** in the build simulation (`--loss-reference-frequency`); **Values only** as a Format
  choice; and Toroid windings **Best, detailed** and **None** (`--no-toroids`).
- Web: a notice "Inputs changed — select Design filter to update the result and downloads."
  when the form no longer matches the result shown.

### Changed

- Help, error messages, table output, and wizard and web labels were rewritten in plain
  language with one term per concept: "build simulation" (was realized-build analysis),
  "ideal values" and "chosen parts" (were calculated exact values and selected nominal
  build), "toroid winding suggestions" (were screened candidates), "tolerance cases" (were
  tolerance corners), "response check" (was response validation), "Use:" / "Nearest single:"
  (were Nearest Std / Parallel Std). Errors name fields in words instead of snake_case and no
  longer pass through Python's own conversion messages.
- Caveats print once where they apply: the toroid "Not checked" line appears once per group
  of inductors in the build simulation, and the random-case and toroid limits only when used.
  Nominal-build SPICE comments follow the same rules: each warning once with its parts
  (`* warning: C1, C2: Below 1 pF …`), and the toroid limitation only when a toroid was used.
  `--toroid-compact` adds a legend line for its percentage.
- Bandpass design warnings print once: inside the table for table output (also in the web
  page), on stderr for values-only, JSON, CSV, SPICE, and response-data output.
- Bandpass human-readable text (build simulation, warnings, limits) uses the table part names
  (Cp1, L1, Cs12, Ce_in, Ce_out) instead of the circuit names.
- Bandpass values-only output (`-q`) lists the capacitors in table order (Ce_in first, then the
  coupling capacitors, Ce_out last). This changes stdout order for scripts that parse it; CSV
  and JSON order is unchanged.
- SPICE comment labels changed: `* realization:` → `* values:` and `* substitution:` →
  `* part used:`. The `key=value` pairs on those lines and every element line are unchanged.
  Decks stay plain ASCII: readable symbols in comments are written as ASCII (`L1-L3`, `ohm`).
- The bandpass calibration solver's four internal failure messages became one plain message;
  for Chebyshev it advises a smaller ripple. The solver reason stays on `__cause__`.
- Negative resonator-capacitor errors name the capacitors (for example `Cp2`) and give advice
  that works for the case: a narrower band or fewer resonators when the coupling capacitors
  empty a tank (the resonator impedance cannot change that), or a lower resonator impedance or
  inductance, or a narrower band, when only the end tanks (`Cp1`, `Cpn`) go negative.
- Bandpass plots are titled `Simulated Response, ideal parts (dB)` and `Simulated Response
  Detail`: they simulate the calculated circuit with lossless, exact-value parts, and the
  shape warning compares that with the ideal response shape. Low-pass and high-pass plot
  titles are unchanged.
- Python API: an explicit `BuildConfig.match_policy.allow_sub_pf=True` passed to
  `filter_lib.design` is combined with `DesignRequest.allow_sub_pf` (either one allows sub-pF
  parts) and now also applies to the table, CSV, and JSON choices.
- The advice above 40% fractional bandwidth now suggests a high-pass filter followed by a
  low-pass filter instead of a transmission-line design.
- The CLI usage line names positional arguments `FILTER_TYPE`, `TOPOLOGY`, `FREQUENCY`, and
  `COUPLING`.
- **`-n` errors (scripts may notice):** every bad `-n` on all three subcommands now prints
  `Error: Number of components must be from 2 to 9` (or `Number of resonators …`) and exits
  with status 1. Before, band-pass `-n 1`/`-n 10` and any non-whole `-n` (`3.5`, `x`) were
  argparse errors with a usage dump and exit status 2. The help shows `-n N`.
- **`--fre` (scripts may notice):** because both `--frequency` and `--freq` now exist, the
  abbreviation `--fre` is ambiguous and refused; use `--freq` or `--frequency`.
- The wizard and web UI offer the same options with the same labels, defaults, and order. Both
  default Toroid windings to **Best, detailed** (the CLI default; the wizard used Up to 3), put
  Qu/QL/QC in the band-pass design section, list the high-pass topology as Pi then T (T stays
  the default), use the 14.175 MHz / 350 kHz band-pass example, and pre-fill the build fields
  with the CLI defaults (5 %, 10 %, 0 extra cases, seed 0, 601 points; a blank field takes the
  default). The wizard's text plot is now off by default, as in the web and CLI.
- Both UIs label the build toroid box **Simulate inductors as the suggested toroid windings**,
  ticked by default (unticked = `--no-toroid-build`). The web form field is now `toroid_build`;
  the 2.2.0 field `no_toroid_build=on` is still accepted.
- Wizard: the build section no longer has a resonator Qu field (it moved to the band-pass
  screen), and Output options lists Format, standard capacitor values, sub-pF, toroid windings,
  text plot, raw units, response data file, and build simulation in the web's order; Enter
  visits each control in that order without ticking it. The messages it gave on **Show
  results** for raw units with an E-series, Values only with the text plot, and build fields
  without the build box are gone, because those controls are now disabled with a reason.
- Web downloads use the inputs of the result shown (a snapshot kept with the result), not the
  form as it is now. A disabled control's visible value is used by each download that can show
  it (Values only with None downloads JSON as `--format json --no-match`). The response data
  downloads leave out Qu/QL/QC instead of refusing them, matching `--plot-data` without them
  and the wizard's response data file; Components (CSV) and SPICE – calculated values still
  refuse resonator Q the result used. The wizard's saved JSON and CSV files follow the same
  mapping.
- Web band-pass Chebyshev with an out-of-range resonator count (for example 10) now reports
  `Number of resonators must be from 2 to 9` first, as the CLI does, instead of the odd-count
  message.
- The wizard shows the reason next to a disabled CSV export choice: the build simulation or
  resonator Q in the result.
- Wizard and web: disabled Qu/QL/QC now say "Resonator Q values are not used with Values only
  or CSV output; choose Table or JSON to use them" instead of asking to remove values that
  cannot be edited. A request that still sends them is refused with the earlier message.
- Wizard and web: a nonzero **Random seed** with 0 **Extra random tolerance cases** is refused
  ("Random seed requires a positive number of extra random tolerance cases"), as the CLI
  refuses `--seed` without `--sample-count`.
- Web: when options become unavailable, their reasons are also announced to screen readers.
- SPICE decks turn any non-ASCII character in comment text into ASCII (accents dropped, other
  symbols `?`) instead of refusing the export.

No JSON key, JSON enum value, CSV column, flag, or choice value was removed or renamed (new
spellings are additive aliases), and numeric results are unchanged.

### Fixed

- Saving from the wizard no longer stops the app when the folder it was started from has been
  deleted; it shows a plain message instead. Other write failures (for example permission
  denied or a full disk) now show the system's short reason instead of Python error text.
- Wizard: Values only with the default E24 no longer fails on **Show results**; a blank build
  tolerance, seed, or point count takes the CLI default instead of being refused; and unticking
  the build box no longer leaves its hidden fields able to block the result.
- Wizard: a build ticked but disabled (Values only or CSV) no longer runs with the result, so it
  can no longer fail or delay it. The saved JSON that uses it is calculated when you save it
  ("Preparing the JSON file…"); a failure saves no JSON, says why, and still saves the response
  data file. Hidden build fields are no longer checked for the result or focused, and values
  typed in the build fields are kept when the box is unticked.
- Wizard: a disabled toroid-detail choice could still be selected with Space from the arrow-key
  highlight; it now cannot.
- Web: a download could differ from the result on screen when the form had been edited after
  the result; downloads now always describe the result shown.
- Web: an option that cannot apply (for example the text plot with JSON, or **Allow capacitors
  below 1 pF** with Values only) was silently ignored; it is now disabled on the page and
  refused in hand-made requests with the same reason.

## 2.2.0 — 2026-10-07 — Web UI and Shared Design Service

Version 2.2.0 also ships every change in the 2.2.0 sections below, which were made after 2.1.0.

### Added

- **Web UI** (`filter-calc web`): a local browser interface for lowpass, highpass, and
  bandpass design with the same options as the CLI and the wizard. The page shows the CLI's
  own table text, and downloads are byte-identical to the CLI's JSON, CSV, exact and
  nominal-build SPICE, and response-data output. It binds to `127.0.0.1:8765` by default and
  warns on any other address. It has no authentication and is meant for use on one computer.
- **SVG response plot** in the web UI, drawn from the same samples as the response-data
  export.
- **Optional `web` extra** (FastAPI, uvicorn, Jinja2, python-multipart). The core install is
  unchanged. Without the extra, `filter-calc web` exits 1 and prints how to install it.
- **Same-page check**: the server refuses browser submissions from other sites (HTTP 403)
  and requests addressed to a host name other than loopback or its bind address. Scripts
  are unaffected.
- The web applies the CLI's output rules, including refusing resonator-loss Q (Qu, QL, QC)
  for outputs that cannot show it.

### Security

- The web UI sends a self-only Content Security Policy, `nosniff`, and `no-referrer` on every
  response, including unexpected errors.
- HTMX runs with eval and swapped-script execution turned off; the vendored `htmx.min.js`
  hash is recorded beside its license and checked by a test.

### Changed

- The CLI handlers and the wizard now share one orchestration path, `filter_lib.design`
  (request validation, synthesis, optional realized-build analysis, rendering, and exports).
  CLI and wizard output is unchanged.
- The development group uses `httpx2`, the HTTP client Starlette's test client now prefers.
- CI installs the `web` extra for the coverage matrix, adds a core-install job that runs the
  suite without it, pins every GitHub Action to a commit SHA, and allows the test matrix 30
  minutes (coverage on Python 3.10 approached the old 20-minute limit).

## 2.2.0 — 2026-09-22 — Accuracy and Stability Fixes

A test-suite review used mutation spot-checks, independent reference models, and CLI/wizard
crash grids. It found the defects below. Each fix has a regression test that fails on the
previous code.

### Fixed

- **LP/HP `--plot` threshold summary**: crossings came from the coarse plot grid and were off
  by up to 1.6% (`lp ch pi 10MHz -n 9 -r 0.01 --plot` printed −3 dB at 10.7M; exact 10.87 MHz).
  Labels are now bisected on the analytic response. The `(-3dB)` plot marker and the wizard
  share the fix.
- **E-series pair limit**: the 10:1 part-ratio limit was compared after binary64 rounding, so
  exact 10:1 pairs were rejected in some decades only. E12 110 pF now selects 10 pF + 100 pF
  (0%) instead of 27 pF + 82 pF (−0.91%). Harmonic (inductor) pairs are fixed the same way.
  About 1% of recommendations change, and none is less accurate. When two pairs give exactly
  the same nominal value, the more balanced pair is chosen in every decade: E24 143 pF is
  68 pF + 75 pF, not 13 pF + 130 pF.
- **Bandpass header precision**: the lower and upper cutoffs were rounded to 4 significant
  figures, which hid the true edges (14.00108 / 14.35108 MHz printed as 14 / 14.35 MHz). They
  now carry enough digits to restate the bandwidth. Headers restate typed inputs exactly
  (`7.0735 MHz`, `12345 Ohm`) instead of `7.074 MHz` and `1.234e+04 Ohm`.
- **Sub-nanohenry inductance** printed with 1–2 significant figures (15.9 pH as `0.02 nH`).
  Inductance now has a pH unit, and values below 1 pH use scientific notation.
- **Oversized values**: values at 1000× or more of the largest prefix printed hundreds of
  digits. They now use scientific notation in the base unit. Capacitance gains a plain `F`
  step. Compact plot labels roll over (`1e+03M` → `1G`).
- **Wizard quit hang**: quitting, Esc, or Design Another during a long realized-build analysis
  left the worker thread running for minutes. The analysis now polls a cancellation check
  before each case.
- **Wizard worker errors**: an unexpected exception in the Results worker exited the app. It is
  now shown as "Calculation failed: …".
- **`BrokenPipeError`**: piping CLI output to `head` printed a traceback; it now exits quietly.
- **`--sim-build` runtime with extreme accepted inputs**:
  - `--source-resistance 1e-300` and `--capacitor-q 1e-300` took 18–35 s. The high-precision
    solver no longer evaluates every admittance at elimination precision, and a port much
    stronger than every branch now takes an exact pinned-node float path. LP cases run in
    0.2–1.1 s.
  - `bp ch -n 9 -r 3 --sim-build` takes 7.8 s instead of 12.3 s, with identical results.
- **Clear messages instead of internal ones**:
  - Too-narrow bandwidth (previously "frequencies must be strictly increasing" or "math
    domain error") now states the minimum fractional bandwidth.
  - A tank impedance or inductance that is too low names that input and its limit.
  - A gain below the binary64 range names the evaluation ports and Q.
  - CLI parse errors name the option (`Bandwidth must be positive: 0`, `Source resistance …`).
  - The wizard no longer doubles "Invalid frequency:" or shows an `inf%` bandwidth hint, and
    build-option errors focus the field that was actually parsed.
- **Float noise in JSON part values**: preferred values were built as `mantissa * 10.0**decade`,
  and that double rounding printed 82 pF as `8.199999999999999e-11` and 47 pF + 270 pF as
  `3.1700000000000004e-10`. Each part and each pair value is now the correctly rounded decimal
  (`8.2e-11`, `3.17e-10`). Recommendations and printed tables are unchanged.
- **High-precision solver accuracy beside an extreme port**: the fallback subtracted branch and
  port logarithms in binary64. With a scale near 690, that left each branch admittance with a
  1e-13 relative error, enough to erase a near-resonant cancellation: a 1e-300 ohm source one
  part in 1e16 off an input trap's resonance returned 0 instead of |V| = 1. The difference is
  now exact, and the fallback's worst error there falls from 100% to about 5e-16. The CLI and
  wizard do not reach this path within the input limits; direct API callers do.
- **Validation convention**: `refine_response`, `build_frequency_grid`, and the toroid wire
  helpers now raise `ValueError` instead of leaking `TypeError`, `OverflowError`, or
  `ZeroDivisionError`, or returning `inf`.

### Changed

- The CLI bandpass table and the wizard bandpass table come from one renderer. The CLI table
  gains the `Response validation:` line, and the wizard table gains the lower and upper cutoff
  lines.
- CSV output from the CLI and wizard saves uses LF line endings with one final newline. Wizard
  JSON saves also end with a newline, byte-identical to the CLI.
- `analyze_build(..., *, should_cancel=None)` accepts an optional cancellation check and raises
  `BuildAnalysisCancelled` (from `filter_lib.shared.build_types`).
- New input limits reject values no lumped filter contains, which previously could keep an
  analysis running for minutes. Component Q (`--inductor-q`, `--capacitor-q`, the wizard's
  resonator Q, and bandpass `--qu`/`--ql`/`--qc`) must be in `[0.01, 1e9]`. Build and SPICE
  source/load resistances must be within 1e-6 to 1e6 times the design impedance. Every value
  inside the limits completes in seconds (at most about 7 s for a 9-resonator bandpass at
  default settings). An out-of-range value is rejected with a message stating the range, and
  the wizard focuses the offending field. The ranges live in
  `filter_lib/shared/physical_input_limits.py`.

### Removed

- Library API: `bandpass.diagrams.print_top_c_diagram`. The shared bandpass table renders the
  diagram with `format_top_c_diagram`; use `print(format_top_c_diagram(n))` for the old output.

### Tests

- The suite grows from 2,916 to 4,179 collected tests, and line+branch coverage rises to about 99%.
- New tests check results against independent references: a separate Top-C ABCD model,
  closed-form prototypes, Cramer's rule and reciprocity for the solver, and 50-digit
  arithmetic.
- New tests check that JSON, CSV, table, and wizard output carry the calculated values.
- A crash grid covers every CLI option.
- Every documented `uv run filter-calc` example now runs as a test.
- Mutation kill rates rose from 57–95% to 78–99%, depending on the area.

## 2.2.0 — 2026-09-22 — Dead Code Cleanup

### Removed

- Library API: unused helpers are removed from `filter_lib.shared` submodules. Some have an
  exact equivalent, some only an alternative, and some no replacement:
  - `toroid_core_data.list_sources`: no replacement. Look up individual source IDs with
    `get_source`.
  - `ToroidCore.source_for(group)`: pass `dict(core.field_sources).get(group)` to
    `get_source` when it is not `None`. `field_sources` holds `(field_group, source_id)`
    pairs, not source records, and an unrecorded group has no entry, where the old method
    returned `None`.
  - `ToroidRecommendation.ranking_key`: no replacement. `recommend_cores` already returns
    candidates in ranked order.
  - `MechanicalFit.wire_length_m`: use `wire_length_mm * 1e-3`, which is exactly how the
    field was computed.
  - `numeric.require_integer`: no replacement.
  - `MatchedSimSummary.deprecated`: no replacement needed. The `--sim-matched` JSON still
    reports `"deprecated": true`.
  - Removing the `wire_length_m` and `deprecated` fields shifts the positional order of the
    later `MechanicalFit` and `MatchedSimSummary` fields. Callers that construct either
    dataclass should pass those fields by keyword.
  - `strict_json.strict_json_dumps`: use `dumps_strict`, the function it aliased.
  - `branch_admittance.branch_admittance`: no replacement. `solve_s21` and
    `solve_transducer_power_gain` compute branch admittances internally.
  - `matched_simulation.simulate_pair`: no exact replacement. `run_matched_simulation`
    measures the calculated and nominal builds through build-realization analysis.
  - `topology_diagrams.print_pi_topology_diagram` and `print_t_topology_diagram`: `print()`
    the result of the matching `format_*_topology_diagram` function, which gives identical
    output.
  - `transfer_response_dispatch.make_bp_response_db`: for the same ideal-prototype response,
    call `bandpass.ideal_response.magnitude_db(f, f0, bw, order, filter_type, ripple_db)`
    with a canonical filter-type name; it does not accept aliases such as `bw` or `ch`.
    `make_bp_netlist_response_db(result)` is a different model: it returns the simulated
    response of the synthesized circuit.
- `python -m filter_lib.wizard.app` is removed; run `filter-calc` or `filter-calc wizard`.
- Unused private aliases in the `bandpass.calculations`, `build_simulation`, and
  `netlist_simulation` compatibility facades are removed; import the implementation modules
  directly.

### Input and API contracts

- `--format spice` and `--sim-build` with a cutoff near the float maximum (for example
  `1.7976931348623157e307`) now exit with `Error: frequency span must be positive and finite`
  instead of an `OverflowError` traceback.
- `solve_transducer_power_gain`, `solve_s21`, and the transducer-gain evaluator raise
  `ValueError: output voltage magnitude must be finite` instead of `OverflowError` when the
  output voltage magnitude exceeds the float range.
- Loading the packaged toroid data rejects overflowing number literals such as `1e999`,
  non-finite core fields, and a negative A_L tolerance.

## 2.2.0 — 2026-09-22 — Source Bug Remediation

### Input and API contracts

- Frequency, impedance, and inductance parsing now reports an exponent beyond the decimal
  range (for example `1e1000000000`) as `must be positive and finite`. It previously raised
  an internal `decimal.Overflow`: a traceback at the CLI and an unhandled error in the wizard.
- LP/HP `frequency_response` accepts every `FILTER_TYPE_ALIASES` key, adding `b` and `c`,
  through the shared canonicalizer. An unknown type now raises the shared message
  `Unknown filter type '<name>'; expected one of butterworth, chebyshev, bessel ...`.
- Harmonic (inductor) parallel pairs below about 1e-308 no longer collapse to 0.0 with a
  −100 % error. The value is computed on exactly scaled parts, so every selection in the
  normal range is bit-for-bit unchanged.
- `export_response_json` raises `ValueError` instead of `TypeError` for non-JSON metadata keys
  or values.

### Output formatting

- `--plot-data csv` writes each frequency as the shortest decimal that round-trips to the same
  binary64 value (`1000000.0`, `1096478.196143185`). This replaces the `%.6g` format from
  2.0.0, which merged distinct narrow-band frequencies. A 1 GHz / 100 kHz bandpass sweep now
  has 601 distinct, increasing CSV frequencies that equal the JSON `frequency_hz` values.
- No output prints a negative zero. Response data, E-series error cells, toroid turn errors,
  build peak and half-power values, and `--sim-matched` deltas now show `0.00` (or `+0.00`
  where a sign is always shown) instead of `-0.00`. In the E-series table, an error that
  rounds to zero now prints `(0.0%)` whatever its sign, where a tiny positive error used to
  print `(+0.0%)`.
- A derived user Qu (for example from `--ql 180 --qc 500`) prints as `Qu=132.4` instead of
  `Qu=132.3529411764706`. Compact values such as `100`, `12345`, or `1e+06` print as
  before. A precise Qu keeps at least four significant digits and all of its integer digits,
  and more only when needed to keep two different Qu values distinct. The
  `Loss-model complete-resonator unloaded Q` line and its `Derived from QL=… and QC=…` values
  follow the same rule, so `--qu 12345` prints `12345` rather than `1.234e+04`, and a widened
  Qu reads the same on both lines. JSON keys and values are unchanged.

### ASCII plots

- Both renderers and both full-plus-zoom pair renderers skip non-positive frequencies before
  ranging the log axis. An input with no positive frequency returns a single
  `No data to plot`. The LP/HP renderer previously raised `math domain error`, and the
  bandpass renderer pinned its axis at 1 Hz. A NaN, infinite, or non-numeric frequency raises
  `Plot frequencies must be finite real numbers`.
- Empty columns inside the plotted span are filled with the response interpolated in
  log-frequency. The default 51-point LP/HP sweep no longer leaves a blank column near the
  right edge. Narrow peaks keep their full height.
- The passband-detail view is omitted when no sample reaches its window, instead of drawing
  an empty grid.

### Wizard

- The ripple fields apply the same `0 < ripple <= 3.0 dB` rule and messages as the Next button,
  so a legal ripple below 0.01 dB is no longer styled invalid. The order and resonator fields
  accept only integers 2–9, so `3.5` is styled invalid before Next rejects it.

### Toroid candidates

- Table output (CLI and wizard, full and compact) now states once per section that RF Q,
  core loss, SRF, saturation, thermal rise, and power handling are not assessed. JSON and CSV
  already carried this per candidate and are unchanged.
- Wire length uses the reported datasheet wire diameter (AWG 14 on T68-2: 1.600 mm, not the
  formula's 1.628 mm). For example, the realized-build substitution line
  `on T68-2, 12 turns of AWG 14` now shows `277 mm` instead of `278 mm`. Build JSON
  `wire_length_mm` changes to match.
- Geometry-estimate DCR uses IACS annealed copper (1.724e-8 Ω·m), the basis of AWG tables,
  instead of 1.68e-8 Ω·m. Manufacturer-table DCR is unchanged.
- The A_L tolerance note is derived from the candidates shown instead of hard-coded as ±5 %.
  When candidates differ, the note refers to each candidate's L range line. A section with
  no candidates omits the note.

### Performance and messages

- `--sim-matched` measures only the calculated and nominal circuits instead of running and
  discarding the full tolerance screening. For a 14.175 MHz / 350 kHz three-resonator
  bandpass, the analysis dropped from 3.18 s to 0.12 s (26×; CLI wall time 3.25 s to 0.26 s).
  Measured values are bit-identical; only the negative-zero formatting above changes the text.
- Build measurements validate each circuit once, not at every frequency. For the same design,
  `--sim-build` analysis dropped from 1.77 s to 1.36 s (1.30×), with bit-identical measurements.
- A bandpass bandwidth below the binary64 resolution of f0 now reports `bandpass bandwidth is
  too small relative to f0 to form a sweep span`. `frequency span must be finite` remains for
  an overflowing span.
- Usage errors use a singular verb for one flag (`--capacitor-tolerance requires --sim-build or
  --format spice`, `... affects tolerance analysis ...`).

## 2.2.0 — 2026-09-22 — Test Suite Audit

- Tests now check component values and responses against published prototype tables and
  independent closed-form or ABCD calculations, rather than repeating implementation formulas
  or asserting only counts, types, and non-empty output.
- Test files named after audits or coverage passes were dissolved into behavior-named files,
  and duplicated tests were removed after confirming no line lost its only coverage.
- Small-magnitude `pytest.approx` comparisons now set `abs=0`; the default 1e-12 absolute
  tolerance had made several picofarad and near-zero checks vacuous.
- Wizard direct-handler stubs are installed with `monkeypatch`, which fixes an order-dependent
  test. New mounted Textual journeys cover each design screen's widgets and focus chain.
- Runtime-budget tests carry a registered `runtime_budget` marker. CI and the documented local
  gates select them by marker instead of by hard-coded test ids, and `--strict-markers` is on.
- The deprecated `--sim-matched` compatibility tests share their expensive simulations, which
  cut about two minutes from a coverage run.

## 2.2.0 — 2026-09-22 — Wizard Toroid Output

- Wizard table output for lowpass, highpass, and bandpass now includes the screened toroid
  winding candidates. It previously omitted them even though wizard JSON and CSV output
  included them. The saved text file follows the on-screen output.
- Output Options adds **Toroid Winding Detail**: Full (default, up to three candidates, as
  `--toroid-full`) or Compact (one line for the best candidate, as `--toroid-compact`).
- Realized-build substitution lines now show winding wire gauge and length, for example
  `on T68-2, 12 turns of AWG 14 (278 mm)`. Build JSON substitution records add `wire_awg`
  and `wire_length_mm`, which are `null` when no screened winding was used. This applies to
  both the CLI `--sim-build` and the wizard.
- CLI table and toroid output are unchanged. CLI and wizard now share one toroid-section
  formatter.

## 2.2.0 — 2026-09-07 — Response Measurement Accuracy

- Build analysis now evaluates requested passband boundaries, refines extrema and half-power
  crossings, and checks successive meshes for convergence. Every tolerance case uses the same
  policy. Unresolved cases and out-of-window skirts remain visible with explicit summary omissions.
- Reported bandwidth identifies its local reference peak and selected connected region;
  disconnected regions and global peak gain remain separate quantities.
- BP plots and response exports use bandwidth-relative windows with center/edge landmarks.
  CLI and wizard share evaluated threshold tables; passband detail also zooms horizontally.
  Narrow-band labels retain enough digits to distinguish the skirts.
- BP SPICE exports use a bounded bandwidth/order-aware linear sweep. LP/HP retain their
  logarithmic sweep. External-SPICE execution is not a bundled test dependency.
- Top-C validation explicitly covers passband and near-stopband behavior. Actual lossless
  circuit harmonic samples and Cohn/equivalent-loss center comparisons are informational;
  synthesis formulas, solver and existing acceptance gates are retained.
- Precise user Q values retain distinct loss-estimate keys instead of colliding with a standard
  example through compact-number formatting.
- Added independent ABCD circuit regression coverage and updated interpretation, theory,
  caveats, architecture, testing and sample-output documentation.

## 2.1.0 — 2026-07-19 — Accuracy, Build, and Release Remediation

This release turns calculated values, physical-part choices, simulations, and limitations into
separate auditable contracts.

### Accuracy and numerical behavior

- Replaced formula-only Top-C claims with per-design calibration and independent netlist
  verification of both −3 dB skirts, connected/outer regions, passband shape, Chebyshev ripple,
  and representative stopband samples. Results expose `response_validation_status`; known
  unrealizable cells fail cleanly.
- Added independent bandpass tank reactance/inductance controls and explicit complete-resonator
  versus component-Q semantics. Extreme-but-representable calculations now use stable
  log-domain, cancellation-resistant, Decimal-scaled, and adaptive Decimal-nodal paths.
- Public numeric APIs consistently reject booleans, wrong types, NaN/infinity, invalid ranges,
  impossible allocations, and non-finite final results with `ValueError` rather than leaking
  interpreter exceptions.
- Explicit `--fl`/`--fh` values are preserved in `requested_parameters` and build `target`
  metadata; reconstructed calculated edges agree within floating precision.

### Buildability and output truthfulness

- Replaced implicit nearest-value behavior with a deterministic capacitor policy: prefer a
  single within 1%, choose a parallel pair only for at least 0.5 percentage-point improvement,
  and require expert action below 1 pF. Table, wizard, JSON, CSV, build, and SPICE surfaces state
  the selection or explicit fallback.
- Added `--sim-build`: selected physical branches, exact fallbacks, constant-series-loss models,
  separate evaluation ports, deterministic tolerance corners, and optional seeded bounded
  samples. Output labels this as simulation—not measurement, yield, probability, or guaranteed
  worst case. `--sim-matched` remains a deprecated compatibility alias.
- Added generic exact and nominal-build SPICE decks from the same named circuits used internally.
  The CLI defaults to `nominal-build`; comments distinguish load voltage from transducer gain.
- Restricted automatic toroid candidates to exact primary-source-verified T25-6, T50-2, and
  T68-2 records. Reports preserve provenance and published winding capacity while explicitly
  declining RF-Q, SRF, core-loss, saturation, thermal, and power claims.
- JSON is strict and finite, CSV is rectangular and policy-auditable, response exporters validate
  every sample, and contradictory/ignored CLI and wizard option combinations now fail visibly.

### Wizard, packaging, and verification

- Added wizard build-analysis controls, detached calculation snapshots, revision-guarded worker
  publication, stale-worker cancellation, failure-safe export, UTF-8/CSV-safe saves, and clear
  Design Another/Export/Quit actions.
- Split synthesis, verification, realization, solver, output, and wizard responsibilities into
  focused modules while retaining supported public facades.
- Package metadata now requires Python 3.10+, ships runtime data, and reports version 2.1.0.
  CI uses current pinned major actions, runs Ruff and coverage-gated tests on Python 3.10–3.13,
  inspects wheel/sdist contents, and smoke-tests the installed wheel.
- The suite now contains more than 2,000 tests with a 90% CI line-coverage floor, including a
  maintained 128-cell bandpass study, solver analytic references, machine-output contracts,
  packaging checks, and real Textual pilot flows.

---

## 2026-07-06 — Math-Audit Remediation + Matched-Value Simulation

**BREAKING**: Chebyshev LP/HP ripple parameter now capped at 3.0 dB (was no upper bound in LP/HP CLI, wizard and bandpass already had the cap). Ripple value of 3.5 dB now errors "Ripple must be at most 3.0 dB" instead of accepting it.

**Chebyshev cutoff convention (display + docs)**: Chebyshev LP/HP table output now prints under the header: "Note: Chebyshev cutoff = ripple-band edge (attenuation = ripple at fc); see threshold table for the -3 dB frequency." Butterworth/Bessel LP/HP do NOT print this note. Bandpass `bw` remains true -3 dB BW. [filter-theory.md](filter-theory.md), [project-overview-pdr.md](project-overview-pdr.md), and README already got targeted edits in earlier phases.

**Bandpass insertion-loss estimate (Cohn 1959)**: New table line: "Est. insertion loss (Cohn): X.X dB @ Qu=100, X.X dB @ Qu=250" (plus user's `--qu` value when given, optional flag). Formula: `IL ≈ 4.343·Σgᵢ/(fbw_synth·Qu)` dB. JSON adds top-level `il_estimates` mapping (e.g. {"100": 3.47, "250": 1.39}); `q_min` unchanged. Bandpass result dict also gained `fbw_synth` field.

**Relabeled Q-safety text**: Old line "Minimum Component Q:" relabeled to "Minimum usable Q (severe loss at this value):" in both LP/HP/BP CLI table output and wizard, matching the design intent.

**Toroid wire-length correction**: Per-turn wire-radius term changed from 4·r_wire to 2π·r_wire (corner arcs sum to a full circle). Wire lengths/DCR values in any doc examples are now a few % higher; turn counts and core rankings unchanged. E.g. T50-2 N=10 AWG22 is now ≈170 mm (was ≈163).

**Bessel bandpass phase caveat (docs only)**: LP→BP transform does not preserve flat group delay. Already added to [caveats-and-known-issues.md](caveats-and-known-issues.md) ("Bessel Bandpass Group Delay" section) and [filter-theory.md](filter-theory.md).

**New `--sim-matched` flag**: Re-simulates the circuit with capacitors replaced by their recommended E-series matches (single or parallel, whichever |error| is smaller; parallel combos simulated as combined value), inductors kept exact. Prints a "Matched-Value Simulation (E24)" comparison block after table output: LP/HP show -3 dB cutoff + worst passband dev with Exact, Matched, Delta columns; BP shows Center f0 / -3 dB BW / Lower edge / Upper edge / Worst passband dev. `--sim-matched --no-match` is a usage error. JSON adds additive `matched_sim` key. New module: `filter_lib/shared/matched_simulation.py`.

**Test Stats**: 1274 tests passing, 95% coverage.

---

## 2026-06-12 — Validation Hardening + Test Strengthening

- **`--version` fallback**: CLI falls back to `filter_lib.__version__` when distribution metadata is unavailable, so source-checkout runs don't fail during parser construction; `__version__` corrected to 2.0.0.
- **Wizard ripple validation**: all three parameter screens reject non-finite (NaN/inf) Chebyshev ripple before storing it in filter state, with regression coverage.
- **Test strengthening**: stronger assertions and added coverage across bandpass, E-series, CLI, and netlist-simulation tests; unreachable defensive guards removed from `eseries.py`, `lp_hp_base_transfer_functions.py`, and `plot_threshold_analysis.py`.

**Test Stats**: 1227 tests passing, 94% coverage.

---

## 2026-06-12 — Capacitors-Only E-Series Matching

**BREAKING**: E-series matching now applies to capacitors only. Inductor standard-match
data has been removed from JSON and CSV export surfaces, including wizard exports;
text table output now directs inductors to be wound to value using the toroid
recommendations.

Also in this consolidation: LP/HP rendering (CLI and wizard) now goes through one shared
module. The wizard component table consequently adopts the CLI's primary-component-first
column order — lowpass T and highpass Pi tables now list Inductors in the left column
(previously the wizard always showed Capacitors first). Internal export surfaces deleted:
`filter_lib.shared.filter_result`, `filter_lib.wizard.validation`, `filter_lib.wizard.widgets`.

---

## 2026-06-12 — Unified Response-Export Schema + Wizard Plot Export

**BREAKING (clean break, user-decided)**: `--plot-data json|csv` now emits one unified schema for LP/HP/BP from `shared/response_export.py` (the three divergent implementations in `shared/transfer_functions.py`, `bandpass/transfer.py`, and `shared/plot_data_export.py` are deleted).

Old → new JSON key mapping (what `--plot-data json` actually emitted before):
- LP/HP: top-level `filter_type`/`cutoff_hz`/`order`/`ripple_db` → nested `filter` block: `category`, `response_type`, `order`, `cutoff_hz`, `topology`, `ripple_db` (Chebyshev only). `data` unchanged.
- BP: previously a flat object — `filter_type` → `filter.response_type`; `f0_hz` → `filter.f0_hz`; `bandwidth_hz` → `filter.bw_hz`; `order` → `filter.order`; `data` unchanged. `filter.category` and `filter.coupling` are new keys. (None ripple was already omitted.)
- CSV: header `frequency_hz,magnitude_db` unchanged; magnitudes stay 2-decimal; BP frequencies change from raw float repr (`14175000.0`) to `%.6g` (`1.4175e+07`), matching LP/HP.
- Library API: the separate `filter_lib.bandpass.export_response_json/csv` functions (nested `{"filter": {type, response, n_resonators}, "frequency_response": [{freq_hz}]}` shape, `freq_hz` CSV header — never wired to the CLI) are deleted; use `filter_lib.shared.response_export`.

**New**:
- Wizard Save now honors the Output Options "Export Plot Data" choice: a second `{category}-{timestamp}-response.{json|csv}` file is written next to the component file (LP/HP from the analytic response; BP from the netlist-simulated sweep). Save notifications show absolute paths for every file written.
- Single `chebyshev_polynomial` implementation (cos/cosh magnitude form, numerically stable outside the passband) in `shared/transfer_functions.py`; the bandpass duplicate is deleted, equivalence-tested against the classic recurrence.

**Test Stats**: 1206 tests passing.

---

## 2.0.0 — 2026-06-12 — Breaking CLI Cleanup + Chebyshev G-Value Unification

One coordinated breaking release so the CLI surface changes land once.

**BREAKING CHANGES**:
1. **`-t` short flag removed** from all three subcommands. `--type` remains; new `-T` short flag for `--topology` on lowpass/highpass. Bandpass keeps `-c/--coupling` unchanged.
2. **`--verify` removed** from `bandpass` — its three self-checks are covered by the unit test suite.
3. **`CHEBYSHEV_G_VALUES` lookup table deleted** (`shared/constants.py`); `bandpass.get_chebyshev_g_values` now computes g-values via `shared/chebyshev_g_calculator` for **arbitrary ripple in (0, 3.0]** (was limited to 0.1/0.5/1.0 dB). The `filter_lib.bandpass.CHEBYSHEV_G_VALUES` re-export is gone.
4. **Default resonator count is 3** (was 2) so the default works with Chebyshev (odd order required).
5. **Toroid table output defaults to top-1 core per inductor** (was top-3). New `--toroid-full` flag restores top-3 in table output; JSON always carries top-3 (CSV rows carry the best match).
6. **Missing required args now exit 2 with a usage line** (argparse error including a working example) instead of `Error: ...` with exit 1.
7. **Supplying `-r/--ripple` with butterworth/bessel warns on stderr** ("ripple is only used by Chebyshev; ignoring") and proceeds. Bandpass ripple is range-validated: `0 < r <= 3.0`.

**New**:
- `wizard` (alias `w`) registered as an explicit subcommand (no-arg invocation still launches it).
- `--version` on the root parser (reads package metadata).
- Exact dB→neper constant `40/ln(10)` in the Chebyshev calculator (was hardcoded 17.37); g-values now match published tables to <1e-4.
- Help text: frequency flags explain the k/M/G suffixes ("m is MHz, not milli"); bandpass `-b` documents true −3 dB bandwidth semantics; epilog examples all execute as written.

**Test Stats**: 1201 tests passing.

---

## 2026-04-24 (Follow-up) — Chebyshev BP 3dB Semantics & Wizard Corrections

Fixes to core filter semantics and wizard display logic, with comprehensive regression testing.

**Key Fixes**:
1. **Chebyshev BP 3dB semantics** — User-supplied `bw` is now true -3dB BW (not ripple-edge BW). New `chebyshev_3db_deviation(order, ripple_db)` helper in `bandpass/transfer.py` computes scaling factor `delta_3dB = cosh(acosh(1/ε)/n)`. Synthesis divides `fbw` by this factor; magnitude plot scales `delta` up by same factor. Butterworth/Bessel unaffected (already land at -3dB).
2. **Wizard HP inductor parallel math** — `format_eseries_recs` now takes `parallel_mode` parameter (`"additive"` for caps, `"harmonic"` for inductors). Wizard now correctly passes `parallel_mode="harmonic"` for HP/LP/BP inductor combos. Was using additive math (incorrect) before.
3. **NaN/infinity validation hardening** — Public float parameters across `lp_hp_base_calculations.py`, `bandpass/calculations.py`, `bandpass/transfer.py`, `transfer_functions.py` now reject NaN/inf with: `if not math.isfinite(x) or x <= 0: raise ValueError("X must be positive and finite")`. Kept "must be positive" substring for regex test compatibility. Also: `frequency_sweep` and `generate_frequency_points` reject `points < 2`.
4. **Wizard export format preselect** — `ResultsScreen` now calls `_preselect_export_format()` on mount to honor user's Output Options export format choice (json/csv/txt).
5. **Regression test suite** — New `test_codex_review_fixes.py` (426 LOC, 40 tests) covering Chebyshev BP 3dB semantics, wizard HP harmonic parallel, NaN/inf validation, export format preselect.

**Test Stats**: 1086 tests (+40), 94% coverage.

---

## 2026-04-24 — Coverage Pass + Bandpass / Validation Hardening

Coverage expansion: 826 → 1046 tests (+220, ~27% growth), 78% → 94% coverage. Four new test modules (189 tests) + expanded existing modules covering CLI coverage gaps, transfer function dispatch, wizard screen navigation, input validation, and event handlers.

**Test Suite Growth**:
- `test_cli_coverage_gaps.py` (45 tests) - CLI main(), subcommand wiring, validation error paths (negative frequency/impedance/ripple rejected with clear errors)
- `test_transfer_and_shared_edges.py` (24 tests) - HP transfer alias dispatch (ch/bs/bw/unknown), E-series edge cases, toroid validation
- `test_wizard_screens_coverage.py` (91 tests) - FilterScreenNavigationMixin, WelcomeScreen, OutputOptionsScreen, ResultsScreen, LP/HP/BP `_calculate` validation via Mock(spec=RadioSet/Input/...) pattern
- `test_wizard_event_handlers_and_final_edges.py` (29 tests) - Input.Submitted handlers, `_on_filter_type_changed`, csv export, wizard entry point, toroid iteration branch

**Wizard Screen Coverage**: Screens now 68-82% covered via Mock pattern + `type(screen).app = property(...)` harness (previously claimed "not covered / interactive"). Full `compose()`/`on_mount` coverage deferred (requires Textual pilot harness).

**Bandpass & Validation**:
- Bandpass true -3 dB edges via quadratic formula (commit e1a7c3a) — source: `bandpass.calculations.compute_bandpass_3db_edges`, uses `f_low = f0²/f_high` dodge catastrophic cancellation for wide BW
- Even-order Chebyshev rejection in LP/HP/BP CLI + wizard (commit 0829ee6) — equal source/load terminations require odd order
- Filter-type alias canonicalization (commit a92d073) — `shared/cli_aliases.py::FILTER_TYPE_ALIASES` single source of truth; dispatch uses `shared/transfer_response_dispatch.py::_canonicalize_filter_type`
- Input validation: negative frequency/impedance/ripple rejected with clear errors

**Testing Patterns**:
- CLI subcommand testing via `_lp_args`/`_hp_args`/`_bp_args` Namespace builders (see `test_cli_coverage_gaps.py`)
- Wizard screen testing via Mock(spec=RadioSet) + `type(screen).app = property(lambda s: app)` override
- JSON coverage report export: `uv run pytest tests/ --cov=filter_lib --cov-report=json:/tmp/rf-cov.json`
- Total runtime: ~0.5s

**Module Coverage Updates**:
- `cli/__init__.py`, `cli/toroid_flags.py`, `cli/wizard_cmd.py`: 100%
- `shared/cli_helpers.py`, `shared/toroid_selection.py`: 100%
- `wizard/filter_screen_navigation_mixin.py`, `wizard/interactive.py`, `wizard/widgets/__init__.py`: 100%
- Wizard screens (lowpass, highpass, bandpass, welcome, output_options, results): 68-82%

## 2026-04-23 — Toroid Inductor Recommendations (GH-6)

Automatic iron-powder T-series toroid core + winding recommendations for every
inductor produced by LP / HP / BP calculations.

- Vendored 43-core iron-powder T-series database (mixes 0/1/2/3/6/7/10/17).
- Per inductor: top 3 recs ranked by accuracy, tie-broken by temp coefficient, then core OD.
- Reports integer turn count, AWG, actual L after N rounding (signed error %),
  ±5% A_L-tolerance L range, Pythagorean wire length, DC resistance,
  DC-based Q upper bound, core dimensions.
- Frequency gating excludes cores whose published range does not cover the design freq.
- Mechanical wire-fit gating (0.9 fill × 1.07 enamel factors) excludes infeasible windings.
- Bandpass emits a single shared block labelled `L_resonant (applies to L1…Ln)`.
- JSON (LP/HP): `toroid_recommendations` array per inductor.
- JSON (BP): top-level `resonator_toroid_recommendations`.
- CSV: 10 new columns (`ToroidCore`, `ToroidMix`, `ToroidTurns`, `ToroidAWG`,
  `ToroidActualL_uH`, `ToroidErrorPct`, `ToroidWireLength_mm`, `ToroidDCR_mohm`,
  `ToroidQ_DC_Upper`, `ToroidTempCoeff_ppm`).
- CLI flags: `--no-toroids` (format-agnostic opt-out; restores pre-feature schema);
  `--toroid-compact` (1-line-per-rec text output).
- Accuracy contract: A_L stored in nH/turn² internally; regression-tested against
  the research doc's unit-mismatched `N = 100·√(L/A_L)` form (e.g. T68-2 @ 2.5 µH
  correctly returns N=21, not 66).
- Q labelled "DC est, upper bound" — core loss and AC skin effect not modelled.
- 93 new tests; all 732 existing tests still pass (total 825).

### Deferred for future work

FT/FB/BLN ferrite, AC resistance w/ skin effect, SRF estimate, core-loss
modeling, saturation/B-field, temperature derating in L range, multi-toroid
stacking, per-inductor AWG override.
