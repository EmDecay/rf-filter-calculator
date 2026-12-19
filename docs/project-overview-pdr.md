# Project Overview & Product Development Requirements

RF Filter Calculator - LC component value calculator for RF circuit design.

## Project Overview

### Purpose
Provide RF engineers and amateur radio operators with a fast, accurate tool to calculate LC filter component values, usable from the command line, a terminal wizard, or a local web page. Designed to reduce design iteration time and eliminate manual calculation errors.

### Core Value Proposition
- **Accuracy**: Precision calculations based on normalized filter prototypes
- **Speed**: Real-time component value generation
- **Accessibility**: Simple CLI, an interactive wizard for learning, and a local web UI for point-and-click design
- **Flexibility**: Multiple filter types, topologies, and response types
- **Practicality**: standard E-series capacitor values that can actually be bought

### Target Users
- RF Engineers (professional)
- Amateur Radio Operators (hobby)
- Students (learning filter theory)
- Hardware Designers (prototyping)

### Current Status
**Version**: 3.1.0, released 2026-12-03 (the table prints a summary by default, the full report on demand; see the [Project Changelog](project-changelog.md))
- More than 4,500 collected tests, with a 90% CI coverage floor
- Full CLI, interactive TUI, and local web UI with advanced plotting
- Complete documentation
- Python 3.11+ compatible (3.11 through 3.14 supported)
- Automated CI with GitHub Actions
- Code quality enforced via ruff linting
- Bandpass external Q set by the end couplers: a series capacitor or a tapped capacitor pair per end (`--end-coupling`); shunt-C coupling removed
- Bandpass top-coupled design calibrated to the requested −3 dB edges, with a per-design response check; 224-cell maintained acceptance matrix up to 25% fractional bandwidth
- Chebyshev g-values computed by formula for arbitrary ripple; capacitors-only E-series matching
- Graph enhancements (GH-7): dB threshold tables + zoomed plots
- Inductor suggestions in one record for every kind (toroid winding, air-core coil, chip inductor) with an error budget and the reason a kind has no part; toroid windings on primary-sourced T25-6, T50-2, and T68-2 (RF Q, SRF, core loss, heating, saturation, and power explicitly not checked) and chip inductors from a sourced Coilcraft and Murata catalog, checked for SRF drift and a henry-based worst case from their guaranteed tolerance and minimum SRF, with their self-capacitance in the build simulation and SPICE
- Build simulation with the chosen parts (or the calculated value where no part was chosen), part losses (Q), separate simulation source/load resistance, fixed tolerance cases, and optional repeatable extra random cases
- Generic SPICE export (calculated values or chosen parts); strict JSON and rectangular quoted CSV
- Plain-language help, errors, output, wizard, and web text, with one shared message per rule
- Comprehensive coverage: CLI subcommands, wizard screen units, real Textual pilot flows,
  worker revision/lifecycle behavior, and input-validation error paths
- Filter-type alias canonicalization & Chebyshev odd-order constraint enforcement
- Bandpass true -3 dB edges via cancellation-resistant quadratic roots

---

## Product Development Requirements (PDR)

### Section 1: Functional Requirements

#### 1.1 Filter Type Support

**FR-1.1.1: Lowpass Filters**
- **Definition**: Low-pass filter design with Pi and T topologies
- **Response Types**: Butterworth, Chebyshev, Bessel
- **Topologies**: Pi (shunt-series-shunt), T (series-shunt-series)
- **Order Range**: 2-9 reactive components
- **Acceptance Criteria**:
  - ✓ Accurate component values within 1% of reference calculations
  - ✓ Plots match theoretical frequency response
  - ✓ Both topologies produce equivalent response magnitude

**FR-1.1.2: Highpass Filters**
- **Definition**: High-pass filter design by the LP→HP transform
- **Response Types**: Butterworth, Chebyshev, Bessel
- **Topologies**: Pi (shunt-first) and T (series-first), as for lowpass; the transform swaps component roles, so shunt elements are inductors and series elements are capacitors
- **Order Range**: 2-9 reactive components
- **Acceptance Criteria**:
  - ✓ Accurate component values
  - ✓ LP→HP component-role swap verified
  - ✓ Frequency response shows proper high-pass behavior

