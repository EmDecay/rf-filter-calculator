# Project Changelog

The changelog has three pages:

- this page: the 3.1.0 entry, then the 3.0.0 entry's release summary and its first topics
  (capacitors, inductors, the Python API, band-pass coupling advice and tank trimmers, band
  presets);
- [3.0.0, continued](project-changelog-3.0.0-bandpass.md): the band-pass response check, the
  buildability verdict, capacitor-T couplers, tapped end coupling, adjustable coupling,
  band-pass loss and the build-level verdict, then the entry's other changes, fixes, Python
  support and documentation;
- [2.3.0 and earlier](project-changelog-2.x.md).

Changes made after the newest release go under an unnumbered `## Unreleased` heading above it;
[Versions and Releases](release-process.md) says how versions are numbered and released.

## Unreleased

### Security

- **Bounded web build work:** the unauthenticated web form now validates build work before
  execution, allowing at most 1,000 extra random tolerance cases, 2,001 frequency points, and
  500,000 cases × points. Concurrent calculations reserve child workers from one process-wide
  CPU budget, and tolerance cases are generated and submitted in batches of at most two per
  worker so cancellation does not queue the full case set. The command line, wizard, and
  direct Python use retain the existing offline limits of 10,000 cases and 5,001 points.

## 3.1.0 — 2026-12-03 — Summary by Default

### Release summary

- **Summary by default:** the table prints a short summary on the command line, in the wizard
  and on the web page: the design, its verdict, the circuit, and one row per part with its
  calculated value and the part to use. The default 40 m band-pass fits in 39 lines.
- **Full report on demand:** `--detail full`, the web page's closed **Full report** section, or
  `F` in the wizard shows the full report, the 3.0.0 table byte for byte.
- **Nothing else changes:** no value, part choice, check or verdict, and JSON, CSV, values only,
  SPICE, response data and the web page's downloads are unchanged. A script or saved file that
  needs the 3.0.0 table adds `--detail full`.

The known limits listed under 3.0.0 still apply.

### Changed

- **The table shows a summary by default**, on the command line, in the wizard and on the web
  page: the design, its verdict with every cause and missed limit in full (the checks not run
  and the assumptions counted), the topology, one row per part with the part to use, the
  band-pass loss and rejection, a short build simulation, and a pointer to the full report.
  `--inductor-suggestions full` and `compact` also add their Inductor Suggestions section to
  the summary. `--detail full` prints the full report, the table output of 3.0.0, which adds
  every check, assumption, rule and part detail; a script or a saved file that needs it, such
  as `filter-calc ... > design.txt`, adds `--detail full`. JSON, CSV, values only, SPICE and
  response data are unchanged, and so are the web page's downloads; the wizard's **Text (as
  shown)** file saves the level on screen. No value, part choice, check or verdict changes:
  only how much of the table is shown.

### Added

- **`--detail summary|full`** chooses how much the table shows (default `summary`). It applies
  to table output only: `--detail full` is refused with `--format json|csv|spice`, `--quiet`,
  `--plot-data` and `--explain`, and `--detail summary`, the default, is never refused.
- **Full report on the web page:** a closed **Full report** section under the result (and its
  response graph) shows exactly what `--detail full` prints, with its own **Copy** button.
- **Full report in the wizard:** on the results screen, `F` or the **Full report** button shows
  the full report, and `F` or **Summary** goes back. A new result opens on the summary. Saving
  as **Text (as shown)** writes the level on screen.

### Documentation

- [Summary and Full Report](user-guide.md#summary-and-full-report), a new user-guide section:
  what the summary always shows, what the full report adds, and how to open it on the command
  line, the web page and the wizard; the guide pages that quote full-report sections link to
  it.
- The first [Sample Output](sample-output.md) page shows the summary of a low-pass, a high-pass
  and a band-pass table and one full report; on the other sample pages, a table command whose
  quoted text only the full report prints carries `--detail full`.

## 3.0.0 — 2026-12-01 — Buildable Designs from HF to UHF

The first tagged release. It removes and renames public names (listed below) without
compatibility aliases.

### Release summary

- **Worst-case capacitor choice:** each capacitor is the part or pair whose worst case within its
  sourced tolerance is closest; below 1 pF the 0.5–0.9 pF fine steps (`--allow-sub-pf`), none
  below 0.5 pF, and tolerance floors for values without a sourced part.
- **Wider inductor coverage:** chip inductors 1.3 nH–8.2 µH and catalog air-core coils 1.65–538 nH.
- **U.S. amateur band presets:** `--band 160m` … `--band 70cm` (FCC Part 97 band edges).
- **Band-pass response check to 25%:** each design's own checks up to 25% fractional bandwidth.
- **Buildability verdict:** every table, JSON and CSV result says in one headline whether the
  filter can be built with catalogued parts, then each cause, missed limit, check and assumption.
- **Capacitor-T couplers:** band-pass couplers below 1 pF built as capacitor Ts (`--coupler-parts`).
- **Tapped end coupling:** a band-pass end whose series capacitor would be below 1 pF is tapped by
  default (`--end-coupling`), which changes the calculated design.
- **Adjustable coupling:** opt-in trimmers, set at alignment, in each T's or tapped end's part to
  ground (`--coupler-parts adjustable-tee`, `--end-coupling adjustable-tapped`).
- **Loss and the build-level verdict:** band-pass tables give the resonator Qu needed for 1, 2 and
  3 dB of added loss and the loss with each suggested coil's stated minimum Q, held against a
  1.5 dB limit; with the build simulation (`--sim-build`) the verdict judges every tolerance case.

Breaking changes are marked in their topics below and on the
[continuation](project-changelog-3.0.0-bandpass.md);
[Migrating from 2.x](user-guide.md#migrating-from-2x) maps each renamed option to its new name.

**Known limits**

- Every VHF/UHF band-preset build in the acceptance matrix (6 m, 2 m, 1.25 m and 70 cm; low-pass,
  high-pass and band-pass; Chebyshev 0.1 dB, n = 5 ladders and n = 3 band-pass, E24) has tolerance
  cases whose band falls below the passband limit: 2 to 28 of 13 to 35 cases, the worst 0.49 dB
  below (1.25 m high-pass). The verdict reports this as a missed limit. Part tolerances need more
  margin than a 0.1 dB passband limit leaves. The 160 m, 40 m and 10 m band-pass builds miss it
  too (23 to 36 cases); the 2 m Butterworth band-pass build meets it in every case.
- With the suggested coils' stated minimum Q, most VHF/UHF band-pass designs lose more than the
  1.5 dB loss limit at the centre: the 2 m preset about 4.1 dB, 1.25 m about 7.4 dB, 70 cm just
  over 1.5 dB (the 6 m preset, 1.48 dB, meets it); narrow (about 1%) VHF/UHF band-passes lose 17
  to 29 dB. The verdict reports this as a missed limit.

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
