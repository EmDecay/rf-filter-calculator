# Caveats & Known Issues

The calculator keeps three things apart: the ideal design (the calculated values), the chosen parts (standard capacitor values and inductor suggestions), and simulations of either. None of those is a measurement of an assembled filter.

## Input and numeric limits

- The order (low-pass and high-pass: the number of inductors and capacitors) or the number of resonators (band-pass) is a whole number from 2 to 9. Chebyshev needs an odd order or number of resonators (3, 5, 7, or 9) for equal source and load impedance.
- Chebyshev ripple is finite and in `0 < ripple <= 3.0 dB` in the CLI, wizard, web UI, and public synthesis APIs.
- Frequency, bandwidth, impedance, Q, and component values must be positive finite numbers. Values whose formulas underflow or overflow IEEE-754 binary64 are rejected instead of producing zero, infinity, NaN, or a misleading component value.
- Part Q (`--inductor-q`, `--capacitor-q`, and bandpass `--qu`/`--ql`/`--qc`, with the same fields in the wizard and web UI) must be from 0.01 to 1e9; omit Q for a lossless part. `--inductor-q` also takes the word `stated` (each part's stated minimum Q), and a stated Q outside that range is not used: its part stays lossless, with the reason. The simulation source and load resistances (build simulation and SPICE) must be within 1e-6 to 1e6 times the design impedance. These bounds exclude only values no lumped filter contains; beyond them a single simulation could take minutes.
- Bandpass requires `bw < f0`. Give either the center and bandwidth or the lower and upper −3 dB edges, not both; the lower edge must be below the upper edge.
- The program has no arbitrary “RF maximum,” but lumped components, interconnects, and the built-in ideal models become inappropriate well before every numerically representable input does.

## Band-pass response check

Top-coupled band-pass design uses a bounded two-variable calibration to place both requested −3 dB edges. A separate dense circuit sweep, the **response check**, then checks:

- the lower and upper −3 dB edges around the center;
- the outermost −3 dB edges, and whether the response is above −3 dB in one range or in separate ranges;
- the passband shape compared with the ideal Butterworth, Chebyshev, or Bessel response;
- Chebyshev ripple; and
- points just outside the passband, at normalized deviations −2, −1.5, +1.5 and +2.

The table shows the result on its `Response Check:` line, and JSON carries `synthesis_validation` and `response_validation_status`. Matching −3 dB edges do not by themselves prove the complete response shape. Up to 25% fractional bandwidth (the tested range) each design's own checks decide: `Passed` (`validated`) when all pass, otherwise one line per failed check with its measured figure and limit, for example `Passband shape not confirmed: shape error 0.51 dB (limit 0.30 dB)` (`not_confirmed` in JSON, with the checks in `synthesis_validation.failed_checks`). Treat a failed check as a direction to read the warnings and check the response yourself before building.

`Passed` (`validated`) does not cover rejection farther from the passband. Harmonic leakage through the top-coupled design can be much higher than the ideal response predicts. The `Attenuation at 2×f₀ … at 3×f₀` line reports the circuit at those frequencies for information only, with no acceptance limit; see [filter theory](filter-theory.md#top-coupled-rejection-away-from-the-passband).

The maintained acceptance study contains 224 cells at 1%, 2%, 5%, 10%, 15%, 20% and 25% fractional bandwidth. In the 128 cells from 1% to 10%, 103 pass the response check, 20 are designed but not confirmed, and 5 known-unrealizable cells are rejected: three 3 dB Chebyshev designs whose −3 dB edges cannot be placed (the error suggests a smaller ripple) and two 10% Bessel designs whose end coupling or resonator capacitors cannot be built. The wider designs mostly miss the shape check: at 15%, 9 of 32 cells pass, 19 miss a check and 4 are rejected; at 20%, 1 passes (Bessel with 4 resonators), 26 miss and 5 are rejected; at 25%, none passes, 26 miss and 6 are rejected. Every rejection above 10% is a Bessel design whose end coupling or resonator capacitors cannot be built. Some 3 dB Chebyshev cases are above −3 dB in separate ranges (for example, a ripple dip inside the band); matching the edges of the range around the center must not be mistaken for checking the whole response.

A design with [tapped ends](user-guide-bandpass.md#end-coupling) (`--end-coupling`; by default where a series end capacitor would be below 1 pF) gets the same response check. With tapped ends forced on the same 224 cells (10 MHz, 50 Ω), the counts of passed, designed but not confirmed, and rejected cells per column are: 1% 28/2/2, 2% 28/2/2, 5% 28/4/0, 10% 22/7/3, 15% 10/17/5, 20% 4/22/6, 25% 1/25/6. A rejection is a design with no exact tapped solution (the message names the condition that fails), a 3 dB Chebyshev design whose tapped calibration does not converge, or the series design's own rejection. Far above the band each tap's part to ground shunts the port, so a tapped design's far rejection differs from a series design's; the table says so, and the response check does not cover it.

Above 25% fractional bandwidth the design method has not been tested: the −3 dB edges still match the request, but the passband shape is not checked (`outside_tested_range` in JSON; `Not checked: passband shape` on the Response Check line), and a warning says so. A response above −3 dB in separate ranges is still reported there, because it is observed directly. Above 40%, a coupled-resonator design becomes impractical, and the warning suggests a high-pass filter followed by a low-pass filter instead. There is no blanket "all designs up to 25% are valid" claim; read the response check of each result.

For Bessel bandpass, the lowpass-to-bandpass transformation does not preserve maximally flat group delay. Verify phase/group delay externally for phase-critical work.

## Buildability verdict

- "Catalogued" means in the calculator's sourced part data ([component-data-sources.md](component-data-sources.md)), not that a part is in stock, still made, or sold in the package you need. The sources record values, tolerances and limits; they do not record availability, lifecycle or packaging.
- The verdict's limits are the calculator's own and are advisory: the 10% coupler and 20% end limits, the 1.5 dB band-pass loss limit, and the build limits (10% passband movement, one passband, trimmers within range, a preset's band inside the passband in every case). They flag designs to look at again; they are not a yield promise for a built filter, and meeting them in the simulated tolerance cases does not mean every built filter will.
- "Can be built with catalogued parts" covers only the checks the calculator runs, listed under the headline in the full report (the summary counts the checks that did not run and the assumptions). The build limits apply only to the cases simulated (the fixed tolerance cases and any extra random ones), not to every combination of tolerances, and only a result with the build simulation can reach the last headline ("every check the calculator runs passed").
- A preset's band is judged in each built case over the sourced band itself, not the mask around it: the mask's 10% margin is the allowance for tolerance, so a built case gets no further allowance. The calculated design's own mask check covers the whole mask, with exact lossless values and a 0.001 dB allowance.
- A ladder's passband movement compares each case's −3 dB cutoff with the calculated design's own −3 dB cutoff, simulated in the same build; a Chebyshev ladder's entered cutoff (its ripple-band edge) is not the reference.
- Without a build that gives every resonator a Q, the band-pass loss limit is judged from a model: each suggested coil's stated minimum Q as a uniform resonator Qu with lossless capacitors (see [Q and loss semantics](#q-and-loss-semantics)). A capacitor Q alone (`--capacitor-q`) leaves the coils lossless, so that model still decides. Low-pass and high-pass loss is not judged.
- Like the build simulation, it leaves out layout, wiring, capacitor ESL and package parasitics (beyond the modelled pair stray, coil self-capacitance and trimmer series inductance); an assembled filter still needs measuring.

## E-series selection is not tolerance

E12, E24, and E96 set how many standard values there are per decade. They do not declare the
tolerance of a part. Capacitor tolerances come from one sourced C0G series, Murata
GRM1885C1H…A01 (0603, 50 V), recorded with its sources in
[component-data-sources.md](component-data-sources.md):

| Value range | Standard grade (default) | Tight grade (`--capacitor-grade tight`) |
|---|---|---|
| 0.5–0.9 pF | ±0.1 pF | ±0.05 pF |
| 1–5 pF | ±0.25 pF | ±0.1 pF |
| 5.1–9.9 pF | ±0.5 pF | ±0.25 pF |
| 10–910 pF | ±5% | ±2% |
| 1–10 nF | ±5% | ±5% |

The sourced table lists 0.5–9.9 pF in 0.1 pF steps and the E24 values from 10 pF to 10 nF
(values with a current reference sheet; a refused request is only "not found"), so every
E12 and E24 value from 1 pF to 10 nF is covered, but only the E96 values with two significant
digits (such as 1.0, 1.1 and 75 pF).

Each capacitor gets one choice, by its worst case within tolerance:

- each candidate covers an interval from its nominal value minus its tolerance to its nominal
  value plus its tolerance, plus, for a pair, the assumed stray across its second part
  (`--stray-capacitance`, default 0.2 pF; an assumption, because no source gives a pad-to-pad
  value for the footprint);
- its score is the larger distance from the calculated value to either end of that interval;
- the best single part and the best pair are found by exhaustive search over the values the
  sourced table lists; the pair is chosen only when it scores at least 0.5 percentage points better;
- ties go to the single part, then to the pair with the smaller ratio, then to the lower
  value; the ratio between the two parts is limited to 10:1;
- `--capacitor-tolerance` can only loosen the grade: each part uses the larger of that
  percentage and its grade's tolerance;
- a value the sourced table does not list (most E96 values, and parts above 10 nF) keeps the
  nominal rule (the nearest single part within 1%, otherwise a pair at least 0.5 points
  closer), is labelled "tolerance not sourced" (JSON and CSV status `tolerance_not_sourced`; the
  CSV policy and the chosen-parts SPICE comment state the assumption), and in the build
  simulation each part not in the table uses the larger of its grade floor and an assumed 5%
  (or the override) while a listed part of the same pair keeps its own tolerance;
- below 1 pF no part is chosen automatically, unless `--allow-sub-pf` (**Allow capacitors below
  1 pF** in the wizard and web UI) is on. It chooses from the sourced fine steps 0.5–0.9 pF,
  whatever the E-series, so those choices have a sourced tolerance; and
- below 0.5 pF, the smallest sourced value, no part is chosen even with `--allow-sub-pf`.

Without a part, a target keeps its calculated value, the row reads `Use: none (below 1 pF; see
warning)` or `Use: none (below 0.5 pF; see warning)`, and the build simulation and chosen-parts
SPICE deck use the calculated value (JSON status `expert_override_required` or
`below_smallest_sourced_value`, an exact fallback). The build varies it by the larger of its
grade floor and 5% (±0.1 pF below 1 pF on the standard grade); when that floor is at least the
value its tolerance is unavailable, the build keeps it fixed, and a band-pass tank whose sizing
depends on it is not a demonstrated fit. JSON and CSV
record the rule, the grade, any override and the stray (`standard_match.policy`, CSV
`RecommendationPolicy`) and at most one choice per capacitor. Inductors are not E-series
matched.

Tolerances are at room temperature (1 MHz up to 1000 pF); the C0G temperature coefficient
(0 ± 30 ppm/°C) adds to them, and the lifecycle of each orderable part is not checked.

## Q and loss semantics

Bandpass `--qu` is the resonator Qu: the unloaded Q of each resonator, with inductor and capacitor losses together. `--ql` and `--qc` give the resonator inductor Q and resonator capacitor Q separately and combine as:

```text
1 / Qu = 1 / (inductor Q) + 1 / (capacitor Q)
```

The labels spell these out instead of writing QL and QC, because filter texts use QL for loaded Q. When only one of them is given, the other part is treated as lossless. The coupling and end capacitors stay lossless when `--qc` is used.

The historical `q_min = (f0 / bw) * q_safety` field is only a heuristic retained for compatibility. It is not a stability threshold and `--q-safety` is not a build-model control. Non-default `--q-safety` is accepted only in JSON so that its compatibility status is visible.

In the build simulation and the chosen-parts SPICE deck, each Q is modeled as a fixed series resistance that gives that Q at the frequency where the Q values apply: the cutoff or center frequency, or `--loss-reference-frequency`. The resistance is fixed across the sweep, so away from that frequency the modeled Q changes. `--loss-reference-frequency` without any Q option is rejected.

`--inductor-q stated` uses each chip inductor's or air-core coil's stated minimum Q: a guaranteed minimum that its maker states at one test frequency of its own (the 1812SMS-56NGLC air coil: 100 at 150 MHz). The build applies it as the same fixed series resistance, at the frequency where the Q values apply, so where that differs from the maker's test frequency the part's Q is not stated and the model only assumes it; a model-limit line says so. Only a guaranteed minimum is used (the packaged catalog holds no family whose Q is typical only); the maker's Q curves are not, and like an entered Q it applies to the part's inductance alone, so its Q at the terminals, with its self-capacitance across it, is a little lower. A toroid winding has no stated Q and stays lossless, as does an inductor built at its calculated value.

The band-pass **Resonator Qu needed** and the stated-Q rows of the full report (`--detail full`) use one model: the same Qu in every resonator, as one series resistance in each tank inductor at f₀, with the calculated values, between equal source and load, and the added loss taken at f₀ only. The Qu needed is the complete resonator Q (inductor and capacitor losses together); a stated-Q row sets it to the coil's stated Q alone, with lossless capacitors, so real capacitor losses add to that row's loss. Neither covers the chosen capacitors, the tolerance cases, or the loss away from f₀; the build simulation does.

Cohn estimates can be seriously inaccurate for large loss. The **Insertion loss at f₀** block puts
each Cohn estimate next to a circuit simulation and notes when they differ by more than 0.5 dB;
agreement at that one frequency does not prove accuracy across the passband or on hardware. The
circuit simulation uses the calculated values, not the chosen parts, and one equivalent series
loss in each resonator inductor rather than separate inductor and capacitor Q. See [user-guide interpretation](user-guide.md#interpreting-response-measurements).

## Build simulation

`--sim-build` (**Simulate the built filter** in the wizard and web UI) uses the same named circuit as the SPICE export and keeps apart:

1. the ideal values (the calculated components);
2. the chosen parts (standard capacitor values, each band-pass tank's fixed part plus trimmer where one fits, and the inductor suggestions `--build-inductors` picks, or the calculated value where no part was chosen, with the reason);
3. the fixed tolerance cases; and
4. optional extra random tolerance cases, repeatable for the same seed.

The fixed cases are nominal, all parts low, all parts high, and each part low and high alone. They show spread but do not guarantee the true worst case. Each capacitor varies by its own tolerance (its grade's, or the larger override; where the tolerance is not sourced, the larger of its grade floor and 5% or the entered tolerance, and a value whose floor is at least the value is kept fixed, its tolerance unavailable) and each inductor by `--inductor-tolerance`; without it, a chip inductor or catalog air coil varies by its own guaranteed tolerance and a toroid winding or calculated value by 10%. The extra random cases draw each part uniformly within its tolerance, each part from its own generator seeded with the seed and the part's name, so one seed gives every part the same draws in two builds of one design (fixed and adjustable couplers, say); they are not a Monte Carlo yield estimate or a probability model. The percentiles in the spread table come from only these cases.

Large case sets can use child processes, but concurrent calculations in one application
process reserve them from one CPU-sized, process-wide budget. That budget does not coordinate
separate application processes on the host. Cases are generated in batches of at most two per
reserved worker, so cancellation does not first materialize or submit the rest of the case set.

A parallel pair also gets its assumed stray (`--stray-capacitance`, default 0.2 pF) as a fixed capacitor across the pair's terminals. It is the same in every case and is never varied, so it does not change the list of cases or the random draws of the real parts; a stray of 0 adds nothing. The chosen-parts SPICE deck contains the same element, named `CSTRAY_<part>`. The build's `Parts used:` list shows the stray on each pair; when no pair carries one (every pair lost, or the stray is 0) it adds a line stating the assumed stray, because the stray decides whether a pair can win.

The simulation reports transducer gain (Gt) and accepts separate simulation source and load resistances. With equal source and load, Gt in dB is the negative of the insertion loss, and the full report says so. Those resistances change only the simulation; the component values are still designed for equal source and load impedance at the impedance you entered.

A −3 dB point outside the simulated frequency range is flagged and left out of the cutoff or edge figures; JSON lists each such case. The simulated frequency range is not adjustable (`--analysis-points` adds points, not range), so check such a design independently, for example with the SPICE deck.

Automatic refinement includes the requested band edges, peaks and dips, and the −3 dB
crossings. A case whose measurement did not converge stays in the case list, is marked "did not
converge; values approximate", and is left out of the spread figures. Convergence on
successively finer frequency points is not a mathematical bound on all frequencies. When the
response is above −3 dB in separate ranges, the cutoff or edges come from the range that holds
the peak (bandpass: the range around the peak nearest the center), not the outermost edges;
check the JSON region records and the lowest gain in passband.

A chip inductor or catalog air coil is simulated as its `L0` with a fixed self-capacitance across it (`CSELF_<inductor>` in the SPICE deck), the upper bound at its catalog inductance from its guaranteed minimum SRF (a part at the low end of its tolerance may have slightly more), so the pair gives the catalog value at the test frequency and the inductance rises toward the SRF. The minimum SRF is measured in the maker's fixture; on a board it changes with the pads, traces and ground, which are not modelled. The tolerance cases move the inductance with the self-capacitance fixed, so a case can sit slightly outside the part's guaranteed range (for LQW15AN25NG80D at ±2%, 24.4997 and 25.5003 nH at its 100 MHz test frequency against exactly 24.5–25.5 nH): read them as stress cases of the model. The build states its qualified range, where every chip inductor and air coil it uses stays within its allowances, and labels any chosen-parts figure that rests on a frequency outside it "predicted with the parasitic model, not qualified"; a high-pass build's passband ends at the top of that range and takes its peak and half-power threshold only inside it. An entered inductor Q applies to a chip's inductance alone, so its Q at the terminals is a little lower, more so near its SRF. Toroid windings and calculated values have no self-capacitance branch and no qualified range.

A band-pass tank with a trimmer is simulated as its fixed part, the assumed stray across each extra part, and the trimmer with the series inductance its fit assumes (`CTRIM_<tank>` and `LTRIM_<tank>` in the SPICE deck). The build at nominal values sets each trimmer so that its tank node's susceptance matches the calculated design's at the tank frequency. Each tolerance case is simulated with the trimmers at those settings (untuned) and again after retuning them within their range (tuned). **Retuning restores each tank's resonance, not the coupling between tanks or the external Q:** a case whose coupling capacitors are off their nominal values keeps a different bandwidth and ripple after retuning, so the tuned response is not the design's response. A trimmer that cannot reach its setting stays at the end of its range and is flagged. Every trimmer fit assumes a series inductance (a bound from Vishay's minimum SRF at the maximum, or an assumed 10 nH), and a trimmer's range is guaranteed only at its maker's measurement frequency, so no fit is guaranteed; a tank's need is conditional when an input tolerance is assumed (a toroid winding, a calculated inductor, an unsourced or unchosen capacitor). The trimmer's own Q, its setting resolution, drift with temperature and adjustment-cycle limits (Vishay: 10 cycles) are not modelled.

A band-pass coupler built as a capacitor T is simulated as its two arms and its part to ground on a junction node of its own, each part varying by its own tolerance, plus the assumed stray (`--stray-capacitance`, default 0.2 pF) from the junction to ground (`CSTRAY_CK<i>G` in the SPICE deck), the same in every case. That junction stray is an assumption, like a pair's, not a measured value. Capacitance directly between the two tanks (across the T, or between the tank nodes on the board) is not modelled, and it adds straight to the coupling: 0.05 pF beside a 0.15 pF coupler adds 33%, outside the T's stated worst case. The 10% coupler limit the verdict applies to every coupler between resonators is the calculator's own and advisory; the bandwidth follows the coupling, so check it on the built filter.

A tapped band-pass end is simulated as its two parts, each varying by its own tolerance, with the source or load connected at the tap; no stray is added there. Board capacitance from the tap to ground adds to the part to ground, and capacitance from the tap to the end resonator adds to the part to the tank; neither is modelled, and either moves the external Q. A pair is chosen for the external Q it gives, so its values can differ from the calculated ones, and the end tank's trimmer absorbs the different loading. An end's worst case (series or tapped) is the external Q's with lossless parts at either end of their tolerance; the 20% end limit the verdict applies to it is the calculator's own and advisory, and the passband shape and the match to the source and load follow it. A tapped end with no catalogued pair is never replaced by a series part, which would change the design: the build simulation holds its calculated values in every case and says so.

An adjustable capacitor T (`--coupler-parts adjustable-tee`) or adjustable tapped end (`--end-coupling adjustable-tapped`) has a trimmer in its part to ground, and **the simulated alignment is ideal**: in each case every coupling trimmer is set, then every end trimmer, then every tank trimmer, once and exactly at the tank frequency, a coupling so the T couples its tanks as the calculated coupler does and an end so the port takes the calculated design's loading. A builder aligns against a measured response instead; the simulation does not model that, nor the trimmers' setting resolution or drift, and the evidence page records no published source for how often to repeat the passes ([alignment guide](tips-and-best-practices.md#aligning-adjustable-couplers-and-ends)). The adjustable parts' worst case is shown as 0% because the knob reaches its target at every corner of the other parts, but every fit still rests on the trimmer's assumed series inductance.

**Single-frequency alignment narrows a UHF passband.** Each trimmer is simulated with its series inductance (an assumed 10 nH where the maker states no bound), which raises its effective capacitance with frequency, so a tank aligned at the tank frequency has more capacitance above it and less below. With `--coupler-parts adjustable-tee --sim-build`, the chosen parts of the 70 cm band-pass preset (`--band 70cm -n 3 -r 0.1`) have a 44.7 MHz bandwidth for its 50.95 MHz design (12.3% narrow), and those of 430–440 MHz (`--fl 430MHz --fh 440MHz -n 3 -r 0.1`) 8.841 MHz for 10 MHz (11.6% narrow), at nominal values. In both designs the tank trimmers carry most of each tank's capacitance, which makes the effect large.

**An offer for series ends is an estimate.** When a design with series ends misses the end limit, the verdict's offer of an adjustable tapped end comes from the divider rule at that design's tank frequency and external Q, before any tapped calibration. Choosing the option calculates the tapped design itself (its own calibration), so its parts and trimmers can differ from those the offer was judged with; if no adjustable end fits that design, its ends fall back to fixed tapped parts and the verdict says so.

The simulation leaves out layout and wiring (other than the assumed stray), package parasitics, capacitor ESL, coupling between parts, self-resonance (SRF) of every part but the chip inductors, the catalog air-core coils and the trimmers' assumed series inductance, part Q and loss unless a Q is given, temperature drift, nonlinear effects, saturation, heating, and power handling.

## Inductor suggestions

Every inductor lists a buildable part of each kind, in the fixed order toroid winding, air-core coil, chip inductor, or the limit that failed for that kind. Toroid windings (HF), catalog air-core coils (1.65 nH to 538 nH) and chip inductors (catalog values from 1.3 nH to 8.2 µH; the error budget decides whether a part serves a target, so a 100 nH part can serve a 102 nH inductor) are offered. Where a catalog air coil qualifies it comes before the chip in the kind order, so it is the part the build and the band-pass tank sizing use. VHF toroids and hand-wound air-core coils are not offered because no published data lets their self-resonance be checked (the core maker publishes no self-resonance or winding-capacitance data, and no self-capacitance model is validated for coils of a few spaced turns); [Component Data Sources](component-data-sources.md#decisions) records the evidence. A design above every toroid core's rated range whose inductances no catalog part reaches within its error budget, or so high in frequency that every catalog part drifts too far, gets no inductor suggestion: build and measure the inductors yourself, and the build simulation uses the calculated values. "Catalogued" means listed with sourced guarantees, not in stock: some Coilcraft variants (the 1 % codes among them) are quoted rather than stocked.

The error budget states the nominal mismatch, the manufacturing tolerance and, for a chip inductor or catalog air coil, the SRF drift and the worst case they total; for toroid windings the SRF drift is "not checked". The build simulation varies every inductor by `--inductor-tolerance` when one is entered, which can differ from the tolerance in the error budget.

### Chip inductor suggestions

A chip inductor or catalog air coil qualifies from its guaranteed tolerance and minimum SRF alone, over the design's check window (low-pass DC to the cutoff, band-pass DC to the upper −3 dB edge, high-pass the cutoff to twice the cutoff), within ±5% SRF drift and ±10% of the target. These checks rest on a parallel-LC model and on the maker's fixture measurements. The check window decides which parts are offered; the build's qualified range, which is usually wider (for a high-pass design it can reach well above twice the cutoff), decides which results are qualified, and anything outside it is a prediction of the model. The minimum Q is shown and used for the band-pass loss figures (and by `--inductor-q stated`), never in choosing a part; current rating, heating and power handling are not checked. Murata's reference specifications ask buyers to approve the product specification before ordering, and the Murata parts' lifecycle status was not verified (their product pages need a script-capable browser). Measure the mounted part's inductance, Q and SRF before committing to a build.

### Toroid winding suggestions

The packaged core data set also keeps legacy records for inspection, but automatic suggestions are restricted to exact cores with primary-source core data: T25-6, T50-2, and T68-2. Material-frequency guidance has its own recorded source.

A core is suggested automatically only when:

- its published material guidance covers the design frequency;
- the whole-turn inductance is within that core's published A_L tolerance of the target; and
- a manufacturer winding limit is not exceeded when such a table exists.

When no core qualifies, the inductor suggestions (JSON `reason_none`; the table's Inductor Suggestions section with `--inductor-suggestions full`, or the full report's when no kind has a part) say `No suitable toroid core in the built-in list`, names the limit that rejected the rated cores (whole-turn inductance within the A_L tolerance, or winding fit), and asks you to choose a core manually; when no core is rated for the frequency, it says so and, above every core's range, why VHF toroids are not offered. Unsourced geometric winding capacity is labeled `Fit: estimated from core size`; it is not used as a hard exclusion. A suggestion count is therefore "up to three," and zero or one suggestion can be the correct result.

The `Q limit from wire DCR alone (ωL/DCR)` number uses only the wire's DC resistance, so it is an upper limit, not predicted or measured RF Q. RF Q, core loss, AC copper loss, SRF, saturation, heating, and power handling are not checked (`not_assessed` in JSON and CSV, `srf_basis: "not_checked"` in the suggestion record). JSON gives the ratio as `wire_dcr_reactance_ratio_ceiling`; the deprecated `q_dc_upper_bound` alias is no longer in the suggestion record.

A_L is stored in nH/turn². The turn calculation is:

```text
Nideal = sqrt(1000 * L[uH] / A_L[nH/turn^2])
```

Measure the wound inductance and characterize Q/SRF under the intended operating conditions before committing to a build.

## Generic SPICE export

`--format spice` exports either the calculated values (`--spice-realization exact`, or `calculated`; lossless) or the same chosen parts used by the build simulation (`nominal-build`, or `chosen-parts`; the default). Chosen-parts decks can include series-loss resistors from the Q options, list each part in a `* part used:` comment, and add each pair's assumed stray as `CSTRAY_<part>` (with a `* stray:` comment); tolerance cases are not embedded in a deck, and making a deck never runs them. Band-pass decks keep the SPICE names `CT1`, `LT1`, `CK1`, `CIN`, `COUT` (a tapped end `CIN1`, `CIN2`, `COUT1`, `COUT2`) and map them to the table names in a `* names:` comment.

The deck's `.print ac vm(node)` is load-node voltage, not gain in dB. A comment gives the transducer-gain expression:

```text
Gt = 4 * Rs / Rl * |Vout / Vsource|^2
```

The project structurally and numerically tests generated decks but does not bundle or invoke an external SPICE engine. Run the deck in your chosen simulator and inspect its dialect-specific diagnostics.

The bandwidth/order-aware BP linear sweep resolves the requested passband; it does not qualify
every possible sharp resonance in a perturbed build. Edit the deck's `.ac` line in your simulator
for the particular measurement and remote rejection requirements. LP/HP decks use logarithmic
sweeps.

## Web UI limits

- The web UI is a local tool. It has no login, stores nothing, and is not hardened for hosting on the internet. Binding with `--host 0.0.0.0` exposes it to everyone on the network and turns off its check that requests are addressed to this computer.
- Browser submissions are accepted only from the web UI's own page. Scripts that send no browser origin headers, such as `curl`, can still use it.
- Before execution, a web build is limited to 0–1,000 extra random tolerance cases, 51–2,001 frequency points (default 601), and at most 500,000 cases × points. For example, 1,000 × 500 is accepted and 1,000 × 501 is refused. Reduce either value, or use the command line or wizard for the larger offline maxima of 10,000 and 5,001.
- A calculation is cut off after 180 seconds ("Calculation stopped after 180 s"), long enough for a nine-resonator band-pass build with 100 extra random cases on a machine about twice as slow as a recent laptop running it in one process. A band-pass calibration stops before its next circuit evaluation, part resolution before its next part, and the build simulation before its next case (or, with worker processes, at once); a low-pass or high-pass synthesis is one closed-form step and is checked only before it starts. At most two outer calculations run at once and the rest wait their turn; their build child workers share the process-wide budget described above.
- Options that cannot apply to the chosen output are disabled on the page with the reason, and a hand-made request that sets one is refused with that reason, as the CLI refuses the flag. One is ignored instead: the standard capacitor values with Values only or Raw units (a radio choice is always submitted). With Inductor suggestions None, **Inductors in the build** disables only its three forced kinds; Auto and Calculated values stay usable and are recorded as chosen, as with the CLI, and a forced kind with None is refused. Downloads judge each option again for their own document: **Allow capacitors below 1 pF** and **Inductors in the build** are ignored by the SPICE – calculated values and response-data downloads, and the response-data downloads leave out the resonator Q, while Components (CSV) and SPICE – calculated values refuse resonator Q that the result used.
- Without JavaScript nothing is disabled live and no stale-inputs notice appears; the server still refuses options that cannot apply, and downloads still use the inputs of the result shown.
- The response graph shows magnitude only, on the fixed frequency points of the response-data export; zoom with the text plot (`--plot`) or by plotting the downloaded data.

## Construction reality

Use C0G/NP0 or other suitable RF capacitors, short interconnects, a solid return path, and physical separation between input and output. Measure actual parts, simulate with package/layout parasitics when they matter, build a prototype, and verify it with a VNA or equivalent instrument.

The calculator does not design elliptic/notch, active, transmission-line, crystal, or SAW filters. It also does not design for unequal source and load impedances or impedance-transforming filters.