**FR-1.1.3: Bandpass Filters**
- **Definition**: Coupled-resonator bandpass design
- **Coupling Types**: Top-coupled series capacitors only (Cs for inter-resonator coupling); the external Q is set by series end capacitors (Ce_in/Ce_out) or tapped end pairs (Ce_in1/Ce_in2, Ce_out1/Ce_out2)
- **Response Types**: Butterworth, Chebyshev (odd resonator counts only), Bessel
- **Resonators**: 2-9 LC tanks
- **Acceptance Criteria**:
  - ✓ Normalized g-values per Matthaei/Young/Jones standard
  - ✓ Coupling capacitor values calculated correctly
  - ✓ Per-design response check of the requested and outer −3 dB edges, separate −3 dB ranges, center, bandwidth, ripple, passband shape, and points just outside the passband; attenuation farther out is informational
  - ✓ Maintained 224-cell matrix (1% to 25% FBW, the tested range): from 1% to 10%, 103 pass (`validated`), 20 not confirmed (`not_confirmed`), 5 rejected as known-unrealizable; at 15%, 20% and 25%, 9, 1 and 0 pass, 19, 26 and 26 are not confirmed, and 4, 5 and 6 are rejected. Above 25% the shape is not checked (`outside_tested_range`)

#### 1.2 Response Type Support

**FR-1.2.1: Butterworth (Maximally Flat)**
- Flat passband response
- -3 dB cutoff at specified frequency
- -20n dB/decade rolloff (n = order)

**FR-1.2.2: Chebyshev (Equiripple)**
- Specified ripple in passband (default 0.5 dB)
- LP/HP cutoff = ripple-band edge (attenuation = ripple at fc, per ARRL/Elsie/Zverev
  convention); the -3 dB point lies beyond fc. Bandpass `bw` remains true -3 dB BW.
- Steeper rolloff than Butterworth
- Ripple parameter settable by user

**FR-1.2.3: Bessel (Linear Phase)**
- Maximally flat group delay
- Smooth passband response
- Better pulse response than Butterworth
- The flat-delay property applies to the lowpass prototype; HP/BP transformations require external phase/group-delay verification

#### 1.3 Standard Capacitor Values

**FR-1.3.1: E-Series Matching (Capacitors Only)**
- **Scope**: Capacitor values matched to E-series standards; inductors shown as raw calculated values
- **E12 Series**: 12 standard values per decade
- **E24 Series**: 24 standard values per decade (default)
- **E96 Series**: 96 standard values per decade
- **Tolerance**: from a sourced C0G grade table (standard or tight grade, optional override that can only loosen it); an E-series name is not a tolerance declaration
- **Matching Strategies**:
  - Worst case: each single part or parallel pair is scored by the larger error of its tolerance interval (plus an assumed stray for a pair); the best single and best pair come from an exhaustive search
  - Parallel combination: selected only when its worst case is at least 0.5 percentage points better
  - Values the sourced table does not list: nominal rule (single within 1%, else a pair), marked "tolerance not sourced"
  - Below 1 pF: no part chosen automatically unless `--allow-sub-pf` (wizard/web: **Allow capacitors below 1 pF**) is on; otherwise the user is told to choose one manually
- **Acceptance Criteria**:
  - ✓ Exactly one choice per capacitor, or an explicit "none (below 1 pF)" status
  - ✓ Selection rule and reason exported in the table's full report, JSON, and CSV; `--allow-sub-pf` reaches table, CSV, JSON, build simulation, and chosen-parts SPICE alike
  - ✓ All three E-series selections work correctly
  - ✓ Inductors always shown as raw values (no matching)

#### 1.4 Output Formats

**FR-1.4.1: Table Format (Default)**
- ASCII circuit topology diagram
- Component values in pF/µH/nH format
- Standard capacitor values with error percentages
- Optional frequency response plot
- Two levels: a summary by default (the design, the verdict, the circuit, one row per part
  with the part to use) and the full report (`--detail full`: every check, assumption,
  selection rule and part detail); the web and wizard show the summary first with the full
  report one click or key away

**FR-1.4.2: JSON Format**
- Structured data export
- Machine-readable for integration
- Complete filter specification

**FR-1.4.3: CSV Format**
- Spreadsheet import compatible
- One component per line
- Unit column for clarity

