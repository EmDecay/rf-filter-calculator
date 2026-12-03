"""Run the pre-feature revision and the working tree side by side and compare what they print.

While the concise default output is built, the table text of today's release must stay
available, byte for byte, as the full report, and every other document must not change at
all. This module pins that by running each command of a reviewed manifest twice, once with
``filter_lib`` from ``BASELINE_REVISION`` (extracted with ``git archive``) and once with the
working tree, each in a new process on the same interpreter, dependencies and environment.
Their standard output, standard error and exit status must be equal; nothing is stored, so
the two runs share whatever the platform's floating point does.

The check is temporary: it is removed once the concise output is the default and documented.

``uv run python -m tests.full_report_differential`` prints a unified diff for every manifest
command whose two runs differ.
"""

from __future__ import annotations

import difflib
import io
import os
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

# The ``main`` commit the concise-output work branches from (tagged v3.0.0).
BASELINE_REVISION = "702ce3cb84eeaab1b82804db0e99b209b1978975"
REPO_ROOT = Path(__file__).resolve().parents[1]
FETCH_COMMAND = f"git fetch origin {BASELINE_REVISION}"

# ``table`` is the text the full report must keep; the others must not change at all.
DOCUMENTS = (
    "table",
    "json",
    "csv",
    "values",
    "spice",
    "response-json",
    "response-csv",
)

# Run in each new process: ``filter_lib`` from the given folder and nowhere else, then the
# CLI's own entry point, exiting as the installed ``filter-calc`` script does
# (``sys.exit(main())``). Without the editable install's finder and path entry, a module the
# folder lacks fails to import instead of coming from the checkout; a ``filter_lib`` module
# found loaded from anywhere else afterwards is written to the violation file, so a
# comparison can never pass by running one tree, or a mix of two, twice. Build cases are
# measured in that one process (as the rest of the suite measures them), so the processes the
# suite already runs on every core do not start more.
_BOOTSTRAP = """
import sys
from pathlib import Path

root = Path(sys.argv[1])
violation = Path(sys.argv[2])
package = root / "filter_lib"
sys.argv = ["filter-calc", *sys.argv[3:]]
sys.meta_path[:] = [
    finder
    for finder in sys.meta_path
    if not getattr(finder, "__module__", "").startswith("__editable__")
]
sys.path[:] = [str(root), *(entry for entry in sys.path if not entry.startswith("__editable__"))]


def _outside(module):
    locations = [getattr(module, "__file__", None), *getattr(module, "__path__", [])]
    locations = [location for location in locations if location]
    return not locations or any(
        not Path(location).resolve().is_relative_to(package) for location in locations
    )


try:
    from filter_lib.shared import tolerance_screening

    tolerance_screening.MAX_CASE_WORKERS = 1
    from filter_lib.cli import main

    status = main()
finally:
    stray = sorted(
        name
        for name, module in list(sys.modules.items())
        if (name == "filter_lib" or name.startswith("filter_lib.")) and _outside(module)
    )
    if stray:
        violation.write_text(f"not loaded from {package}: {', '.join(stray)}")
raise SystemExit(status)
"""


@dataclass(frozen=True)
class Entry:
    """One manifest command.

    ``argv`` is what the baseline runs; ``document`` is ``table`` or one of the other
    documents; ``covers`` names the states it is there for; ``shows`` holds text that the
    baseline's standard output must contain, each the line or value that shows those states,
    and ``lacks`` text it must not contain (a state that is an absence), so a command that
    stops reaching its state is noticed.
    """

    argv: tuple[str, ...]
    document: str
    covers: str
    shows: tuple[str, ...]
    lacks: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return " ".join(self.argv)


def _entry(
    command: str, document: str, covers: str, *shows: str, lacks: tuple[str, ...] = ()
) -> Entry:
    return Entry(tuple(command.split()), document, covers, shows, lacks)


_BUILD_HEADING = "Build Simulation (chosen parts; simulated, not measured)"

