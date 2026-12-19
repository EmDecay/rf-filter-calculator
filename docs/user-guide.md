# User Guide

Complete reference for all commands, options, and features. Upgrading from 2.x? See
[Migrating from 2.x](#migrating-from-2x).

The guide has five pages:

- **User Guide** (this page): the [commands overview](#commands-overview), the
  [low-pass](#lowpass-command) and [high-pass](#highpass-command) commands,
  [input formats](#input-formats), [output formats](#output-formats),
  [ASCII frequency response plots](#ascii-frequency-response-plots) and
  [migrating from 2.x](#migrating-from-2x)
- [Bandpass Command](user-guide-bandpass.md): loss and resonator Q, couplers between
  resonators, end coupling, coupling advice, tank trimmers and adjustable coupling
- [Band Presets and Buildability Verdict](user-guide-presets-and-verdict.md): the presets,
  the verdict and the build simulation lines
- [Interactive Wizard and Web UI](user-guide-wizard-and-web.md): the wizard's screens, and
  the web page, its downloads and its form-field to CLI-flag table
- [Standard Capacitor Values and Inductor Suggestions](user-guide-parts.md): how a standard
  capacitor is chosen, its tolerance, and the toroid, air-core coil and chip inductor
  suggestions

## Commands Overview

| Command | Aliases | Description |
|---------|---------|-------------|
| `lowpass` | `lp` | Low-pass filter (Pi or T topology) |
| `highpass` | `hp` | High-pass filter (Pi or T topology) |
| `bandpass` | `bp` | Coupled-resonator band-pass filter |
| `wizard` | `w` | Interactive terminal wizard (also the default with no arguments) |
| `web` | - | Browser interface on this computer (needs the optional `web` dependencies) |

`filter-calc --version` prints the version of the code that runs, and
`filter-calc <command> --help` lists every option for that command.

## Lowpass Command

Designs low-pass filters with Pi or T topology.

- **Pi topology**: shunt C - series L - shunt C - ... (capacitors at odd positions)
- **T topology**: series L - shunt C - series L - ... (inductors at odd positions)

### Syntax

```bash
uv run filter-calc lowpass <FILTER_TYPE> <TOPOLOGY> <FREQUENCY> [options]
uv run filter-calc lp <FILTER_TYPE> -T pi|t -f <FREQUENCY> [options]
```

### Positional Arguments

| Argument | Description |
|----------|-------------|
| `FILTER_TYPE` | Response type: `butterworth` (`bw`, `b`), `chebyshev` (`ch`, `c`), or `bessel` (`bs`) |
| `TOPOLOGY` | `pi` (shunt first) or `t` (series first), the element nearest the input (also `--topology`) |
| `FREQUENCY` | Cutoff frequency, e.g. `10MHz`: the −3 dB point for Butterworth and Bessel, the ripple-band edge for Chebyshev |

### Options

| Option | Default | Description |
|--------|---------|-------------|
| `--type` | - | Response type, as a flag instead of the positional argument |
| `-T, --topology` | - | Topology: `pi` (shunt first) or `t` (series first), as a flag instead of the positional argument |
| `-f, --frequency, --freq` | - | Cutoff frequency, as a flag instead of the positional argument |
| `--band` | - | U.S. amateur band preset instead of a frequency; see [Band Presets](user-guide-presets-and-verdict.md#band-presets) |
| `-n, --components` | 3 | Order: the number of inductors and capacitors, 2-9; Chebyshev needs an odd order. Anything else, including a non-whole number, is refused with `Order must be from 2 to 9` (exit status 1) |
| `-z, --impedance` | 50 | Source and load impedance in ohms; k and M suffixes allowed (`m` also means mega) |
| `-r, --ripple` | 0.5 | Chebyshev ripple in dB, `0 < r <= 3.0` (ignored by other types) |
| `-e, --eseries` | E24 | Standard capacitor values to choose from: E12, E24, or E96 (12, 24, or 96 values per decade); sets how many values there are, not part tolerance |
| `--no-match` | - | Show only calculated capacitor values; do not choose standard values |
| `--allow-sub-pf` | - | Also choose capacitors below 1 pF, from the sourced 0.5–0.9 pF fine steps; none below 0.5 pF (see [Standard Capacitor Values](user-guide-parts.md#standard-capacitor-values-e-series)) |
| `--raw` | - | Unrounded values in farads and henries (scientific notation), without standard-value matching |
| `-q, --quiet` | - | Print only the component values, one per line |
| `--format` | table | Output format: `table`, `json`, `csv`, `spice` |
| `--detail` | summary | How much the table shows: `summary` (the design, its verdict, the topology and every part to use) or `full` (the whole report: every check, assumption, rule and part detail); table output only |
| `--plot` | - | Add a text plot of the frequency response to the table |
| `--plot-data` | - | Print only the frequency response, as `json` or `csv` |
| `--explain` | - | Print a short description of the response type and exit |
| `--inductor-suggestions` | best | Inductor suggestions: `best`, `full`, `compact` (table only), or `none` (left out of every output); see [Inductor Suggestions](user-guide-parts.md#inductor-suggestions) |
| `--sim-build` | - | Build simulation: simulate the filter with the chosen parts, part losses (Q), and tolerance cases |

### Examples

```bash
# 5th-order Butterworth Pi at 7.1 MHz for 40m band
uv run filter-calc lp bw pi 7.1MHz -n 5

# Chebyshev with 1 dB ripple at 28 MHz
uv run filter-calc lp ch pi 28MHz -r 1.0 -n 7

# Output with frequency response plot
uv run filter-calc lp bw pi 10MHz --plot

# JSON output for scripting
uv run filter-calc lp bw pi 10MHz --format json

# The full report: every check, assumption, rule and part detail behind the summary
uv run filter-calc lp bw pi 7.1MHz -n 5 --detail full

# Finer E96 standard capacitor values
uv run filter-calc lp bw pi 10MHz -e E96

# Tight-grade capacitors, a looser 3% tolerance floor, and a 0.1 pF stray across each pair
uv run filter-calc lp bw pi 146MHz -n 5 --capacitor-grade tight --capacitor-tolerance 3 --stray-capacitance 0.1pF

# Simulate the built filter with part losses (Q) and component tolerances
uv run filter-calc lp bw pi 10MHz --sim-build \
  --inductor-q 100 --capacitor-q 500 \
  --capacitor-tolerance 5 --inductor-tolerance 10 --format json
```

### Build Simulation and SPICE Controls

These controls are shared by lowpass, highpass, and bandpass commands. The build simulation
uses the chosen parts: the standard capacitor values and the inductor suggestions.

| Option | Meaning |
|--------|---------|
| `--sim-build` | Simulate the ideal values and the chosen parts, at nominal values and across tolerance cases (all parts low, all high, each part low and high alone). Table or JSON output only |
| `--inductor-tolerance PCT` (alias `--ind-tolerance`) | Tolerance of every inductor in ± percent, 0 to under 100 (default: each chip inductor's or air-core coil's own guaranteed tolerance, and 10 for toroid windings and calculated values). Capacitors use their own tolerances; see Standard Capacitor Values |
| `--inductor-q Q`, `--capacitor-q Q` | Part losses (Q), 0.01 to 1e9, for `--sim-build` and the chosen-parts SPICE deck. Each Q becomes a fixed series resistance at the frequency where the Q values apply. Omit for lossless parts |
| `--inductor-q stated` | Instead of a number: each chip inductor or air-core coil the build uses gets its maker's stated minimum Q; see [Stated inductor Q](#stated-inductor-q) |
| `--source-resistance`, `--load-resistance` | Simulation source and load resistance (1e-6 to 1e6 times `-z`). Component values are still designed for equal source and load impedance |
| `--loss-reference-frequency` | Frequency at which the Q values apply (default: cutoff or center frequency); needs a Q option |
| `--sample-count N` (alias `--samples`), `--seed S` | Extra random tolerance cases, 0 to 10000, each part drawn uniformly within its tolerance; the same seed repeats the same cases. Each part draws from its own generator, seeded with the seed and the part's name, so two builds of one design (with fixed and with adjustable couplers, say) give every part they share the same draws. Not a production-yield estimate |
| `--analysis-points N` | Frequency points in the `--sim-build` sweep, 51–5001 (default 601); measurements are refined between points automatically |
| `--build-inductors` | What `--sim-build` and the chosen-parts SPICE deck use for each inductor: `auto` (default), `toroid`, `air-coil`, `chip`, or `calculated`; see [Inductors in the build](user-guide-parts.md#inductors-in-the-build) |
| `--format spice --spice-realization exact` (or `calculated`) | SPICE deck with the calculated values, without losses |
| `--format spice --spice-realization nominal-build` (or `chosen-parts`) | SPICE deck with the chosen parts and any Q losses (the default) |

The 10,000-case and 5,001-point maxima are the offline limits used by the command line, the
wizard, and direct Python `BuildConfig` calls. The unauthenticated web form has smaller
[web-only build limits](user-guide-wizard-and-web.md#long-calculations), including a combined
cases × points limit; its default remains 601 points.

The build simulation is a simulation, not a measurement, and the tolerance cases do not
guarantee the true worst case.

A build with 24 or more tolerance cases, when more than one CPU is available to the
application process, can use up to one child worker per available CPU. Concurrent calculations
reserve those workers from one process-wide budget instead of each starting a CPU-wide pool.
Cases are produced and submitted in ordered batches of at most two per reserved worker, so a
cancellation stops production before the remaining cases are materialized. Each case is
measured exactly as it would be in one process, so the output is the same; only the time changes
(a nine-resonator band-pass with 100 extra random cases took 83 s in one process and 7 s with
14 workers).

### Stated inductor Q

```bash
uv run filter-calc lp ch pi 146MHz -n 5 -r 0.1 --sim-build --inductor-q stated --detail full
```

`--inductor-q` takes a number or exactly the word `stated` (any other word is refused). With
`stated`, each chip inductor or air-core coil the build uses gets its maker's stated minimum Q
as the series resistance of its inductance at the frequency where the Q values apply
(`--loss-reference-frequency`, default the cutoff or center frequency): `Part losses (Q at 146
MHz): inductors 25.` for the LQW15AN75NG80D chips above. The maker states that minimum at its
own test frequency (here 200 MHz), so the part's Q at the model frequency is not stated unless
the two are the same; a model-limit line says so. A toroid winding (its maker states no Q), an
inductor built at its calculated value (no qualifying part, `--inductor-suggestions none`,
`--build-inductors calculated`, or a forced kind without a part) and a stated Q outside 0.01 to
1e9 stay lossless, and a model-limit line gives the reason (`L1, L2: lossless, because a toroid
winding's maker states no Q.`).

It applies where a numeric inductor Q does, with `--sim-build` (table, raw table or JSON) and
to the chosen-parts SPICE deck, and is refused elsewhere with the same message. It combines
with `--capacitor-q` and `--loss-reference-frequency`, and is refused with the band-pass
resonator Q (`--qu`, `--ql`, `--qc`). With no Q option every part stays lossless, and
band-pass tank sizing never changes with the mode. In the wizard and web UI it is **Inductor Q
from**, beside **Inductor Q** in the build fields: **The "Inductor Q" field** (default; web
`build_inductor_q_mode=entered`) or **Each part's stated minimum Q** (`stated`), which needs
the **Inductor Q** field blank. Build JSON keeps `build_model.inductor_q` a number or `null`
and adds `inductor_q_mode` (`entered`, `stated`, or `null` without an inductor Q),
`inductor_q_by_part` (each inductor's `quality_factor` and `source`, the maker's test frequency,
and the `lossless_reason`) and, in this mode, `effective_loss_model.source:
"stated_minimum_q"`. For band-pass, a build that gives every resonator coil its stated Q decides
the [loss limit](user-guide-bandpass.md#loss-and-resonator-q) with its own loss.

### Interpreting response measurements

Build measurements evaluate the exact requested band boundaries and refine interior extrema
and −3 dB crossings; `--analysis-points` sets the initial frequency points, not the total
number of circuit evaluations. The [refinement rules](../filter_lib/shared/response_refinement.py)
compare successive meshes to 0.001 dB and 0.00001 times the requested bandwidth (BP) or cutoff
(LP/HP), with at most four passes, and narrow crossing brackets to 0.0000001 times that scale.
That is numerical convergence, not hardware accuracy or proof that no narrower feature lies
between evaluated frequencies. More points, extra random cases, and high-order or strongly
perturbed cases cost more circuit evaluations.

Every ideal-value, chosen-parts, and tolerance-case record in JSON includes
`measurement_converged`, `response_evaluations` and `separate_ranges_held` (the last two
refinement passes both found separate ranges above half power). A case that did not converge
stays in the case list but is left out of the spread figures ("did not converge; values
approximate"; JSON `unresolved_cases` and `omitted_cases` count them). A −3 dB point outside the
simulated frequency range is `null`, with `edge_at_simulation_grid_boundary: true`, and is left
out of the edge figures; more points do not widen that range.

BP bandwidth belongs to the range above −3 dB around the peak nearest the requested center,
identified by `reference_peak_frequency_hz`, `reference_peak_gain_db`, and
`half_power_threshold_db`; when it differs from the overall `peak_transducer_gain_db` the table
says "−3 dB measured from the … peak at …". `half_power_regions` lists every range above that
level, `selected_region_index` (zero-based) the one used, and `center_in_selected_region`
whether it holds the requested center; with separate ranges the table says so. Check these
cases before relying on the spread figures. The build's −3 dB level is half power,
3.0102999566 dB below the reference peak; the plot tables use exactly 3.0 dB. For LP/HP,
"lowest gain in passband" covers the simulated part of the passband, not DC or infinity.

## Highpass Command

Designs high-pass filters with Pi or T topology.

- **T topology**: series C - shunt L - series C - ... (capacitors at odd positions)
- **Pi topology**: shunt L - series C - shunt L - ... (inductors at odd positions)

### Syntax

```bash
uv run filter-calc highpass <FILTER_TYPE> <TOPOLOGY> <FREQUENCY> [options]
uv run filter-calc hp <FILTER_TYPE> -T pi|t -f <FREQUENCY> [options]
```

Arguments and options are the same as for the lowpass command.

### Examples

```bash
# Block below 14 MHz (20m band high-pass, T topology)
uv run filter-calc hp bw t 14MHz -n 5

# Pi topology highpass
uv run filter-calc hp bw -f 14MHz -n 5 --topology pi

# Steep Chebyshev rolloff
uv run filter-calc hp ch t 3.5MHz -r 0.5 -n 7
```

## Input Formats

Frequencies take `Hz`, `kHz`, `MHz`, or `GHz`, with or without `Hz` (`10MHz`, `10M`, `500k`,
`1G`), scientific notation (`10e6`), or plain hertz (`10000000`). Impedances take a plain
number of ohms (`50`), `ohm` or `Ω` (`50ohm`, `50Ω`), and k or M suffixes (`1kohm`, `1M`).
Suffixes are case-insensitive, so `10m` is 10 MHz and `50mohm` is 50 MΩ, not 50 mΩ. Zero or
negative frequencies and impedances are refused.

## Output Formats

The default **table** is a short summary of the design; `--detail full` prints the full report
instead. [Sample Output](sample-output.md) shows every format.

### Summary and Full Report

The table comes at two levels, rendered from the same design, so their numbers agree. The
command line, the wizard and the web UI show the same text at each level (the wizard adds one
line before a build simulation: `Above: the ideal design. Below: a simulation of building it
with the chosen parts.`).

The **summary** (the default; `--detail summary`) always has:

- the title and the header: a [band preset](user-guide-presets-and-verdict.md#band-presets)'s
  band, any allocation row and its mask check; the cutoff (a Chebyshev's ripple-band edge),
  impedance and order, or for a band-pass f₀, the −3 dB edges, the bandwidth and fractional
  bandwidth, the resonators, impedance, ripple and any tapped ends; and a band-pass's
  Response Check or Shape Check row, word for word;
- the [buildability verdict](user-guide-presets-and-verdict.md#buildability-verdict)'s headline
  and every `Because` and `Missed limit` line word for word, with the `Not checked` and
  `Assumes` lines counted, for example `(2 not checked, 3 assumptions: see the full report)`;
- every band-pass design warning;
- the topology diagram;
- the parts list: one row per part with its calculated value and the part to use (a single
  capacitor or a parallel pair with its nominal error against the calculated value, a tank's fixed part and trimmer, a
  capacitor T, a tapped pair, an adjustable T or end, a toroid winding, air-core coil or chip
  inductor), one row for a band-pass's equal resonator inductors (`L1–L3`), a note when
  `--build-inductors` builds a different inductor from the one the tank trimmers are sized
  for, and the alignment order of adjustable couplers and ends. With a build simulation an
  inductor row names what the build used. With `--no-match` or `--raw` the capacitor rows give
  the calculated values only, and the inductor rows still name their suggestion (`--raw`
  prints every calculated value in farads and henries);
- for a band-pass, the loss at f₀ for resonator Qu 100 and 250 (and any `--qu` you give), the
  rejection at 2×f₀ and 3×f₀ with ideal parts, and, when the
  [coupling advice](user-guide-bandpass.md#coupling-advice) runs, its result in a short note;
- with `--inductor-suggestions full` or `compact`, the
  [Inductor Suggestions](user-guide-parts.md#inductor-suggestions) section at that detail;
- with `--plot`, the text plot;
- with `--sim-build`, the build simulation's ideal-value and chosen-parts rows, a note when a
  calculated value stands in for a part, and the range of the cutoff or bandwidth over the
  tolerance cases (after retuning the trimmers, when there are any), or why no case gave a
  usable value;
- last, `More detail: "Full report" (--detail full)`.

The **full report** (`--detail full`, the table 3.0.0 printed by default) adds every
`Not checked` and `Assumes` line, the component value tables, the standard-value rule and each
capacitor's `Use:` line (with `Nearest single:` beside a pair), the band-pass loss analysis (the
Cohn estimates, the Qu needed for 1, 2 and 3 dB, the loss with each suggested coil's stated Q)
and external Q, the Tank Trimmers, Adjustable Coupling, coupler and end-coupling details, the
Inductor Suggestions section (one suggestion per inductor by default; `--inductor-suggestions
full` lists up to three of each kind and why a kind has none), and the build simulation's
settings, the parts it used, the kinds and count of tolerance cases with the spread of each
figure over them, and its model limits. JSON (`--sim-build --format json`) holds every
tolerance case's own record.

To see the full report:

- **Command line:** add `--detail full`. It applies to the table only (JSON, CSV, values only,
  SPICE and response data have one level each), so it is refused with `--format
  json|csv|spice`, `--quiet`, `--plot-data` and `--explain`; `--detail summary` is never
  refused. A script or a saved file that needs every detail adds it: `filter-calc …
  --detail full > design.txt`.
- **Web UI:** open the **Full report** section under the result and its graph; see
  [What the page shows](user-guide-wizard-and-web.md#what-the-page-shows).
- **Wizard:** press `F` or select **Full report** on the results screen; see
  [Results](user-guide-wizard-and-web.md#4-results).

### JSON

```bash
uv run filter-calc lp bw pi 10MHz --format json
```

Strict JSON (non-finite numbers are refused, never emitted as `NaN` or `Infinity`):
`filter_type`, `cutoff_frequency_hz` (band-pass: center, edges, and bandwidth),
`impedance_ohms`, `order`, `topology`, and `components` with `capacitors` (each with its
`standard_match`) and `inductors` (each with its [`inductor_suggestions`](user-guide-parts.md#inductor-suggestions)).
With `--sim-build`, it keeps the requested target, the ideal-value response (`simulated`), the
chosen parts (`nominal_build`, including any calculated values used in place of a part), the
effective loss model, the tolerance cases (`tolerance_analysis`), the simulation source and
load resistance (`evaluation`), and the limitations separate. LP/HP measurements expose one
cutoff; bandpass exposes two −3 dB edges, center, and bandwidth. The last key,
`buildability`, is the [buildability verdict](user-guide-presets-and-verdict.md#buildability-verdict).

### CSV

```bash
uv run filter-calc lp bw pi 10MHz --format csv
```

RFC-style quoted CSV; every row has the same number of columns, even when warning text
contains commas. The standard-value columns give the one choice
made for each capacitor and the selection rule (`RecommendationPolicy`). For each inductor's best
suggestion, `InductorKind`, `InductorPart` and `InductorSRFBasis` name it, the
`InductorBudget*` columns give its error budget in percent of the target (the SRF drift columns
blank when it is not checked), the `Toroid*` columns give a toroid's details and repeat
that RF Q, SRF, and power handling are not checked, and the `Chip*` columns give a chip
inductor's maker, tolerance and catalog test frequency, minimum SRF, minimum Q with its test
frequency, the inductance at the top of the check window with that frequency, the
self-capacitance, the range within its allowances, the two allowances, the source URL, the model basis (the
parallel-LC model and the maker's fixture; board mounting changes the SRF) and the chip
caveats. The last three columns are the [buildability verdict](user-guide-presets-and-verdict.md#buildability-verdict).

### SPICE

```bash
# Calculated, lossless values
uv run filter-calc lp bw pi 10MHz --format spice --spice-realization exact

# Chosen parts, with part losses (Q) as series resistance
uv run filter-calc lp bw pi 10MHz --format spice \
  --spice-realization nominal-build --inductor-q 100 --capacitor-q 500
```

The deck is generic SPICE. It prints load voltage and comments the exact transducer-gain
relationship. Comment lines say which values it uses (`* values: calculated, lossless (exact)`
or `* values: chosen parts (nominal-build)`), list each part of a chosen-parts deck
(`* part used: … part=T50-2 turns=18`), and, for bandpass, map SPICE names to table names
(`* names: CT1=Cp1 LT1=L1 … CK1=Cs12 … CIN=Ce_in COUT=Ce_out`; a pair is `CT2A+CT2B=Cp2`, a
capacitor T `CK1A,CK1B,CK1G=Cs12`, a tapped end `CIN1=Ce_in1 CIN2=Ce_in2`, an adjustable T
`CK1A,CK1B,CTRIM_CK1=Cs12`, an adjustable end `CIN2+CTRIM_CIN=Ce_in2`).
As in the build simulation block, each warning appears once with its parts, and the toroid
limitation only when a toroid was used. BP decks sweep linearly with at least 128 intervals per
resonator per requested bandwidth, LP/HP with 200 points per decade, over the build-simulation
range rather than remote rejection requirements. `--analysis-points` is not accepted for
SPICE-only output. No simulator is bundled.

## ASCII Frequency Response Plots

Add `--plot` to draw the frequency response in the terminal. The table then includes two
vertically stacked plots and a table of the frequencies at −3, −10, and −20 dB:

1. **Ideal Frequency Response (dB)**: the complete response on a logarithmic frequency axis,
   from 0 dB down to a bottom row labeled `≤-60` (lower values are drawn there), with the
   cutoff marked (fc) or the bandpass center (f₀). Bandpass simulates the circuit with
   lossless, exact-value parts: `Simulated Response, ideal parts (dB)`.
2. **Ideal Response Detail (0 to -6 dB)** (bandpass: Simulated Response Detail): the top few
   dB at twice the frequency resolution, to show ripple and the transition; BP also narrows
   the window to the passband. Chebyshev uses max(6, 2×ripple) dB; a completely flat passband
   skips it. LP/HP mark the −3 dB point under the axis, e.g. `▲ -3 dB at 10.9 MHz`.

The table under the plots lists where the response crosses each level: −3 dB is half power
(the cutoff for Butterworth and Bessel; beyond the ripple-band edge for Chebyshev), −10 dB
the start of significant attenuation, and −20 dB a strong attenuation reference. "N/A" means
the level is not reached within the sweep. For **Lowpass** and **Highpass** the table has one
`Frequency` column, found by bisecting the ideal response inside the bracket the plot grid
gives, so it is exact to the digits shown: `lp ch pi 10MHz -n 9 -r 0.01 --plot` reports the
−3 dB point as `10.9 MHz` (exactly 10.87 MHz).

For **Bandpass** the table has `Lower` and `Upper` columns, under a line naming the reference:
`Levels below are relative to the peak nearest the center (0.000 dB at 14.17 MHz).` A second
line says how many ranges are above −3 dB when there is more than one, and `The frequencies
below did not converge; treat them as approximate.` is printed when that happens. BP plots and
response-data exports share a bandwidth-relative sweep that includes the requested center and
both geometric band edges (for at least five points); exports are sampled curves, not
converged measurements. Narrow-band frequencies keep extra digits (in Hz). With `--fl`/`--fh`,
plot labels use the geometrically centered edges, which reproduce the entered edges to
floating-point precision.

### Export Response Data

`--plot-data json` (with metadata) or `--plot-data csv` prints only the response samples, for
example `uv run filter-calc lp bw pi 10MHz --plot-data json > response.json`.

## Migrating from 2.x

Version 3.0.0 renames the toroid-only options to generic inductor-suggestion names, without
compatibility aliases, and removes `--sim-matched`. The renames change no number: HF designs keep
their inductor values and toroid picks, and only labels changed. (Capacitor choices change for a
separate reason, the [worst-case rule](user-guide-parts.md#how-a-value-is-chosen).) Each old name maps to a new one:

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

The table's "Toroid Winding Suggestions (iron-powder T-series)" section is now **Inductor
Suggestions**, CSV gains the `InductorKind`, `InductorPart`, `InductorSRFBasis` and
`InductorBudget*` columns before the `Toroid*` columns, and the
chosen-parts SPICE deck writes `part=T50-2` where it wrote `core=T50-2`. The Python API changes
are listed in the [changelog](project-changelog.md).