**FR-1.4.4: Values Only (`-q`)**
- Only the component values, one per line
- Suitable for scripting

#### 1.5 Frequency Response Visualization

**FR-1.5.1: ASCII Plots**
- Logarithmic frequency axis
- dB magnitude scale (adaptive range)
- -3dB reference line
- Cutoff frequency marking
- Works for all filter types
- Dual plot view: full-range + zoomed passband (0 to -6dB)
- 2× frequency resolution in zoomed view for smoother curves
- Automatic with `--plot` flag (no new CLI flags needed)

**FR-1.5.2: Threshold Detection & Summary Tables**
- Automatic detection of -3, -10, -20 dB crossing frequencies
- One `Frequency` column for Lowpass and Highpass
- `Lower` / `Upper` columns for Bandpass
- "N/A" for thresholds not reached within sweep range

**FR-1.5.3: Data Export**
- JSON format: Frequency array with magnitude_db
- CSV format: Spreadsheet-compatible frequency response

#### 1.6 Interactive Wizard (Textual TUI)

**FR-1.6.1: Guided Design Mode**
- No command-line arguments triggers interactive TUI wizard
- Screen-based navigation: Welcome → Parameters → Output options → Results
- Arrow keys, Tab, Enter for navigation
- Fields start at the CLI defaults; a blank frequency field uses the example its label names
- Validation at each step with error messages
- Escape key to navigate back, Ctrl+C to exit

**FR-1.6.2: Parameter Input Screens**
- Filter type selection screen (lowpass/highpass/bandpass)
- Category-specific parameter screens with conditional UI
- Chebyshev ripple field appears only when needed
- Band-pass: center and width or lower/upper −3 dB band edges; optional resonator size and
  resonator Q (Qu, or resonator inductor Q and capacitor Q) in "Resonators and losses"
- VerticalScroll support for small terminals (<25 lines)

**FR-1.6.3: Output options**
- Same options, labels, defaults, and order as the web form
- Format: Table, Values only, JSON, or CSV
- Standard capacitor values (E12/E24/E96/None) and the **Allow capacitors below 1 pF** checkbox
- Inductor suggestions (table detail): Best, detailed (default), Up to 3 per kind, detailed, Best, one line, or None (`--inductor-suggestions`)
- Text plot in the table (off by default) and raw units
- Response data file option (leaves out resonator Q)
- Optional build simulation controls for tolerances, part Q, the frequency at which the Q values apply, simulation source/load resistance, extra random tolerance cases and seed, frequency points, and Inductors in the build (Auto by default; `--build-inductors`); fields pre-filled with the CLI defaults; the wizard retains the CLI's offline maxima of 10,000 cases and 5,001 points; refined measurements report convergence and separate −3 dB ranges
- Options that cannot apply to the chosen format are disabled with a one-line reason from the shared rule (`filter_lib.design.option_applicability`); saved files use each disabled option's visible value where it applies
- Async calculation with loading indicator

**FR-1.6.4: Parameter Defaults**
- Impedance: 50Ω (standard RF)
- Ripple: 0.5 dB (Chebyshev)
- E-series: E24 (values per decade; not tolerance)
- Components/Resonators: 3 (user configurable)
- Build simulation: CLI defaults (capacitors at their sourced grade tolerance; inductor tolerance blank, which is 10 % for toroid windings and calculated values; 0 extra cases, seed 0, 601 points; Inductors in the build: Auto)

#### 1.7 Web UI (optional `web` extra)

**FR-1.7.1: Local Browser Design**
- `filter-calc web` serves the UI on `127.0.0.1:8765` by default; `--host` and `--port` change it
- A tab per category with form fields that mirror the CLI flags and use the CLI's parsers,
  defaults, and error messages
- The result panel shows the CLI's text output; an optional SVG response graph uses the response-data samples
- Downloads (Design JSON, Components CSV, SPICE – calculated values, SPICE – chosen parts, response data JSON/CSV) are byte-identical to
  CLI output; `POST /api/design/<category>` returns the `--format json` document, the same
  bytes as the Design JSON download for the same fields
