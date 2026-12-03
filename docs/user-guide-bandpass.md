# User Guide: Bandpass Command

Part of the [User Guide](user-guide.md), which lists every page.

The table sections this page describes (the insertion-loss block, External Q, each coupler's
and end's `Use:` lines, **Tank Trimmers** and **Adjustable Coupling**) are in the full report
(`--detail full`). The default summary keeps one row per part with the part to use, the loss at
f₀ for two resonator Qu values, the rejection at the harmonics and the coupling advice; see
[Summary and Full Report](user-guide.md#summary-and-full-report).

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
[Band Presets](user-guide-presets-and-verdict.md#band-presets)), only one of them. With edges, the design center is
the geometric mean `f₀ = √(f_low × f_high)`; JSON `requested_parameters` and the build `target`
keep the parsed edges exactly, and the reported edges agree with them to floating-point precision.

### Options

The standard-value options (`-e`, `--no-match`, `--allow-sub-pf`, `--capacitor-grade`,
`--capacitor-tolerance`, `--stray-capacitance`), the output options (`--raw`, `-q`, `--format`,
`--plot`, `--plot-data`, `--explain`), `--inductor-suggestions`, and the
[build simulation and SPICE controls](user-guide.md#build-simulation-and-spice-controls) are the same as for
lowpass. Band-pass adds:

| Option | Default | Description |
|--------|---------|-------------|
| `--type` | - | Response type, as a flag instead of the positional argument |
| `-c, --coupling` | - | Coupling `top` (alias `t`), as a flag instead of the positional argument |
| `-f, --frequency, --freq` | - | Center frequency |
| `-b, --bandwidth` | - | Bandwidth between the −3 dB edges, for every response type including Chebyshev |
| `--fl`, `--fh` | - | Lower and upper −3 dB edges, together, instead of `-f` and `-b` |
| `--band` | - | U.S. amateur band preset instead of the other frequency options; see [Band Presets](user-guide-presets-and-verdict.md#band-presets) |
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
  has tested (25%).` (`outside_tested_range`). A response above −3 dB in separate ranges is
  still reported, on its own line.

Wide designs often miss the shape check even inside the tested range, and some cannot be built;
check each result. The `Attenuation at 2×f₀ … at 3×f₀` line (`harmonic_response` in
JSON) reports the lossless circuit there, without an acceptance limit.

### Loss and resonator Q

```bash
uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 -e E24 --detail full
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

**The loss limit (1.5 dB).** The [buildability verdict](user-guide-presets-and-verdict.md#buildability-verdict) holds a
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
[`--inductor-q stated`](user-guide.md#stated-inductor-q); [sample](sample-output-presets-loss-and-verdict.md#band-pass-loss)). A coil
whose maker states no Q leaves the loss unchecked until you give a Q:

```bash
uv run filter-calc bp ch top --band 40m -n 3 -r 0.1 --detail full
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
uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 --detail full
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
  10 nF) also falls back, saying no T is possible. When no choice fits every tank, a tank that
  no choice can fit is set aside and the other tanks still decide (a coupler may still fall back
  to keep them fitted); only when no choice fits even those does every coupler keep what was
  asked, and the row says so.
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
  whose worst case is above 10% adds a line to the [verdict](user-guide-presets-and-verdict.md#buildability-verdict):
  `Missed limit: couplers Cs12, Cs23 may each be off by up to 14.5% (limit 10%), with every
  part at either end of its tolerance; the bandwidth follows the coupling.`, followed by the
  [offer](user-guide-presets-and-verdict.md#buildability-verdict) of an adjustable T when one fits. The limit is advisory. A direct part near 1 pF misses it too (1.00 pF at ±0.25 pF is ±25%), so some HF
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
- **Where it applies.** Like the other capacitor choices, every choice but `auto` needs an
  E-series: the CLI refuses `direct`, `tee` or `adjustable-tee` with `--no-match`, `-q`,
  `--raw` without `--sim-build`, `--plot-data`, `--explain` and `--spice-realization exact`.
  `auto` is what leaving the flag out means, so it is never refused, on the CLI as in the
  wizard and web UI.

### End coupling

**End coupling** (wizard and web: under *Passband* after the impedance, band-pass only; CLI
`--end-coupling`) sets how the source and load connect to the end resonators. It changes the
calculated design, so unlike the capacitor choices it needs no E-series and every output uses
it: the table, values only, raw units, JSON, CSV, both SPICE decks and the response data. Only
`--explain` refuses it (a choice other than `auto`, which is what leaving it out means).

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
uv run filter-calc bp ch top --fl 430MHz --fh 440MHz -n 3 -r 0.1 --detail full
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
  there is below 1 pF (a fixed threshold of the design, whatever **Allow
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
  above 20% adds a line to the [verdict](user-guide-presets-and-verdict.md#buildability-verdict):
  `Missed limit: the external Q set by Ce_in1, Ce_in2 may be off by up to 27.0% (limit 20%),
  with every part at either end of its tolerance; the passband's shape and its match to the
  source and load follow it.`, followed by the [offer](user-guide-presets-and-verdict.md#buildability-verdict) of an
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
uv run filter-calc bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --coupler-parts direct --detail full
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
  or the best pair by the [worst-case rule](user-guide-parts.md#how-a-value-is-chosen) for the middle of the range.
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
need more than any packaged trimmer spans (each end tank of the 3.6 MHz, 100 kHz
three-resonator Butterworth design, `bp bw top -f 3.6MHz -b 100kHz -n 3`, needs a span of about
190 pF beside the fixed part's own tolerance), so it keeps its standard-value part.

**In the build.** A tank with a trimmer is built as its fixed part, a fixed `CSTRAY_CT<i>`
across it, and the trimmer `CTRIM_CT<i>` with its series inductance (written to the chosen-parts
SPICE deck as `LTRIM_CT<i>` in series). The build at nominal values sets each trimmer so that its node's
susceptance, with every built branch, its Q and the ports, equals the calculated design's at the
tank frequency; the deck holds those settings. Every tolerance case is simulated twice: with each
trimmer at its nominal setting (the untuned response) and after retuning each trimmer for that
case within its range (the tuned response). The full report prints both spreads, the summary the
retuned one; JSON gives each case's `tuning` (the settings, `in_range` for each, and the tuned
measurement) beside its untuned `measurement`, and `trimmer_out_of_range_cases`. A trimmer that cannot reach its setting stays at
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
uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 -e E24 --coupler-parts adjustable-tee --detail full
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
  (see [Buildability Verdict](user-guide-presets-and-verdict.md#buildability-verdict)).
