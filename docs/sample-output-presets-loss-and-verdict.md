# Sample Output: Band Presets, Band-Pass Loss and Buildability Verdict

Part of [Sample Output](sample-output.md), which lists every page and states the version the
examples reflect.

## Band Presets

A [band preset](user-guide-presets-and-verdict.md#band-presets) names the band, its mask and the passband limit in
the header. A Butterworth ladder puts its −3 dB cutoff beyond the mask edge, where that edge
loses exactly 0.5 dB (excerpt):

```bash
uv run filter-calc lp bw pi --band 70cm -n 5 --inductor-suggestions none --no-match --detail full
```

```text
Butterworth Pi Low-Pass Filter
==================================================
Band Preset:         70cm, 420 MHz to 450 MHz (U.S. (FCC Part 97) amateur allocations)
Mask:                417 MHz to 453 MHz, the band plus 10% of its width on each side
Passband Limit:      0.5 dB loss at most over the whole mask
Cutoff Frequency:    559.056 MHz
Impedance Z₀:        50 Ω
Order:               5
Mask Check:          Mask met
==================================================

Verdict: Buildability was not checked: part selection is turned off
  Not checked: the capacitor parts, because "Standard capacitor values" is None
    (--no-match). Choose E12, E24 or E96 to have parts chosen.
  Not checked: the inductor parts, because "Inductor suggestions (table detail)"
    (--inductor-suggestions none) is None. Choose another detail to have them
    chosen.
  Not checked: how much part tolerances move the cutoff. The build simulation
    needs standard capacitor values: choose E12, E24 or E96 for "Standard
    capacitor values" (not --no-match) and turn on "Simulate the built filter"
    (--sim-build).
```

A band-pass preset reports the mask and the response shape separately. The 80 m design needed 5%
edge headroom to keep its mask inside. At 24.32% fractional bandwidth it is inside the 25% tested
range, so its own checks decide: the mask is met, but the passband shape and the ripple miss their
limits, each named on its own line (excerpt):

```bash
uv run filter-calc bp ch top --band 80m -n 3 -r 0.1 --inductor-suggestions none --no-match --detail full
```

```text
Chebyshev Coupled-Resonator Band-Pass Filter
==================================================
Band Preset:         80m, 3.5 MHz to 4 MHz (U.S. (FCC Part 97) amateur allocations)
Mask:                3.45 MHz to 4.05 MHz, the band plus 10% of its width on each side
Passband Limit:      0.1 dB loss at most over the whole mask
Center Frequency f₀: 3.7771 MHz
Lower -3 dB Edge fₗ: 3.34555 MHz
Upper -3 dB Edge fₕ: 4.26432 MHz
-3 dB Bandwidth:     918.8 kHz
Fractional BW:       24.32%
Impedance Z₀:        50 Ω
Ripple:              0.1 dB
Edge Headroom:       passband limit placed at 3.436 MHz to 4.066 MHz, 5% wider than the mask, to
                     keep the mask inside
Resonators:          3
Coupling:            Top-coupled (series capacitors)
Mask Check:          Mask met
Shape Check:         Passband shape not confirmed: shape error 0.51 dB (limit 0.30 dB)
                     Passband ripple not confirmed: ripple 0.46 dB (limit 0.30 dB, the requested
                     0.1 dB plus 0.2 dB)
==================================================

Verdict: Buildability was not checked: part selection is turned off
  Missed limit: passband shape not confirmed: shape error 0.51 dB (limit
    0.30 dB).
  Missed limit: passband ripple not confirmed: ripple 0.46 dB (limit 0.30 dB,
    the requested 0.1 dB plus 0.2 dB).
  Not checked: the capacitor parts, because "Standard capacitor values" is None
    (--no-match). Choose E12, E24 or E96 to have parts chosen.
  Not checked: the inductor parts, because "Inductor suggestions (table detail)"
    (--inductor-suggestions none) is None. Choose another detail to have them
    chosen.
  Not checked: the loss with the coils of L1–L3. No part is chosen for them, so
    no stated Q gives the loss.
  Not checked: how much part tolerances move the band edges. The build
    simulation needs standard capacitor values: choose E12, E24 or E96 for
    "Standard capacitor values" (not --no-match) and turn on "Simulate the built
    filter" (--sim-build).

Warnings:
  ⚠ Passband shape not confirmed: shape error 0.51 dB (limit 0.30 dB). The passband edges are
    placed to keep the band's mask inside; check the response plot before building.
  ⚠ Passband ripple not confirmed: ripple 0.46 dB (limit 0.30 dB, the requested 0.1 dB plus 0.2
    dB). The passband edges are placed to keep the band's mask inside; check the response plot
    before building.
```

The −3 dB edges, center and bandwidth are the calculated design's half-power points.

## Band-Pass Loss

Every band-pass full report follows the insertion-loss comparison with the uniform resonator Qu the
calculated design needs for 1, 2 and 3 dB of added loss at f₀, then one row per suggested coil
with the loss at its maker's stated minimum Q (excerpt; JSON `qu_needed` and `stated_q_loss`):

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

The row's 5.45 dB is above the 1.5 dB loss limit, so the verdict says so (the excerpt in
[Band-Pass Adjustable Coupling](sample-output-bandpass-coupling.md#band-pass-adjustable-coupling) shows the line). With
`--inductor-q stated` the build simulation gives each coil it uses that stated Q, and its own
loss then decides the loss limit. The 2 m preset with its default capacitor-T couplers (excerpt):

```bash
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1 -e E24 --sim-build --inductor-q stated --detail full
```

```text
Verdict: Can be built with catalogued parts, but misses a limit
  Missed limit: couplers Cs12, Cs23 may each be off by up to 13.3% (limit 10%),
    with every part at either end of its tolerance; the bandwidth follows the
    coupling. An adjustable capacitor T would let alignment set the coupling,
    with 2 more trimmers, when "Coupler parts" is Adjustable capacitor T
    (--coupler-parts adjustable-tee).
  Missed limit: the loss in the build simulation: with every part at the low end
    of its tolerance, the loss at the passband's reference peak is 4.52 dB
    (limit 1.5 dB), with the Q the build simulation gives each resonator.
    Distributed resonators (helical, cavity) are a possibility outside this
    calculator.
  Missed limit: how far the passband moves in the build simulation: in 1 of the
    31 simulated cases a -3 dB edge or the -3 dB bandwidth moves by more than
    10% of the bandwidth (670.7 kHz); the most, 13.9% (931.7 kHz), with every
    part at the low end of its tolerance.
  Missed limit: the 2m band (144 MHz to 148 MHz) inside the passband in the
    build simulation: in 31 of the 31 simulated cases the response somewhere in
    the band falls more than 0.1 dB below the case's own reference peak; the
    most, 1.23 dB at 144 MHz, with every part at the low end of its tolerance.
...
Build Simulation (chosen parts; simulated, not measured)
──────────────────────────────────────────────────
Simulated with a 50 Ω source and a 50 Ω load; gains are transducer gain (Gt).
Source and load are equal, so each gain in dB is the negative of the insertion loss.
Part losses (Q at 146 MHz): inductors 100.
...
Model limits:
  - The inductor Q of L1–L3 is each part's stated minimum Q, which its maker states at the
    frequency it names; it is applied at 146 MHz, where the part's Q is not stated unless that
    is the same frequency.
  - Each Q is modeled as a fixed series resistance that gives that Q at 146 MHz; away from 146
    MHz the modeled Q changes.
...
```

Each tolerance case is judged after retuning its trimmers. The same build without part losses
(`--sim-build` alone) leaves the loss to the stated-Q row (4.14 dB) and misses the band in 28 of
its 31 cases, by up to 0.22 dB; the lossy coils round the passband further, to 1.23 dB below the
peak at the 144 MHz band edge. JSON `build_model.inductor_q_mode` is `stated`,
`effective_loss_model.source` is `stated_minimum_q`, and `inductor_q_by_part` gives each coil's
Q with its source (fragment):

```json
"inductor_q_by_part": [
  {
    "name": "L1",
    "logical_name": "LT1",
    "part_name": "1812SMS-56NGLC",
    "quality_factor": 100.0,
    "source": "stated",
    "stated_q_test_frequency_hz": 150000000.0,
    "lossless_reason": null
  }
]
```

## Buildability Verdict

Every table, JSON and CSV result carries a
[buildability verdict](user-guide-presets-and-verdict.md#buildability-verdict): one headline, then each cause,
missed limit, check that did not run and assumption. The table shows it right after the header
(excerpts below, from the full report; the summary counts the checks that did not run and the
assumptions), JSON as its last key and CSV in its last three columns. Below is one sample
of each headline. Without a build the tolerance spread is not checked, so only a result with
the build simulation can reach the last one. A band-pass verdict also holds the loss with the
suggested coils against the 1.5 dB loss limit ([Band-Pass Loss](#band-pass-loss)).

A coupling capacitor below 1 pF, built as its direct part (headline 1):

```bash
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1 --coupler-parts direct --detail full
```

```text
Verdict: Cannot be built with catalogued parts
  Because: no catalogued part for Cs12, Cs23: no part is chosen below 1 pF. Turn
    on "Allow capacitors below 1 pF" (--allow-sub-pf) to choose from the sourced
    0.5–0.9 pF steps.
  Missed limit: the loss with the chosen coils: with 1812SMS-56NGLC (L1–L3) at
    its stated minimum Q of 100, the added loss at f₀ is 4.14 dB (limit 1.5 dB).
    Its maker states that Q at 150 MHz; its Q at 146 MHz is not stated. The
    model needs a resonator Q of 280 to stay within the limit. Distributed
    resonators (helical, cavity) are a possibility outside this calculator.
  Not checked: how much part tolerances move the band edges. Turn on "Simulate
    the built filter" (--sim-build) to check it.
  Assumes: the trimmers of Cp1–Cp3 have at most 10.00 nH series inductance (an
    assumption; the maker states no bound).
  Assumes: the trimmer fits of Cp1–Cp3 hold only while the parts beside them
    stay within their assumed tolerances (Cp1: Cs12; Cp2: Cs12, Cs23; Cp3:
    Cs23). Assumed: Cs12, Cs23 (no standard part chosen; its calculated value at
    ±0.1 pF assumed).
```

With the default `--coupler-parts auto` the same couplers are capacitor Ts, whose worst case
misses the coupler limit (headline 3):

```bash
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1 --detail full
```

```text
Verdict: Can be built with catalogued parts, but misses a limit
  Missed limit: couplers Cs12, Cs23 may each be off by up to 13.3% (limit 10%),
    with every part at either end of its tolerance; the bandwidth follows the
    coupling. An adjustable capacitor T would let alignment set the coupling,
    with 2 more trimmers, when "Coupler parts" is Adjustable capacitor T
    (--coupler-parts adjustable-tee).
  Missed limit: the loss with the chosen coils: with 1812SMS-56NGLC (L1–L3) at
    its stated minimum Q of 100, the added loss at f₀ is 4.14 dB (limit 1.5 dB).
    Its maker states that Q at 150 MHz; its Q at 146 MHz is not stated. The
    model needs a resonator Q of 280 to stay within the limit. Distributed
    resonators (helical, cavity) are a possibility outside this calculator.
  Not checked: how much part tolerances move the band edges. Turn on "Simulate
    the built filter" (--sim-build) to check it.
  Assumes: the trimmers of Cp1, Cp3 have at most 10.00 nH series inductance (an
    assumption; the maker states no bound).
  Assumes: the trimmer of Cp2 has at most 10.34 nH series inductance (the bound
    from its minimum SRF of 700 MHz at its maximum).
```

Part selection turned off (headline 2):

```bash
uv run filter-calc lp ch pi --band 40m -n 5 -r 0.1 --no-match --detail full
```

```text
Verdict: Buildability was not checked: part selection is turned off
  Not checked: the capacitor parts, because "Standard capacitor values" is None
    (--no-match). Choose E12, E24 or E96 to have parts chosen.
  Not checked: how much part tolerances move the cutoff. The build simulation
    needs standard capacitor values: choose E12, E24 or E96 for "Standard
    capacitor values" (not --no-match) and turn on "Simulate the built filter"
    (--sim-build).
  Assumes: L1, L2 are toroid windings within ±10% of each winding's inductance;
    RF Q, core loss and self-resonance are not checked for toroids.
```

A failed response check (headline 3):

```bash
uv run filter-calc bp ch top --band 6m -n 3 -r 0.5 --detail full
```

```text
Verdict: Can be built with catalogued parts, but misses a limit
  Missed limit: passband ripple not confirmed: ripple 0.75 dB (limit 0.70 dB,
    the requested 0.5 dB plus 0.2 dB).
  Missed limit: the loss with the chosen coils: with 1812SMS-R15GLC (L1–L3) at
    its stated minimum Q of 100, the added loss at f₀ is 1.94 dB (limit 1.5 dB).
    Its maker states that Q at 150 MHz; its Q at 52 MHz is not stated. The model
    needs a resonator Q of 131 to stay within the limit. Distributed resonators
    (helical, cavity) are a possibility outside this calculator.
  Not checked: how much part tolerances move the band edges. Turn on "Simulate
    the built filter" (--sim-build) to check it.
  Assumes: the trimmers of Cp1, Cp3 have at most 10.55 nH series inductance (the
    bound from its minimum SRF of 400 MHz at its maximum).
  Assumes: the trimmer of Cp2 has at most 10.00 nH series inductance (an
    assumption; the maker states no bound).
```

A split passband and a passband that moves in the build simulation (headline 3). Each tolerance
case is classified once, so the 18 split cases count as failures of their own and the moved
−3 dB cutoff is one of the other three cases, measured against the calculated design's own
−3 dB cutoff; each line counts its cases and the second names the case that moved most:

```bash
uv run filter-calc hp ch t 450MHz -n 9 -r 3 --sim-build
```

```text
Verdict: Can be built with catalogued parts, but misses a limit
  Missed limit: a single passband in the build simulation: in 18 of the 21
    simulated cases, the nominal case among them, the response rises above its
    half-power level (3 dB below the case's reference peak) in separate
    frequency ranges.
  Missed limit: how far the passband moves in the build simulation: in 1 of the
    21 simulated cases the -3 dB cutoff moves by more than 10% of the calculated
    design's -3 dB cutoff (45 MHz); the most, 11.9% (53.5 MHz), with every part
    at the low end of its tolerance.
```

Every part catalogued, the build not run (headline 4):

```bash
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1 --detail full
```

```text
Verdict: Can be built with catalogued parts; some checks did not run
  Not checked: how much part tolerances move the cutoff. Turn on "Simulate the
    built filter" (--sim-build) to check it.
  Assumes: L1, L2 are toroid windings within ±10% of each winding's inductance;
    RF Q, core loss and self-resonance are not checked for toroids.
```

The same filter with the build simulation: every tolerance case meets every build limit, so
only the toroid assumption is listed (headline 5):

```bash
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1 -e E24 --sim-build --detail full
```

```text
Verdict: Can be built with catalogued parts; every check the calculator runs passed
  Assumes: L1, L2 are toroid windings within ±10% of each winding's inductance;
    RF Q, core loss and self-resonance are not checked for toroids.
```

With `--format json` it counts each class in `tolerance_analysis.build_limits` and names the
case whose −3 dB cutoff moved most, here 8.2% of the calculated design's −3 dB cutoff
(`simulated.measurement.cutoff_hz`, 34.04 MHz) with every part at the low end of its
tolerance; each case's own `limits` record gives its status and its measurement against Z
(fragment):

```json
"build_limits": {
  "z_fraction": 0.1,
  "z_reference": "cutoff",
  "each_case_classified_once": true,
  "failure_cases": {
    "split_passband": 0,
    "trimmer_out_of_range": 0,
    "passband_moved": 0,
    "built_mask_missed": 0
  },
  "not_checked_cases": {
    "split_outside_qualified_range": 0,
    "unresolved_cases": 0,
    "landmark_not_measured": 0,
    "built_mask_not_checked": 0
  },
  "met_cases": 19,
  "z_limiting_case": {
    "case_id": "coherent:low",
    "largest_shift_fraction": 0.08172275024334574
  },
  "mask_limiting_case": null
}
```

JSON carries the same lines in its last key, `buildability`:

```bash
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1 --format json
```

```json
{
  "buildability": {
    "headline": "some_checks_not_run",
    "headline_text": "Can be built with catalogued parts; some checks did not run",
    "lines": [
      {
        "kind": "not_checked",
        "code": "build_not_run",
        "parts": [],
        "text": "Not checked: how much part tolerances move the cutoff. Turn on \"Simulate the built filter\" (--sim-build) to check it."
      },
      {
        "kind": "assumes",
        "code": "toroid_winding",
        "parts": [
          "L1",
          "L2"
        ],
        "text": "Assumes: L1, L2 are toroid windings within ±10% of each winding's inductance; RF Q, core loss and self-resonance are not checked for toroids."
      }
    ]
  }
}
```