- Same options, labels, defaults, and order as the wizard; options that cannot apply are disabled with a reason, and the server refuses them in hand-made requests
- Downloads use the inputs of the result shown (plus visible values of disabled controls where they apply); a notice appears when the form has changed since
- Before execution, a build is limited to 0–1,000 extra random tolerance cases, 51–2,001
  frequency points (default 601), and at most 500,000 cases × points; larger offline work uses
  the command line or wizard

**FR-1.7.2: Safe Local Defaults**
- Loopback bind by default, with a warning for any other address
- Only the page's own origin may submit work; requests must be addressed to this server
- Calculations use two outer threads and a 180 s timeout that stops the build simulation;
  tolerance-case child workers share one process-wide CPU budget and receive at most two
  cases per worker in each batch
- Without the extra, `filter-calc web` exits 1 with an install hint

---

### Section 2: Non-Functional Requirements

#### 2.1 Performance

**NFR-2.1.1: Response Time**
- CLI calculation: <100ms (excluding plot rendering)
- Plot rendering: <50ms
- Wizard response: <50ms per prompt
- Total end-to-end: <500ms typical

**NFR-2.1.2: Memory Usage**
- Base process: <50 MB
- Transfer function calculation: <100 MB
- No memory leaks over extended use

#### 2.2 Accuracy

**NFR-2.2.1: Calculation Precision**
- Component values: ±0.1% relative to normalized values
- Frequency response: ±0.5 dB max deviation
- Bessel lowpass magnitude/normalization is regression tested; transformed HP/BP phase and group delay require external verification

**NFR-2.2.2: Mathematical Correctness**
- Normalized g-values from standard references
- Transfer function formulas verified against literature
- Test suite validates against reference implementations

#### 2.3 Usability

**NFR-2.3.1: CLI Clarity**
- Help text available via `-h, --help`
- Clear error messages with suggestions
- Frequency format flexibility (10MHz = 10M = 10e6)

**NFR-2.3.2: Documentation**
- README with quick start
- User guide with complete reference
- Examples with actual output
- Theory background document

#### 2.4 Reliability

**NFR-2.4.1: Input Validation**
- All user inputs validated before calculation
- Clear error messages for invalid values
- No silent failures

**NFR-2.4.2: Testing**
- More than 4,500 collected tests covering calculations, outputs, build analysis,
  packaging, and the Textual wizard
- Coverage must remain at or above 90%
- GitHub Actions CI runs lint, format, tests on the oldest and newest supported Python,
  coverage, and distribution smoke checks on push/PR

#### 2.5 Maintainability

**NFR-2.5.1: Code Quality**
- Public functions have useful docstrings, boundary units, and type hints
- Modules are split when doing so reduces real complexity or matches an existing boundary;
  line count alone is not a design requirement
- Comments explain non-obvious logic
- Ruff linting enforced (E/F/I/UP/B rules, py311+ target)
- Code formatting standardized via ruff format

**NFR-2.5.2: Architecture Clarity**
- Clear separation of concerns (CLI → Calculate → Display)
- Consistent patterns across filter types
- Shared utilities reduce duplication

#### 2.6 Portability

