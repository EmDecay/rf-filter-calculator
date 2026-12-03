# RF Filter Calculator Documentation

Calculates LC filter component values for RF engineers and amateur radio operators. Use it from the command line, in a guided terminal wizard, or in a local web page; all three share one engine and give identical results.

## Documentation Index

- [Quick Start Guide](quick-start.md) - Get up and running quickly
- [User Guide](user-guide.md) - Complete usage reference: commands, low-pass and high-pass options, input and output formats (the table's summary and full report), and migrating from 2.x
  - [Bandpass Command](user-guide-bandpass.md) - Band-pass options, loss and resonator Q, couplers between resonators, end coupling, coupling advice, tank trimmers, and adjustable coupling
  - [Band Presets and Buildability Verdict](user-guide-presets-and-verdict.md) - U.S. amateur band presets, the buildability verdict, and the build simulation lines
  - [Interactive Wizard and Web UI](user-guide-wizard-and-web.md) - Wizard screens, and the web page with its downloads and form-field to CLI-flag table
  - [Standard Capacitor Values and Inductor Suggestions](user-guide-parts.md) - How a standard capacitor is chosen and its tolerance, and the toroid, air-core coil and chip inductor suggestions
- [Web UI](user-guide-wizard-and-web.md#web-ui) - Browser interface, form-field to CLI-flag table, downloads, and local-only behaviour
- [Response Measurement Interpretation](user-guide.md#interpreting-response-measurements) - Convergence, peak references, separate −3 dB ranges, and approximation limits
- [Filter Theory](filter-theory.md) - Background on filter types and topologies
- [Tips & Best Practices](tips-and-best-practices.md) - Get the most out of the tool
- [Caveats & Known Issues](caveats-and-known-issues.md) - Edge cases and limitations
- [Component Data Sources](component-data-sources.md) - Sourced part data and coverage evidence behind the planned VHF/UHF part suggestions
  - [VHF Toroid Core Data](component-data-sources-toroid-cores.md) - Per-core Micrometals datasheet record behind the decision not to offer VHF toroids
  - [Knowles Voltronics Trimmer Data](component-data-sources-knowles-trimmers.md) - Per-part Knowles catalog ranges packaged with the other trimmers
  - [Inductor Family Data](component-data-sources-inductor-families.md) - Wirewound chips below 10 nH and above 100 nH and catalog air-core coils, with their screen results (packaged with the chip catalog)
  - [Band Edges, Policy References and Design Citations](component-data-sources-band-edges.md) - U.S. amateur band edges from 47 CFR 97.301, the published norms behind the buildability thresholds, and the Y–Δ, capacitive-transformation and alignment references
- [Sample Output](sample-output.md) - Example outputs for all filter types
  - [Band-Pass Coupling](sample-output-bandpass-coupling.md) - Couplers, coupling advice and tank trimmers, tapped end coupling, and adjustable coupling
  - [Band Presets, Band-Pass Loss and Buildability Verdict](sample-output-presets-loss-and-verdict.md) - Preset headers, the loss block, and verdict examples
  - [Inductor Suggestions and Build Simulation](sample-output-inductors-and-build.md) - Inductor suggestion sections and build simulation output
- [Project Changelog](project-changelog.md) - The 3.1.0 entry, then the 3.0.0 release summary, known limits, and changes
  - [3.0.0, Continued](project-changelog-3.0.0-bandpass.md) - The rest of the 3.0.0 entry, from the band-pass response check on
  - [2.3.0 and Earlier](project-changelog-2.x.md) - Entries before 3.0.0
- [Testing Guide](testing.md) - Test suite documentation and coverage
- [Versions and Releases](release-process.md) - How version numbers are chosen, when they change, and how a release is made
- [Textual Wizard Patterns](textual-wizard-patterns.md) - Developer guide to wizard screen architecture

## Features

- **Filter Types**: Low-pass (Pi/T), High-pass (Pi/T), Band-pass (coupled resonators)
- **Response Types**: Butterworth, Chebyshev, Bessel
- **Standard Capacitor Values**: E12/E24/E96 with one stated choice rule per capacitor; the E-series sets values per decade, not tolerance. `--allow-sub-pf` also chooses values below 1 pF
- **Build Simulation**: The chosen parts (standard capacitors and inductor suggestions, or the calculated value where no part was chosen), optional part losses (Q), fixed tolerance cases, and optional repeatable extra random cases
- **Checked Band-Pass Results**: Top-coupled designs with a per-design response check rather than a blanket support claim
- **Inductor Suggestions**: One record for every inductor kind (toroid winding, air-core coil, chip inductor) with an error budget, and the reason a kind has no part; primary-sourced HF toroid windings, sourced catalog air-core coils (1.65–538 nH) and chip inductors (1.3 nH–8.2 µH), the catalog parts checked for SRF drift and worst case up to about 450 MHz, are offered, with what is and is not checked stated explicitly
- **Outputs**: Table (a short summary by default, the full report with `--detail full`), strict JSON, rectangular CSV, response data, ASCII plots, and generic SPICE decks (calculated values or chosen parts)
- **Interactive Wizard**: Guided design and build-simulation controls with safe export behavior
- **Web UI**: Local browser page with the CLI's output text, an SVG response graph, and byte-identical downloads (optional `web` dependencies)

## Requirements

- Python 3.11 or higher (3.11 through 3.14 are supported; see [Supported Python Versions](code-standards.md#supported-python-versions))
- `textual` library (for interactive TUI wizard)
- Optional `web` dependencies for the browser UI: FastAPI, uvicorn, Jinja2, and python-multipart (`uv sync --extra web`, or `pip install "rf-filter-calculator[web]"` for an installed package)
- The development dependency group supplies pytest, coverage, and Ruff

## Installation

Requires [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/EmDecay/rf-filter-calculator.git
cd rf-filter-calculator
uv sync
```

For the web UI, add the optional `web` extra; for development (pytest, Ruff), add the dev group:

```bash
uv sync --extra web
uv sync --group dev --extra web
```

Run the tool:

```bash
uv run filter-calc lowpass butterworth pi 10MHz   # command line
uv run filter-calc                                # interactive wizard
uv run filter-calc web                            # web UI at http://127.0.0.1:8765/
```
