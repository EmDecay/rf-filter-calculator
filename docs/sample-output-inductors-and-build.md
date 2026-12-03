# Sample Output: Inductor Suggestions and Build Simulation

Part of [Sample Output](sample-output.md), which lists every page and states the version the
examples reflect.

## Inductor Suggestions

```bash
uv run filter-calc lp bw pi 10MHz --inductor-suggestions compact
```

The suggestion section of the output is:

```text
Inductor Suggestions
──────────────────────────────────────────────────
Toroid windings (iron-powder T-series):
Checked: rated frequency range, whole-turn inductance within A_L tolerance, wire fit.
Not checked: RF Q, core loss, SRF, saturation, heating, power handling. Measure before use.
% in parentheses: error vs target from rounding to whole turns.

  L1 target: 1.59 µH at 10 MHz
  1. Toroid T50-2    18 turns AWG 20   1.59 µH (-0.25%)   DCR 12.1 mΩ   Q limit (wire DCR): 8,210
```

At VHF the catalog parts take over: no toroid is rated there, and each catalog air-core coil and
chip inductor is checked over the design's check window. For this 146 MHz low-pass no air coil
qualifies (`--inductor-suggestions full` says why), so the part comes from the chip catalog
(Coilcraft 0603CS and 1008CS, Murata LQW18AN_00, LQW18AN_80 and LQW15AN_80, 1.3 nH to 8.2 µH):

```bash
uv run filter-calc lp ch pi 146MHz -n 5 -r 0.1 --sim-build --detail full
```

