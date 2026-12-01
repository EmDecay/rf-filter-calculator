"""Every document of each newer design path is the same from the CLI, the web and the wizard.

One design per path: a band preset, a capacitor-T coupler, tapped ends, an adjustable T,
adjustable tapped ends with the build, and the build with each inductor's stated Q. For each,
the CLI document is compared byte for byte with the web as a browser gets it (the result is
shown, then each download posts the result's own snapshot form) and with the wizard's saved
JSON and CSV. One wizard save goes through the mounted results screen's Save button.

The web form is the page's own defaults with the design's fields, as a browser submits it; the
wizard state is the design's fields. The capacitor-T and tapped-end paths are reached by Auto
(their forced choices have tests of their own).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import pytest

pytest.importorskip("fastapi")

from filter_lib.design import band_from_edges, design  # noqa: E402
from filter_lib.web.form_parsing import form_defaults  # noqa: E402
from filter_lib.wizard.calculation_handler import calculate_and_format  # noqa: E402
from filter_lib.wizard.export_formatting import (  # noqa: E402
    format_component_csv,
    format_component_json,
)
from filter_lib.wizard.state import FilterState  # noqa: E402
from filter_lib.wizard.state_design_inputs import CSV_WITH_BUILD_MESSAGE  # noqa: E402
from tests.cli_parity_helpers import cli_stdout  # noqa: E402
from tests.test_web_option_alignment import _snapshot  # noqa: E402
from tests.web_helpers import HTMX, output_text, web_client  # noqa: E402

E24 = ("-e", "E24")
# Documents of the chosen parts: they take the E-series and the part options.
PART_DOCUMENTS = {
    "json": ("--format", "json"),
    "csv": ("--format", "csv"),
    "spice-nominal": ("--format", "spice", "--spice-realization", "nominal-build"),
    "table": (),
}
# Documents of the calculated design: the design inputs only.
DESIGN_DOCUMENTS = {
    "spice-exact": ("--format", "spice", "--spice-realization", "exact"),
    "response-json": ("--plot-data", "json"),
    "response-csv": ("--plot-data", "csv"),
}
DOWNLOADS = ["json", "csv", "spice-nominal", *DESIGN_DOCUMENTS]
STATED = ("--inductor-q", "stated")
# The build with fewer sweep points, so the built paths stay quick.
BUILD = ("--sim-build", "--analysis-points", "101")
WEB_BUILD = dict(sim_build="on", build_grid_points="101")
WIZARD_BUILD = dict(build_analysis_enabled=True, build_grid_points=101)


@dataclass(frozen=True)
class Path:
    category: str
    # The design inputs (every document) and the part options (part documents only).
    design: tuple[str, ...]
    web: dict
    wizard: dict
    parts: tuple[str, ...] = ()
    # The flags each part document adds (the build and the stated Q reach only the documents
    # they apply to; the others leave them out, as the surfaces do).
    extra: dict = field(default_factory=dict)

    def argv(self, document: str) -> tuple[str, ...]:
        if document in DESIGN_DOCUMENTS:
            return (*self.design, *DESIGN_DOCUMENTS[document])
        flags = (*PART_DOCUMENTS[document], *self.extra.get(document, ()))
        return (*self.design, *E24, *self.parts, *flags)

    def form(self) -> dict:
        return {**form_defaults(self.category), **self.web}

    def state(self) -> FilterState:
        return FilterState(category=self.category, eseries="E24", **self.wizard)


def _bandpass(**fields) -> dict:
    return dict(filter_type="chebyshev", topology="top", order=3, ripple_db=0.1, **fields)


EDGES_430_440 = dict(
    zip(("frequency_hz", "bandwidth_hz"), band_from_edges(430e6, 440e6), strict=True),
    requested_f_low_hz=430e6,
    requested_f_high_hz=440e6,
)
WEB_430_440 = dict(band_spec="edges", f_low="430MHz", f_high="440MHz")
BP3 = ("-n", "3", "-r", "0.1")
WEB_BP3 = dict(filter_type="chebyshev", resonators="3", ripple="0.1")

PATHS = {
    "band-preset": Path(
        "highpass",
        ("hp", "ch", "pi", "--band", "6m", "-n", "5", "-r", "0.1"),
        dict(filter_type="chebyshev", topology="pi", band="6m", components="5", ripple="0.1"),
        dict(filter_type="chebyshev", topology="pi", band="6m", order=5, ripple_db=0.1),
    ),
    "capacitor-tee": Path(
        "bandpass",
        ("bp", "ch", "top", "--band", "2m", *BP3),
        dict(WEB_BP3, band="2m"),
        _bandpass(band="2m"),
    ),
    "tapped-ends": Path(
        "bandpass",
        ("bp", "ch", "top", "--fl", "430MHz", "--fh", "440MHz", *BP3),
        dict(WEB_BP3, **WEB_430_440),
        _bandpass(**EDGES_430_440),
    ),
    "adjustable-tee": Path(
        "bandpass",
        ("bp", "ch", "top", "-f", "144MHz", "-b", "5MHz", *BP3),
        dict(WEB_BP3, frequency="144MHz", bandwidth="5MHz", coupler_parts="adjustable-tee"),
        _bandpass(frequency_hz=144e6, bandwidth_hz=5e6, coupler_parts="adjustable-tee"),
        parts=("--coupler-parts", "adjustable-tee"),
    ),
    # End coupling is a design input: every document carries it, the calculated ones too.
    "adjustable-tapped-ends-built": Path(
        "bandpass",
        (
            *("bp", "ch", "top", "--fl", "430MHz", "--fh", "440MHz", *BP3),
            *("--end-coupling", "adjustable-tapped"),
        ),
        dict(WEB_BP3, **WEB_430_440, end_coupling="adjustable-tapped", **WEB_BUILD),
        _bandpass(**EDGES_430_440, end_coupling="adjustable-tapped", **WIZARD_BUILD),
        extra={"json": BUILD, "table": BUILD},
    ),
    # The design JSON and the table carry the build with the stated Q; the chosen-parts deck
    # takes the stated Q without the build; the CSV and the calculated documents leave both out.
    "stated-inductor-q": Path(
        "bandpass",
        ("bp", "ch", "top", "--band", "2m", *BP3),
        dict(WEB_BP3, band="2m", **WEB_BUILD, build_inductor_q_mode="stated"),
        _bandpass(band="2m", **WIZARD_BUILD, build_inductor_q_mode="stated"),
        extra={"json": (*BUILD, *STATED), "table": (*BUILD, *STATED), "spice-nominal": STATED},
    ),
}
IDS = list(PATHS)

# Each CLI document and web result once per worker: several tests read the same one.
_CLI: dict[tuple[str, str], str] = {}
_VIEWS: dict[str, str] = {}


def _cli(monkeypatch, capsys, name: str, document: str) -> str:
    key = (name, document)
    if key not in _CLI:
        _CLI[key] = cli_stdout(monkeypatch, capsys, *PATHS[name].argv(document))
    return _CLI[key]


def _view(client, name: str) -> str:
    """The result fragment the page shows after Calculate."""
    if name not in _VIEWS:
        path = PATHS[name]
        response = client.post(f"/design/{path.category}", data=path.form(), headers=HTMX)
        assert response.status_code == 200, response.text
        _VIEWS[name] = response.text
    return _VIEWS[name]


@pytest.fixture(scope="module")
def client():
    with web_client() as test_client:
        yield test_client


@pytest.mark.parametrize("document", DOWNLOADS)
@pytest.mark.parametrize("name", IDS)
def test_each_download_of_the_result_shown_is_the_cli_document(
    monkeypatch, capsys, client, name, document
):
    """The download buttons post the snapshot of the inputs the result was calculated from."""
    path = PATHS[name]
    expected = _cli(monkeypatch, capsys, name, document)
    snapshot = _snapshot(_view(client, name))

    response = client.post(f"/export/{path.category}/{document}", data=snapshot)

    assert response.status_code == 200, response.text
    assert response.content.decode() == expected


@pytest.mark.parametrize("name", IDS)
def test_the_design_json_route_is_the_cli_document(monkeypatch, capsys, client, name):
    path = PATHS[name]
    expected = _cli(monkeypatch, capsys, name, "json")

    response = client.post(f"/api/design/{path.category}", data=path.form())

    assert response.status_code == 200, response.text
    assert response.content.decode() == expected


@pytest.mark.parametrize("name", IDS)
def test_the_web_result_is_the_cli_table(monkeypatch, capsys, client, name):
    expected = _cli(monkeypatch, capsys, name, "table")

    assert output_text(_view(client, name)) + "\n" == expected


def _saved(state: FilterState, document: str) -> str:
    """The file the wizard saves: the result is calculated and published as the results screen
    does, then a saved document that needs a design of its own gets one, as Save does."""
    revision = state.begin_calculation()
    outcome = calculate_and_format(state)
    assert outcome.succeeded, outcome.error
    assert state.publish_success(
        revision, outcome.output_text, outcome.result, outcome.build_analysis, outcome.design
    )
    if state.document_refusal(document) is None and state.needs_own_design(document):
        state.document_designs[document] = design(state.document_request(document))
    return (format_component_json if document == "json" else format_component_csv)(state)


# The wizard refuses a CSV while the build is ticked, as the CLI refuses --format csv with
# --sim-build; the web's CSV download leaves the build out instead.
BUILT_PATHS = [name for name in IDS if "json" in PATHS[name].extra]
WIZARD_SAVES = [
    (name, document)
    for name in IDS
    for document in ("json", "csv")
    if not (document == "csv" and name in BUILT_PATHS)
]


@pytest.mark.parametrize(("name", "document"), WIZARD_SAVES)
def test_each_wizard_save_is_the_cli_document(monkeypatch, capsys, name, document):
    expected = _cli(monkeypatch, capsys, name, document)

    assert _saved(PATHS[name].state(), document) == expected


@pytest.mark.parametrize("name", BUILT_PATHS)
def test_the_wizard_refuses_a_csv_with_the_build_ticked(name):
    with pytest.raises(ValueError, match=re.escape(CSV_WITH_BUILD_MESSAGE)):
        _saved(PATHS[name].state(), "csv")


def test_the_wizard_s_save_button_writes_the_cli_document(monkeypatch, capsys, tmp_path):
    """Through the mounted results screen: show the result, choose JSON, press Save."""
    from tests.test_wizard_json_save_design import _save_json

    name = "adjustable-tapped-ends-built"
    expected = _cli(monkeypatch, capsys, name, "json")
    monkeypatch.chdir(tmp_path)

    notices = _save_json(PATHS[name].state())

    [saved] = list(tmp_path.glob("bandpass-*.json"))
    assert saved.read_text(encoding="utf-8") == expected
    assert notices[-1][1].startswith("Saved to ")


def test_each_path_takes_its_new_route(monkeypatch, capsys):
    """The designs exercise what they are named after, so a parity pass is not vacuous."""

    def data(name: str) -> dict:
        return json.loads(_cli(monkeypatch, capsys, name, "json"))

    assert data("band-preset")["band_preset"]["name"] == "6m"
    tee = data("capacitor-tee")["components"]["coupling_capacitors"]
    assert {row["coupler_parts"]["used"] for row in tee} == {"tee"}
    tapped = data("tapped-ends")["end_coupling"]
    assert (tapped["input"], tapped["output"]) == ("tapped", "tapped")
    adjustable = data("adjustable-tee")["components"]["coupling_capacitors"]
    assert {row["coupler_parts"]["used"] for row in adjustable} == {"adjustable-tee"}
    ends = data("adjustable-tapped-ends-built")
    assert ends["end_coupling"]["requested"] == "adjustable-tapped"
    rows = ends["components"]["end_coupling_capacitors"]
    assert rows and all("adjustable" in row["end_parts"] for row in rows)
    assert ends["tolerance_analysis"]["cases"]
    model = data("stated-inductor-q")["build_model"]
    assert model["inductor_q_mode"] == "stated"