MANIFEST: tuple[Entry, ...] = (
    # Ladders: low-pass and high-pass, Pi and T, every response type.
    _entry(
        "lowpass butterworth pi 10MHz -n 5",
        "table",
        "Butterworth low-pass Pi; parallel pairs; toroid suggestions",
        "Butterworth Pi Low-Pass Filter",
        "  Use:            47.00 pF || 150.00 pF",
        "  1. Toroid winding T68-2",
    ),
    _entry(
        "lp bw t 10MHz",
        "table",
        "low-pass T, default order",
        "Butterworth T Low-Pass Filter",
        "Order:               3",
    ),
    _entry(
        "hp bw t 10MHz -n 5",
        "table",
        "high-pass T",
        "Butterworth T High-Pass Filter",
    ),
    _entry(
        "hp ch -T pi -f 10MHz -r 0.5",
        "table",
        "Chebyshev ladder; high-pass Pi",
        "Chebyshev Pi High-Pass Filter",
        "Ripple:              0.5 dB",
    ),
    _entry(
        "lp bs t 10MHz -n 5",
        "table",
        "Bessel ladder",
        "Bessel T Low-Pass Filter",
    ),
    _entry(
        "lp ch pi 146MHz -n 5 -r 0.1",
        "table",
        "Chebyshev low-pass Pi; a single part; chip inductor suggestions",
        "Chebyshev Pi Low-Pass Filter",
        "  Use:            43.00 pF (-0.1%)",
        "  1. Chip inductor LQW15AN75NG80D  Murata LQW15AN_80, 0402 (1005) package",
    ),
    # Band presets.
    _entry(
        "lp bw pi --band 60m",
        "table",
        "ladder band preset with an Allocation row",
        "Allocation:          transmitting is allowed only in 5.3515 MHz to 5.3665 MHz",
        "Mask Check:",
    ),
    _entry(
        "hp bw t --band 40m",
        "table",
        "high-pass band preset",
        "Butterworth T High-Pass Filter",
        "Band Preset:         40m, 7 MHz to 7.3 MHz",
    ),
    _entry(
        "bp bw top --band 40m",
        "table",
        "band-pass band preset; tank trimmers (a fixed part plus a trimmer); parallel pairs",
        "Band Preset:         40m, 7 MHz to 7.3 MHz",
        "Shape Check:         Shape confirmed",
        "  Use:            220.00 pF + trimmer TM180 (see Tank Trimmers)",
        "  Use:            62.00 pF || 62.00 pF (+0.3%)",
        "Tank Trimmers",
    ),
    # Capacitor states.
    _entry(
        "lp bw pi 1kHz -e E96",
        "table",
        "a selected value whose tolerance is not sourced; an inductor with no suggestion",
        "  Tolerance not sourced (a part is not in the sourced table): chosen by nominal",
        "  No inductor suggestion qualifies:",
    ),
    _entry(
        "lp bw pi 5GHz -n 3",
        "table",
        "no part below 1 pF",
        "  Use:            none (below 1 pF; see warning)",
    ),
    _entry(
        "lp bw pi 5GHz -n 3 --allow-sub-pf",
        "table",
        "a selected fine-step part",
        "  600.00 fF is a fine-step value",
    ),
    _entry(
        "lp bw pi 10GHz -n 3 --allow-sub-pf",
        "table",
        "no part below 0.5 pF with --allow-sub-pf",
        "  Use:            none (below 0.5 pF; see warning)",
    ),
    _entry(
        "lp bw pi 10MHz -n 5 --no-match",
        "table",
        "--no-match",
        "Verdict: Buildability was not checked: part selection is turned off",
        '  Not checked: the capacitor parts, because "Standard capacitor values" is None',
    ),
    _entry(
        "lp bw pi 10MHz -n 5 --raw",
        "table",
        "--raw",
        "│ C1: 1.967263e-10 F     │ L1: 1.287591e-06 H     │",
    ),
    _entry(
        "bp bw top -f 14.175MHz -b 350kHz --raw --sim-build",
        "table",
        "--raw --sim-build",
        "│ Cp1: 1.858357e-10 F    │ L1: 5.614516e-07 H     │",
        _BUILD_HEADING,
    ),
    # Text plots.
    _entry(
        "lp bw pi 7.1MHz -n 5 --plot",
        "table",
        "--plot on a ladder",
        "Ideal Frequency Response (dB)",
        "Ideal Response Detail (0 to -6 dB)",
    ),
    _entry(
        "bp bw top -f 14.175MHz -b 350kHz --plot",
        "table",
        "--plot on a band-pass",
        "Simulated Response, ideal parts (dB): Butterworth, 3 resonators",
        "Simulated Response Detail (0 to -6 dB)",
    ),
    # Inductor suggestions.
    _entry(
        "lp bw pi 10MHz -n 5 --inductor-suggestions full",
        "table",
        "--inductor-suggestions full",
        "  2. Toroid winding T50-2  (mix 2, red/clear, 95 ppm/°C)",
        "  2. Chip inductor 1008CS-132XJRC  Coilcraft 1008CS, 1008 (2520) package",
    ),
    _entry(
        "bp ch top --band 2m -n 3 -r 0.1 --inductor-suggestions compact",
        "table",
        "--inductor-suggestions compact",
        "  1. Air coil 1812SMS-56NGLC (Coilcraft)   56.00 nH at 149.4 MHz   ±2%",
    ),
    _entry(
        "lp bw pi 10MHz --inductor-suggestions none",
        "table",
        "--inductor-suggestions none",
        '  Not checked: the inductor parts, because "Inductor suggestions (table detail)"',
        "Inductors: no standard values; use the calculated value.",
    ),
    # Band-pass part realizations.
    _entry(
        "bp ch top --band 2m -n 3 -r 0.1",
        "table",
        "air-coil suggestions; capacitor Ts; tanks beside Ts with a net-positive plain part",
        "  1. Air-core coil 1812SMS-56NGLC  Coilcraft Midi Spring",
        "  Use:            capacitor T,",
        "  No trimmer:     4.70 pF || 9.10 pF (-0.8%)",
        "  Note: Beside a capacitor T, a part without a trimmer is for",
    ),
    _entry(
        "bp bw top -f 500MHz -b 10MHz",
        "table",
        "tapped ends (auto); capacitor Ts; trimmer alone; a net-positive plain part",
        "End Coupling:        Tapped capacitors at both ends",
        "  Use:            2.70 pF (the tapped pair: Ce_in1 2.70 pF and Ce_in2 15.00 pF;",
        "  Use:            trimmer AT 2320G-0 alone (see Tank Trimmers)",
        "  Note: Beside a capacitor T, a part without a trimmer is for 1.44 pF: the",
        "  No trimmer:     1.50 pF (+3.9%)",
    ),
    _entry(
        "bp ch top --band 2m -n 3 -r 0.1 --coupler-parts adjustable-tee",
        "table",
        "adjustable capacitor T",
        "  Use:            adjustable capacitor T, 2.00 pF arms, trimmer alone to ground",
        "Adjustable Coupling",
    ),
    _entry(
        "bp ch top --band 70cm -n 3 -r 0.1 --end-coupling adjustable-tapped",
        "table",
        "adjustable tapped ends",
        "  Use:            2.70 pF (the adjustable tapped end: Ce_in2 is trimmer",
        "  Use:            trimmer BFC280820508 alone (the adjustable tapped end with",
    ),
    _entry(
        "bp ch top -f 4.35GHz -b 100MHz -r 0.1 --end-coupling tapped",
        "table",
        "a tapped end with no pair; a tank beside a T with nothing left; "
        "a part below 0.5 pF; coupling advice with no value advised",
        "  Use:            none: no catalogued pair of parts fits the calculated tapped",
        "  Use:            none (nothing is left beside the capacitor T)",
        "  Use:            none (below 0.5 pF; see warning)",
        "  catalogued parts of 1 pF or more with a built-in inductor suggestion, so no tank",
    ),
    _entry(
        "bp bw top -f 20kHz -b 1kHz -n 2 --coupler-parts tee",
        "table",
        "a capacitor T asked for that fell back to the direct part",
        '  Note: The capacitor T asked for ("Coupler parts" Capacitor T) is not possible:',
    ),
    _entry(
        "bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --coupler-parts direct",
        "table",
        "coupling advice with an advised value",
        'Rerun with "Resonator inductance" set to 21 nH (--tank-inductance 21nH). Recalculated',
    ),
    # Band-pass checks and the resonator Q.
    _entry(
        "bp bw top -f 14MHz -b 4MHz",
        "table",
        "above the tested range (a design warning in the table)",
        "Response Check:      Not checked: passband shape.",
        "  ⚠ Fractional bandwidth 28.6% is above the 25% this design method was tested up to.",
    ),
    _entry(
        "bp ch top -f 10MHz -b 1.5MHz -n 5 -r 0.5",
        "table",
        "a response check not confirmed",
        "Response Check:      Passband shape not confirmed: shape error 0.34 dB (limit 0.30 dB)",
    ),
    _entry(
        "bp bw top -f 14.175MHz -b 350kHz --qu 200",
        "table",
        "resonator Q given",
        "Your Qu: 200",
        "  Qu=200:  Cohn estimate 3.52 dB, circuit simulation 3.50 dB",
    ),
    # Build simulations.
    _entry(
        "lp bw pi 10MHz -n 5 --sim-build",
        "table",
        "a ladder build where every check passed",
        "Verdict: Can be built with catalogued parts; every check the calculator runs passed",
        _BUILD_HEADING,
        "  -3 dB cutoff:            9.298 / 9.698 / 10.04 / 10.4 / 10.92 MHz",
    ),
    _entry(
        "hp ch t 450MHz -n 9 -r 3 --sim-build",
        "table",
        "a high-pass build with chip inductors' parasitic model; missed limits",
        "  Missed limit: a single passband in the build simulation: in 18 of the 21",
        "  L1: 22.00 nH, chip inductor LQW15AN22NG80D, plus 56.89 fF self-capacitance",
        "  allowances; results outside it are predicted with the parasitic model, not qualified.",
    ),
    _entry(
        "bp bw top --band 40m --sim-build --analysis-points 51",
        "table",
        "a band-pass build with retuned trimmers; a missed limit",
        "  Missed limit: how far the passband moves in the build simulation: in 2 of the",
        "  retuned for that case; every trimmer reached its setting in every case.",
        "Spread after retuning the trimmers in each case:",
    ),
    _entry(
        "bp bw top --band 40m --sim-build --build-inductors calculated --analysis-points 51",
        "table",
        "--build-inductors calculated",
        "The tanks are sized for toroid winding T68-2, the first inductor suggestion; the build\n"
        "  uses the calculated inductance, so its trimmers may not reach every setting.",
        "  L1:     1.11 µH, calculated value used (inductor suggestions not used)",
    ),
    _entry(
        "bp bw top --band 40m --sim-build --build-inductors chip --analysis-points 51",
        "table",
        "a forced inductor kind that differs from the one the tanks are sized for",
        "The tanks are sized for toroid winding T68-2, the first inductor suggestion; the build\n"
        "  uses chip inductor 1008CS-122XGRC, so its trimmers may not reach every setting.",
        "  L1:     1.20 µH, chip inductor 1008CS-122XGRC, plus 338.07 fF self-capacitance",
    ),
    # Every other document (they must not change at all).
    _entry(
        "lp bw pi 10MHz --format json",
        "json",
        "JSON of a low-pass Pi (two capacitors, one inductor) without a build",
        '"cutoff_frequency_hz"',
        '"topology": "pi"',
        '"name": "C2"',
        '"inductor_suggestions"',
        lacks=('"tolerance_analysis"', '"name": "L2"'),
    ),
    _entry(
        "bp bw top --band 40m --sim-build --analysis-points 51 --format json",
        "json",
        "JSON of a band-pass build with retuned trimmers",
        '"center_frequency_hz"',
        '"trimmers_retuned_in_each_case": true',
        '"buildability": {',
    ),
    _entry(
        "bp ch top --band 2m -n 3 -r 0.1 --inductor-suggestions none --format json",
        "json",
        "JSON of a band-pass preset with --inductor-suggestions none",
        '"center_frequency_hz"',
        '"band_preset": {',
        '    "inductors": [\n      {\n        "name": "L1",\n        "value_henries": ',
        lacks=('"inductor_suggestions"',),
    ),
    _entry(
        "bp bw top -f 500MHz -b 10MHz --format csv",
        "csv",
        "CSV of a band-pass with tapped ends and capacitor Ts",
        "Ce_in1,3.69,pF,",
        ",tapped_end,",
        ',tee,"capacitor T, 2.40 pF arms, 62',
    ),
    _entry(
        "lp bw pi 10MHz -n 5 -q",
        "values",
        "values only",
        "C1: 196.73 pF\nC2: 636.62 pF\nC3: 196.73 pF\nL1: 1.29 µH\nL2: 1.29 µH\n",
        lacks=("Verdict",),
    ),
    _entry(
        "lp bw pi 10MHz -n 5 -q --raw",
        "values",
        "values only with --raw",
        "C1: 1.967263e-10 F\nC2: 6.366198e-10 F\nC3: 1.967263e-10 F\n"
        "L1: 1.287591e-06 H\nL2: 1.287591e-06 H\n",
        lacks=("Verdict",),
    ),
    _entry(
        "bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --format spice --spice-realization calculated",
        "spice",
        "the calculated-values SPICE deck",
        "* values: calculated, lossless (exact)",
    ),
    _entry(
        "bp ch top --band 2m -n 3 -r 0.1 --format spice --spice-realization chosen-parts",
        "spice",
        "the chosen-parts SPICE deck",
        "* values: chosen parts (nominal-build)",
        "CSTRAY_",
    ),
    _entry(
        "bp bw top -f 14.175MHz -b 350kHz --plot-data json",
        "response-json",
        "response data as JSON",
        '  "filter": {',
        '  "data": [',
        lacks=('"components"',),
    ),
    _entry(
        "lp bw pi 10MHz --plot-data csv",
        "response-csv",
        "response data as CSV",
        "frequency_hz,magnitude_db\n1000000.0,0.00",
    ),
)