The suggestion section (L2's block is the same) is:

```text
Inductor Suggestions
──────────────────────────────────────────────────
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

and its build simulation, where each chip inductor carries its self-capacitance and the parts are
qualified up to 532.7 MHz:

```text
Build Simulation (chosen parts; simulated, not measured)
──────────────────────────────────────────────────
Simulated with a 50 Ω source and a 50 Ω load; gains are transducer gain (Gt).
Source and load are equal, so each gain in dB is the negative of the insertion loss.
Part losses (Q): none; all parts are lossless.
Passband = up to the requested cutoff, including it.
Qualified range: DC to 532.7 MHz, where every chip inductor and air-core coil stays within its
  allowances; results outside it are predicted with the parasitic model, not qualified.
Ideal values:  -3 dB cutoff 165.7 MHz
               peak gain 0.00 dB, lowest gain in passband -0.10 dB
Chosen parts:  -3 dB cutoff 165.1 MHz
               peak gain 0.00 dB, lowest gain in passband -0.11 dB
Parts used:
  C1: 12.00 pF || 13.00 pF (E24), plus 200.00 fF stray (assumed)
  L1: 75.00 nH, chip inductor LQW15AN75NG80D, plus 58.74 fF self-capacitance
  C2: 43.00 pF (E24)
  L2: 75.00 nH, chip inductor LQW15AN75NG80D, plus 58.74 fF self-capacitance
  C3: 12.00 pF || 13.00 pF (E24), plus 200.00 fF stray (assumed)
Tolerance cases: each capacitor at its standard-grade tolerance, each chip inductor and air-core
  coil at its own tolerance (±2%).
  17 cases: nominal, all low, all high,
  and each part low and high alone.
```

When no kind has a part, each kind says why. The ninth-order 3 dB Chebyshev T high-pass at
450 MHz and 200 Ω needs 87 to 91 nH from 450 to 900 MHz, which no catalog part reaches
(`uv run filter-calc hp ch t 450MHz -n 9 -r 3 -z 200 --inductor-suggestions compact`, first
inductor):

```text
Inductor Suggestions
──────────────────────────────────────────────────

  L1 target: 91.15 nH at 450 MHz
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

A toroid suggestion is checked only for the core's rated frequency range, whole-turn inductance
within the A_L tolerance, and wire fit; automatic suggestions are limited to the primary-sourced
T25-6, T50-2, and T68-2 records. RF Q, core loss, SRF, saturation, heating, and power handling
are not checked; measure the winding before use. A chip inductor is checked for its SRF drift
and its worst case against the target, from the maker's guaranteed tolerance and minimum SRF;
its stated minimum Q is shown, and used for the band-pass loss figures and by
`--inductor-q stated`, never in choosing the part; its current rating, heating, power handling
and the SRF once mounted on a board are not checked. The detailed views (`best`, the default, and `full`) end each suggestion with its
error budget, and a chip inductor's with its worst case; see the
[user guide](user-guide-parts.md#inductor-suggestions).

## Build Simulation

```bash
uv run filter-calc lp bw pi 10MHz -n 5 --sim-build --detail full
```

The build-simulation block that follows the table and the inductor suggestions is:

```text
Build Simulation (chosen parts; simulated, not measured)
──────────────────────────────────────────────────
Simulated with a 50 Ω source and a 50 Ω load; gains are transducer gain (Gt).
Source and load are equal, so each gain in dB is the negative of the insertion loss.
Part losses (Q): none; all parts are lossless.
Passband = up to the requested cutoff, including it.
Ideal values:  -3 dB cutoff 10 MHz
               peak gain 0.00 dB, lowest gain in passband -3.01 dB
Chosen parts:  -3 dB cutoff 10.04 MHz
               peak gain 0.00 dB, lowest gain in passband -2.93 dB
Parts used:
  C1: 47.00 pF || 150.00 pF (E24), plus 200.00 fF stray (assumed)
  L1: 1.28 µH, 15 turns of AWG 16 on T68-2 (328 mm wire)
  C2: 75.00 pF || 560.00 pF (E24), plus 200.00 fF stray (assumed)
  L2: 1.28 µH, 15 turns of AWG 16 on T68-2 (328 mm wire)
  C3: 47.00 pF || 150.00 pF (E24), plus 200.00 fF stray (assumed)
Tolerance cases: each capacitor at its standard-grade tolerance, L ±10%.
  19 cases: nominal, all low, all high,
  and each part low and high alone.
Spread across these cases (min / 5th percentile / median / 95th percentile / max):
  Peak gain:               0.000 / 0.000 / 0.000 / 0.000 / 0.000 dB
  Lowest gain in passband: -4.896 / -3.744 / -2.927 / -2.274 / -1.531 dB
  -3 dB cutoff:            9.298 / 9.698 / 10.04 / 10.4 / 10.92 MHz
Build warnings:
  - L1, L2: Not checked: RF Q, core loss, SRF, saturation, heating, power handling. Measure
    before use.
Model limits:
  - Chosen parts are simulated at their nominal values, without lead or package parasitics.
  - Each parallel pair has an assumed 0.2 pF stray across it, the same in every tolerance case;
    it is an assumption, not a measured value.
  - Toroid windings were checked only for frequency range, whole-turn inductance, and wire fit.
  - The tolerance cases do not guarantee the true worst case.
  - The simulation leaves out layout and wiring (other than the assumed stray), self-resonance
    (SRF), temperature drift, nonlinear effects, and power handling.
```

With `--format json`, the complete component JSON gains these top-level blocks:

```bash
uv run filter-calc lp bw pi 10MHz --sim-build \
  --inductor-q 100 --capacitor-q 500 \
  --sample-count 20 --seed 73 --format json > build.json
```

```json
{
  "target": {
    "category": "lowpass",
    "response_type": "butterworth",
    "order": 3,
    "cutoff_frequency_hz": 10000000.0,
    "design_impedance_ohm": 50.0,
    "equal_termination_synthesis": true
  },
  "simulated": {
    "realization": "calculated_exact_values"
  },
  "nominal_build": {
    "realization": "selected_nominal_physical_parts",
    "qualified_range_hz": null,
    "passband_top_hz": null,
    "peak_range_hz": null,
    "substitutions": [
      {
        "logical_name": "L1",
        "kind": "L",
        "method": "suggested_inductor",
        "status": "screened_candidate",
        "inductor_kind": "toroid",
        "part_name": "T50-2",
        "turns": 18,
        "wire_awg": 20,
        "self_capacitance_f": null,
        "tolerance_pct": 10.0,
        "own_tolerance": false
      }
    ]
  },
  "tolerance_analysis": {
    "method": "deterministic_corners_plus_seeded_uniform_screening",
    "tolerance_source": "each_part",
    "capacitor_grade": "standard",
    "capacitor_tolerance_override_pct": null,
    "inductor_tolerance_pct": null,
    "inductor_fallback_tolerance_pct": 10.0,
    "sample_count": 20,
    "seed": 73,
    "grid_points": 601
  },
  "evaluation": {
    "source_resistance_ohm": 50.0,
    "load_resistance_ohm": 50.0,
    "gain_metric": "transducer_power_gain_db",
    "unequal_loads_change_evaluation_not_synthesis": true
  },
  "build_model": {
    "inductor_q": 100.0,
    "inductor_q_mode": "entered",
    "inductor_q_by_part": [
      {
        "name": "L1",
        "logical_name": "L1",
        "part_name": "T50-2",
        "quality_factor": 100.0,
        "source": "entered",
        "stated_q_test_frequency_hz": null,
        "lossless_reason": null
      }
    ],
    "build_inductor_choice": "auto",
    "suggested_inductors_used": true,
    "suggested_inductor_elements": [
      "L1"
    ]
  }
}
```

JSON key and enum names did not change when the readable text was reworded: `nominal_build` is
the chosen-parts simulation, `simulated` the ideal values, and `tolerance_analysis` the
tolerance cases. `build_model.build_inductor_choice` is the `--build-inductors` value, and each
inductor that uses a suggestion has `method: "suggested_inductor"` with its `inductor_kind` and
`part_name`; an inductor simulated at its calculated value has `method: "exact_fallback"` and
says why in its `status` and warning. A chip inductor also gives its `self_capacitance_f` (the
fixed `CSELF_` branch across it) and the `tolerance_pct` its tolerance cases use, with
`own_tolerance: true` when no inductor tolerance was entered; `tolerance_analysis` gives the
entered `inductor_tolerance_pct` (`null` here) and the 10% fallback for toroid windings and
calculated values. With a chip inductor in the build,
`nominal_build.qualified_range_hz` is the range where every chip inductor stays within its
allowances (`null` here: a toroid winding's SRF is not checked), `passband_top_hz` and
`peak_range_hz` are where a high-pass build's passband stops and where it takes its peak, and
each chosen-parts measurement (`"model": "chosen_parts"`; the ideal one is `"ideal"`) lists in
`outside_qualified_range` the figures predicted with the parasitic model, not qualified (each
spread summary has `outside_qualified_range` too). Every measurement also gives
`peak_frequency_hz`, where its peak gain is. `build_model.inductor_q_mode` is `entered` for a number,
`stated` for `--inductor-q stated` and `null` without an inductor Q, and `inductor_q_by_part`
gives each inductor's Q in the build, its `source` (`entered`, `stated`, `resonator_q`,
`design_q_model` or `lossless`) and, when lossless, the reason. Each tolerance case's `limits`
record and `tolerance_analysis.build_limits` hold the build-level verdict
([Buildability Verdict](sample-output-presets-loss-and-verdict.md#buildability-verdict)). The omitted fields include the other parts used,
the simulated branches, measurements, every tolerance case, the spread summaries, the effective
loss model, warnings, and limitations. This is a simulation, not a measurement, a yield estimate, or
a guaranteed worst case.

The measurement records also identify `measurement_converged`, `response_evaluations`,
`reference_peak_gain_db`, `half_power_threshold_db`, `half_power_regions`, and the selected
zero-based region index. `grid_points` is the initial number of frequency points. A measurement
that did not converge remains in the case list but is left out of the spread figures and
counted explicitly. See [interpretation](user-guide.md#interpreting-response-measurements)
before using results whose response is above −3 dB in separate ranges or whose −3 dB point is
outside the simulated frequency range.