**NFR-2.6.1: Platform Support**
- Python 3.11+ required; each release is supported until it reaches end of life (see
  [Supported Python Versions](code-standards.md#supported-python-versions))
- Runs on macOS, Linux, Windows
- No platform-specific dependencies

**NFR-2.6.2: Dependencies**
- Minimal external dependencies
- Textual (TUI for interactive wizard) — the only required runtime dependency
- Optional `web` extra (FastAPI, uvicorn, Jinja2, python-multipart) for the web UI; the core
  install never needs it
- CLI built on stdlib argparse
- No system dependencies beyond Python

---

### Section 3: Technical Constraints

#### 3.1 Algorithm Constraints

**TC-3.1.1: Normalized Prototypes**
- LP/HP ladders scale normalized prototypes to the requested frequency and impedance
- Top-C bandpass starts from normalized prototype values, then calibrates internal tank
  frequency and synthesis bandwidth against the generated circuit
- Independent circuit-response gates compare the bandpass result with the selected prototype;
  prototype shape is not assumed merely because edge calibration converged

**TC-3.1.2: Transfer Function Stability**
- Passive synthesized networks are evaluated with finite scale-safe AC nodal analysis
- Non-finite inputs and non-finite serialized results are rejected
- Per-design response validation, not an abstract pole-stability heuristic, gates bandpass claims

#### 3.2 Component Value Constraints

**TC-3.2.1: Practical Component Ranges**
- The numerical APIs accept positive finite values when the derived circuit remains representable
- Practicality is not inferred from numeric representability; package parasitics, SRF, voltage/current rating, layout, and available parts must be checked separately
- Below 1 pF no standard value is chosen automatically unless `--allow-sub-pf` is given

**TC-3.2.2: Frequency Range**
- No arbitrary numeric 100 Hz–10 GHz gate is imposed
- Lumped-element and component-model validity must be assessed for the actual frequency and construction

#### 3.3 Chebyshev-Specific Constraints

**TC-3.3.1: Order and Ripple Constraints**
- Chebyshev filters with equal source/load terminations require odd order (3, 5, 7, 9) — enforced for LP, HP, and BP
- Ripple supported in (0, 3.0] dB across CLI, wizard, and LP/HP/BP public synthesis APIs

#### 3.4 Bandpass-Specific Constraints

**TC-3.4.1: Q Requirements**
- `q_min = (f0/bw) * q_safety` is retained only as a labeled compatibility heuristic, not a stability threshold
- `--qu` means complete resonator unloaded Q; `--ql` and `--qc` combine reciprocally
- Build analysis converts Q to constant series resistance at an explicit reference frequency
- Q inputs are estimates and do not replace measured insertion loss or component characterization

**TC-3.4.2: Frequency Specification**
- Either (center freq + bandwidth) OR (low + high cutoff)
- Not both simultaneously
- Lower cutoff < center < upper cutoff required

---

### Section 4: Design Decisions

#### 4.1 Architectural Choices

**DD-4.1.1: Modular Filter Type Organization**
- Separate directories for each filter type (lowpass, highpass, bandpass)
- Each has own calculations.py, display.py, transfer.py
- Rationale: Easier to extend with new filter types, clear separation
- Trade-off: Some duplication in display patterns (acceptable via shared utilities)

**DD-4.1.2: Shared Utilities Module**
- Centralized parsing, formatting, E-series matching, plotting
- Imported by each filter type module
- Rationale: DRY principle, consistent behavior across filters
- Enables easy updates to all filters simultaneously

**DD-4.1.3: Calculation/Presentation Decoupling**
- Lowpass calculations return `(capacitors, inductors, order)` and highpass `(inductors, capacitors, order)`; bandpass returns a result dict with coupling fields
- Display functions assemble result dicts and return formatted strings
- Rationale: Decouples calculation from presentation
- Enables flexible output format switching

#### 4.2 Display Design

**DD-4.2.1: Capacitor and Winding Guidance**
- Standard capacitor values apply to capacitors in every topology
- Inductors remain calculated winding targets rather than E-series substitutions
- Inductor suggestions may provide a buildable part (in this version, a whole-turn toroid
  winding) when exact primary-source eligibility and frequency/tolerance checks are met
- Displays distinguish calculated values, chosen parts, calculated values used in place of a
  part, and capacitors below 1 pF that must be chosen manually

**DD-4.2.2: ASCII Plots vs Graphical**
- ASCII plots in terminal (no external dependencies)
- Frequency response data export for external plotting
- Rationale: Maximum portability, no graphics library dependency
- Trade-off: Lower visual quality than matplotlib, but acceptable for terminal

#### 4.3 UI/UX Choices

**DD-4.3.1: Textual TUI Wizard as Default**
- `uv run filter-calc` (no args) triggers interactive Textual TUI wizard
- Screen-based navigation: Welcome → Parameters → Output options → Results
- CLI command args also available for scripting
- Rationale: Rich terminal UI lowers learning curve, provides guided experience, professional appearance
- Expert users can use CLI directly with command arguments

**DD-4.3.2: Interactive Menu System**
- Arrow keys for navigation
- Space for checkboxes
- Enter to confirm
- Rationale: Familiar to CLI users, accessible without mouse


**DD-4.3.3: Local Web UI as an Optional Third Surface**
- `uv run filter-calc web` serves a browser page on 127.0.0.1:8765 from the optional `web` extra
- The page shows the CLI's own output text, and its downloads are byte-identical to CLI output
- CLI, wizard, and web share one design service, so results cannot drift between surfaces
- Local-only by default: loopback bind, same-page request check, no stored data
- Rationale: a graphical surface with a response plot, without a second implementation or a
  Node toolchain; see [system-architecture.md](system-architecture.md#web-architecture)

---

### Section 5: Acceptance Criteria & Testing Strategy

#### 5.1 Calculation Accuracy

**AC-5.1.1: Lowpass/Highpass Component Values**
```
Test: Calculate 5th-order Butterworth lowpass at 10MHz, Z=50Ω
Expected: ±0.1% match to reference design software
Status: ✓ Verified against multiple sources
```

**AC-5.1.2: Bandpass Component Values**
```
Test: Calculate and independently sweep 3-resonator Butterworth bandpass 14-14.35MHz
Expected: requested and outer skirts, connected passband, center/BW, and response-shape gates pass
Status: ✓ Verified by calibrated circuit synthesis and independent nodal-analysis checks
```

**AC-5.1.3: Frequency Response Accuracy**
```
Test: Plot response, check -3dB point
Expected: Butterworth/Bessel: -3dB at specified cutoff frequency ±5%.
          Chebyshev LP/HP: attenuation = ripple at specified cutoff (ripple-band
          edge convention); -3dB lies beyond fc for LP, below fc for HP.
Status: ✓ Verified via transfer function evaluation
```

#### 5.2 E-Series Matching

**AC-5.2.1: Single Value Matching**
```
Test: Match 196.73 pF to E24
Expected: 200 pF (1.7% error)
Status: ✓ Verified for all E-series values
```

**AC-5.2.2: Parallel Combination Matching**
```
Test: Match 636.62 pF to E24 parallel
Expected: 560 pF + 75 pF in parallel = 635 pF (-0.25% error)
Status: ✓ Verified via exhaustive search
```

#### 5.3 Output Formats

**AC-5.3.1: JSON Format**
```
Test: uv run filter-calc lp bw pi 10MHz --format json
Expected: Valid JSON, parseable by jq
Status: ✓ Verified with Python json module
```

**AC-5.3.2: CSV Format**
```
Test: uv run filter-calc lp bw pi 10MHz --format csv
Expected: Import into Excel without errors
Status: ✓ Verified with LibreOffice Calc
```

#### 5.4 Usability

**AC-5.4.1: Wizard Navigation**
```
Test: Arrow keys, space, enter work as expected
Expected: Selections highlighted, checkboxes togglable
Status: ✓ Manual testing verified
```

**AC-5.4.2: Error Messages**
```
Test: Invalid frequency, order out of range
Expected: Clear message suggesting valid values
Status: ✓ ValueError messages tested
```

#### 5.5 Performance

**AC-5.5.1: CLI Response Time**
```
Test: Time "uv run filter-calc lp bw pi 10MHz"
Expected: <500ms total
Status: ✓ Measured ~200ms on reference machine
```

---

### Section 6: Future Enhancements (Out of Scope)

#### 6.1 Potential Features
- [ ] Multi-stage filters (cascade designs)
- [ ] Impedance matching networks (L-networks)
- [ ] PCB layout recommendations
- [ ] Interactive circuit editor
- [ ] Import measured component models or S-parameters
- [ ] Manufacturing cost estimation

#### 6.2 Potential Platforms
- [x] Web UI: delivered in 2.2.0 as a local FastAPI + HTMX page (`filter-calc web`)
- [ ] GUI application (PyQt/Tkinter)
- [ ] Mobile app (iOS/Android via React Native)
- [ ] Excel add-in via PyXLL

#### 6.3 Potential Optimizations
- [ ] GPU acceleration for batch calculations (overkill)
- [ ] Caching of normalized g-values (minimal impact)
- [ ] Precompiled C extensions for transfer functions (negligible perf gain)

---

### Section 7: Success Metrics

#### 7.1 Quality Metrics
| Metric | Target | Current | Status |
|--------|--------|---------|--------|
| Test Coverage | ≥90% | Enforced by CI | ✓ Met |
| Test Count | >300 | >4,500 collected | ✓ Exceeded |
| Documentation Files | >6 | 14 | ✓ Exceeded |
| Code Issues | 0 critical | 0 | ✓ Met |
| Response Time | <500ms | ~200ms | ✓ Met |

#### 7.2 Usability Metrics
| Metric | Target | Method |
|--------|--------|--------|
| User Satisfaction | 4+/5 | User feedback forms |
| Error Recovery Rate | 100% | Clear error messages |
| Learning Curve | <5 min to basic usage | Wizard testing |
| Documentation Clarity | 4+/5 | User feedback |

#### 7.3 Adoption Metrics
| Metric | Target | Method |
|--------|--------|--------|
| GitHub Stars | 50+ | Repository tracking |
| Community Issues | Responsive (24h) | Issue response time |
| Usage Statistics | Track downloads | Package analytics |

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | Jan 2026 | Initial release |
| 1.1 | Jan 30 2026 | Removed inductor E-series recommendations; capacitor-only E-series matching |
| 1.2 | Feb 3-8 2026 | Wizard refactoring (modularized calculation/formatting); strategy pattern LP/HP base modules; navigation mixin + radio helpers; ruff linting (py310); GitHub Actions CI; 556 tests; 67 files reformatted |
| 1.2+ | Apr 2 2026 | Documentation sync (updated PDR, success metrics, code standards, architecture notes) |
| 1.4+ | Apr 24 2026 | Coverage pass: 826→1046 tests (94% coverage); CLI/wizard/validation full testing; filter-type alias canonicalization; bandpass true -3dB edges; Chebyshev odd-order constraint |
| 2.0.0 | Jun 11-12 2026 | Accuracy remediation: bandpass series end-coupling (shunt-C removed); netlist-simulated bandpass plots; formula-based Chebyshev g-values for arbitrary ripple; capacitors-only E-series matching; unified --plot-data export schema; coordinated breaking CLI cleanup; 1046→1227 tests |
| 2.1.0 | Jul 19 2026 | Per-design calibrated bandpass validation; deterministic preferred-value policy; primary-sourced toroid screening; realized-build loss/tolerance analysis; generic SPICE; strict machine output; numeric/API hardening; wizard/export lifecycle fixes; Python 3.10–3.13 packaging and CI gates |
| 2.2.0 | Oct 7 2026 | Local web UI (`filter-calc web`, optional `web` extra) with CLI-identical output and an SVG response plot; one shared design service for CLI, wizard, and web; accuracy and stability fixes made after 2.1.0 |
| 2.3.0 | Oct 8 2026 | Plain-language help, errors, output, wizard, and web text; `--allow-sub-pf` on CLI, wizard, and web; wizard and web aligned (same options, labels, defaults; inapplicable options disabled with a reason; downloads use the result's inputs); `--frequency`/`--freq` everywhere, `--spice-realization` aliases, one `-n` error; no JSON key, CSV column, flag, or choice value removed; numbers unchanged |
| 3.0.0 | Dec 1 2026 | First tagged release. Worst-case capacitor choice from a sourced C0G grade table (`--capacitor-grade`, `--capacitor-tolerance`, `--stray-capacitance`); generic inductor suggestions (`--inductor-suggestions`, `--build-inductors`) with chip inductors and catalog air-core coils replace the toroid-only options; every chosen part resolved once in `design()`; U.S. amateur band presets; band-pass response check to 25%; buildability verdict; capacitor-T couplers, tapped end coupling and adjustable coupling; band-pass loss limits; `--sim-matched` removed; Python 3.11–3.14 |
| 3.1.0 | Dec 3 2026 | The table prints a summary by default on the CLI, wizard and web (design, verdict, circuit, one row per part with the part to use); `--detail full`, the web's closed Full report section or the wizard's `F` key show the full report, the 3.0.0 table byte for byte; JSON, CSV, values only, SPICE, response data and every value, part choice and verdict unchanged |

---

## References & Standards

- **Matthaei, Young, Jones**: "Microwave Filters, Impedance-Matching Networks, and Coupling Structures"
- **IEEE Xplore**: Standard filter design references
- **Amateur Radio Handbook**: Practical RF filter designs
- **E-Series Standard**: IEC 60063 component value series

---

## Document Control

**Last Updated**: November 20, 2026
**Author**: Matt N3AR
**Status**: Active (Production)
**Next Review**: Q1 2027
