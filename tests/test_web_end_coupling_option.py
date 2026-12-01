"""The web "End coupling" choice: page, parsing, refusals, and CLI parity.

The choice maps onto ``DesignRequest.end_coupling``. It is a design input (it changes the
calculated design), so every output and every download of a band-pass design uses it, each
byte-identical to ``filter-calc bp ... --end-coupling <choice>``; no output disables or
refuses it. Only band-pass filters have end couplers: the ladder forms do not offer the
choice, and a ladder request that carries it, Auto included, is refused with the request's
message (the ladder commands have no such flag).
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("fastapi")

from markupsafe import escape  # noqa: E402

from filter_lib.design.end_coupling_option_inputs import (  # noqa: E402
    END_COUPLING_BANDPASS_ONLY_MESSAGE,
    END_COUPLING_HELP,
    END_COUPLING_LABEL,
    END_COUPLING_OPTION_CHOICES,
)
from filter_lib.design.option_applicability import OPTIONS  # noqa: E402
from filter_lib.shared.end_coupling import (  # noqa: E402
    DEFAULT_END_COUPLING,
    END_COUPLING_CHOICES,
)
from filter_lib.web.form_parsing import form_defaults, parse_design_form  # noqa: E402
from filter_lib.web.option_states import OPTION_STATES_JSON  # noqa: E402
from filter_lib.web.routes_export import EXPORT_KINDS  # noqa: E402
from tests.cli_parity_helpers import cli_stderr, cli_stdout  # noqa: E402
from tests.web_helpers import HTMX, output_text, web_client  # noqa: E402

# A 20 m band-pass whose ends are series under Auto: Tapped capacitors changes the design.
HF = (
    {
        "filter_type": "chebyshev",
        "frequency": "14.2MHz",
        "bandwidth": "350kHz",
        "resonators": "3",
        "ripple": "0.1",
    },
    ("bp", "ch", "top", "-f", "14.2MHz", "-b", "350kHz", "-n", "3", "-r", "0.1"),
    "tapped",
)
# A 70 cm band-pass whose series end capacitors would be below 1 pF, so Auto taps both
# ends: Series capacitor changes the design.
UHF = (
    {
        "filter_type": "chebyshev",
        "band_spec": "edges",
        "f_low": "432MHz",
        "f_high": "434MHz",
        "resonators": "3",
        "ripple": "0.1",
    },
    ("bp", "ch", "top", "--fl", "432MHz", "--fh", "434MHz", "-n", "3", "-r", "0.1"),
    "series",
)
# The same 70 cm band-pass with adjustable tapped ends: each part to ground with a trimmer.
UHF_ADJUSTABLE = (UHF[0], UHF[1], "adjustable-tapped")
DESIGNS = {"hf-tapped": HF, "uhf-series": UHF, "uhf-adjustable": UHF_ADJUSTABLE}
LADDERS = {
    "lowpass": {"filter_type": "butterworth", "topology": "pi", "frequency": "10MHz"},
    "highpass": {"filter_type": "butterworth", "topology": "t", "frequency": "10MHz"},
}
# The CLI flags of each download; every one carries the end coupling (spec section 16).
EXPORT_FLAGS = {
    "json": ("--format", "json"),
    "csv": ("--format", "csv"),
    "spice-nominal": ("--format", "spice", "--spice-realization", "nominal-build"),
    "spice-exact": ("--format", "spice", "--spice-realization", "exact"),
    "response-json": ("--plot-data", "json"),
    "response-csv": ("--plot-data", "csv"),
}


@pytest.fixture(scope="module")
def client():
    with web_client() as test_client:
        yield test_client


def _flag(mode: str) -> tuple[str, str]:
    return ("--end-coupling", mode)


# The page -------------------------------------------------------------------------------


def test_only_the_bandpass_form_offers_the_choice_starting_at_auto(client):
    page = client.get("/?category=bandpass").text

    for value, label in END_COUPLING_OPTION_CHOICES:
        checked = " checked" if value == DEFAULT_END_COUPLING else ""
        # No data-option: no output disables a design input.
        assert f'name="end_coupling" value="{value}"{checked}>' in page, value
        assert f"<span>{label}</span>" in page
    assert f'id="f-end_coupling-label">{END_COUPLING_LABEL}</span>' in page
    assert str(escape(END_COUPLING_HELP)) in page
    # In the design fields, after the source and load impedance it connects.
    assert (
        page.index('name="impedance"')
        < page.index('name="end_coupling"')
        < page.index("Resonators and losses")
        < page.index('name="eseries"')
    )
    for category in LADDERS:
        assert not re.search(r'name="end_coupling"', client.get(f"/?category={category}").text)


def test_the_option_table_never_disables_it():
    """A design input is not one of the rule's options, so the page's table never names it."""
    assert "end_coupling" not in OPTIONS
    assert "end_coupling" not in OPTION_STATES_JSON


def test_only_the_fresh_bandpass_form_has_the_default():
    assert form_defaults("bandpass")["end_coupling"] == DEFAULT_END_COUPLING
    for category in LADDERS:
        assert "end_coupling" not in form_defaults(category)


# Parsing --------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", END_COUPLING_CHOICES)
def test_the_choice_maps_onto_the_design_request(mode):
    fields = HF[0]
    assert parse_design_form("bandpass", fields).request.end_coupling == DEFAULT_END_COUPLING

    request = parse_design_form("bandpass", {**fields, "end_coupling": mode}).request

    assert request.end_coupling == mode


def test_an_unknown_choice_is_refused_with_the_label():
    with pytest.raises(
        ValueError, match="^End coupling must be one of: auto, series, tapped, adjustable-tapped$"
    ):
        parse_design_form("bandpass", {**HF[0], "end_coupling": "shunt"})


# Ladders have no end couplers -----------------------------------------------------------


@pytest.mark.parametrize("category", list(LADDERS))
def test_a_ladder_form_with_the_choice_is_refused_with_the_request_message(
    monkeypatch, capsys, client, category
):
    sent = {**LADDERS[category], "end_coupling": "series"}

    response = client.post(f"/design/{category}", data=sent, headers=HTMX)

    assert response.status_code == 400
    message = escape(END_COUPLING_BANDPASS_ONLY_MESSAGE)
    assert f'<p class="notice__message">{message}</p>' in response.text
    # The ladder commands have no such option.
    assert "error:" in cli_stderr(monkeypatch, capsys, "lp", "bw", "pi", "10MHz", *_flag("series"))


@pytest.mark.parametrize("mode", END_COUPLING_CHOICES)
@pytest.mark.parametrize(
    "path", ["/api/design/lowpass", "/api/design/highpass", "/export/lowpass/json"]
)
def test_a_ladder_request_carrying_the_field_is_refused_even_at_auto(client, path, mode):
    category = path.split("/")[-2] if path.startswith("/export") else path.split("/")[-1]

    response = client.post(path, data={**LADDERS[category], "end_coupling": mode})

    assert (response.status_code, response.json()) == (
        400,
        {"error": END_COUPLING_BANDPASS_ONLY_MESSAGE},
    )


# Documents ------------------------------------------------------------------------------


@pytest.mark.parametrize("design", list(DESIGNS))
def test_the_choice_changes_the_design(monkeypatch, capsys, design):
    """So the parity tests below notice a dropped choice. Adjustable tapped ends keep auto's
    tapped design (the values only are the same) and change its parts (the table)."""
    _fields, argv, mode = DESIGNS[design]
    shown = () if mode == "adjustable-tapped" else ("-q",)

    chosen = cli_stdout(monkeypatch, capsys, *argv, *_flag(mode), *shown)

    assert chosen != cli_stdout(monkeypatch, capsys, *argv, *shown)


@pytest.mark.parametrize("design", list(DESIGNS))
def test_table_is_the_cli_output(monkeypatch, capsys, client, design):
    fields, argv, mode = DESIGNS[design]
    expected = cli_stdout(monkeypatch, capsys, *argv, *_flag(mode))

    response = client.post("/design/bandpass", data={**fields, "end_coupling": mode}, headers=HTMX)

    assert response.status_code == 200
    assert output_text(response.text) + "\n" == expected


@pytest.mark.parametrize("design", list(DESIGNS))
def test_the_design_json_route_is_the_cli_output(monkeypatch, capsys, client, design):
    fields, argv, mode = DESIGNS[design]
    expected = cli_stdout(monkeypatch, capsys, *argv, *_flag(mode), "--format", "json")

    response = client.post("/api/design/bandpass", data={**fields, "end_coupling": mode})

    assert response.status_code == 200
    assert response.text == expected


def test_every_download_kind_is_listed():
    assert set(EXPORT_FLAGS) == set(EXPORT_KINDS)


@pytest.mark.parametrize("design", list(DESIGNS))
@pytest.mark.parametrize("kind", list(EXPORT_FLAGS))
def test_every_download_uses_the_choice(monkeypatch, capsys, client, kind, design):
    """Including the calculated-values deck and the response data, which leave the part
    options out: the end coupling changes the calculated design itself."""
    fields, argv, mode = DESIGNS[design]
    expected = cli_stdout(monkeypatch, capsys, *argv, *EXPORT_FLAGS[kind], *_flag(mode))

    response = client.post(f"/export/bandpass/{kind}", data={**fields, "end_coupling": mode})

    assert response.status_code == 200
    assert response.content.decode() == expected


@pytest.mark.parametrize(
    "fields, flags",
    [
        ({"output_format": "quiet"}, ("-q",)),
        ({"eseries": "none"}, ("--no-match",)),
        ({"raw": "on"}, ("--raw",)),
        ({"output_format": "csv"}, ("--format", "csv")),
    ],
    ids=["values-only", "no-match", "raw", "csv"],
)
def test_outputs_without_standard_values_use_it_too(monkeypatch, capsys, client, fields, flags):
    """Unlike the part options, nothing refuses it: these outputs show the calculated design."""
    design_fields, argv, mode = HF
    expected = cli_stdout(monkeypatch, capsys, *argv, *flags, *_flag(mode))

    sent = {**design_fields, **fields, "end_coupling": mode}
    response = client.post("/design/bandpass", data=sent, headers=HTMX)

    assert response.status_code == 200
    assert output_text(response.text) + "\n" == expected
