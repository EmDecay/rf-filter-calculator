# Sample Output

These examples reflect version 3.0.0 (see the [changelog](project-changelog.md)), whose table
printed the full report; each table command here carries `--detail full`, added after 3.0.0,
because the table now prints a summary unless asked for the full report. Long
machine-readable payloads are shown as selected valid fragments; run the command to obtain the
complete schema.

The examples are on four pages:

- **Sample Output** (this page): the [low-pass](#low-pass-table), [high-pass](#high-pass-table)
  and [band-pass](#band-pass-table) tables, [strict JSON](#strict-json),
  [rectangular CSV](#rectangular-csv), [generic SPICE](#generic-spice),
  [response-data export](#response-data-export) and the
  [wizard, web UI and version](#wizard-web-ui-and-version)
- [Band-Pass Coupling](sample-output-bandpass-coupling.md): couplers, coupling advice and
  tank trimmers, tapped end coupling, and adjustable coupling
- [Band Presets, Band-Pass Loss and Buildability Verdict](sample-output-presets-loss-and-verdict.md)
- [Inductor Suggestions and Build Simulation](sample-output-inductors-and-build.md)

## Low-Pass Table

```bash
uv run filter-calc lp bw pi 10MHz --inductor-suggestions none --detail full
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
[inductor suggestions](sample-output-inductors-and-build.md#inductor-suggestions) and its footnote points to them.

## High-Pass Table

```bash
uv run filter-calc hp bw t 10MHz --inductor-suggestions none --detail full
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
uv run filter-calc bp bw top -f 14.175MHz -b 350kHz --inductor-suggestions none --no-match --detail full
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
The last three columns are the [buildability verdict](sample-output-presets-loss-and-verdict.md#buildability-verdict): the headline and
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

JSON response export has a `filter` metadata object and a `data` array of
`frequency_hz`/`magnitude_db` records. Frequencies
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
