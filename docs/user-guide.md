# User Guide

Complete reference for all commands, options, and features. Upgrading from 2.x? See
[Migrating from 2.x](#migrating-from-2x).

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
| `--band` | - | U.S. amateur band preset instead of a frequency; see [Band Presets](#band-presets) |
| `-n, --components` | 3 | Order: the number of inductors and capacitors, 2-9; Chebyshev needs an odd order. Anything else, including a non-whole number, is refused with `Order must be from 2 to 9` (exit status 1) |
| `-z, --impedance` | 50 | Source and load impedance in ohms; k and M suffixes allowed (`m` also means mega) |
| `-r, --ripple` | 0.5 | Chebyshev ripple in dB, `0 < r <= 3.0` (ignored by other types) |
| `-e, --eseries` | E24 | Standard capacitor values to choose from: E12, E24, or E96 (12, 24, or 96 values per decade); sets how many values there are, not part tolerance |
| `--no-match` | - | Show only calculated capacitor values; do not choose standard values |
| `--allow-sub-pf` | - | Also choose capacitors below 1 pF, from the sourced 0.5–0.9 pF fine steps; none below 0.5 pF (see [below](#standard-capacitor-values-e-series)) |
| `--raw` | - | Unrounded values in farads and henries (scientific notation), without standard-value matching |
| `-q, --quiet` | - | Print only the component values, one per line |
| `--format` | table | Output format: `table`, `json`, `csv`, `spice` |
| `--plot` | - | Add a text plot of the frequency response to the table |
| `--plot-data` | - | Print only the frequency response, as `json` or `csv` |
| `--explain` | - | Print a short description of the response type and exit |
| `--inductor-suggestions` | best | Inductor suggestions: `best`, `full`, `compact` (table only), or `none` (left out of every output); see [Inductor Suggestions](#inductor-suggestions) |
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
| `--build-inductors` | What `--sim-build` and the chosen-parts SPICE deck use for each inductor: `auto` (default), `toroid`, `air-coil`, `chip`, or `calculated`; see [Inductors in the build](#inductors-in-the-build) |
| `--format spice --spice-realization exact` (or `calculated`) | SPICE deck with the calculated values, without losses |
| `--format spice --spice-realization nominal-build` (or `chosen-parts`) | SPICE deck with the chosen parts and any Q losses (the default) |

The build simulation is a simulation, not a measurement, and the tolerance cases do not
guarantee the true worst case.

### Stated inductor Q

```bash
uv run filter-calc lp ch pi 146MHz -n 5 -r 0.1 --sim-build --inductor-q stated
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
the [loss limit](#loss-and-resonator-q) with its own loss.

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

## Bandpass Command

Designs coupled-resonator band-pass filters; each resonator is an L–C tank.

### Syntax

```bash
uv run filter-calc bandpass <FILTER_TYPE> <COUPLING> [options]
uv run filter-calc bp <FILTER_TYPE> <COUPLING> [options]
```

### Positional Arguments

| Argument | Description |
|----------|-------------|
| `FILTER_TYPE` | Response type: `butterworth`, `chebyshev`, `bessel` (or aliases) |
| `COUPLING` | Coupling between resonators: `top` or `t` (series capacitors Cs12/Cs23; the only supported type). The ends are set by [`--end-coupling`](#end-coupling) |

### Frequency Specification

Give either the center and bandwidth (`-f <center> -b <bandwidth>`), the lower and upper
−3 dB edges (`--fl <lower_edge> --fh <upper_edge>`), or a band preset (`--band <name>`, see
[Band Presets](#band-presets)), only one of them. With edges, the design center is
the geometric mean `f₀ = √(f_low × f_high)`; JSON `requested_parameters` and the build `target`
keep the parsed edges exactly, and the reported edges agree with them to floating-point precision.

### Options

The standard-value options (`-e`, `--no-match`, `--allow-sub-pf`, `--capacitor-grade`,
`--capacitor-tolerance`, `--stray-capacitance`), the output options (`--raw`, `-q`, `--format`,
`--plot`, `--plot-data`, `--explain`), `--inductor-suggestions`, and the
[build simulation and SPICE controls](#build-simulation-and-spice-controls) are the same as for
lowpass. Band-pass adds:

| Option | Default | Description |
|--------|---------|-------------|
| `--type` | - | Response type, as a flag instead of the positional argument |
| `-c, --coupling` | - | Coupling `top` (alias `t`), as a flag instead of the positional argument |
| `-f, --frequency, --freq` | - | Center frequency |
| `-b, --bandwidth` | - | Bandwidth between the −3 dB edges, for every response type including Chebyshev |
| `--fl`, `--fh` | - | Lower and upper −3 dB edges, together, instead of `-f` and `-b` |
| `--band` | - | U.S. amateur band preset instead of the other frequency options; see [Band Presets](#band-presets) |
| `-n, --resonators` | 3 | Number of resonators, 2-9; Chebyshev needs an odd number. Anything else is refused with `Number of resonators must be from 2 to 9` |
| `-z, --impedance` | 50 | Source and load impedance in ohms |
| `-r, --ripple` | 0.5 | Chebyshev ripple in dB, `0 < r <= 3.0` |
| `--qu` | - | Resonator Qu: unloaded Q of each resonator, inductor and capacitor losses together (0.01 to 1e9). Adds an insertion-loss estimate and sets the resonator losses for `--sim-build` and the chosen-parts SPICE deck. Estimates at Qu = 100 and 250 are always shown |
| `--ql`, `--qc` | - | Resonator inductor Q and resonator capacitor Q at the center frequency (each 0.01 to 1e9), instead of `--qu`; combined as `1/Qu = 1/(inductor Q) + 1/(capacitor Q)` |
| `--resonator-impedance` (alias `--tank-impedance`) | `-z` | Resonator (L–C tank) impedance `sqrt(L/C)`; it can differ from the source and load impedance |
| `--resonator-inductance` (alias `--tank-inductance`) | - | Inductance of every resonator, e.g. `1.2uH`; cannot be combined with `--resonator-impedance` |
| `--coupler-parts` | auto | How each coupler between resonators (Cs12 …) is built: `auto`, `direct`, `tee` or `adjustable-tee`; see [Couplers between resonators](#couplers-between-resonators) |
| `--end-coupling` | auto | How the source and load connect to the end resonators: `auto`, `series`, `tapped` or `adjustable-tapped`; it changes the calculated design. See [End coupling](#end-coupling) |

### Examples

```bash
# 20m amateur band filter (14.0-14.35 MHz)
uv run filter-calc bp bw top -f 14.175MHz -b 350kHz

# Same filter using low/high specification
uv run filter-calc bp bw top --fl 14MHz --fh 14.35MHz

# 5-resonator Chebyshev (odd count required)
uv run filter-calc bp ch top -f 7.15MHz -b 200kHz -n 5 -r 0.5

# 1.2 µH resonator inductors, with separate inductor and capacitor Q
uv run filter-calc bp bw top -f 14.2MHz -b 500kHz \
  --resonator-inductance 1.2uH --ql 180 --qc 500 --sim-build
```

The calculator places each top-coupled design's −3 dB edges where requested and prints a
**Response Check** line (`response_validation_status` in JSON). The check covers the −3 dB
edges, a single passband, the passband shape, Chebyshev ripple, and points just outside the
passband; farther out, top-coupled rejection can differ from the ideal response and is not
checked. Up to 25% fractional bandwidth (the tested range) each design's own checks decide:

- `Passed (simulated circuit matches the requested response)` (`validated`) when every check
  passes.
- Otherwise one line per failed check, naming its measured figure and its limit (`not_confirmed`,
  with the checks in `synthesis_validation.failed_checks`), for example
  `Passband shape not confirmed: shape error 0.42 dB (limit 0.30 dB)` or
  `Single passband not confirmed: the response is above -3 dB in 2 separate ranges`.
- Above 25%: `Not checked: passband shape. The bandwidth is wider than the range the calculator
  has validated (25%).` (`outside_tested_range`). A response above −3 dB in separate ranges is
  still reported, on its own line.

Wide designs often miss the shape check even inside the tested range, and some cannot be built;
check each result. The `Attenuation at 2×f₀ … at 3×f₀` line (`harmonic_response` in
JSON) reports the lossless circuit there, without an acceptance limit.

### Loss and resonator Q

```bash
uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 -e E24
```

```text
Insertion loss at f₀ for resonator Qu (inductor and capacitor losses together):
  Qu=100:  Cohn estimate 5.59 dB, circuit simulation 5.45 dB
  Qu=250:  Cohn estimate 2.24 dB, circuit simulation 2.21 dB
Resonator Qu needed for added loss at f₀: 556 for 1 dB, 277 for 2 dB, 184 for 3 dB
With each suggested coil at its stated minimum Q (capacitors lossless):
  1812SMS-56NGLC (L1–L3): stated minimum Q 100 at 150 MHz, modelled at 144 MHz: 5.45 dB added
    loss; the part's Q at f₀ is not stated
```

The **Insertion loss at f₀** block gives, for each resonator Qu, the Cohn estimate (a small-loss
approximation) and a circuit simulation of the calculated parts with one equivalent series loss
in each resonator inductor. When they differ by more than 0.5 dB the table adds `(estimate off by
more than 0.5 dB; use the simulated value)` and JSON `loss_estimate_validation` says
`poor_approximation_at_center`; this is a reporting rule, not a reason to reject the design.
Use `--sim-build` for separate inductor and capacitor Q or the chosen parts. Q keys in
`il_estimates` keep enough precision to tell a user value from the examples; parse them as numbers.

**Resonator Qu needed** uses the same model: every resonator has the same Qu, set as one series
resistance in each tank inductor at f₀, and the added loss is the calculated circuit's lossless
gain at f₀ less its lossy gain, between the design's equal source and load. The line gives the
Qu for 1, 2 and 3 dB of added loss, rounded up to a whole number; it can read `unavailable`,
with the reason, for one loss or all three (see [filter theory](filter-theory.md#resonator-qu)).
JSON `qu_needed` has each solved Qu with its residual, or its status and reason.

**Stated-Q rows.** After it comes one row per distinct suggested coil (the part the inductor
suggestions show as best): the added loss in the same model with Qu equal to that part's stated
minimum Q and the capacitors lossless. The row names the part, the inductors it serves, its
stated minimum Q, the maker's test frequency and the model frequency (f₀), and adds `the part's
Q at f₀ is not stated` when they differ. A toroid winding's row says `its maker states no Q, so
its loss is not checked`; inductors with no part (no qualifying part, or `--inductor-suggestions
none`) say `no part chosen, so no stated Q`; a stated Q outside 0.01 to 1e9 ends `outside the Q
range the calculator accepts, so not used`. JSON `stated_q_loss` has one record per row
(`part_name`, `kind`, `inductors`, `status`, `stated_q_min`, `q_test_frequency_hz`,
`model_frequency_hz`, `q_stated_at_model_frequency`, `added_center_loss_db`).

**The loss limit (1.5 dB).** The [buildability verdict](#buildability-verdict) holds a
band-pass design's loss against 1.5 dB; low-pass and high-pass loss is not judged. One figure
decides:

1. With the build simulation, when the build gave every resonator a Q (`--inductor-q` with a
   number; the resonator Q from `--qu`, `--ql` or `--qc`, which sets the complete resonator Qu;
   or `--inductor-q stated` with every resonator coil rated): the build's own loss, the highest
   loss at a tolerance case's reference peak among the cases whose measurement converged with
   that peak where the chosen parts are qualified. When no case qualifies, the loss is not
   checked (`Not checked: the loss in the build simulation. None of the … simulated cases has a
   converged reference peak where the chosen parts are qualified, …`); the stated-Q rows do not
   stand in for it.
2. Otherwise the worst stated-Q row, also with `--capacitor-q` alone, which leaves the coils
   lossless. A row with no figure gives its own "Not checked" line (a toroid winding; no part;
   a stated Q outside 0.01 to 1e9, `Its stated Q (…) is outside the 0.01 to 1e+09 the
   calculator accepts.`), and the other rows still count.

A missed limit names the part, its stated Q and where its maker states it, the resonator Qu the
model needs to stay within the limit, and a possibility outside this calculator:

```text
  Missed limit: the loss with the chosen coils: with 1812SMS-56NGLC (L1–L3) at
    its stated minimum Q of 100, the added loss at f₀ is 5.45 dB (limit 1.5 dB).
    Its maker states that Q at 150 MHz; its Q at 144 MHz is not stated. The
    model needs a resonator Q of 370 to stay within the limit. Distributed
    resonators (helical, cavity) are a possibility outside this calculator.
```

The build's line starts `Missed limit: the loss in the build simulation: with every part at the
low end of its tolerance, the loss at the passband's reference peak is 4.52 dB (limit 1.5 dB),
with the Q the build simulation gives each resonator.` (the 2 m preset with
[`--inductor-q stated`](#stated-inductor-q); [sample](sample-output.md#band-pass-loss)). A coil
whose maker states no Q leaves the loss unchecked until you give a Q:

```bash
uv run filter-calc bp ch top --band 40m -n 3 -r 0.1
```

```text
  Not checked: the loss with T68-2 (L1–L3). Its maker states no Q; give
    "Inductor Q" (--inductor-q) with "Simulate the built filter" (--sim-build)
    to check the loss with a Q you choose.
```

### Couplers between resonators

At VHF a coupler between resonators (Cs12, Cs23, …) is often below 1 pF, where no part is chosen
automatically, or below 0.5 pF, where none is sourced. **Coupler parts** (wizard and web: in the
output options after the capacitor choices, band-pass only; CLI `--coupler-parts`) sets how each
is built. The end couplers are set by [End coupling](#end-coupling).

| Wizard and web | CLI | How each coupler between resonators is built |
|---|---|---|
| Auto (default) | `auto` | A capacitor T below 1 pF, the direct part from 1 pF up |
| Direct part | `direct` | One capacitor or a parallel pair, chosen like any other capacitor: below 1 pF only with **Allow capacitors below 1 pF** (`--allow-sub-pf`), never below 0.5 pF |
| Capacitor T | `tee` | A capacitor T, whatever the coupler's value |
| Adjustable capacitor T | `adjustable-tee` | A capacitor T whose part to ground includes a trimmer that alignment sets, whatever the coupler's value; see [Adjustable coupling](#adjustable-coupling) |

A **capacitor T** is two equal arms in series through a junction and a part from the junction
to ground, each a catalogued single part of 1 pF or more, plus the assumed stray (**Stray
capacitance per extra part**, `--stray-capacitance`, default 0.2 pF) from the junction to
ground. It gives a coupling far
below its parts ([filter theory](filter-theory.md#capacitor-t-couplers-bandpass)); the
calculated design does not change, only the chosen parts:

```bash
uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1
```

```text
Cs12 calculated 507.10 fF
  Use:            capacitor T, 10.00 pF arms, 180.00 pF to ground; 500.00 fF
                  before stray (-1.4%), 499.50 fF with the 0.2 pF junction stray
                  (-1.5%); worst case ±14.5%
```

The worst case takes every part at either end of its tolerance and the junction stray anywhere
from 0 to the assumed stray. A T also adds most of an arm to each tank beside it, which the
[tank trimmers](#tank-trimmers) must absorb, so the calculator chooses every coupler of a design
together, and its [ends](#end-coupling) with them: every tank must keep a trimmer fit, then as
few couplers as possible are built other than asked, then the smallest worst case (when some
choice keeps every end and coupler within its limit, the ends' worst case first), the smallest
total shunt and the lowest values ([coupler_tee.py](../filter_lib/shared/coupler_tee.py),
[coupler_chain.py](../filter_lib/shared/coupler_chain.py)).

- **Fallback.** When the best T would leave a tank beside it without a trimmer fit, the coupler
  is built as its direct part: its standard-values row adds a note naming the tank, and the
  verdict an `Assumes:` line. In Auto a T comes before `--allow-sub-pf`, which then supplies the
  fallback from the 0.5–0.9 pF fine steps; without it a fallback below 1 pF has no part. A T
  needs arms above twice the coupler, so Capacitor T on a coupler above 5 nF (parts go up to
  10 nF) also falls back, saying no T is possible. When no choice fits every tank, every coupler
  keeps what was asked, and the row says so.
- **A tank without its trimmer.** A T adds more to each tank beside it than the calculated
  coupler did (its part to ground), so that tank's `No trimmer:` part is chosen for its net
  value, the calculated value less that excess, and a note says so: `Note: Beside a capacitor
  T, a part without a trimmer is for 9.21 pF: the calculated 18.21 pF less what the T adds to
  the tank (its part to ground).` JSON gives it as `tank_trimmers.tanks[].plain_part_beside_tees`
  (`net_farads`, `parts_f`; `null` without a T), and the CSV standard-value columns show the
  same part; JSON `standard_match` keeps the choice for the calculated value. A tank with no
  trimmer fit is built
  and judged with the net part; when the T leaves nothing, the build uses the calculated
  value's part and warns that the tank is not tuned.
- **The coupler limit.** Every coupler between resonators with parts, a T or a direct part,
  whose worst case is above 10% adds a line to the [verdict](#buildability-verdict):
  `Missed limit: couplers Cs12, Cs23 may each be off by up to 14.5% (limit 10%), with every
  part at either end of its tolerance; the bandwidth follows the coupling.`, followed by the
  [offer](#buildability-verdict) of an adjustable T when one fits. The limit is advisory. A direct part near 1 pF misses it too (1.00 pF at ±0.25 pF is ±25%), so some HF
  designs report it. For comparison, the direct 0.5 pF fine steps of the design above are off
  by up to 21.1%:

  ```bash
  uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 --coupler-parts direct --allow-sub-pf
  ```

- **Outputs.** The diagram draws each T where the table shows chosen parts (not with Raw units),
  a note under the standard-values heading explains it,
  and the build's `Parts used:` line lists its arms, shunt and junction stray. JSON adds
  `coupler_parts` to each coupler between resonators when standard values are chosen (`mode`,
  `asked`, `used`, `worst_case_pct`, `limit_pct`, the `tee` parts and coupling,
  `fallback_tanks`, `tee_possible` (false in any mode when no catalogued arm is more than
  twice the coupler), `tanks_beside_fit` (every tank beside it has a demonstrated trimmer fit),
  `kept_as_asked_without_fit`, the candidates searched); CSV adds `CouplerParts`, `CouplerArmPF`, `CouplerShuntPF`,
  `CouplerBeforeStrayPF`, `CouplerWithStrayPF`, `CouplerWorstCasePct` and
  `CouplerFallbackTanks` before the verdict columns, and a T's row gives `RecommendedStdKind`
  `tee`, the T in `RecommendedStdValues` and the reason `capacitor_tee`. The build simulation and the chosen-parts SPICE deck build the T as
  `CK<i>A`, `CK<i>B` and `CK<i>G` on its own junction node, with `CSTRAY_CK<i>G` beside the
  shunt; each part varies by its own tolerance, the stray never.
- **Where it applies.** Like the other capacitor choices, it needs an E-series unless it is
  Auto and is refused with `--no-match`, `-q`, `--raw` without `--sim-build`, `--plot-data`,
  `--explain` and `--spice-realization exact`.

### End coupling

**End coupling** (wizard and web: under *Passband* after the impedance, band-pass only; CLI
`--end-coupling`) sets how the source and load connect to the end resonators. It changes the
calculated design, so unlike the capacitor choices it needs no E-series and every output uses
it: the table, values only, raw units, JSON, CSV, both SPICE decks and the response data. Only
`--explain` refuses it.

| Wizard and web | CLI | Each end |
|---|---|---|
| Auto (default) | `auto` | Tapped where its series capacitor would be below 1 pF, otherwise a series capacitor |
| Series capacitor | `series` | One capacitor from the port to the end resonator (Ce_in, Ce_out) |
| Tapped capacitors | `tapped` | The port connects to a tap between two capacitors: one to the end resonator (Ce_in1, Ce_out1) and one to ground (Ce_in2, Ce_out2) |
| Adjustable tapped capacitors | `adjustable-tapped` | The tapped design (the same calculated values as Tapped capacitors), with each part to ground including a trimmer that alignment sets; see [Adjustable coupling](#adjustable-coupling) |

At UHF a series end capacitor is often below 1 pF, where no part is chosen automatically. A
tapped end takes half the end resonator's capacitance instead, as two larger capacitors (the
divider rule, [filter theory](filter-theory.md#tapped-capacitor-end-coupling-bandpass)), and
leaves the rest to the resonator's own capacitor:

```bash
uv run filter-calc bp ch top --fl 430MHz --fh 440MHz -n 3 -r 0.1
```

```text
End Coupling:        Tapped capacitors at both ends
...
│ Ce_in1: 4.17 pF        │
│ Ce_in2: 27.99 pF       │
│ Cs12: 111.16 fF        │
│ Cs23: 111.16 fF        │
│ Ce_out1: 4.17 pF       │
│ Ce_out2: 27.99 pF      │
└────────────────────────┘

External Q (input):  62.43 (set by Ce_in1 and Ce_in2)
External Q (output): 62.43 (set by Ce_out1 and Ce_out2)
```

With `--end-coupling series` the same filter needs 934.13 fF end capacitors, and its verdict
is "Cannot be built with catalogued parts".

- **How Auto decides.** Auto calculates the series design first. An end whose series capacitor
  there is below 1 pF (a fixed threshold of the design, plan decision PD8, whatever **Allow
  capacitors below 1 pF** says) is tapped, and the design is calculated again from the series
  design's solution: two of the design's 40 calibrations for a hand-entered design; a band
  preset runs its whole search twice, each with its own retries and remedies. When the tapped
  design has no exact solution, does not converge, or reaches the calculation limit before its
  first calibration, Auto keeps the series design and warns: `Tapped end coupling was not used, although a series end capacitor is below
  1 pF: … The ends use series capacitors.` Tapped capacitors taps both ends whatever their
  value and refuses a design with no tapped solution (`No exact tapped-end design exists for
  this filter: …`, naming the condition that fails and what to change); a calibration that
  does not converge has its own message (`Could not calibrate this design with tapped end
  coupling: …`).
  A tap needs a resonator impedance below about R·Qe/4 (R the source or load resistance, Qe the
  external Q), so a high **Resonator impedance** can rule it out. The standard-value options
  never change a tapped design, and its response check is its own.
- **Chosen parts.** With an E-series a tapped end is a pair of catalogued single parts of that
  series, each 1 pF to 10 nF. The pair is chosen for the external Q it gives, not part by part:
  each candidate is scored by the exact worst case of that external Q with both parts at either
  end of their tolerance, and the ends are chosen together with the
  [couplers between resonators](#couplers-between-resonators), so that every tank keeps a
  trimmer fit ([tapped_end_parts.py](../filter_lib/shared/tapped_end_parts.py)). A pair can
  therefore differ from the calculated values; the end resonator's trimmer absorbs its
  different loading:

  ```text
  Ce_in1 calculated 4.17 pF
    Use:            3.30 pF (the tapped pair: Ce_in1 3.30 pF and Ce_in2 22.00 pF;
                    external Q worst case ±27.0%)
  Ce_in2 calculated 27.99 pF
    Use:            22.00 pF (the tapped pair with Ce_in1)
  ```

- **No catalogued pair.** A series part never replaces a tapped end, because it would change
  the design. With no pair the rows say so, the verdict reads "Cannot be built with catalogued
  parts" (`Because: no catalogued pair of parts fits the tapped end Ce_in1, Ce_in2 at its
  calculated values, and a series part would change the design. A lower "Resonator impedance"
  (--resonator-impedance) gives the tap larger values.`), the build simulation holds the
  calculated values in every case and says so, and the [coupling advice](#coupling-advice)
  runs. Capacitor Ts elsewhere are kept.
- **The end limit.** Every end with parts, series or tapped, whose external Q worst case is
  above 20% adds a line to the [verdict](#buildability-verdict) (plan decision PD24):
  `Missed limit: the external Q set by Ce_in1, Ce_in2 may be off by up to 27.0% (limit 20%),
  with every part at either end of its tolerance; the passband's shape and its match to the
  source and load follow it.`, followed by the [offer](#buildability-verdict) of an
  adjustable tapped end when one fits. The limit is advisory
  ([its basis](component-data-sources-band-edges.md#policy-references)). A series end near
  1 pF misses it too: the 2.20 pF end capacitors of the 70 cm band-pass preset are off by up
  to 23.0%.

  ```bash
  uv run filter-calc bp ch top --band 70cm -n 3 -r 0.1
  ```

- **Outputs.** A design with a tapped end adds an `End Coupling:` header line, draws the tap
  in the diagram, lists `Ce_in1`, `Ce_in2`, … in the component table, names both parts on the
  External Q lines, and adds a note that tapped ends change the response far above the band
  (each tap's part to ground shunts high frequencies). With an E-series a note under the
  standard-values heading explains the pair. JSON always has an `end_coupling` object
  (`requested`; `input` and `output`, each `series` or `tapped`; `series_reference_f`, the
  series design's end capacitors Auto decided from, `null` unless Auto; `series_kept_reason`,
  why Auto kept series ends, else `null`), and with an E-series each end capacitor gets
  `end_parts`: `end`, `kind`, `worst_case_pct`, `limit_pct`, and for a tapped end `part`
  (`to_tank` or `to_ground`), `pair` (`to_tank`, `to_ground`, `tank_loading_farads`; `null`
  without a pair), `no_catalogued_pair`, `tank_beside_fits`, `kept_without_fit` and the
  candidates searched. Its `standard_match` keeps the plain choice for the calculated value. In
  CSV a tapped end's `RecommendedStd*` columns give its part of the pair
  (`RecommendedStdKind` `tapped`, reason `tapped_end`), and every end's `CouplerParts` and
  `CouplerWorstCasePct` give its kind and its external Q worst case. Both SPICE decks and the
  build name a tapped end's parts `CIN1`, `CIN2`, `COUT1`, `COUT2`, with the port node as the
  tap (`* part used: CIN1 E24 part of a tapped pair …`); the build JSON method is
  `tapped_end_part`, or `tapped_end_calculated` with status `no_catalogued_pair`.

### Coupling advice

A Top-C coupling capacitor shrinks as the tank inductance grows (about as `1/L`; an end
capacitor about as `1/√L`). When some coupling capacitor (`Ce_in`, `Cs12`, …, `Ce_out`) has no
catalogued part of 1 pF or more that fits beside its tanks (a
[capacitor T](#couplers-between-resonators) or a [tapped end](#end-coupling) counts when it has
catalogued parts and every tank beside it keeps a demonstrated trimmer fit; a direct part below
1 pF does not), the table adds a **Coupling Advice** section after the standard values,
and JSON a `coupling_advice` object (`null` otherwise; CSV, values-only and SPICE leave it out).
It needs standard values (an E-series).

The advice names the tank inductance closest to the design's whose rerun gives every coupling
capacitor catalogued parts of 1 pF or more (a value the sourced table does not list, such as an
E96 value that is not made, does not count) and has a qualifying inductor suggestion for its
tanks. It tries only values a built-in inductor suggestion can supply: the catalog value of a
chip inductor or catalog air coil, or a whole-turn winding of a verified toroid core. It starts
at the inverse-`L` estimate and recalculates at most 8 designs. Each one is the rerun you would
make: the value is written as the text it prints, read back, and recalculated with every other
setting of the run, **Coupler parts** (`--coupler-parts`) and **End coupling**
(`--end-coupling`) included. So the printed value is exactly the one checked.
With Auto the 2 m design below builds its 0.386 pF couplers as capacitor Ts and needs no
advice; with direct parts it gets one:

```bash
uv run filter-calc bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --coupler-parts direct
```

```text
Coupling Advice
──────────────────────────────────────────────────
Part availability: Cs12, Cs23 get no catalogued part of 1 pF or more that fits beside
  their tanks, with 54.51 nH tanks. A lower tank inductance raises every coupling
  capacitor.
Rerun with "Resonator inductance" set to 21 nH (--tank-inductance 21nH). Recalculated
  with that value, every coupling capacitor gets catalogued parts of 1 pF or more
  (Ce_in, Ce_out: 4.30 pF, worst case ±14.3%; Cs12, Cs23: 1.00 pF, worst case ±25.2%),
  and its tanks are built with air-core coil B07TFLC. Every capacitor of the design
  changes; use the rerun's own output.
```

The advice names the part the rerun's build uses for its tanks (here a 22 nH air coil that
qualifies for 21 nH; when the build uses calculated inductances it says only that a built-in
suggestion qualifies) and each coupling capacitor's worst case (an end's is its external Q's);
±25.2% is above the [coupler limit](#couplers-between-resonators), which the rerun's verdict
reports. JSON lists
each advised coupler's `built_as` and `worst_case_pct`, and for each trial
`inductor_suggestion_qualifies`, `parts_not_in_sourced_data`, `coupler_worst_case_pct` and the
rerun's `response_validation_status`.

Apply it with `--tank-inductance 21nH` (wizard and web: **Resonator inductance**; clear
**Resonator impedance** if it was set, which the advice then says; JSON
`advised.remove_options` lists both spellings of that option, `--resonator-impedance` and
`--tank-impedance`, so drop whichever the command used, with its value). If the estimate's
value is too low to couple the ports, the search jumps past the limit the failure names; if
its couplers get parts below 1 pF, it tries the next value up before going down. The
inverse-`L` estimate
itself, 21.06 nH, gives Cs12 = 0.99955 pF and no part, which is why the advice uses a value a
part supplies. When no value works within the 8 recalculations, or no suggestion supplies a
lower value, the section says so and advises nothing.

### Tank trimmers

Every band-pass tank with standard values gets a **Tank Trimmers** section (JSON
`tank_trimmers`; CSV `TankFixedParts`, `TrimmerPart`, `TrimmerRequired*PF`, `TrimmerRange*PF`,
`TrimmerSeriesInductanceNH`, `TrimmerSeriesInductanceBasis`, `TrimmerFit`, `TankNeed*PF`,
`TankNeedBasis` and `TankNeedAssumptions` on the tank rows): a fixed standard part plus a sourced trimmer,
set at the calibrated tank frequency (145.974 MHz for the 2 m design above) so that the tank's
susceptance matches the calculated design's.

- **What the tank needs.** The fixed part and trimmer together must cover the capacitance the
  tank needs when every other part at its node is at either end of its tolerance: the first
  inductor suggestion, which the default build uses (a chip inductor at both tolerance ends, at
  its minimum SRF and with no drift; a toroid winding, or the calculated value when there is no
  suggestion, at the assumed ±10%; when the build is told to use another inductor, the section
  says so and JSON `tank_trimmers.sized_for_inductor` names the one sized for), each coupling
  capacitor (a [capacitor T](#couplers-between-resonators) with its whole loading of the tank,
  its near arm in series with the far arm and the shunt), and each end capacitor in series with the design's
  source or load impedance (its effective shunt `Ce/(1 + (ωRCe)²)`, which is largest at
  `Ce = 1/(ωR)`; both ends and that point are used). A [tapped end](#end-coupling), its two
  parts and the port, is one branch, taken over both parts' tolerances; without loss it adds
  least where the two parts sum to `1/(ωR)`, and that point is used when it lies inside them.
  The design's resonator Q (`--qu`, `--ql`, `--qc`) is included. The tolerances add in pF.
- **The design alone decides the split.** The build's own source and load resistances, part
  Q, inductor tolerance and inductor choice never change it, so the table, JSON, CSV and the
  chosen-parts SPICE deck of a design always list the same trimmer. The build simulates that
  split under its own settings and flags any case the trimmer cannot reach, including every
  case when the build's capacitor Q leaves the trimmer too little range.
- **Sourced or conditional.** The need is sourced when every part tolerance in it is sourced.
  A toroid winding, a calculated inductor, a capacitor whose tolerance is not sourced, or a
  coupling capacitor with no chosen part makes it **conditional**, and the section names each
  assumption (`Conditional on assumed tolerances: Cs12 (no standard part chosen; its calculated
  value at ±0.1 pF assumed).`). The assumed stray and the port resistances are stated inputs.
  A coupling capacitor whose tolerance is unavailable is held at its calculated value, and the
  tank is then **not a demonstrated fit** (`Not a demonstrated fit: …`).
- **The trimmer's range there.** A trimmer's range is guaranteed at 200 kHz (Vishay), at 1 MHz
  (the Knowles glass and quartz piston trimmers) or at a frequency the maker does not state
  (Exxelia, Suntan and the Knowles K and K_HV lines); at VHF its series inductance raises its effective
  capacitance `C/(1 − ω²LsC)`. For a Vishay part with a minimum SRF at its maximum the
  inductance is bounded (`Ls ≤ 1/((2π·SRF)²·Cmax)`); for every other part it is an assumed
  10 nH. Either is taken as an upper bound, so the range relied on runs from the raised minimum
  to the unraised maximum, and **every fit is conditional on that inductance**, never
  guaranteed. Only the rising (capacitive) part of the knob's travel is used: below the
  trimmer's series resonance, or below the earlier loss peak when the trimmer has a Q. BFC280820109 (3–10 pF, SRF at least 500 MHz) with 10 nH reaches only 3.0777 pF at
  its low stop at 146 MHz, so a tank needing 3.00 pF from it does not fit.
- **The split.** A trimmer fits when its range contains what it must supply: the need less the
  fixed part at either end of its tolerance and the assumed 0.2 pF stray across each extra part
  (one with a single fixed part, two with a pair). The fixed part is none, the best single part
  or the best pair by the [worst-case rule](#how-a-value-is-chosen) for the middle of the range.
  Splits rank by the smallest trimmer range, then the best-centred fixed part, then fewer parts;
  the table shows the first and JSON up to three (one per trimmer). When none fits, the section
  prints what the fixed part and trimmer together must supply. With a fit, the standard-value
  section's `Use:` line for that tank names the split (`Use: 22.00 pF || 24.00 pF + trimmer
  QM10 (see Tank Trimmers)`) and a `No trimmer:` line gives the plain standard-value choice
  (beside a capacitor T, for the tank's [net value](#couplers-between-resonators));
  the CSV `RecommendedStd*` columns give the same part, JSON `standard_match` keeps the plain
  choice for the calculated value, and the trimmer columns and `tank_trimmers` give the split.

The trimmers packaged are the sourced ones with both range ends stated as bounds: Vishay BFC2
808, Exxelia AT 0300/1300 R2, AT 03HV, AT 9402G, AT 9410G and AT 23XXG, Suntan TSC3S, and the
Knowles Voltronics glass and quartz piston, K air and K_HV PTFE lines
([component-data-sources.md](component-data-sources.md#trimmer-capacitors) and its
[Knowles appendix](component-data-sources-knowles-trimmers.md)). No Knowles line states an SRF,
so each is fitted with the assumed 10 nH series inductance. On HF the wide-range Knowles piston
trimmers (up to 250 pF) fit most tanks; on the lowest bands a tank with a toroid winding can
need more than any packaged trimmer spans (the 3.6 MHz, 100 kHz three-resonator design needs
about 190 pF beside the fixed part's own tolerance), so it keeps its standard-value part.

**In the build.** A tank with a trimmer is built as its fixed part, a fixed `CSTRAY_CT<i>`
across it, and the trimmer `CTRIM_CT<i>` with its series inductance (written to the chosen-parts
SPICE deck as `LTRIM_CT<i>` in series). The build at nominal values sets each trimmer so that its node's
susceptance, with every built branch, its Q and the ports, equals the calculated design's at the
tank frequency; the deck holds those settings. Every tolerance case is simulated twice: with each
trimmer at its nominal setting (the untuned response) and after retuning each trimmer for that
case within its range (the tuned response). The table prints both spreads; JSON gives each case's
`tuning` (the settings, `in_range` for each, and the tuned measurement) beside its untuned
`measurement`, and `trimmer_out_of_range_cases`. A trimmer that cannot reach its setting stays at
the end of its range and is flagged. Retuning restores each tank's resonance, not the coupling
between tanks or the external Q, so the tuned response is not the design's response (unless the
couplers and ends are [adjustable](#adjustable-coupling): their trimmers are set first).

```bash
uv run filter-calc bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --tank-inductance 21nH --sim-build
```

### Adjustable coupling

A fixed coupler or end spreads with its parts' tolerances (the [coupler](#couplers-between-resonators)
and [end](#end-coupling) limits). Two opt-in band-pass choices put a trimmer where alignment can
set the coupling or the loading instead; the trimmers are chosen with the standard values:

- **Adjustable capacitor T** (`--coupler-parts adjustable-tee`): every coupler between
  resonators is a capacitor T with equal catalogued arms and a part to ground that is a
  catalogued fixed part plus a trimmer, or the trimmer alone. Alignment sets the trimmer so the
  T couples its two tanks as the calculated coupler does at the tank frequency. It adds one
  trimmer per coupler (n − 1). Like the other coupler choices it needs an E-series.
- **Adjustable tapped capacitors** (`--end-coupling adjustable-tapped`): the tapped design,
  forced at any frequency, with the same calculated values as Tapped capacitors (JSON
  `end_coupling.requested` is `adjustable-tapped`, `input` and `output` are `tapped`). Each
  end's part to the tank (Ce_in1, Ce_out1) is one catalogued part, and its part to ground
  (Ce_in2, Ce_out2) a catalogued fixed part plus a trimmer, or the trimmer alone. Alignment sets
  the trimmer so the port takes the calculated design's loading from the end tank. It adds two
  trimmers.

```bash
uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 -e E24 --coupler-parts adjustable-tee
```

```text
Cs12 calculated 507.10 fF
  Use:            adjustable capacitor T, 1.60 pF arms, trimmer alone to ground
                  (trimmer KP4HV); alignment sets the coupling (see Adjustable
                  Coupling)
```

- **Sizing.** A trimmer fits when its guaranteed range at the tank frequency holds everything
  its setting must reach with every other part of its T or end at either end of its tolerance:
  both arms, the fixed part and the junction stray (0 to the assumed stray) for a T; the part
  to the tank and the fixed part for an end. The knob then reaches its target at every corner,
  so the worst case shown is 0%. As for a [tank trimmer](#tank-trimmers), the range rests on the
  trimmer's series inductance, so **every fit is conditional on it**. The couplers and ends are
  still chosen together with the tanks: the tanks are sized with each aligned T's and end's
  loading over its corners.
- **The end's target is the port's loading.** The trimmer sets the conductance the port takes
  from the end tank, `|Ya/(Ya + Yb + 1/R)|²/R` (Ya the part to the tank, Yb the part to ground,
  R the port), not the end's total conductance. With part losses the total also counts the
  power the end's own parts dissipate: at 435 MHz with Ce_in1 = 4.18 pF, capacitor Q 100 and
  Ce_in2 = 35.107 pF the total is 0.32051 mS but the port takes only 0.21803 mS, so aligning
  the total would leave the external Q 47% high
  ([coupling_tuning.py](../filter_lib/shared/coupling_tuning.py)).
- **Fallback.** When no adjustable T fits a coupler while every tank keeps a fit, a fixed
  capacitor T or the direct part is used; its standard-values row adds a note and the verdict
  an `Assumes:` line naming it. When no adjustable end fits, a fixed tapped pair is used
  instead, with an `Assumes:` line. JSON `end_parts.adjustable_asked_but_not_used` is `true`
  whenever an adjustable end was asked for and not used.
  When there is no catalogued pair either, the end holds its calculated values like any
  [tapped end with no pair](#end-coupling), and the verdict gives only that cause (no
  fallback line).
- **Outputs.** The standard-values rows give the T's arms and its part to ground (above) or the
  end's parts (`Use: 2.70 pF (the adjustable tapped end: Ce_in2 is trimmer BFC280820508 alone)`),
  under a note that explains them, and a table section **Adjustable Coupling**, after Tank
  Trimmers, gives each trimmer's fixed part, guaranteed range, what it must reach and its range
  at the tank frequency, like the Tank Trimmers section. JSON adds `adjustable` to an adjustable
  T's `coupler_parts` (`arm`, `shunt`, `tank_loading_farads`) and to an adjustable end's
  `end_parts` (`to_tank`, `to_ground`, `port_loading_target_s`, `tank_loading_farads`); `shunt`
  and `to_ground` give the fixed part, the need, the trimmer, its series inductance and range,
  and `fit: "conditional_on_series_inductance"`. Other records do not change. In CSV their rows
  give `RecommendedStdKind` `adjustable-tee` or `adjustable-tapped` (reason
  `adjustable_capacitor_tee` or `adjustable_tapped_end`) and fill the trimmer columns
  (`TankFixedParts` to `TrimmerFit`) on the T's row and on the end's part to ground.
- **In the build.** The T is `CK<i>A`, `CK<i>B`, the fixed part `CK<i>G` if any, the fixed
  junction stray `CSTRAY_CK<i>G` and the trimmer `CTRIM_CK<i>` ("Cs12 trimmer"); the end is
  `CIN1`, `CIN2` if it has a fixed part, and `CTRIM_CIN` ("Ce_in trimmer"; `COUT…` at the
  output). Each trimmer carries its series inductance (`LTRIM_CK<i>`, `LTRIM_CIN`, `LTRIM_COUT`
  in the chosen-parts SPICE deck), and the build methods are `adjustable_capacitor_tee` and
  `adjustable_tapped_end_part`. Each case sets every coupling trimmer, then every end trimmer,
  then tunes the tanks, in one pass. A coupling or end trimmer counts as reached when its
  residual `|value − target|/target` is at most 1e-9, or when `|value − target|` is within the
  target's own absolute allowance (1e-18 S, for a transfer susceptance and for a port's
  loading alike); otherwise it stays at the end of its range and the case counts as one with a
  trimmer that could not reach its setting. In JSON, each coupling or
  end entry of a case's `tuning.settings` (and of `trimmer.nominal_setting`) adds `role`
  (`coupling` or `end`), `target_s`, `achieved_s`, `residual` and `leftover_conductance_s` (a
  coupling's residual transfer conductance, an end's conductance dissipated in its own parts);
  tank entries are unchanged. A model-limit line says the simulated alignment is ideal: each
  trimmer set exactly, once, in that order. A builder aligns iteratively against a sweep; see
  [aligning adjustable couplers and ends](tips-and-best-practices.md#aligning-adjustable-couplers-and-ends)
  and the [caveats](caveats-and-known-issues.md#build-simulation).
- **The verdict** offers either choice when its limit is missed and an adjustable fit exists
  (see [Buildability Verdict](#buildability-verdict)).

## Band Presets

`--band <name>` (lowpass, highpass and bandpass) designs for a U.S. amateur band (FCC Part 97)
instead of frequencies you enter:

```bash
uv run filter-calc lp ch pi --band 2m -n 5 -r 0.1
uv run filter-calc hp bw t --band 40m
uv run filter-calc bp ch top --band 80m -n 3 -r 0.1
```

A preset sets the **mask**, the band plus 10% of its width on each side, and the **passband
limit**: the ripple for Chebyshev, 0.5 dB for Butterworth and Bessel. The design keeps the mask
**inside the passband**: no frequency of the mask loses more than the passband limit (with a
0.001 dB allowance) in the calculated design, with exact lossless values between equal source
and load. Chosen parts, losses and tolerances are not part of that check; `--sim-build`
simulates them, and the verdict then judges every tolerance case over the band itself
([Build simulation lines](#build-simulation-lines)).
The edges come from 47 CFR 97.301 and, for 60 m, 97.303(h)
([Band Edges](component-data-sources-band-edges.md#band-edges) gives each rule and source):

| Preset | Band | Mask |
|---|---|---|
| `160m` | 1.8–2.0 MHz | 1.78–2.02 MHz |
| `80m` | 3.5–4.0 MHz (the 80 m and 75 m rows combined) | 3.45–4.05 MHz |
| `60m` | 5330.5–5406.4 kHz | 5322.91–5413.99 kHz |
| `40m` | 7.0–7.3 MHz | 6.97–7.33 MHz |
| `30m` | 10.1–10.15 MHz | 10.095–10.155 MHz |
| `20m` | 14.0–14.35 MHz | 13.965–14.385 MHz |
| `17m` | 18.068–18.168 MHz | 18.058–18.178 MHz |
| `15m` | 21.0–21.45 MHz | 20.955–21.495 MHz |
| `12m` | 24.89–24.99 MHz | 24.88–25.00 MHz |
| `10m` | 28.0–29.7 MHz | 27.83–29.87 MHz |
| `6m` | 50–54 MHz | 49.6–54.4 MHz |
| `2m` | 144–148 MHz | 143.6–148.4 MHz |
| `1.25m` | 222–225 MHz | 221.7–225.3 MHz |
| `70cm` | 420–450 MHz | 417–453 MHz |

`60m` is the FCC's 60 m band. Transmitting is allowed only in its 5351.5–5366.5 kHz segment and
on four channels, which the header's **Allocation** line lists; the filter passes the whole band.

**Low-pass and high-pass.** The preset sets the cutoff. Chebyshev puts its ripple edge on the mask
edge; Butterworth and Bessel put the −3 dB cutoff beyond it, where the mask edge loses exactly
the passband limit (`lp bw pi --band 70cm -n 5`: cutoff 559.056 MHz). The `-n` range and
Chebyshev's odd orders still apply. The header names the band, mask and passband limit and adds
a **Mask Check** line.

**Band-pass.** The crossings of the passband limit are calibrated onto the mask edges, and then
the whole mask is checked, since a Chebyshev ripple trough can dip below the limit inside it.
When the mask is missed, two bounded remedies run in order, and the first trial that meets the
mask is the design:

1. **Edge headroom**: the target span is widened about the mask's center, 5% at a time, up to
   40% (header line `Edge Headroom`).
2. **Internal ripple**, Chebyshev only: the design uses a smaller ripple than requested, 2.5% of
   it at a time, down to 75% (header line `Internal Ripple`; `bp ch top --band 2m -n 3 -r 0.1`
   is designed at 0.095 dB).

The header then gives two separate results in place of the Response Check line:

- **Mask Check**: `Mask met`; `Mask missed (by X dB at F)` when the remedies run out (the
  closest trial is kept); or `Not checked: the calculation limit (40 calibrations per design)
  was reached first`.
- **Shape Check**: `Shape confirmed`, or one line per failed check, from the
  [response check](#bandpass-command) with its usual limits (or `Not checked: passband shape`
  above 25% fractional bandwidth). With 3 resonators at 0.1 dB, `80m` and `160m` (about 24%
  fractional bandwidth) show `Mask met` with `Passband shape not confirmed` and `Passband ripple
  not confirmed`. The outcome depends on the design: the same bands with 9 resonators at 0.1 dB
  report `Mask missed`.

**Mask met, shape not confirmed** means the calculated circuit keeps the whole mask within the
passband limit, but its response differs from the ideal shape by more than the check allows
(the numbers are on the Shape Check lines). The band is passed; the response differs from the
ideal in the ways those lines name. Before building, look at the response plot
(`--plot`) to see whether the difference matters for your use, or try more resonators. Above
40% fractional bandwidth a coupled-resonator design becomes impractical; use a high-pass filter
followed by a low-pass filter instead.

The −3 dB edges, center and bandwidth printed for a preset are the calculated design's
half-power points. A starting estimate that the input checks refuse gets a plain message: `80m`
at 0.000001 dB ripple with 3 resonators estimates a −3 dB bandwidth of 129.66% of the center, so
the message suggests a larger ripple or more resonators. A band-pass design runs at most 40
calibrations, shared by the remedies and the [coupling advice](#coupling-advice) reruns (each
rerun of a preset runs its remedies again); when the advice reaches that limit it says `The
search stopped at the calculation limit`.

**One frequency method.** A preset is refused beside the ladder `FREQUENCY` argument,
`-f/--frequency/--freq`, `-b/--bandwidth`, `--fl` or `--fh` (`Give either a band preset or
frequencies, not both: the preset sets the frequencies itself`), and with `--explain`. `--band`
no longer abbreviates `--bandwidth`: `-f 144MHz --band 5MHz` used to mean `--bandwidth 5MHz` and
is now refused; write `-b` or `--bandwidth`.

JSON adds a `band_preset` object (the preset, its source, the mask check and, for band-pass, the
remedy used); band-pass `requested_parameters.frequency_specification` is `band_preset`. CSV and
SPICE gain no fields. In the wizard and web UI, **Band preset** lists **Custom** first (the
default: enter the frequencies), then each preset as `2m (144 MHz to 148 MHz)`; choosing one
hides the frequency fields.

## Interactive Wizard (Textual TUI)

Running `uv run filter-calc` with no arguments starts the wizard for guided filter design.

### Design Flow

The wizard has four screens; a selected text plot is rendered in Results. The wizard and the
web UI offer the same options with the same labels, defaults, and order. Fields start at the
CLI defaults; a blank frequency field uses the value its label names (for example
`blank = 10MHz`). Invalid values are reported on the field to fix.

#### 1. Welcome

Under *Choose a filter*, pick **Low-Pass**, **High-Pass**, or **Band-Pass** and press Enter.

#### 2. Filter design (one screen per category)

- **Low-pass and high-pass:** *Response and topology*: Response (Butterworth, Chebyshev,
  Bessel), Topology (Pi (shunt first) or T (series first); low-pass defaults to Pi, high-pass
  to T), and passband ripple in dB, shown only for Chebyshev. *Frequency and size*: cutoff
  frequency (the label says −3 dB point or ripple-band edge to match the response), order
  (the number of inductors and capacitors, 2-9), and impedance, equal source and load (`50`).
- **Band-pass:** *Response and coupling*: Response, Coupling (top-coupled, the only option), and
  ripple for Chebyshev. *Passband*: *Specify the band by* **Center and width** (`14.175MHz`,
  `350kHz`) or **Band edges** (lower and upper −3 dB edges, `14MHz` and `14.35MHz`, the same as
  `--fl`/`--fh`), with a fractional bandwidth note shown as you type; number of resonators
  (2-9), impedance, and **End coupling**: Auto (default), Series capacitor, Tapped capacitors, or
  Adjustable tapped capacitors (`--end-coupling auto|series|tapped|adjustable-tapped`; see
  [End coupling](#end-coupling)), which every format uses. *Resonators and losses (optional)*: resonator impedance `sqrt(L/C)` or
  resonator inductance, not both; and **Resonator Qu**, or **Resonator inductor Q** and
  **Resonator capacitor Q** (`--qu`, `--ql`, `--qc`). These are disabled, with the reason,
  when the format chosen on the next screen cannot show them (Values only and CSV).
- **Band preset** (`--band`) opens *Frequency and size* and *Passband*: Custom (default) or a
  [band preset](#band-presets), which hides the frequency fields.

#### 3. Output options

- *Format*: Table (default), Values only (`-q`), JSON, or CSV.
- *Standard capacitor values*: E12, E24 (default), E96, or None (`--no-match`), plus **Allow
  capacitors below 1 pF** (`--allow-sub-pf`; needs E12, E24, or E96). For a band-pass design,
  **Coupler parts** follows the capacitor choices: Auto (default), Direct part, Capacitor T, or
  Adjustable capacitor T (`--coupler-parts auto|direct|tee|adjustable-tee`; see
  [Couplers between resonators](#couplers-between-resonators)).
- *Inductor suggestions (table detail)*: Best, detailed (default), Up to 3 per kind, detailed,
  Best, one line, or None (`--inductor-suggestions best|full|compact|none`); see
  [Inductor Suggestions](#inductor-suggestions).
- **Text plot in the table** (`--plot`, off by default) and **Raw units (F, H)** (`--raw`).

*Response data file*: None, or a JSON or CSV response file (`--plot-data`), saved when you export
the results. It is the ideal response, so it leaves out the resonator Q.

*Build simulation (optional)*: tick **Simulate the built filter** (`--sim-build`) to show its
fields, pre-filled with the CLI defaults (a blank field takes that default): capacitor and
inductor tolerance (±%), inductor Q with **Inductor Q from** beside it (the field, or each
part's stated minimum Q: `--inductor-q stated`, see [Stated inductor Q](#stated-inductor-q)),
capacitor Q, **Frequency at which the Q values apply**
(`--loss-reference-frequency`; blank = the cutoff or center frequency), simulation source and
load resistance, extra random tolerance cases, random seed, frequency points, and **Inductors
in the build** (`--build-inductors`): Auto (default), Toroid windings, Air-core coils, Chip
inductors, or Calculated values.

An option that cannot apply is disabled, with a one-line reason under it, and treated as not
set, like leaving out the CLI flag (the rule is the one the CLI enforces): Values only disables
the standard capacitor values, the text plot, the two table-only inductor suggestion choices,
and the build simulation; Inductor suggestions None disables the three forced kinds of
**Inductors in the build** (Auto and Calculated values stay usable and build the calculated
values).
Select **Show results** to calculate.

#### 4. Results

Shows the same output the CLI prints for these settings. **Design another** starts over, and
**Export** offers *Save as* Text (as shown), JSON (full design), or CSV (components) plus
**Save**, which also writes the selected response-data file, in the folder shown on the
screen. If a file cannot be written, or the starting folder no longer exists, the wizard says
so and keeps running.

Saved JSON and CSV files use each disabled option's visible value where that file can show it,
like the web UI's downloads: with Values only and None, the JSON file is `--format json
--no-match`; with Values only and the build ticked, the JSON file includes the build, simulated
when you save it ("Preparing the JSON file…"; a problem with the build fields is reported then).
CSV is disabled, with the reason shown, when the result includes the build or resonator Q.

**Keys:** ↑↓ and Tab/Shift+Tab move between fields, Enter selects or continues, Space ticks a
box, Escape goes back (quits from Welcome), Q quits from Results, and Ctrl+C exits. Frequency
and impedance fields accept the CLI's [input formats](#input-formats).

## Web UI

The web UI is a third way to use the same calculator. It needs the optional extra:

```bash
uv sync --extra web
uv run filter-calc web [--host <address>] [--port <port>]
```

The server listens on `127.0.0.1:8765` unless told otherwise and prints its address. It has no
authentication and is meant for one computer; binding to any other address prints a warning.
Only the calculator's own page can submit designs: a browser request from another site is
refused with HTTP 403 (scripts such as `curl` are not affected). Requests must be addressed to
`127.0.0.1`, `localhost`, `[::1]`, or the `--host` address; binding to every interface
(`--host 0.0.0.0` or `::`) skips that check, so only do that on a network you trust.

### What the page shows

- The result panel shows exactly the text `filter-calc` prints for the same settings, including
  the inductor suggestions, the text plot when ticked, and the build-simulation block.
  Band-pass design warnings appear once: in the table for Table format, otherwise in a notice
  above the output.
- **Response graph** adds an SVG chart of the `--plot-data` frequency and magnitude data (ideal
  transfer function for LP/HP, simulated circuit for BP), with a dashed −3 dB guide.
- Invalid input shows the CLI's message (web-only fields have their own plain messages), and
  the form keeps what you typed. Without JavaScript, submissions reload the whole page.

### Downloads

Each button returns a file whose contents are byte-identical to the CLI command shown:

| Button | CLI equivalent |
|---|---|
| Design (JSON) | `--format json` (includes the build simulation when **Simulate the built filter** is ticked) |
| Components (CSV) | `--format csv` |
| SPICE – calculated values | `--format spice --spice-realization exact` |
| SPICE – chosen parts | `--format spice` (uses the build section's part Q, **Inductor Q from**, Q frequency, simulation source/load and **Inductors in the build** values whether or not the build is ticked, as `--format spice` takes those flags; needs an E-series) |
| Response data (JSON) / (CSV) | `--plot-data json` / `--plot-data csv` |

Downloads use the inputs of the result shown; after an edit the page says "Inputs changed —
select Design filter to update the result and downloads." until you select **Design filter** or
undo the edit. A disabled option's visible value is used by each download that can show it,
judged by the same rule as the page. With Values only and None, Design (JSON) is `--format json --no-match`; with
Values only or CSV and the build ticked, Design (JSON) and SPICE – chosen parts include it; with
CSV and Qu, Design (JSON) and SPICE – chosen parts use `--qu`. Raw units, the text plot, and the
table-only inductor suggestion choices never reach a download; Inductor suggestions None does.
**Allow capacitors below 1 pF** and **Coupler parts** are used by the Design, Components, and
SPICE – chosen parts downloads; SPICE – calculated values and the response data ignore them.
**End coupling** changes the calculated design, so every download uses it.

Components (CSV) and SPICE – calculated values refuse resonator Q (Qu, or the inductor and
capacitor Q) that the result shown used, as the CLI does. The response data downloads leave the
resonator Q out, so they equal `--plot-data` without them (the wizard's response data file does
the same). `POST /api/design/<category>` with the same form fields returns the `--format json`
document directly, for scripts: the same bytes as the Design JSON download. As for that
download, display-only fields (Format, Raw units, Text plot, the table-only inductor detail)
are ignored, and a `visible.<name>` value is used where it applies to the JSON.

### Form fields and CLI flags

Field names mirror the CLI flags, so a design can move between the two.

| Form field (name) | CLI flag | Notes |
|---|---|---|
| Response (`filter_type`) | positional type or `--type` | Aliases such as `bw`, `ch`, `bs` are accepted |
| Topology (`topology`) | positional or `-T` | Lowpass and highpass |
| Coupling (`coupling`) | positional `top` | Bandpass; top coupling is the only coupling |
| Band preset (`band`: `custom` or a preset name) | `--band` | Custom (default) reads the frequency fields; a preset reads none of them, also for `POST /api/design/<category>` |
| Cutoff / Center frequency (`frequency`) | positional or `-f` | Same unit suffixes as the CLI |
| Bandwidth (−3 dB) (`bandwidth`) | `-b` | Bandpass, when the band is given by center and width |
| Lower / Upper edge (−3 dB) (`f_low`, `f_high`) | `--fl`, `--fh` | Bandpass, when `band_spec` is `edges` |
| Order / Number of resonators (`components`, `resonators`) | `-n` | |
| Impedance (`impedance`) | `-z` | |
| End coupling (`end_coupling`: auto, series, tapped, adjustable-tapped) | `--end-coupling` | Bandpass form only; a lowpass or highpass request that sends it is refused, Auto included. Auto (default) / Series capacitor / Tapped capacitors / Adjustable tapped capacitors; never disabled, since every output shows the calculated design |
| Passband ripple (`ripple`) | `-r` | Shown and used for Chebyshev only |
| Resonator impedance / inductance (`resonator_impedance`, `resonator_inductance`) | `--resonator-impedance`, `--resonator-inductance` | Bandpass |
| Resonator Qu, Resonator inductor Q, Resonator capacitor Q (`qu`, `ql`, `qc`) | `--qu`, `--ql`, `--qc` | Bandpass; disabled with Values only and CSV |
| Format (`output_format`: table, quiet, json, csv) | `--format`; Values only is `-q` | |
| Standard capacitor values (`eseries`) | `-e`; **None** is `--no-match` | |
| Allow capacitors below 1 pF (`allow_sub_pf`) | `--allow-sub-pf` | Needs E12, E24, or E96 |
| Capacitor grade (`capacitor_grade`: standard, tight) | `--capacitor-grade` | Needs E12, E24, or E96 |
| Capacitor tolerance (±%) (`capacitor_tolerance_pct`) | `--capacitor-tolerance` | Blank by default (the grade's tolerance); needs E12, E24, or E96 |
| Stray capacitance per extra part (`stray_capacitance`) | `--stray-capacitance` | Blank by default (0.2 pF); needs E12, E24, or E96 |
| Coupler parts (`coupler_parts`: auto, direct, tee, adjustable-tee) | `--coupler-parts` | Bandpass form only; a lowpass or highpass request that sends it is refused. Auto (default) / Direct part / Capacitor T / Adjustable capacitor T; every choice but Auto needs E12, E24, or E96 |
| Inductor suggestions (table detail) (`inductor_suggestions`: best, full, compact, none) | `--inductor-suggestions` | Best, detailed (default) / Up to 3 per kind, detailed / Best, one line / None; full and compact need Table |
| Text plot in the table (`plot`) | `--plot` | Table only |
| Raw units (F, H) (`raw`) | `--raw` | Table or Values only |
| Response graph (`svg_plot`) | none | Web only |
| Simulate the built filter (`sim_build`) | `--sim-build` | Needs table or JSON output and an E-series |
| Build fields (`build_inductor_tolerance_pct`, `build_inductor_q`, `build_capacitor_q`, `build_reference_frequency`, `build_source_resistance`, `build_load_resistance`, `build_sample_count`, `build_seed`, `build_grid_points`) | `--inductor-tolerance`, `--inductor-q`, `--capacitor-q`, `--loss-reference-frequency`, `--source-resistance`, `--load-resistance`, `--sample-count`, `--seed`, `--analysis-points` | Labeled Inductor tolerance (±%), Inductor/Capacitor Q, Frequency at which the Q values apply, Simulation source/load resistance (Ω), Extra random tolerance cases, Random seed, Frequency points. Pre-filled with the CLI defaults (the inductor tolerance is blank: each chip inductor's own tolerance, and 10% for toroid windings and calculated values); a blank takes the default. The page reads them only when the build box is ticked; the SPICE – chosen parts download reads the part Q, Q frequency and source/load fields (and **Inductors in the build**) whether or not it is, so those stay shown; the inductor tolerance, extra random cases, seed and frequency points show and apply only with the build. A nonzero seed needs extra random cases |
| Inductor Q from (`build_inductor_q_mode`: entered, stated) | `--inductor-q stated` | The "Inductor Q" field (`entered`, default) / Each part's stated minimum Q (`stated`, which needs the Inductor Q field blank and no resonator Q). A build field, like the other inductor Q; a hand-made request that sends `stated` with a number is refused |
| Inductors in the build (`build_inductors`: auto, toroid, air-coil, chip, calculated) | `--build-inductors` | Auto (default) / Toroid windings / Air-core coils / Chip inductors / Calculated values. A build field: read only when the build box is ticked. With Inductor suggestions None, the three forced kinds are disabled; the SPICE – calculated values and response-data downloads leave it out |

An option that cannot apply is disabled, with the reason under it, by the wizard's rule, and is
not submitted (like leaving out the CLI flag). A hand-made request that sets one anyway is
refused with that reason, except two that are ignored: the standard capacitor values with
Values only or Raw units (a radio choice is always submitted), and **Inductors in the build**
set to Auto or Calculated values with Inductor suggestions None (the build then uses the
calculated inductances, as the CLI does); a kind with None is refused, as on the CLI. The
deprecated `--q-safety` has no web field. The **SPICE – calculated values** and **Response
data** downloads leave out every standard-capacitor field, as if disabled.

### Long calculations

A request waits up to 60 seconds. When that runs out, the page reports "Calculation stopped
after 60 s. Try fewer resonators, or with the build simulation, fewer extra random tolerance
cases or frequency points." and the calculation
stops at its next check: a band-pass calibration or response check before its next circuit
evaluation, part resolution before its next part, and the build simulation before its next
case. A low-pass or high-pass synthesis is one closed-form step and is checked before it
starts. At most two calculations run at once; further requests wait their turn.

## Input Formats

Frequencies take `Hz`, `kHz`, `MHz`, or `GHz`, with or without `Hz` (`10MHz`, `10M`, `500k`,
`1G`), scientific notation (`10e6`), or plain hertz (`10000000`). Impedances take a plain
number of ohms (`50`), `ohm` or `Ω` (`50ohm`, `50Ω`), and k or M suffixes (`1kohm`, `1M`).
Suffixes are case-insensitive, so `10m` is 10 MHz and `50mohm` is 50 MΩ, not 50 mΩ. Zero or
negative frequencies and impedances are refused.

## Buildability Verdict

Every table, JSON and CSV result says whether the filter can be built from the parts the
calculator knows about. The table shows it right after the header; the wizard and the web show
the same block at the top of the result. Values-only output, the SPICE decks and the response
data have none.

```bash
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1
```

```text
Verdict: Can be built with catalogued parts; some checks did not run
  Not checked: how much part tolerances move the cutoff. Turn on "Simulate the
    built filter" (--sim-build) to check it.
  Assumes: L1, L2 are toroid windings within ±10% of each winding's inductance;
    RF Q, core loss and self-resonance are not checked for toroids.
```

The headline is the first of these that applies:

| Headline | When |
|---|---|
| Cannot be built with catalogued parts | A part has no catalogued choice: a capacitor below 1 pF (without "Allow capacitors below 1 pF") or below 0.5 pF, a chosen part that is not in the sourced data, a capacitor whose tolerance cannot be given, a band-pass [tapped end](#end-coupling) with no catalogued pair, a band-pass tank that no trimmer fits or whose fit is not demonstrated, an inductor with no qualifying part, or a forced inductor kind with no part |
| Buildability was not checked: part selection is turned off | "Standard capacitor values" is None (`--no-match`), "Raw units (F, H)" (`--raw`) hides the capacitor parts of a table without a build, "Inductor suggestions (table detail)" is None, or "Inductors in the build" is Calculated values |
| Can be built with catalogued parts, but misses a limit | Every part is catalogued, and a check that ran failed: a band-pass response check, a band preset's mask, a band-pass [coupler between resonators](#couplers-between-resonators) whose worst case is above 10%, a band-pass [end](#end-coupling) whose external Q worst case is above 20%, a band-pass [loss](#loss-and-resonator-q) above 1.5 dB, or a tolerance case in the build simulation that [fails a build limit](#build-simulation-lines) |
| Can be built with catalogued parts; some checks did not run | Every part is catalogued, nothing failed, and something was not checked |
| Can be built with catalogued parts; every check the calculator runs passed | Every check ran and passed; only a result with the build simulation can get it, since without one the tolerance spread is not checked |

The lines under it list every cause (`Because:`), every missed limit with its value and limit
or its count of cases (`Missed limit:`), every check that did not run with how to run it or why
it cannot (`Not checked:`), and every assumption (`Assumes:`). Assumptions never set the
headline. A measurement that is missing, or did not converge without showing a miss, is "Not
checked", never a pass.

- **Catalogued** means in the calculator's sourced part data
  ([Component Data Sources](component-data-sources.md)): the Murata capacitors from 0.5 pF to
  10 nF, the packaged trimmers, the toroid cores and the catalog air-core coils and chip
  inductors. It does not mean a part is in stock, still made, or sold in the package you need;
  the sources do not record availability, lifecycle or packaging.
- **The limits are advisory.** They are the calculator's own limits (the response check's, a
  preset's passband limit, the 10% coupler limit, the 20% end limit, the 1.5 dB band-pass loss
  limit, and in the build simulation one passband, every trimmer within its range, a passband
  that moves by at most 10% and a preset's band inside the passband in every simulated case),
  not a yield promise: a built filter can miss them, and a design that misses one can still
  serve.
- **Without a build** the verdict judges the parts, the calculated design's own checks (the
  band-pass response check, a preset's mask), the band-pass loss from the
  [stated-Q rows](#loss-and-resonator-q), and says the tolerance spread was not checked
  (without standard values, that the build needs them). **With "Simulate the built filter"**
  (`--sim-build`) it also judges every tolerance case against the
  [build limits](#build-simulation-lines).
- **Adjustable offers.** When a coupler between resonators misses the 10% limit and an
  [adjustable capacitor T](#adjustable-coupling) fits every coupler (every tank keeping a fit),
  the coupler line ends `An adjustable capacitor T would let alignment set the coupling, with 2
  more trimmers, when "Coupler parts" is Adjustable capacitor T (--coupler-parts
  adjustable-tee).` (n − 1 trimmers). When an end misses the 20% limit, or a tapped end has no
  catalogued pair, and an adjustable tapped end fits both ends, that line ends `An adjustable
  tapped end would let alignment set the input and output loading, with two more trimmers,
  when "End coupling" is Adjustable tapped capacitors (--end-coupling adjustable-tapped).` For a
  design with series ends the offer's tapped values are estimated by the divider rule at that
  design's tank frequency and external Q; choosing the option then calculates the tapped
  design itself. The offers are judged from the parts, never the build, and searched once per
  design (not inside a [coupling advice](#coupling-advice) trial). An adjustable choice that
  falls back to a fixed T, the direct part or a fixed tapped pair adds an `Assumes:` line (an
  adjustable end with no catalogued pair at all gives only the no-pair cause), and
  every trimmer (a tank's, a T's or an end's) is named in the `Assumes:` line for the series
  inductance its fit assumes.
- **A band-pass tank** is judged as its fixed part plus trimmer when one fits; when none
  does, the plain standard-value choice the build uses is judged as well. Each trimmer fit
  assumes the trimmer's series inductance and, where the parts beside the tank have assumed
  tolerances (a toroid winding, a capacitor with no part), those tolerances; both are listed.
- **CSV** cannot carry the build simulation, so its "Not checked" line says to choose Table or
  JSON for "Format" (`--format`) with `--sim-build`. A raw table without a build does not
  show the capacitor parts, so it reports part selection as turned off for them, whatever the
  standard capacitor values were set to, and names everything needed to check them.
- **JSON** has a `buildability` object, the last key: `headline` (`cannot_be_built`,
  `not_checked_selection_off`, `misses_a_limit`, `some_checks_not_run`,
  `every_check_passed`), `headline_text`, and `lines`, each with `kind` (`because`,
  `missed_limit`, `not_checked`, `assumes`), `code`, `parts` (the table names it is about,
  empty for the whole design) and `text`. **CSV** ends every row with `Buildability` (the
  headline), `BuildabilityDesignLines` (the lines about the whole design) and
  `BuildabilityPartLines` (the lines about that row's part), lines joined by ` | `.

```bash
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1
uv run filter-calc lp ch pi --band 40m -n 5 -r 0.1 --no-match
```

### Build simulation lines

```bash
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1 -e E24 --sim-build
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1 -e E24 --sim-build --inductor-q stated
```

With `--sim-build` the verdict judges every tolerance case (the nominal case among them) on the
case's response after retuning its trimmers, or as built when it has none, and classifies each
case exactly once:

- **Failed**, a `Missed limit:` line: a trimmer cannot reach its setting and stays at the end
  of its range; the response is above its half-power level (3 dB below the case's reference
  peak) in separate ranges within the qualified frequencies (a split counts when the case's
  measurement converged, or when its last two refinement passes both found it); the passband
  moves by more than Z (below); or, with a band preset, the response somewhere in the band falls
  more than the passband limit below the case's own reference peak.
- **Not checked**, a `Not checked:` line, when nothing failed: the measurement did not converge;
  a split is shown only with frequencies where a chosen part is not qualified; the landmark Z
  is measured at lies at the end of the simulated frequencies, was not found, or lies where the
  chosen parts are predicted with the parasitic model, not qualified, or (ladders) the
  calculated design's own −3 dB cutoff was not measured; or a preset's band was not measured or
  could not be judged (its reference peak or the band is not qualified, or the search for the
  band's lowest gain did not converge).
- **Met** otherwise.

Every limit here is judged in every simulated case; none is left as a blanket "not assessed"
line, so a build that meets them all can reach the last headline (the 30 MHz low-pass above).
A failed case is never also counted as not checked, a case that could not be judged never
counts as met, and a case that fails two limits is counted on both lines. Each line counts its
cases among the simulated ones, and the lines on how far the passband moves and on the preset's
band name the limiting case in words: `with every part at the low end of its tolerance`, `with
L2 alone at the high end of its tolerance`, or `in random tolerance case 3`. The 2 m preset
above, with its coils at their stated Q, misses both (and the
[loss limit](#loss-and-resonator-q)):

```text
  Missed limit: how far the passband moves in the build simulation: in 1 of the
    31 simulated cases a -3 dB edge or the -3 dB bandwidth moves by more than
    10% of the bandwidth (670.7 kHz); the most, 13.9% (931.7 kHz), with every
    part at the low end of its tolerance.
  Missed limit: the 2m band (144 MHz to 148 MHz) inside the passband in the
    build simulation: in 31 of the 31 simulated cases the response somewhere in
    the band falls more than 0.1 dB below the case's own reference peak; the
    most, 1.23 dB at 144 MHz, with every part at the low end of its tolerance.
```

**Z, how far the passband may move,** is 10% of a reference, judged like for like:

- **Band-pass:** either −3 dB edge moves by more than 10% of the reference −3 dB bandwidth, or
  the bandwidth is off by more than that. The reference is the design's own edges: the
  requested ones, or a preset's calculated half-power points.
- **Low-pass and high-pass, every response type, entered cutoff or preset:** the case's −3 dB
  cutoff moves by more than 10% of the calculated design's own −3 dB cutoff, which the build
  simulates in the same frequency window (JSON `simulated.measurement.cutoff_hz`). The entered
  cutoff is not the reference: for Chebyshev it is the ripple-band edge, but with part
  tolerances most cases dip below the ripple level inside the passband, and coil losses move
  that edge far, so it is no stable landmark. When the calculated design's cutoff was not measured,
  the cases are not checked (`… cannot be compared: the calculated design's own -3 dB cutoff
  was not measured`).

**A preset's band in each built case** is judged over the sourced band itself, not the mask
around it: the mask's margin is the allowance for tolerance, so there is no further allowance.
The case's lowest gain there must be at least its own reference peak less the passband limit.
The reference peak is, for band-pass, the qualified peak nearest the center, and for low-pass
and high-pass the highest eligible peak. A case whose band was not measured is not checked,
never met. The calculated design's mask check (the header's **Mask Check**) is separate,
covers the whole mask and keeps its 0.001 dB allowance.

Build JSON gives each tolerance case a `limits` record: its `status` (`met`, `missed`,
`not_checked`), its `failures` and `not_checked` codes, `z` (status, reasons, the limit and the
shifts; for a ladder `landmark_hz`, the case's −3 dB cutoff) and, with a preset, `mask` (both
band-edge gains, the lowest gain over the band and where it is, the lowest refined interior
minimum as `interior_minimum_gain_db` and `interior_minimum_frequency_hz` (`null` when the
band has none), the reference peak,
and the highest peak when that is another, the passband limit and margin, the trimmer settings
the case was judged with, and convergence).
`tolerance_analysis.build_limits` counts the cases of each failure and each check not run, the
cases that met every limit, and names the limiting case of Z and of the band
([sample](sample-output.md#buildability-verdict)). The limits apply to the cases simulated:
the fixed tolerance cases and any extra random ones, not every possible combination.

## Output Formats

The default **table** has the [buildability verdict](#buildability-verdict), ASCII diagrams,
component tables, standard capacitor values, and inductor suggestions.
[Sample Output](sample-output.md) shows every format.

### JSON

```bash
uv run filter-calc lp bw pi 10MHz --format json
```

Strict JSON (non-finite numbers are refused, never emitted as `NaN` or `Infinity`):
`filter_type`, `cutoff_frequency_hz` (band-pass: center, edges, and bandwidth),
`impedance_ohms`, `order`, `topology`, and `components` with `capacitors` (each with its
`standard_match`) and `inductors` (each with its [`inductor_suggestions`](#inductor-suggestions)).
With `--sim-build`, it keeps the requested target, the ideal-value response (`simulated`), the
chosen parts (`nominal_build`, including any calculated values used in place of a part), the
effective loss model, the tolerance cases (`tolerance_analysis`), the simulation source and
load resistance (`evaluation`), and the limitations separate. LP/HP measurements expose one
cutoff; bandpass exposes two −3 dB edges, center, and bandwidth. The last key,
`buildability`, is the [buildability verdict](#buildability-verdict).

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
caveats. The last three columns are the [buildability verdict](#buildability-verdict).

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

## Standard Capacitor Values (E-Series)

The calculator chooses a standard value for each calculated capacitor from E12, E24 (default),
or E96: 12, 24, or 96 values per decade; `--no-match` shows calculated values only. An
E-series sets how many standard values there are, not the part tolerance. Tolerances come from
one sourced C0G series, Murata GRM1885C1H…A01 (0603, 50 V);
[component-data-sources.md](component-data-sources.md) records each value and its source.

| Value range | Standard grade (default) | Tight grade |
|---|---|---|
| 0.5–0.9 pF | ±0.1 pF | ±0.05 pF |
| 1–5 pF | ±0.25 pF | ±0.1 pF |
| 5.1–9.9 pF | ±0.5 pF | ±0.25 pF |
| 10–910 pF | ±5% | ±2% |
| 1–10 nF | ±5% | ±5% |

Below 1 pF the sourced series is made in 0.1 pF steps, so every E-series chooses from
0.5, 0.6, 0.7, 0.8 and 0.9 pF there (the table labels such a part a "fine-step value").
Nothing smaller is sourced: below 0.5 pF no part is chosen for any capacitor, even with
`--allow-sub-pf`.

### How a value is chosen

Each capacitor gets one choice, shown on the `Use:` line, by its worst case within tolerance.
Each candidate covers an interval, its nominal value ± its tolerance (plus, for a pair, the
assumed stray across its second part), and scores the larger distance from the calculated
value to either end.

- **Single part or two in parallel**: the best single part and the best pair come from an
  exhaustive search over the values the sourced table lists; the pair is used only when it scores
  at least 0.5 percentage points better, and `Nearest single:` then shows the nearest single
  part. Ties go to the single part, then the pair with the smaller ratio, then the lower value;
  a pair's parts are within 10:1.
- **Tolerance not sourced**: a value the sourced table does not list (most E96 values, and parts
  above 10 nF) is chosen by the nominal rule (the nearest single part within 1%, otherwise a
  pair at least 0.5 points closer), and the row adds, for example, `Tolerance not sourced (a
  part is not in the sourced table): chosen by nominal value, ±5% assumed (the larger of its
  grade floor and 5%).`
- **Below 1 pF**: no part is chosen automatically. The row reads `Use: none (below 1 pF; see
  warning)`, the nearest single value is shown for reference only, and the warning says `Below
  1 pF no part is chosen automatically. Choose one manually, or turn on "Allow capacitors below
  1 pF" (--allow-sub-pf).`
- **Below 0.5 pF**: no part is chosen, with or without `--allow-sub-pf`. The row reads `Use:
  none (below 0.5 pF; see warning)` and the warning says the value is `below the smallest
  sourced value (0.5 pF)`.

### Tolerance of a value without a sourced part

A part the sourced table lists has its sourced tolerance (or the larger override). Any other
value, a part the table does not list or a calculated value used without a part (its build
simulation and its band-pass tank sizing), varies by the larger of its **grade floor** and p%
of it, where p is `--capacitor-tolerance` or 5% when none is entered. An explicit 0 means the
floor alone. The floors are the table above, open at both ends: standard ±0.1 pF up to 0.9 pF,
±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF) and ±5% from 10 pF; tight ±0.05, ±0.1 and ±0.25 pF,
±2% (10–910 pF) and ±5% from 1000 pF. Between two ranges (0.95 pF, 5.05 pF) the looser one
applies. So an E96 1.02 pF part is ±0.25 pF, not ±5% (±0.05 pF).

When the floor is at least the value (a calculated 0.04 pF against ±0.1 pF), the tolerance is
**unavailable**: the warning says `Tolerance unavailable: …`, the build simulation keeps the
value fixed in every tolerance case (JSON `circuit_elements[].fixed_reason`), and a band-pass
tank whose need holds it fixed is **not a demonstrated fit** (`Not a demonstrated fit: …` in the
Tank Trimmers section; in JSON `need_basis` `not_demonstrated`, `held_fixed`, `fits` false and
each split's `fit` `not_demonstrated`; CSV `TrimmerFit` `not_demonstrated`). The split is still
listed and simulated. No simulated part ever varies by its whole value or more.

A band-pass tank capacitor below 0.5 pF gets no trimmer either: the Tank Trimmers section reads
`Cp1: no part is chosen: the tank is below the smallest sourced value (0.5 pF).` (JSON
`reason_none`) and the build uses the calculated value.

The section heading states the grade, its tolerances, any override and the stray. Three
options change the choice; they apply to the table, CSV, JSON, `--sim-build` and the
chosen-parts SPICE deck, need an E-series, and are refused with `--no-match`, `--quiet`,
`--raw` (unless `--sim-build` is used), `--explain`, `--plot-data` and
`--spice-realization exact`:

| Option | Wizard and web | Meaning |
|--------|----------------|---------|
| `--capacitor-grade standard\|tight` | **Capacitor grade** | The tolerance grade (default standard; tight is one step tighter below 1000 pF, and from 1000 pF both grades are ±5%) |
| `--capacitor-tolerance PCT` | **Capacitor tolerance (±%)** | An override that can only loosen the grade: each part uses the larger of this percentage and its grade's tolerance. Blank: the grade's tolerance. A value without a sourced part uses the larger of it (instead of the assumed 5%) and its grade floor |
| `--stray-capacitance CAP` | **Stray capacitance per extra part** | The assumed stray across the second part of a pair, 0 to 10 pF (default 0.2 pF, blank in the wizard and web). An assumption: no source gives a pad-to-pad value for the footprint |

`--allow-sub-pf` (**Allow capacitors below 1 pF** in the wizard and web UI) also chooses parts
from 0.5 to 0.9 pF, the sourced fine steps, as singles and as pair members, whatever the
E-series. It applies to the same outputs, needs an E-series, and is refused with the same
options. A band-pass coupler between resonators below 1 pF is built as a capacitor T by default
instead; `--coupler-parts` (**Coupler parts**) follows the same rule
([Couplers between resonators](#couplers-between-resonators)). A band-pass end whose series
capacitor would be below 1 pF is tapped by default instead, which changes the calculated
design rather than the part choice ([End coupling](#end-coupling)).

JSON gives each choice's `status` (`recommended`, `tolerance_not_sourced`,
`expert_override_required` below 1 pF, or `below_smallest_sourced_value` below 0.5 pF),
`tolerance_basis` (`sourced` or `assumed`), each part's `tolerance_farads`, and for a
capacitor without a part `fallback_tolerance_farads` and `tolerance_unavailable`. The rule is
in `standard_match.policy` (`rule`, `capacitor_series`, `capacitor_grade`, `grade_tolerances`,
`tolerance_override_pct`, `assumed_tolerance_pct_when_not_sourced` (p), `grade_floors`,
`smallest_sourced_capacitance_f`, `stray_capacitance_f`, `stray_capacitance_basis`,
`min_parallel_improvement_pct_points`, `minimum_capacitance_f`, `allow_sub_pf`). CSV gives
the status and a one-line `RecommendationPolicy` (with `not-sourced-floor=`). Standard values
are chosen for capacitors only; inductors keep their calculated values, with
[inductor suggestions](#inductor-suggestions) where a part qualifies.

### Example Output

From `uv run filter-calc lp bw pi 5GHz -n 3`, where the target is below 1 pF:

```text
C1 calculated 636.62 fF
  Use:            none (below 1 pF; see warning)
  Nearest single: 600.00 fF (-5.8%), for reference only
  Warning: Below 1 pF no part is chosen automatically. Choose one manually, or
           turn on "Allow capacitors below 1 pF" (--allow-sub-pf).
```

With `--allow-sub-pf` added, the same capacitor gets the 0.6 pF fine step (±0.1 pF):

```text
C1 calculated 636.62 fF
  Use:            600.00 fF (-5.8%)
  600.00 fF is a fine-step value (sourced in 0.1 pF steps below 1 pF, whatever
    the E-series).
```

From `uv run filter-calc lp bw pi 146MHz -n 5`, a 2 m low-pass: the worst case of 13 pF
(±0.65 pF) is 1.12 pF from the target, and of 4.3 pF ∥ 9.1 pF (±0.25 and ±0.5 pF, plus the
0.2 pF stray) 0.88 pF, so the pair is chosen:

```text
C1 calculated 13.47 pF
  Use:            4.30 pF || 9.10 pF (-0.6%)
  Nearest single: 13.00 pF (-3.5%)
```

## ASCII Frequency Response Plots

Add `--plot` to draw the frequency response in the terminal. The table then ends with two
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

## Inductor Suggestions

For every inductor the calculator looks for a buildable part of each kind, always in the same
order: toroid winding, air-core coil, chip inductor. Each kind keeps its own selection rules,
and a kind with no part for an inductor states the limit that failed. Toroid windings on HF
cores, catalog air-core coils and chip inductors are offered:

| Kind | Offered | Reason shown when there is no part |
|---|---|---|
| Toroid winding | T25-6, T50-2, and T68-2, within each core's rated frequency range ([below](#toroid-winding-suggestions)) | "No suitable toroid core in the built-in list: …" naming the limit that failed (whole-turn inductance within the A_L tolerance, or winding fit), or outside every core's range "No built-in toroid core is rated for 146 MHz: mix 2 cores are rated from 2 MHz to 30 MHz and mix 6 cores from 10 MHz to 50 MHz.", followed above 50 MHz by "VHF toroids are not offered: the core maker publishes no self-resonance or winding-capacitance data, so the inductance near the band cannot be checked." |
| Air-core coil | 115 catalog parts: Coilcraft Micro Spring (0906, 1606), Mini Spring (AxxT, BxxT), Low Profile Mini Spring (1508, 2508), Midi Spring (1812SMS) and Maxi Spring (132-xxSM), 1.65 nH to 538 nH, each with a guaranteed tolerance, minimum SRF and minimum Q, screened like chip inductors ([below](#chip-inductor-and-air-core-coil-suggestions)). Hand-wound coils are not offered | "No catalog air-core coil qualifies: …" naming the limit that failed, as for chip inductors. Only without any catalog coil would it read "Hand-wound air-core coils are not offered: no published self-capacitance model is validated for coils of a few spaced turns, so their self-resonance cannot be checked." |
| Chip inductor | 753 parts from Coilcraft 0603CS and 1008CS and Murata LQW18AN_00, LQW18AN_80 and LQW15AN_80, 1.3 nH to 8.2 µH, each with a guaranteed tolerance, minimum SRF and minimum Q ([below](#chip-inductor-and-air-core-coil-suggestions)) | "No chip inductor qualifies: …" naming the limit that failed (the ±10% allowance once tolerance and SRF drift are counted, the ±5% SRF drift, or either) and the frequencies checked |

[component-data-sources.md](component-data-sources.md) records the evidence behind each
decision (its "Chip inductors", "VHF iron-powder toroids", "Air-core coils", and "Decisions"
sections); the packaged catalog is its "Recommended catalog" table and the catalog rows of
[Inductor Family Data](component-data-sources-inductor-families.md#catalog-rows).

Where a catalog air coil and a chip inductor both qualify, the air coil comes first in the
kind order, so it is the part the build and the band-pass tank sizing use. For example the 2 m
band-pass `bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5` builds its 54.51 nH tanks from the Midi
Spring 1812SMS-56NGLC; `--inductor-suggestions full` lists the chip 0603CS-56NXGRW after it.

### How much is shown

`--inductor-suggestions` (wizard and web **Inductor suggestions (table detail)**) sets how
much of the suggestions the table shows:

| Value | Wizard and web | Table shows |
|---|---|---|
| `best` (default) | Best, detailed | The part the build uses, else the first suggestion in kind order |
| `full` | Up to 3 per kind, detailed | Up to three of every kind, and why each kind without a part has none |
| `compact` | Best, one line | The best suggestion on one line |
| `none` | None | Nothing; suggestions are left out of every output, and the build simulation and the chosen-parts SPICE deck use the calculated inductances |

`full` and `compact` change only the table, so they are refused with `--quiet`, JSON, CSV,
SPICE, and `--plot-data` (`--inductor-suggestions full cannot be used with --format json`).
`best`, `full`, and `compact` resolve the same parts, so the build and every other document
are the same for each: JSON always lists up to three per kind and CSV the best. The list is never filled with parts that do not
qualify.

Each detailed suggestion ends with its error budget, for example `Error budget: -0.25%
nominal, ±4.99% tolerance, SRF drift not checked`, every term in percent of the target: the
part's nominal distance from the target, its ± manufacturing tolerance (for a toroid, the
core's ±5% A_L tolerance of the achieved inductance, restated against the target), and the
change of inductance from self-resonance, not checked for toroid windings. The terms add up
to the part's true worst case. A chip inductor or catalog air coil, whose SRF is checked, adds a
line with the worst case they total and the ±10% allowance it meets. An inductor with no
suggestion lists one reason per kind, as from `uv run filter-calc hp ch t 450MHz -n 9 -r 3 -z
200`, whose 91.15 nH from 450 to 900 MHz no catalog part reaches:

```text
  L1 target: 91.15 nH at 450 MHz
  ────────────────────────────────────────────────
  No inductor suggestion qualifies:
  - No built-in toroid core is rated for 450 MHz: mix 2 cores are rated from 2 MHz to 30
    MHz and mix 6 cores from 10 MHz to 50 MHz. VHF toroids are not offered: the core
    maker publishes no self-resonance or winding-capacitance data, so the inductance
    near the band cannot be checked.
  - No catalog air-core coil qualifies: each part in the built-in air-core coil catalog
    (1.65 nH to 538.00 nH) either drifts more than ±5% from its catalog value from 450
    MHz to 900 MHz because of its self-resonance or misses this inductance by more than
    ±10% once its tolerance and SRF drift are counted.
  - No chip inductor qualifies: each part in the built-in chip catalog (1.30 nH to 8.20
    µH) either drifts more than ±5% from its catalog value from 450 MHz to 900 MHz
    because of its self-resonance or misses this inductance by more than ±10% once its
    tolerance and SRF drift are counted.
```

The component table's footnote reads `Inductors: no standard values; see Inductor
Suggestions.` when the section shows a suggestion, else `…; use the calculated value.`
Bandpass resonators share one inductance and one block (`L1–L3 (all equal) target: …`). The
design frequency is the cutoff (lowpass, highpass) or the center frequency `f0` (bandpass).

In JSON each inductor carries `inductor_suggestions` (absent with `none`): `best` (`kind` and
`rank`, or `null`) and `kinds`, one entry per kind in order with its `suggestions` and
`reason_none`. Each suggestion gives `kind`, `rank`, `part_name`, `status`, `target_henries`,
`achieved_henries`, `tolerance_pct`, `srf_basis` (`not_checked` for toroids,
`guaranteed_minimum` for chip inductors and catalog air coils), `srf_accuracy`, `error_budget`
(with `worst_case_pct` when the SRF is checked), `allowance_range_hz` (the frequencies where a
catalog part stays within its allowances; `null` for toroids), `source`, the kind's own `build`
details, and `warnings`. A catalog part's `build` gives `tolerance_pct` (percent of the
catalog value) beside the maker's code: `tolerance_code`, `tolerance_value` and
`tolerance_unit` (`%` or `nH`). In CSV a chip inductor fills the `Chip…` columns and a catalog
air coil the matching `AirCoil…` columns, after them.

### Inductors in the build

`--build-inductors` (wizard and web **Inductors in the build**, a build field) sets what
`--sim-build` and the chosen-parts SPICE deck use for each inductor:

| Value | Wizard and web | Build uses |
|---|---|---|
| `auto` (default) | Auto | Each inductor's first suggestion in the order toroid, air coil, chip |
| `toroid`, `air-coil`, `chip` | Toroid windings, Air-core coils, Chip inductors | That kind's best suggestion |
| `calculated` | Calculated values | The calculated inductances; the suggestions stay visible |

It needs `--sim-build` or `--format spice` (`--build-inductors requires --sim-build or --format
spice`) and is refused with an exact SPICE deck, which uses no parts. An inductor with no
suggestion of the chosen kind is simulated at its calculated value and the build warnings say
why; with `uv run filter-calc lp bw pi 10MHz --sim-build --build-inductors chip`, whose 1.59 µH is
above the chip catalog: `L1: No chip inductor qualifies: every part in the built-in chip catalog
(10.00 nH to 100.00 nH) misses this inductance by more than ±10% once its tolerance and SRF
drift are counted (checked from DC to 10 MHz). The simulation uses the calculated value.` A kind
cannot be forced without
suggestions: `--inductor-suggestions none --build-inductors toroid` is refused with `There are
no inductor suggestions to build with when Inductor suggestions is None; the build uses the
calculated inductances`. `auto` and `calculated` are accepted with `none`.

### Toroid winding suggestions

A toroid core is suggested only when its records have primary-sourced core, frequency, and
winding-capacity data, which limits automatic suggestions to T25-6, T50-2, and T68-2. The core
must be rated for the design frequency, reach the inductance within its A_L tolerance using
whole turns, and fit the winding. From `uv run filter-calc lp bw pi 10MHz`:

```text
Inductor Suggestions
──────────────────────────────────────────────────
Toroid windings (iron-powder T-series):
Checked: rated frequency range, whole-turn inductance within A_L tolerance, wire fit.
Not checked: RF Q, core loss, SRF, saturation, heating, power handling. Measure before use.
% vs target: error from rounding to whole turns.
L range: the same turns across the core's ±5% A_L tolerance.

  L1 target: 1.59 µH at 10 MHz
  ────────────────────────────────────────────────
  1. Toroid winding T50-2  (mix 2, red/clear, 95 ppm/°C)
     18 turns of AWG 20   L: 1.59 µH (-0.25% vs target)
     L range (A_L ±5%): 1.51 µH – 1.67 µH
     Wire: 311 mm of AWG 20 (0.800 mm dia.)   DCR: 12.1 mΩ   Fit: single layer (datasheet)
     Q limit from wire DCR alone (ωL/DCR): 8,210 at 10 MHz. Real Q is lower.
     Size: 12.70 × 7.70 × 4.83 mm (OD × ID × H)   Source: Micrometals, Inc. datasheet
     Error budget: -0.25% nominal, ±4.99% tolerance, SRF drift not checked
```

`compact` prints one line for the best part, and one legend line replaces the detailed view's
`% vs target` and `L range` lines (from `uv run filter-calc lp bw pi 10MHz --inductor-suggestions compact`):

```text
% in parentheses: error vs target from rounding to whole turns.

  L1 target: 1.59 µH at 10 MHz
  1. Toroid T50-2    18 turns AWG 20   1.59 µH (-0.25%)   DCR 12.1 mΩ   Q limit (wire DCR): 8,210
```

When the build simulation uses a winding, its `Parts used:` line names the inductance, turns,
wire gauge, core, and wire length (bandpass lines use the table names Cp1, L1, Cs12, Ce_in,
Ce_out). For `uv run filter-calc bp bw top -f 10MHz -b 500kHz -n 3 --sim-build`:

```text
  L1:     820.80 nH, 12 turns of AWG 14 on T68-2 (277 mm wire)
```

The JSON substitution record gives `method: "suggested_inductor"` with `inductor_kind`,
`part_name`, `turns`, `wire_awg`, and `wire_length_mm`; they are `null` for capacitors and for
inductors where the calculated value is used (`calculated value used (no inductor suggestion
used)` or `(inductor suggestions not used)` in the table).

A winding is a suggestion, not an RF suitability claim: RF Q, core loss, SRF, saturation,
heating, and power handling are not checked, and `ωL/DCR` uses only the wire's DC resistance,
so it is an upper limit, not RF Q. A core outside its published frequency range is excluded.
Published winding tables decide the fit where they exist; a geometric estimate is labeled
`Fit: estimated from core size` and never adds an unverified legacy core. Measure the built
filter and consult the manufacturer data before applying power; see the
[caveats](caveats-and-known-issues.md#toroid-winding-suggestions).


### Chip inductor and air-core coil suggestions

A chip inductor or air-core coil is suggested only from the sourced catalog: Coilcraft 0603CS
and 1008CS and Murata LQW18AN_00, LQW18AN_80 and LQW15AN_80 wirewound chips from 1.3 nH to
8.2 µH, and Coilcraft Micro, Mini, Low Profile Mini, Midi and Maxi Spring air-core coils from
1.65 nH to 538 nH, each with its guaranteed inductance tolerance, minimum self-resonant
frequency (SRF) and minimum Q, as listed in
[component-data-sources.md](component-data-sources.md#recommended-catalog) and
[its appendix](component-data-sources-inductor-families.md#catalog-rows). A tolerance is a
percentage (±1% to ±10%) or, for Murata's smallest chips, an absolute deviation (±0.1 nH,
±0.2 nH or ±0.5 nH): the output shows the maker's code (`5.00 nH ±0.1 nH at 100 MHz`) and the
screen compares that exact deviation, while the error budget, the JSON `tolerance_pct` and the
CSV columns give it in percent of the catalog value (±0.1 nH on 5 nH is 2%). Air coils share
the chip screen, ranking, model and caveats, under their own heading.
Each part is modelled as `L0` in parallel with a self-capacitance `C_self`, where
`L0 = L_m (1 − (f_m/SRF)²)` from its catalog value `L_m` at its test frequency `f_m`, and
`C_self = 1/((2π·SRF)²·L0)` from the minimum SRF (an upper bound at the catalog inductance,
because a real part's SRF is at or above the minimum; a part at the low end of its tolerance may
have a slightly larger one). Its inductance then drifts with frequency, `L(f) = L0/(1 − (f/SRF)²)`,
below its catalog value under `f_m` and above it over `f_m`.

**Check window.** A part is checked over the design's check window: a low-pass from DC to the
cutoff, a band-pass from DC to the upper −3 dB edge, and a high-pass from the cutoff to twice
the cutoff. It qualifies when, everywhere in the window:

- its drift at the minimum SRF stays within ±5% of the catalog value, and
- at both ends of its guaranteed tolerance, both window ends, and both SRF limits (the
  minimum, and no drift), its inductance stays within ±10% of the target. Tolerance and drift
  combine in henries, so a 5% part at 5% drift is 10.25% and fails. A part exactly at a limit
  is within it.

The checks always use the maker's guaranteed tolerance, even when a tighter inductor tolerance
is entered for the build. Qualifying parts rank by the smallest worst case, then by part
number; the minimum Q is shown and never used for ranking. The figures depend on this
parallel-LC model and on the maker's fixture measurements: on a board the SRF changes.

From `uv run filter-calc lp ch pi 146MHz -n 5 -r 0.1`:

```text
Chip inductors (wirewound; the maker's guaranteed tolerance and minimum SRF):
Checked from DC to 146 MHz: SRF drift within ±5% of the catalog value, and tolerance
plus drift within ±10% of the target.
Not checked: Q in part selection (the maker's minimum Q is shown; it does not affect
which part is chosen), current rating, heating, power handling, and the SRF once mounted
on a board. Measure before use.
L at 146 MHz: the part's inductance there at its minimum SRF. Self-capacitance: the
upper bound from that SRF at the catalog inductance.
Inductance, self-capacitance and allowance range come from the parallel-LC part model
with the maker's minimum SRF and catalog values measured in its fixture; board mounting
changes the SRF.

  L1 target: 74.74 nH at 146 MHz
  ────────────────────────────────────────────────
  1. Chip inductor LQW15AN75NG80D  Murata LQW15AN_80, 0402 (1005) package
     75.00 nH ±2% at 100 MHz   SRF min 2.4 GHz   Q min 25 at 200 MHz
     L at 146 MHz: 75.15 nH   Self-capacitance: 58.74 fF
     Within its allowances from DC to 532.7 MHz
     Source: Murata LQW15AN_80 reference specification, Spec No. JELF243A_0100K-01, p. 8
     Error budget: +0.35% nominal, ±2.01% tolerance, SRF drift -0.17% to +0.20%
     Worst case: -1.83% to +2.56% of the target (allowance ±10%)
```

The lines give the part number, maker, family and package; the catalog value with its
guaranteed tolerance and test frequency, the minimum SRF and the minimum Q; the inductance at
the top of the check window and the self-capacitance, both at the minimum SRF; the frequencies
at which the part stays within both allowances; the source (title, revision and page); and the
error budget. The budget's drift runs from the most negative to the most positive drift in the
window, including no drift, each taken at the tolerance end it adds to, so the worst case is
the budget's total; the printed range is rounded inward, so the part is within its allowances
everywhere in it. `compact` prints `1. Chip LQW15AN75NG80D (Murata)   75.15 nH at 146 MHz   ±2%
SRF min 2.4 GHz`.

**In the build.** The build simulation and the chosen-parts SPICE deck model each chip inductor
and catalog air coil as `L0` with a fixed capacitor `CSELF_<inductor>` across it (`L1 self-capacitance` in readable
text), which together give the catalog value at the test frequency; the `Parts used:` line
reads `L1: 75.00 nH, chip inductor LQW15AN75NG80D, plus 58.74 fF self-capacitance`. Without an
entered inductor tolerance the tolerance cases of each chip inductor and air coil use its own
guaranteed tolerance (`Tolerance cases: …, each chip inductor and air-core coil at its own
tolerance (±2%).`); toroid
windings and calculated values keep ±10%. The self-capacitance stays fixed while a case moves
the inductance, so a case can fall slightly outside the part's guaranteed range: the cases are
stress cases of the model, not qualified values. Capacitor ESL, package and trace parasitics,
and each part's Q and loss (unless a Q is given) are not modelled. An entered inductor Q is
applied to the chip's inductance alone, so with its self-capacitance across it the Q at its
terminals is a little lower, more so near its SRF (the model limits say so), and the qualified
range says it is the lossless part model's.

**Qualified range.** The build states the frequencies where every chip inductor and air coil
it uses stays within its allowances: `Qualified range: DC to 532.7 MHz, where every chip
inductor and air-core coil stays within its allowances; results outside it are predicted with
the parasitic model, not qualified.` Every frequency a chosen-parts result reports is checked against it: a cutoff or
edge (and a band-pass center and bandwidth taken from it), the peak the −3 dB points are
measured from, the frequency of the peak gain, and any separate range above −3 dB. Any of them
outside the range is labelled (`-3 dB cutoff predicted with the parasitic model, not
qualified`), a spread row with such a case says so, and JSON lists them in
`outside_qualified_range` (each spread summary has the same flag); edges measured from a peak
outside the range are outside too, and a range above −3 dB left open at the end of the sweep is
reported when that end is outside; ideal values, the band-pass attenuation at 2×f₀ and 3×f₀ (ideal
lossless parts), and the response data are never labelled. A high-pass build's passband has no
upper edge, so it ends at the top of the qualified range (never below twice the cutoff), and
its peak and half-power threshold are taken only inside that range: `Passband = from the
requested cutoff up to 900 MHz, including both; a high-pass build takes its peak and half-power
threshold only where its chip inductors and air-core coils are qualified.` (`uv run filter-calc
hp bw pi 125MHz -n 3 -z 19.8 --sim-build --build-inductors chip`; with `auto` the 2508-27NGLC
air coil is built instead, qualified to 313.9 MHz). A cutoff crossing below the range is still reported, labelled. A build
whose inductors are toroid windings or calculated values has no qualified range, and its figures
use the whole sweep as before.
## Migrating from 2.x

Version 3.0.0 renames the toroid-only options to generic inductor-suggestion names, without
compatibility aliases, and removes `--sim-matched`. The renames change no number: HF designs keep
their inductor values and toroid picks, and only labels changed. (Capacitor choices change for a
separate reason, the [worst-case rule](#how-a-value-is-chosen).) Each old name maps to a new one:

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
