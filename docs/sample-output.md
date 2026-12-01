# Sample Output

These examples reflect version 3.0.0 (see the [changelog](project-changelog.md)). Long
machine-readable payloads are shown as selected valid fragments; run the command to obtain the
complete schema.

## Low-Pass Table

```bash
uv run filter-calc lp bw pi 10MHz --inductor-suggestions none
```

```text
Butterworth Pi Low-Pass Filter
==================================================
Cutoff Frequency:    10 MHz
Impedance Z₀:        50 Ω
Order:               3
==================================================

Verdict: Buildability was not checked: part selection is turned off
  Not checked: the inductor parts, because "Inductor suggestions (table detail)"
    (--inductor-suggestions none) is None. Choose another detail to have them
    chosen.
  Not checked: how much part tolerances move the cutoff. Turn on "Simulate the
    built filter" (--sim-build) to check it.

Topology:
  IN ───┬───┤ L1 ├───┬─── OUT
        │            │       
       ===          ===      
       C1           C2       
        │            │       
       GND          GND      

                 Component Values                 
┌────────────────────────┬────────────────────────┐
│       Capacitors       │       Inductors        │
├────────────────────────┼────────────────────────┤
│ C1: 318.31 pF          │ L1: 1.59 µH            │
│ C2: 318.31 pF          │                        │
└────────────────────────┴────────────────────────┘
Inductors: no standard values; use the calculated value.

E24 Standard Capacitor Values
──────────────────────────────────────────────────
E24 = 24 standard values per decade; it does not set the part tolerance.
Each capacitor gets the single part or parallel pair whose worst case (each part at
either end of its tolerance, plus the assumed stray across a pair) is closest to
the calculated value; a pair only if it is at least 0.5 percentage points closer.
Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),
±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).
Without a sourced part a value varies by the larger of 5% and its grade floor:
±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),
the looser between ranges.
Stray: 0.2 pF across the second part of a pair (an assumption).

C1 calculated 318.31 pF
  Use:            47.00 pF || 270.00 pF (-0.4%)
  Nearest single: 330.00 pF (+3.7%)
C2 calculated 318.31 pF
  Use:            47.00 pF || 270.00 pF (-0.4%)
  Nearest single: 330.00 pF (+3.7%)
```