def candidate_argv(entry: Entry) -> tuple[str, ...]:
    """What the working tree is run with for ``entry``: a table asks for the full report
    (``--detail full``), every other document runs the baseline's own command."""
    if entry.document == "table":
        return (*entry.argv, "--detail", "full")
    return entry.argv


@dataclass(frozen=True)
class Run:
    """What one process printed and how it exited."""

    stdout: bytes
    stderr: bytes
    status: int


def _environment() -> dict[str, str]:
    """This process's environment without Python's own settings (``PYTHONPATH``, and
    diagnostics such as ``PYTHONVERBOSE`` that would print the two trees' paths), with UTF-8
    output."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    environment["PYTHONIOENCODING"] = "utf-8"
    return environment


def run_cli(
    source_root: Path, argv: tuple[str, ...] | list[str], *, pycache_prefix: Path | None = None
) -> Run:
    """Run ``filter-calc *argv`` with ``filter_lib`` from ``source_root`` in a new process.

    The process uses this interpreter, its installed dependencies and this environment, and
    starts in an empty folder of its own. Its bytecode goes to ``pycache_prefix`` (a new
    folder when ``None``), never to or from the trees' own caches: a cache written before an
    edit of the same size within the same second would otherwise run the old code. Give one
    new folder per session to compile each tree once.
    """
    root = Path(source_root).resolve()
    with tempfile.TemporaryDirectory() as folder:
        prefix = pycache_prefix if pycache_prefix is not None else Path(folder) / "pycache"
        violation = Path(folder) / "wrong-tree"
        completed = subprocess.run(
            [
                sys.executable,
                *("-X", f"pycache_prefix={prefix}"),
                *("-c", _BOOTSTRAP, str(root), str(violation), *argv),
            ],
            cwd=folder,
            env=_environment(),
            capture_output=True,
            timeout=600,
            check=False,
        )
        if violation.exists():
            error = completed.stderr.decode("utf-8", "replace")
            raise RuntimeError(f"{violation.read_text()}\n{error}")
    return Run(completed.stdout, completed.stderr, completed.returncode)


def baseline_problem() -> str | None:
    """Why the baseline revision cannot be extracted here, or ``None`` when it can."""
    found = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "cat-file", "-e", f"{BASELINE_REVISION}^{{commit}}"],
        capture_output=True,
        check=False,
    )
    if found.returncode == 0:
        return None
    return (
        f"The baseline revision {BASELINE_REVISION} is not in this repository's object store "
        f"(a shallow clone?). Fetch it with: {FETCH_COMMAND}"
    )


def extract_baseline(destination: Path) -> Path:
    """Extract the baseline revision's ``filter_lib`` into ``destination``; return the root."""
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", "--format=zip", BASELINE_REVISION, "filter_lib"],
        capture_output=True,
        check=True,
    )
    with zipfile.ZipFile(io.BytesIO(archive.stdout)) as tree:
        tree.extractall(destination)
    return destination


