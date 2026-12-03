# Sample Output: Band-Pass Coupling

Part of [Sample Output](sample-output.md), which lists every page and states the version the
examples reflect.

## Band-Pass Couplers, Coupling Advice and Tank Trimmers

The 2 m band-pass as designed needs 0.386 pF couplers between resonators. By default
(`--coupler-parts auto`, **Coupler parts** Auto in the wizard and web UI) each is built as a
[capacitor T](user-guide-bandpass.md#couplers-between-resonators): the diagram draws it, the standard
values give its parts, its coupling and its worst case, and the verdict holds that worst case
against the 10% coupler limit (excerpt):

```bash
uv run filter-calc bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --detail full
```

```text
Verdict: Can be built with catalogued parts, but misses a limit
  Missed limit: couplers Cs12, Cs23 may each be off by up to 14.6% (limit 10%),
    with every part at either end of its tolerance; the bandwidth follows the
    coupling. An adjustable capacitor T would let alignment set the coupling,
    with 2 more trimmers, when "Coupler parts" is Adjustable capacitor T
    (--coupler-parts adjustable-tee).
  Missed limit: the loss with the chosen coils: with 1812SMS-56NGLC (L1–L3) at
    its stated minimum Q of 100, the added loss at f₀ is 7.39 dB (limit 1.5 dB).
    Its maker states that Q at 150 MHz; its Q at 146 MHz is not stated. The
    model needs a resonator Q of 520 to stay within the limit. Distributed
    resonators (helical, cavity) are a possibility outside this calculator.
  Not checked: how much part tolerances move the band edges. Turn on "Simulate
    the built filter" (--sim-build) to check it.
  Assumes: the trimmers of Cp1–Cp3 have at most 10.00 nH series inductance (an
    assumption; the maker states no bound).
...
Topology:
      Ce_in     Cs12           Cs23      Ce_out     
  IN ──┤├──┬─┤├───┬──┤├───┬─┤├───┬──┤├───┬──┤├── OUT
           │      │       │      │       │          
        ┌──┴──┐   │    ┌──┴──┐   │    ┌──┴──┐       
        │     │  ─┴─   │     │  ─┴─   │     │       
        Cp1  L1  ─┬─   Cp2  L2  ─┬─   Cp3  L3       
        │     │   │    │     │   │    │     │       
        └──┬──┘   │    └──┬──┘   │    └──┬──┘       
           │      │       │      │       │          
          GND    GND     GND    GND     GND         
...
A coupler between resonators below 1 pF is built as a capacitor T: two equal arms
through a junction and a part from the junction to ground, each a catalogued part
of 1 pF or more. Its worst case takes every part at either end of its tolerance
and the junction stray from 0 to the assumed stray.

Cp1 calculated 18.80 pF
  Use:            6.20 pF + trimmer TF5A (see Tank Trimmers)
  No trimmer:     4.70 pF || 4.70 pF (-1.7%)
  Nearest single: 10.00 pF (+4.5%)
  Note: Beside a capacitor T, a part without a trimmer is for 9.57 pF: the
    calculated 18.80 pF less what the T adds to the tank (its part to ground).
Cp2 calculated 21.03 pF
  Use:            trimmer KP4HV alone (see Tank Trimmers)
  No trimmer:     2.70 pF (+4.9%)
  Note: Beside a capacitor T, a part without a trimmer is for 2.57 pF: the
    calculated 21.03 pF less what the T adds to the tank (its part to ground).
...
Cs12 calculated 386.34 fF
  Use:            capacitor T, 10.00 pF arms, 240.00 pF to ground; 384.62 fF
                  before stray (-0.4%), 384.32 fF with the 0.2 pF junction stray
                  (-0.5%); worst case ±14.6%
...
```

Each T adds about 9.6 pF to each tank beside it, so the tanks' fixed parts shrink: Cp2, between
two Ts, is a trimmer alone. The part without a trimmer (`No trimmer:`) is chosen for what is
left, as the note under each tank says. JSON describes each T under `coupler_parts`
(fragment):

```bash
uv run filter-calc bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --format json
```

```json
{
  "name": "Cs12",
  "value_farads": 3.863359338999785e-13,
  "coupler_parts": {
    "mode": "auto",
    "asked": "tee",
    "used": "tee",
    "worst_case_pct": 14.607792205004118,
    "limit_pct": 10.0,
    "tee": {
      "arm": {
        "value_farads": 1e-11,
        "tolerance_farads": 5e-13
      },
      "shunt": {
        "value_farads": 2.4e-10,
        "tolerance_farads": 1.2e-11
      },
      "junction_stray_farads": 2e-13,
      "coupling_before_stray_farads": 3.846153846153846e-13,
      "coupling_with_stray_farads": 3.843197540353574e-13,
      "tank_loading_farads": [
        9.134615384615386e-12,
        1.0096449487554906e-11
      ]
    },
    "fallback_tanks": [],
    "tee_possible": true,
    "tanks_beside_fit": true,
    "kept_as_asked_without_fit": false,
    "tee_candidates_considered": 4559,
    "tee_candidates_cut": true
  }
}
```

The chosen-parts SPICE deck builds each T on its own junction node (excerpt):

```bash
uv run filter-calc bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --format spice
```

```spice
* names: CT1+CTRIM_CT1=Cp1 LT1=L1 CTRIM_CT2=Cp2 LT2=L2 CT3+CTRIM_CT3=Cp3 LT3=L3 CK1A,CK1B,CK1G=Cs12 CK2A,CK2B,CK2G=Cs23 CIN=Ce_in COUT=Ce_out
...
* part used: CK1 E24 capacitor T calculated=3.863359339e-13 arms=1e-11 shunt=2.4e-10 nominal=3.84319754035e-13 stray=2e-13
* capacitor T: CK1A and CK1B are its arms through a junction node, CK1G the shunt from the junction to ground; nominal is the coupling the T gives with its junction stray
* stray: CSTRAY_CK1G is the assumed stray at this T's junction, the same in every tolerance case
...
CK1A 1 6 1e-11
CK1B 6 2 1e-11
CK1G 6 0 2.4e-10
CSTRAY_CK1G 6 0 2e-13
```

With direct parts the couplers get no part below 1 pF. After its standard values the table then
advises a tank inductance, and each tank beside a coupler without a part has a conditional need
(excerpt):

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

Tank Trimmers
──────────────────────────────────────────────────
...
Cp1: 4.30 pF || 11.00 pF + trimmer Knowles TF5A, 0.80–4.50 pF guaranteed
  Together they must supply 17.43–18.97 pF at 145.974 MHz; the trimmer must supply
    0.93–4.47 pF, and its range there is 0.81–4.50 pF, assuming at most 10.00 nH series
    inductance (an assumption; the maker states no bound).
  Voltronics TF series piston trimmer; TF5A: THT vertical PC mount; annular band glass,
    TC ±50 ppm/C, 750 V; Q as stated: min 650 at 1 MHz (setting not stated); range
    guaranteed at 1 MHz.
  Source: Knowles, Trimmers and Non-Magnetic Components catalog, R5 (PDF dated
    2024-08-22), p. 44
  Conditional on assumed tolerances: Cs12 (no standard part chosen; its calculated value
    at ±0.1 pF assumed).
```

Each tank is sized for its default pick, here the catalog air coil 1812SMS-56NGLC, which comes
before the chip inductors in the kind order. The advice names the part its rerun's build uses
for the 21 nH tanks, the 22 nH air coil B07TFLC (±1 %), which qualifies for 21 nH and comes
before the chip LQW15AN21NG80D. After the advice every coupling capacitor has a part, so every
tank's need rests on sourced tolerances, and the build tunes each trimmer (excerpt; the same
with `--coupler-parts direct`, because the rerun's couplers are not below 1 pF):

```bash
uv run filter-calc bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --tank-inductance 21nH --sim-build --detail full
```

```text
Cp2: 47.00 pF + trimmer Knowles TF8A, 1.00–8.50 pF guaranteed
  Together they must supply 51.00–53.09 pF at 145.974 MHz; the trimmer must supply
    1.45–8.44 pF, and its range there is 1.01–8.50 pF, assuming at most 10.00 nH series
    inductance (an assumption; the maker states no bound).
...
Chosen parts:  center 146.0017 MHz, -3 dB bandwidth 4.142 MHz, edges 143.9455 MHz / 148.0873 MHz
               peak gain 0.00 dB, lowest gain in passband -2.24 dB
Parts used:
  Cp1:    9.10 pF || 33.00 pF + trimmer BFC280820109 set to 6.08 pF (6.41 pF effective at
          145.974 MHz), plus 400.00 fF stray (assumed)
  L1:     22.00 nH, air-core coil B07TFLC, plus 262.42 fF self-capacitance
  Cp2:    47.00 pF + trimmer TF8A set to 4.66 pF (4.85 pF effective at 145.974 MHz), plus
          200.00 fF stray (assumed)
...
Each case is simulated with every trimmer at its nominal setting, then again with every trimmer
  retuned for that case; every trimmer reached its setting in every case.
Spread across these cases, trimmers at their nominal settings (min / 5th percentile / median /
  95th percentile / max):
  ...
  Center:                  141.7748 / 145.6572 / 146.0017 / 146.3487 / 150.5678 MHz
  -3 dB bandwidth:         1.684 / 2.189 / 4.14 / 4.679 / 4.817 MHz
Spread after retuning the trimmers in each case:
  ...
  Center:                  145.9876 / 145.9945 / 146.0017 / 146.0109 / 146.0206 MHz
  -3 dB bandwidth:         3.014 / 3.63 / 4.142 / 4.709 / 5.273 MHz
```

Retuning brings every case's center back to 146 MHz, but not its bandwidth: the 1 pF coupling
capacitors keep their ±0.25 pF tolerance (±25.2%, which the rerun's verdict reports against the
coupler limit), and retuning restores each tank's resonance, not the coupling between tanks.

## Band-Pass Tapped End Coupling

A 430–440 MHz band-pass would need 934.13 fF series end capacitors. By default
(`--end-coupling auto`, **End coupling** Auto in the wizard and web UI) each end is
[tapped](user-guide-bandpass.md#end-coupling) instead, which changes the calculated design (excerpt):

```bash
uv run filter-calc bp ch top --fl 430MHz --fh 440MHz -n 3 -r 0.1 --detail full
```

```text
Coupling:            Top-coupled (series capacitors)
End Coupling:        Tapped capacitors at both ends
Response Check:      Passed (simulated circuit matches the requested response)
==================================================

Verdict: Can be built with catalogued parts, but misses a limit
  Missed limit: the external Q set by Ce_in1, Ce_in2 may be off by up to 27.0%
    (limit 20%), with every part at either end of its tolerance; the passband's
    shape and its match to the source and load follow it. An adjustable tapped
    end would let alignment set the input and output loading, with two more
    trimmers, when "End coupling" is Adjustable tapped capacitors
    (--end-coupling adjustable-tapped).
  Missed limit: the external Q set by Ce_out1, Ce_out2 may be off by up to 24.0%
    (limit 20%), with every part at either end of its tolerance; the passband's
    shape and its match to the source and load follow it. An adjustable tapped
    end would let alignment set the input and output loading, with two more
    trimmers, when "End coupling" is Adjustable tapped capacitors
    (--end-coupling adjustable-tapped).
...
Tapped ends change the response far from the passband: each tap's part to ground shunts high
frequencies, so far above the band the rejection differs from series end capacitors.
  Attenuation at 2×f₀: 100.76 dB; at 3×f₀: 108.65 dB (ideal lossless parts)

Topology:
        Ce_in1     Cs12           Cs23      Ce_out1       
  IN ──┬──┤├──┬─┤├───┬──┤├───┬─┤├───┬──┤├───┬──┤├──┬── OUT
       │      │      │       │      │       │      │      
       │   ┌──┴──┐   │    ┌──┴──┐   │    ┌──┴──┐   │      
      ─┴─  │     │  ─┴─   │     │  ─┴─   │     │  ─┴─     
Ce_in2─┬─  Cp1  L1  ─┬─   Cp2  L2  ─┬─   Cp3  L3  ─┬─ Ce_out2
       │   │     │   │    │     │   │    │     │   │      
       │   └──┬──┘   │    └──┬──┘   │    └──┬──┘   │      
       │      │      │       │      │       │      │      
      GND    GND    GND     GND    GND     GND    GND     
...
│ Cp1: 3.55 pF           │ L1: 18.30 nH           │
│ Cp2: 7.10 pF           │ L2: 18.30 nH           │
│ Cp3: 3.55 pF           │ L3: 18.30 nH           │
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
...
A tapped end connects its port to a tap between two catalogued parts of 1 pF or
more: one to the end resonator (Ce_in1, Ce_out1) and one to ground (Ce_in2,
Ce_out2). Its worst case is the external Q's with both parts at either end of
their tolerance (limit 20%).
...
Ce_in1 calculated 4.17 pF
  Use:            3.30 pF (the tapped pair: Ce_in1 3.30 pF and Ce_in2 22.00 pF;
                  external Q worst case ±27.0%)
Ce_in2 calculated 27.99 pF
  Use:            22.00 pF (the tapped pair with Ce_in1)
...
```

The tap takes half of each end resonator's capacitance, so the end tanks (Cp1, Cp3) are half the
middle one. Each pair is chosen for the external Q it gives, together with the capacitor Ts
between the resonators, so its values differ from the calculated ones; each tank's trimmer
absorbs the difference in loading. JSON records how the ends were decided in a top-level
`end_coupling` object, and gives each row of `components.end_coupling_capacitors` an
`end_parts` object (fragments; the row's `standard_match` is left out):

```bash
uv run filter-calc bp ch top --fl 430MHz --fh 440MHz -n 3 -r 0.1 --format json
```

```json
"end_coupling": {
  "requested": "auto",
  "input": "tapped",
  "output": "tapped",
  "series_reference_f": {
    "input": 9.341320971128416e-13,
    "output": 9.341320971128416e-13
  },
  "series_kept_reason": null
}
```

```json
{
  "name": "Ce_in1",
  "value_farads": 4.174701854456537e-12,
  "end_parts": {
    "end": "input",
    "kind": "tapped",
    "worst_case_pct": 26.96758434240002,
    "limit_pct": 20.0,
    "part": "to_tank",
    "pair": {
      "to_tank": {
        "value_farads": 3.3e-12,
        "tolerance_farads": 2.5e-13
      },
      "to_ground": {
        "value_farads": 2.2e-11,
        "tolerance_farads": 1.1e-12
      },
      "tank_loading_farads": [
        2.694762078019397e-12,
        3.110276719512688e-12
      ]
    },
    "no_catalogued_pair": false,
    "tank_beside_fits": true,
    "kept_without_fit": false,
    "pair_candidates_considered": 3650,
    "pair_candidates_cut": true
  }
}
```

Both SPICE decks connect each port to its tap (excerpt of the calculated-values deck):

```bash
uv run filter-calc bp ch top --fl 430MHz --fh 440MHz -n 3 -r 0.1 --format spice --spice-realization exact
```

```spice
* ports: input=4 output=5 ground=0 source=NSOURCE
* names: CT1=Cp1 LT1=L1 CT2=Cp2 LT2=L2 CT3=Cp3 LT3=L3 CK1=Cs12 CK2=Cs23 CIN1=Ce_in1 CIN2=Ce_in2 COUT1=Ce_out1 COUT2=Ce_out2
...
CIN1 4 1 4.17470185446e-12
CIN2 4 0 2.7988940805e-11
COUT1 3 5 4.17470185446e-12
COUT2 5 0 2.7988940805e-11
RLOAD 5 0 50
```

## Band-Pass Adjustable Coupling

The 144 MHz, 5 MHz band-pass builds its couplers as capacitor Ts whose worst case misses the
10% coupler limit, so its verdict offers the [adjustable capacitor T](user-guide-bandpass.md#adjustable-coupling)
(excerpt):

```bash
uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 -e E24
```

```text
Verdict: Can be built with catalogued parts, but misses a limit
  Missed limit: couplers Cs12, Cs23 may each be off by up to 14.5% (limit 10%),
    with every part at either end of its tolerance; the bandwidth follows the
    coupling. An adjustable capacitor T would let alignment set the coupling,
    with 2 more trimmers, when "Coupler parts" is Adjustable capacitor T
    (--coupler-parts adjustable-tee).
```

With that option each coupler's part to ground is a trimmer that alignment sets: its worst case
is 0%, so no coupler misses the limit, and its trimmer joins the series-inductance assumption.
The loss with the suggested coils at their stated minimum Q still misses the 1.5 dB loss limit
(see [Band-Pass Loss](sample-output-presets-loss-and-verdict.md#band-pass-loss)), with either coupler (excerpt):

```bash
uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 -e E24 --coupler-parts adjustable-tee --detail full
```

```text
Verdict: Can be built with catalogued parts, but misses a limit
  Missed limit: the loss with the chosen coils: with 1812SMS-56NGLC (L1–L3) at
    its stated minimum Q of 100, the added loss at f₀ is 5.45 dB (limit 1.5 dB).
    Its maker states that Q at 150 MHz; its Q at 144 MHz is not stated. The
    model needs a resonator Q of 370 to stay within the limit. Distributed
    resonators (helical, cavity) are a possibility outside this calculator.
  Not checked: how much part tolerances move the band edges. Turn on "Simulate
    the built filter" (--sim-build) to check it.
  Assumes: the trimmers of Cp1, Cp3, Cs12, Cs23 have at most 10.00 nH series
    inductance (an assumption; the maker states no bound).
  Assumes: the trimmer of Cp2 has at most 6.37 nH series inductance (the bound
    from its minimum SRF of 850 MHz at its maximum).
...
An adjustable capacitor T, or an adjustable tapped end, has a fixed part plus a
trimmer (or the trimmer alone) as its part to ground; aligning the trimmer sets
the coupling or the end's loading, so its parts' tolerances do not spread it (see
Adjustable Coupling).
...
Cs12 calculated 507.10 fF
  Use:            adjustable capacitor T, 1.60 pF arms, trimmer alone to ground
                  (trimmer KP4HV); alignment sets the coupling (see Adjustable
                  Coupling)
...
Adjustable Coupling
──────────────────────────────────────────────────
Each adjustable capacitor T's part to ground, and each adjustable tapped end's, is a
  fixed part plus a trimmer (or the trimmer alone). Alignment sets the trimmer so the T
  couples its tanks as the calculated coupler does, or so the port takes the calculated
  design's loading from the end tank, at the tank frequency (143.962 MHz); then the
  tanks are tuned. A trimmer fits when its guaranteed range there holds what it must
  supply with every other part of its T or tapped end at either end of its tolerance.
  Every fit assumes the trimmer's series inductance, so it is not guaranteed. See the
  alignment guide in docs/tips-and-best-practices.md.

Cs12 (1.60 pF arms): no fixed part, trimmer Knowles KP4HV (or KF4HV, KT4HV, KJ4HV,
  KM4HV), 0.60–4.00 pF guaranteed
  Together they must reach 0.69–3.05 pF at 143.962 MHz over both arms (1.60 pF ±0.25 pF
    each) and the junction stray (0 to 0.20 pF); the trimmer must supply 0.69–3.05 pF,
    and its range there is 0.60–4.00 pF, assuming at most 10.00 nH series inductance (an
    assumption; the maker states no bound).
  Voltronics K_HV series PTFE trimmer; KP4HV: lead style P; KF4HV: lead style F; KT4HV:
    lead style T; KJ4HV: lead style J; KM4HV: lead style M; PTFE, TC 50±50 ppm/C, 1000
    V; Q as stated: 2000 at 100 MHz, maximum rated C, without terminals (not labelled a
    minimum); range measurement frequency not stated.
  Source: Knowles, Trimmers and Non-Magnetic Components catalog, R5 (PDF dated
    2024-08-22), p. 33
...
```

The section follows Tank Trimmers and lists Cs23 the same way. JSON gives each adjustable T's
`coupler_parts.adjustable` (`arm`, `shunt`, `tank_loading_farads`), and with `--sim-build`
each case's coupling settings add `role`, `target_s`, `achieved_s`, `residual` and
`leftover_conductance_s`; see [Adjustable coupling](user-guide-bandpass.md#adjustable-coupling).
