# User Guide: Standard Capacitor Values and Inductor Suggestions

Part of the [User Guide](user-guide.md), which lists every page.

The table lines this page quotes (each capacitor's `Use:` and `Nearest single:` lines, the
selection rule and the **Inductor Suggestions** section) are in the full report
(`--detail full`). The default summary gives each part's choice as one row of its parts list,
and adds the Inductor Suggestions section with `--inductor-suggestions full` or `compact`; see
[Summary and Full Report](user-guide.md#summary-and-full-report).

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
`--spice-realization exact`. `--capacitor-grade standard` is the default, what leaving the
option out means, so it is never refused, on the CLI as in the wizard and web UI:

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
([Couplers between resonators](user-guide-bandpass.md#couplers-between-resonators)). A band-pass end whose series
capacitor would be below 1 pF is tapped by default instead, which changes the calculated
design rather than the part choice ([End coupling](user-guide-bandpass.md#end-coupling)).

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

From `uv run filter-calc lp bw pi 5GHz -n 3 --detail full`, where the target is below 1 pF:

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

From `uv run filter-calc lp bw pi 146MHz -n 5 --detail full`, a 2 m low-pass: the worst case
of 13 pF (±0.65 pF) is 1.12 pF from the target, and of 4.3 pF ∥ 9.1 pF (±0.25 and ±0.5 pF,
plus the 0.2 pF stray) 0.88 pF, so the pair is chosen:

```text
C1 calculated 13.47 pF
  Use:            4.30 pF || 9.10 pF (-0.6%)
  Nearest single: 13.00 pF (-3.5%)
```

## Inductor Suggestions

For every inductor the calculator looks for a buildable part of each kind, always in the same
order: toroid winding, air-core coil, chip inductor. Each kind keeps its own selection rules,
and a kind with no part for an inductor states the limit that failed. Toroid windings on HF
cores, catalog air-core coils and chip inductors are offered:

| Kind | Offered | Reason shown when there is no part |
|---|---|---|
| Toroid winding | T25-6, T50-2, and T68-2, within each core's rated frequency range ([below](#toroid-winding-suggestions)) | "No suitable toroid core in the built-in list: …" naming the limit that failed (whole-turn inductance within the A_L tolerance, or winding fit), or outside every core's range "No built-in toroid core is rated for 146 MHz: mix 2 cores are rated from 2 MHz to 30 MHz and mix 6 cores from 10 MHz to 50 MHz.", followed above 50 MHz by "VHF toroids are not offered: the core maker publishes no self-resonance or winding-capacitance data, so the inductance near the band cannot be checked." |
| Air-core coil | 115 catalog parts: Coilcraft Micro Spring (0906, 1606), Mini Spring (AxxT, BxxT), Low Profile Mini Spring (1508, 2508), Midi Spring (1812SMS) and Maxi Spring (132-xxSM), 1.65 nH to 538 nH, each with a guaranteed tolerance, minimum SRF and minimum Q, checked like chip inductors ([below](#chip-inductor-and-air-core-coil-suggestions)). Hand-wound coils are not offered | "No catalog air-core coil qualifies: …" naming the limit that failed, as for chip inductors. Only without any catalog coil would it read "Hand-wound air-core coils are not offered: no published self-capacitance model is validated for coils of a few spaced turns, so their self-resonance cannot be checked." |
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
much of the suggestions the table shows. The Inductor Suggestions section below is the full
report's; the summary names each inductor's part in one row of its parts list (or the
calculated value, when the build simulation uses it) and adds the section only for `full` and
`compact`:

| Value | Wizard and web | Inductor Suggestions section shows | In the summary |
|---|---|---|---|
| `best` (default) | Best, detailed | The part the build uses, else the first suggestion in kind order | The parts-list row only |
| `full` | Up to 3 per kind, detailed | Up to three of every kind, and why each kind without a part has none | The row and the section |
| `compact` | Best, one line | The best suggestion on one line | The row and the section |
| `none` | None | Nothing; suggestions are left out of every output, and the build simulation and the chosen-parts SPICE deck use the calculated inductances | The calculated value only |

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
200 --detail full`, whose 91.15 nH from 450 to 900 MHz no catalog part reaches:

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

A kind (`toroid`, `air-coil`, `chip`) needs `--sim-build` or `--format spice`
(`--build-inductors requires --sim-build or --format spice`) and is refused with an exact SPICE
deck, which uses no parts. `auto`, and `calculated` where nothing builds the parts, are what
leaving the option out gives, so they are never refused, as in the wizard and web UI. An inductor with no
suggestion of the chosen kind is simulated at its calculated value and the build warnings say
why; with `uv run filter-calc lp bw pi 10MHz --sim-build --build-inductors air-coil --detail
full`, whose 1.59 µH is above the air-core coil catalog: `L1: No catalog air-core coil qualifies: every part
in the built-in air-core coil catalog (1.65 nH to 538.00 nH) misses this inductance by more than
±10% once its tolerance and SRF drift are counted (checked from DC to 10 MHz). The simulation
uses the calculated value.` A kind cannot be forced without
suggestions: `--inductor-suggestions none --build-inductors toroid` is refused with `There are
no inductor suggestions to build with when Inductor suggestions is None; the build uses the
calculated inductances`. `auto` and `calculated` are accepted with `none`.

### Toroid winding suggestions

A toroid core is suggested only when its records have primary-sourced core, frequency, and
winding-capacity data, which limits automatic suggestions to T25-6, T50-2, and T68-2. The core
must be rated for the design frequency, reach the inductance within its A_L tolerance using
whole turns, and fit the winding. From `uv run filter-calc lp bw pi 10MHz --detail full`:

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
Ce_out). For `uv run filter-calc bp bw top -f 10MHz -b 500kHz -n 3 --sim-build --detail full`:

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

From `uv run filter-calc lp ch pi 146MHz -n 5 -r 0.1 --detail full`:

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
everywhere in it. `compact` prints one line:

```text
  1. Chip LQW15AN75NG80D (Murata)   75.15 nH at 146 MHz   ±2%   SRF min 2.4 GHz
```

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
hp bw pi 125MHz -n 3 -z 19.8 --sim-build --build-inductors chip --detail full`; with `auto` the 2508-27NGLC
air coil is built instead, qualified to 313.9 MHz). A cutoff crossing below the range is still reported, labelled. A build
whose inductors are toroid windings or calculated values has no qualified range, and its figures
use the whole sweep as before.