def _text_lines(data: bytes) -> list[str]:
    return data.decode("utf-8", "replace").splitlines(keepends=True)


def describe_difference(baseline: Run, candidate: Run) -> str:
    """A unified diff of each stream that differs and the two exit statuses if they do;
    empty when the runs are equal."""
    parts: list[str] = []
    for label, old, new in (
        ("standard output", baseline.stdout, candidate.stdout),
        ("standard error", baseline.stderr, candidate.stderr),
    ):
        if old == new:
            continue
        diff = list(
            difflib.unified_diff(
                _text_lines(old),
                _text_lines(new),
                fromfile=f"baseline {label}",
                tofile=f"working tree {label}",
            )
        )
        parts.extend(diff or [f"{label}: the bytes differ, the decoded text does not\n"])
        if diff and not diff[-1].endswith("\n"):
            parts.append("\n")
    if baseline.status != candidate.status:
        parts.append(f"exit status: baseline {baseline.status}, working tree {candidate.status}\n")
    return "".join(parts)


def unmet_conditions(entry: Entry, baseline: Run) -> list[str]:
    """Why the baseline's run does not show the state ``entry`` is there for: it failed, or a
    text of ``entry.shows`` is missing, or one of ``entry.lacks`` is present. Empty when met."""
    if baseline.status != 0:
        error = baseline.stderr.decode("utf-8", "replace")
        return [f"the baseline exited with status {baseline.status}:\n{error}"]
    # Lines end in "\n" in every text below, whatever the platform's line ending.
    stdout = baseline.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    return [
        f"the baseline does not show {text!r}" for text in entry.shows if text not in stdout
    ] + [f"the baseline shows {text!r}" for text in entry.lacks if text in stdout]


def _compare(root: Path, entry: Entry, pycache_prefix: Path) -> str:
    baseline = run_cli(root, entry.argv, pycache_prefix=pycache_prefix)
    candidate = run_cli(REPO_ROOT, candidate_argv(entry), pycache_prefix=pycache_prefix)
    report = describe_difference(baseline, candidate)
    return report + "".join(f"{text}\n" for text in unmet_conditions(entry, baseline))


def main() -> int:
    problem = baseline_problem()
    if problem is not None:
        print(problem, file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as folder:
        root = extract_baseline(Path(folder) / "baseline")
        prefix = Path(folder) / "pycache"
        with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
            reports = list(pool.map(lambda entry: _compare(root, entry, prefix), MANIFEST))
    differing = 0
    for entry, report in zip(MANIFEST, reports):
        if report:
            differing += 1
            print(f"=== filter-calc {entry.id}\n{report}")
    print(f"{differing} of {len(MANIFEST)} commands differ.")
    return 1 if differing else 0


if __name__ == "__main__":
    sys.exit(main())