`Use:` is the one choice made for each capacitor, by its worst case within tolerance: the
single part or parallel pair whose interval (each part at either end of its tolerance, plus the
assumed stray across a pair) ends closest to the calculated value. A pair is used only when it
is at least 0.5 percentage points better than the best single part; `Nearest single:` then
shows the nearest single part for comparison. A value the sourced table does not list is
chosen by the nominal rule and marked "Tolerance not sourced". Below 1 pF no part is chosen
automatically: the row reads `Use: none (below 1 pF; see warning)`, the nearest single value is
shown for reference only, and a warning names the `--allow-sub-pf` option (**Allow capacitors
below 1 pF** in the wizard and web UI), which lets the calculator choose the sourced fine steps
from 0.5 to 0.9 pF. Below 0.5 pF no part is chosen even with it: the row reads `Use: none
(below 0.5 pF; see warning)` and the warning says the value is below the smallest sourced
value (0.5 pF).
Without `--inductor-suggestions none`, the table ends with the
[inductor suggestions](#inductor-suggestions) and its footnote points to them.

## High-Pass Table

```bash
uv run filter-calc hp bw t 10MHz --inductor-suggestions none
```

```text
Butterworth T High-Pass Filter
==================================================
Cutoff Frequency:    10 MHz
Impedance Z₀:        50 Ω
Order:               3
==================================================

Verdict: Buildability was not checked: part selection is turned off
  Not checked: the inductor parts, because "Inductor suggestions (table detail)"
    (--inductor-suggestions none) is None. Choose another detail to have them
    chosen.
  Not checked: how much part tolerances move the cutoff. Turn on "Simulate the
    built filter" (--sim-build) to check it.

Topology:
  IN ───┤C1├───┬───┤C2├─── OUT
               │              
              ===             
              L1              
               │              
              GND             

                 Component Values                 
┌────────────────────────┬────────────────────────┐
│       Capacitors       │       Inductors        │
├────────────────────────┼────────────────────────┤
│ C1: 318.31 pF          │ L1: 397.89 nH          │
│ C2: 318.31 pF          │                        │
└────────────────────────┴────────────────────────┘
Inductors: no standard values; use the calculated value.

E24 Standard Capacitor Values
──────────────────────────────────────────────────
E24 = 24 standard values per decade; it does not set the part tolerance.
Each capacitor gets the single part or parallel pair whose worst case (each part at
either end of its tolerance, plus the assumed stray across a pair) is closest to
the calculated value; a pair only if it is at least 0.5 percentage points closer.
Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),
±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).
Without a sourced part a value varies by the larger of 5% and its grade floor:
±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),
the looser between ranges.
Stray: 0.2 pF across the second part of a pair (an assumption).

C1 calculated 318.31 pF
  Use:            47.00 pF || 270.00 pF (-0.4%)
  Nearest single: 330.00 pF (+3.7%)
C2 calculated 318.31 pF
  Use:            47.00 pF || 270.00 pF (-0.4%)
  Nearest single: 330.00 pF (+3.7%)
```

## Band-Pass Table

```bash
uv run filter-calc bp bw top -f 14.175MHz -b 350kHz --inductor-suggestions none --no-match
```

```text
Butterworth Coupled-Resonator Band-Pass Filter
==================================================
Center Frequency f₀: 14.175 MHz
Lower -3 dB Edge fₗ: 14.00108 MHz
Upper -3 dB Edge fₕ: 14.35108 MHz
-3 dB Bandwidth:     350 kHz
Fractional BW:       2.47%
Impedance Z₀:        50 Ω
Resonators:          3
Coupling:            Top-coupled (series capacitors)
Response Check:      Passed (simulated circuit matches the requested response)
==================================================

Verdict: Buildability was not checked: part selection is turned off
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

Insertion loss at f₀ for resonator Qu (inductor and capacitor losses together):
  Qu=100:  Cohn estimate 7.04 dB, circuit simulation 6.87 dB
  Qu=250:  Cohn estimate 2.82 dB, circuit simulation 2.81 dB
Resonator Qu needed for added loss at f₀: 704 for 1 dB, 352 for 2 dB, 234 for 3 dB
With each suggested coil at its stated minimum Q (capacitors lossless):
  L1–L3: no part chosen, so no stated Q
Response check covers the -3 dB edges, passband shape, and points just outside the passband.
Farther out, top-coupled rejection can differ from the ideal Butterworth response and is not checked.
  Attenuation at 2×f₀: 83.36 dB; at 3×f₀: 84.96 dB (ideal lossless parts)

Topology:
      Ce_in     Cs12           Cs23      Ce_out     
  IN ──┤├──┬──────┤├──────┬──────┤├──────┬──┤├── OUT
           │              │              │          
        ┌──┴──┐        ┌──┴──┐        ┌──┴──┐       
        │     │        │     │        │     │       
        Cp1  L1        Cp2  L2        Cp3  L3       
        │     │        │     │        │     │       
        └──┬──┘        └──┬──┘        └──┬──┘       
           │              │              │          
          GND            GND            GND         

                 Component Values                 
┌────────────────────────┬────────────────────────┐
│    Tank Capacitors     │       Inductors        │
├────────────────────────┼────────────────────────┤
│ Cp1: 185.84 pF         │ L1: 561.45 nH          │
│ Cp2: 216.75 pF         │ L2: 561.45 nH          │
│ Cp3: 185.84 pF         │ L3: 561.45 nH          │
└────────────────────────┴────────────────────────┘
Inductors: no standard values; use the calculated value.

┌────────────────────────┐
│  Coupling Capacitors   │
├────────────────────────┤
│ Ce_in: 35.71 pF        │
│ Cs12: 3.92 pF          │
│ Cs23: 3.92 pF          │
│ Ce_out: 35.71 pF       │
└────────────────────────┘

External Q (input):  40.55 (set by Ce_in)
External Q (output): 40.55 (set by Ce_out)
```

Band-pass values are calibrated against a simulation of the circuit, and every result carries its
own response check (`response_validation_status` in JSON). The attenuation line reports the
lossless circuit at harmonics of f₀; it is not part of the response check.

## Band-Pass Couplers, Coupling Advice and Tank Trimmers

The 2 m band-pass as designed needs 0.386 pF couplers between resonators. By default
(`--coupler-parts auto`, **Coupler parts** Auto in the wizard and web UI) each is built as a
[capacitor T](user-guide.md#couplers-between-resonators): the diagram draws it, the standard
values give its parts, its coupling and its worst case, and the verdict holds that worst case
against the 10% coupler limit (excerpt):

```bash
uv run filter-calc bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5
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
uv run filter-calc bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --tank-inductance 21nH --sim-build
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
[tapped](user-guide.md#end-coupling) instead, which changes the calculated design (excerpt):

```bash
uv run filter-calc bp ch top --fl 430MHz --fh 440MHz -n 3 -r 0.1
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
10% coupler limit, so its verdict offers the [adjustable capacitor T](user-guide.md#adjustable-coupling)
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
(see [Band-Pass Loss](#band-pass-loss)), with either coupler (excerpt):

```bash
uv run filter-calc bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 -e E24 --coupler-parts adjustable-tee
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
`leftover_conductance_s`; see [Adjustable coupling](user-guide.md#adjustable-coupling).

## Band Presets

A [band preset](user-guide.md#band-presets) names the band, its mask and the passband limit in
the header. A Butterworth ladder puts its −3 dB cutoff beyond the mask edge, where that edge
loses exactly 0.5 dB (excerpt):

```bash
uv run filter-calc lp bw pi --band 70cm -n 5 --inductor-suggestions none --no-match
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
uv run filter-calc bp ch top --band 80m -n 3 -r 0.1 --inductor-suggestions none --no-match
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

Every band-pass table follows the insertion-loss comparison with the uniform resonator Qu the
calculated design needs for 1, 2 and 3 dB of added loss at f₀, then one row per suggested coil
with the loss at its maker's stated minimum Q (excerpt; JSON `qu_needed` and `stated_q_loss`):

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

The row's 5.45 dB is above the 1.5 dB loss limit, so the verdict says so (the excerpt in
[Band-Pass Adjustable Coupling](#band-pass-adjustable-coupling) shows the line). With
`--inductor-q stated` the build simulation gives each coil it uses that stated Q, and its own
loss then decides the loss limit. The 2 m preset with its default capacitor-T couplers (excerpt):

```bash
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1 -e E24 --sim-build --inductor-q stated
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
[buildability verdict](user-guide.md#buildability-verdict): one headline, then each cause,
missed limit, check that did not run and assumption. The table shows it right after the header
(excerpts below), JSON as its last key and CSV in its last three columns. Below is one sample
of each headline. Without a build the tolerance spread is not checked, so only a result with
the build simulation can reach the last one. A band-pass verdict also holds the loss with the
suggested coils against the 1.5 dB loss limit ([Band-Pass Loss](#band-pass-loss)).

A coupling capacitor below 1 pF, built as its direct part (headline 1):

```bash
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1 --coupler-parts direct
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
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1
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
uv run filter-calc lp ch pi --band 40m -n 5 -r 0.1 --no-match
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
uv run filter-calc bp ch top --band 6m -n 3 -r 0.5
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
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1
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
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1 -e E24 --sim-build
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

## Strict JSON

```bash
uv run filter-calc lp bw pi 10MHz --format json
```

A selected capacitor fragment is:

```json
{
  "filter_type": "butterworth",
  "cutoff_frequency_hz": 10000000.0,
  "impedance_ohms": 50.0,
  "order": 3,
  "topology": "pi",
  "components": {
    "capacitors": [
      {
        "name": "C1",
        "value_farads": 3.183098861837907e-10,
        "standard_match": {
          "status": "recommended",
          "tolerance_basis": "sourced",
          "selected": {
            "kind": "parallel",
            "components": [
              {
                "value_farads": 4.7e-11,
                "tolerance_farads": 2.35e-12
              },
              {
                "value_farads": 2.7e-10,
                "tolerance_farads": 1.35e-11
              }
            ],
            "value_farads": 3.17e-10,
            "error_pct": -0.41151288120356627
          },
          "reason": "parallel_worst_case_materially_better",
          "warnings": [],
          "fallback_tolerance_farads": null,
          "tolerance_unavailable": false
        }
      }
    ]
  }
}
```

and the inductor's suggestions (the first toroid of three shown, and of the first chip
inductor only its kind, rank, part, status, tolerance and SRF basis), with each suggestion's
`build` details (for the toroid its core, winding, wire, and what was and was not checked)
left out here:

```json
{
  "name": "L1",
  "value_henries": 1.5915494309189518e-06,
  "inductor_suggestions": {
    "best": {
      "kind": "toroid",
      "rank": 1
    },
    "kinds": [
      {
        "kind": "toroid",
        "suggestions": [
          {
            "kind": "toroid",
            "rank": 1,
            "part_name": "T50-2",
            "status": "screened_candidate",
            "target_henries": 1.5915494309189518e-06,
            "achieved_henries": 1.5875999999999992e-06,
            "tolerance_pct": 5.0,
            "srf_basis": "not_checked",
            "srf_accuracy": null,
            "error_budget": {
              "nominal_mismatch_pct": -0.2481500632168454,
              "tolerance_pct": 4.987592496839158,
              "srf_drift_pct": null,
              "worst_case_pct": null
            },
            "allowance_range_hz": null,
            "source": {
              "publisher": "Micrometals, Inc.",
              "title": "T50-2 DataSheet, revision 20190524",
              "url": "https://datasheets.micrometals.com/T50-2-DataSheet.pdf"
            },
            "warnings": [
              "Not checked: RF Q, core loss, SRF, saturation, heating, power handling. Measure before use."
            ]
          }
        ],
        "reason_none": null
      },
      {
        "kind": "air-coil",
        "suggestions": [],
        "reason_none": "No catalog air-core coil qualifies: every part in the built-in air-core coil catalog (1.65 nH to 538.00 nH) misses this inductance by more than ±10% once its tolerance and SRF drift are counted (checked from DC to 10 MHz)."
      },
      {
        "kind": "chip",
        "suggestions": [
          {
            "kind": "chip",
            "rank": 1,
            "part_name": "1008CS-152XGRC",
            "status": "qualified_by_guaranteed_limits",
            "tolerance_pct": 2.0,
            "srf_basis": "guaranteed_minimum"
          }
        ],
        "reason_none": null
      }
    ]
  }
}
```

The complete result includes all components and the selection-rule fields
(`standard_match.policy`: the rule, the capacitor series and grade with its tolerances, any
override, the assumed stray, and `allow_sub_pf`). JSON serialization is strict: `NaN` and
infinities are never emitted. With `--inductor-suggestions none` the `inductor_suggestions` key
is absent.

For explicit band-pass edges, `requested_parameters` and the `--sim-build` `target` block
retain the parsed requested values exactly and mark
`"frequency_specification": "edge_frequencies"`.

## Rectangular CSV

```bash
uv run filter-calc lp bw pi 10MHz --format csv
```

```csv
Component,Value,Unit,NearestStdValue,NearestStdUnit,NearestStdErrorPct,ParallelStdValues,ParallelStdErrorPct,Eseries,RecommendedStdKind,RecommendedStdValues,RecommendedStdErrorPct,RecommendationStatus,RecommendationReason,RecommendationWarnings,RecommendationPolicy,InductorKind,InductorPart,InductorSRFBasis,InductorBudgetNominalPct,InductorBudgetTolerancePct,InductorBudgetSRFDriftLowPct,InductorBudgetSRFDriftHighPct,ToroidCore,ToroidMix,ToroidTurns,ToroidAWG,ToroidActualL_uH,ToroidErrorPct,ToroidWireLength_mm,ToroidDCR_mohm,ToroidWireDCRReactanceRatioCeiling,ToroidTempCoeff_ppm,ToroidCandidateStatus,ToroidProvenanceStatus,ToroidCoreSourceURL,ToroidFrequencySourceURL,ToroidMechanicalStatus,ToroidMechanicalSourceURL,ToroidRFQStatus,ToroidSRFStatus,ToroidPowerStatus,ToroidWarnings,ChipManufacturer,ChipTolerancePct,ChipLTest_MHz,ChipSRFMin_MHz,ChipQMin,ChipQTest_MHz,ChipAchievedL_nH,ChipAchievedLAt_MHz,ChipSelfCapacitance_fF,ChipAllowanceLow_MHz,ChipAllowanceHigh_MHz,ChipSourceURL,ChipDriftAllowancePct,ChipDesignAllowancePct,ChipModelBasis,ChipWarnings,AirCoilManufacturer,AirCoilTolerancePct,AirCoilLTest_MHz,AirCoilSRFMin_MHz,AirCoilQMin,AirCoilQTest_MHz,AirCoilAchievedL_nH,AirCoilAchievedLAt_MHz,AirCoilSelfCapacitance_fF,AirCoilAllowanceLow_MHz,AirCoilAllowanceHigh_MHz,AirCoilSourceURL,AirCoilDriftAllowancePct,AirCoilDesignAllowancePct,AirCoilModelBasis,AirCoilWarnings,Buildability,BuildabilityDesignLines,BuildabilityPartLines
C1,318.31,pF,330.00,pF,3.7,47.00 pF || 270.00 pF,-0.4,E24,parallel,47.00 pF || 270.00 pF,-0.4,recommended,parallel_worst_case_materially_better,,worst-case;grade=standard;grade-tolerance=0.5-0.9pF:0.1pF/1-5pF:0.25pF/5.1-9.9pF:0.5pF/10-10000pF:5%;part-tolerance=larger-of-grade-and-override;tolerance-override=none;not-sourced-tolerance=5%(assumed);not-sourced-floor=<=0.9pF:0.1pF/1-5pF:0.25pF/5.1-9.9pF:0.5pF/>=10pF:5%;stray=0.2pF(assumed);parallel-improvement>=0.5pp;minimum-cap=1pF,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,Can be built with catalogued parts; some checks did not run,"Not checked: how much part tolerances move the cutoff. CSV cannot carry the build simulation: choose Table or JSON for ""Format"" (--format table or json) and turn on ""Simulate the built filter"" (--sim-build).",
C2,318.31,pF,330.00,pF,3.7,47.00 pF || 270.00 pF,-0.4,E24,parallel,47.00 pF || 270.00 pF,-0.4,recommended,parallel_worst_case_materially_better,,worst-case;grade=standard;grade-tolerance=0.5-0.9pF:0.1pF/1-5pF:0.25pF/5.1-9.9pF:0.5pF/10-10000pF:5%;part-tolerance=larger-of-grade-and-override;tolerance-override=none;not-sourced-tolerance=5%(assumed);not-sourced-floor=<=0.9pF:0.1pF/1-5pF:0.25pF/5.1-9.9pF:0.5pF/>=10pF:5%;stray=0.2pF(assumed);parallel-improvement>=0.5pp;minimum-cap=1pF,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,Can be built with catalogued parts; some checks did not run,"Not checked: how much part tolerances move the cutoff. CSV cannot carry the build simulation: choose Table or JSON for ""Format"" (--format table or json) and turn on ""Simulate the built filter"" (--sim-build).",
L1,1.59,µH,,,,,,,,,,,,,,toroid,T50-2,not_checked,-0.25,4.99,,,T50-2,2,18,20,1.5876,-0.25,310.8,12.15,8210,95,screened_candidate,primary_verified,https://datasheets.micrometals.com/T50-2-DataSheet.pdf,https://www.amidoncorp.com/2ipt/,manufacturer_single_layer,https://datasheets.micrometals.com/T50-2-DataSheet.pdf,not_assessed,not_assessed,not_assessed,"Not checked: RF Q, core loss, SRF, saturation, heating, power handling. Measure before use.",,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,Can be built with catalogued parts; some checks did not run,"Not checked: how much part tolerances move the cutoff. CSV cannot carry the build simulation: choose Table or JSON for ""Format"" (--format table or json) and turn on ""Simulate the built filter"" (--sim-build).","Assumes: L1 is a toroid winding within ±10% of its winding's inductance; RF Q, core loss and self-resonance are not checked for toroids."
```

All rows have the same column count. Warning fields are CSV-quoted when necessary.
The last three columns are the [buildability verdict](#buildability-verdict): the headline and
the lines about the whole design on every row (here the CSV hint, since CSV cannot carry the
build simulation), then the lines about that row's own part (here L1's toroid assumption).
The inductor columns describe each inductor's best suggestion: its kind, part, SRF basis and
error budget (each term in percent of the target; the drift is blank when the SRF is not
checked), then the `Toroid*`, `Chip*` and `AirCoil*` details (blank for the other kinds); with
`--inductor-suggestions none` they are left out. A chip or catalog air-coil row gives its
maker, tolerance (in percent of the catalog value, also for a maker's code in nH) and
catalog test frequency, minimum SRF, minimum Q with its test frequency, the inductance at the
top of the check window (and that frequency) and the self-capacitance, both at the minimum SRF,
the range where the part stays within its allowances, the source URL, what the figures rest on
(the part model and the maker's fixture; board mounting changes the SRF), and the chip caveats.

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

At VHF the chip inductors take over: no toroid is rated there, and the sourced chip catalog
(Coilcraft 0603CS, Murata LQW18AN_00, LQW18AN_80 and LQW15AN_80, 10 nH to 100 nH) is checked
over the design's check window:

```bash
uv run filter-calc lp ch pi 146MHz -n 5 -r 0.1 --sim-build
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
[user guide](user-guide.md#inductor-suggestions).

## Build Simulation

```bash
uv run filter-calc lp bw pi 10MHz -n 5 --sim-build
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
([Buildability Verdict](#buildability-verdict)). The omitted fields include the other parts used,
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

## Generic SPICE

```bash
uv run filter-calc bp bw top -f 14.175MHz -b 350kHz \
  --format spice --spice-realization exact
```

```spice
* RF Filter Calculator generic AC deck
* category: bandpass
* values: calculated, lossless (exact)
* printed trace: vm(5) is load-node voltage, not gain in dB
* transducer gain: Gt=4*Rs/Rl*|V(5)/V(NSOURCE)|^2
* limitations: ideal values; no layout, parasitic, SRF, temperature, or power effects
* ports: input=4 output=5 ground=0 source=NSOURCE
* names: CT1=Cp1 LT1=L1 CT2=Cp2 LT2=L2 CT3=Cp3 LT3=L3 CK1=Cs12 CK2=Cs23 CIN=Ce_in COUT=Ce_out
VINPUT NSOURCE 0 AC 1
RSOURCE NSOURCE 4 50
CT1 1 0 1.85835651098e-10
LT1 1 0 5.61451636781e-07
CT2 2 0 2.16748717175e-10
LT2 2 0 5.61451636781e-07
CT3 3 0 1.85835651098e-10
LT3 3 0 5.61451636781e-07
CK1 1 2 3.91596876867e-12
CK2 2 3 3.91596876867e-12
CIN 4 1 3.57096111503e-11
COUT 3 5 3.57096111503e-11
RLOAD 5 0 50
.ac lin 6921 11368069.3069 17675000
.print ac vm(5)
.end
```

`nominal-build` is the default `--spice-realization`: it uses the chosen parts (standard
capacitor values and the inductor suggestions `--build-inductors` picks) and the same
fixed-series-resistance Q model as the build simulation, and adds a `* part used:` comment for
each part (`part=T50-2 turns=18` for a toroid winding). Each parallel pair also gets its assumed
stray as a capacitor named `CSTRAY_<part>` across the pair's terminals, with a `* stray:`
comment; it stays fixed in every tolerance case. A chip inductor or catalog air coil is its `L0` (the inductance
without self-capacitance) with a capacitor named `CSELF_<inductor>` across it, the
self-capacitance from its minimum SRF, with a `* self-capacitance:` comment; the two give the
catalog value at the part's test frequency. From
`uv run filter-calc lp ch pi 146MHz -n 5 -r 0.1 --format spice`:

```spice
* part used: L1 chip inductor calculated=7.47381012205e-08 nominal=7.5e-08 part=LQW15AN75NG80D self-capacitance=5.87369180535e-14
* self-capacitance: CSELF_L1 is this inductor's self-capacitance from its minimum SRF, the same in every tolerance case; L1 is the inductance without it
L1 1 2 7.48697916667e-08
CSELF_L1 1 2 5.87369180535e-14
```

`exact` uses the calculated values without
losses, and takes none of the standard-capacitor options or `--build-inductors`. `chosen-parts` and
`calculated` are accepted as the same two choices. Band-pass decks keep the SPICE element names
`CT1`, `LT1`, `CK1`, `CIN`, and `COUT`; the `* names:` comment maps them to the table names
(`Cp1`, `L1`, `Cs12`, `Ce_in`, `Ce_out`). The `.print` trace is load voltage; use the commented
expression for transducer power gain. The band-pass sweep is linear and sized by bandwidth and
resonator count so narrow bands are sampled. Low-pass and high-pass decks keep a logarithmic
sweep.

## Response-Data Export

```bash
uv run filter-calc lp bw pi 10MHz --plot-data csv
```

```csv
frequency_hz,magnitude_db
1000000.0,0.00
1096478.196143185,0.00
1202264.4346174132,0.00
```

JSON response export uses a `filter` metadata object and a parallel `data` array. Frequencies
must be positive finite numbers and magnitudes must be finite real dB values. CSV frequencies
use the shortest decimal that round-trips to the same binary64 value, so each row matches the
JSON `frequency_hz` exactly; neither format prints a negative zero.

## Wizard, Web UI, and Version

```bash
uv run filter-calc       # wizard
uv run filter-calc web   # web UI (needs the optional web dependencies)
uv run filter-calc --version
```

The wizard uses four screens: Welcome (Choose a filter), one filter form, Output options, and
Results. The Results screen renders a selected plot in place and offers Design another, Export
(Save as Text, JSON, or CSV), and Quit. Escape navigates back; Ctrl+C exits.

The web UI's result panel shows the same text as the table examples above, and its downloads
match the JSON, CSV, SPICE, and response-data examples byte for byte.
