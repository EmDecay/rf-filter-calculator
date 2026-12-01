"""The web "Coupler parts" choice: page, parsing, refusals, and CLI parity.

The choice maps onto ``DesignRequest.coupler_parts``; every document it changes must be
byte-identical to ``filter-calc bp ... --coupler-parts <choice>``, and every document it
cannot change must equal the CLI's output without it. Only band-pass filters have couplers
between resonators: the ladder forms do not offer the choice, and a ladder request that
carries another choice than Auto is refused with the request's message.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("fastapi")

from markupsafe import escape  # noqa: E402

from filter_lib.design.coupler_option_inputs import (  # noqa: E402
    COUPLER_PARTS_BANDPASS_ONLY_MESSAGE,
    COUPLER_PARTS_HELP,
    COUPLER_PARTS_LABEL,
    COUPLER_PARTS_OPTION_CHOICES,
)
from filter_lib.design.option_applicability import (  # noqa: E402
    COUPLER_PARTS,
    OutputChoices,
    option_reason,
)
from filter_lib.design.render_options import needs_eseries_message  # noqa: E402
from filter_lib.shared.coupler_tee import (  # noqa: E402
    COUPLER_PARTS_CHOICES,
    DEFAULT_COUPLER_PARTS,
)
from filter_lib.web.form_parsing import parse_design_form  # noqa: E402
from tests.cli_parity_helpers import cli_stderr, cli_stdout  # noqa: E402
from tests.web_helpers import HTMX, output_text, web_client  # noqa: E402

# A 2 m band-pass whose couplers between resonators fall below 1 pF: Direct part chooses
# no part for them, Capacitor T (and Auto) builds each as a T.
BP = {
    "filter_type": "chebyshev",
    "frequency": "144MHz",
    "bandwidth": "5MHz",
    "resonators": "3",
    "ripple": "0.1",
}
BP_ARGV = ("bp", "ch", "top", "-f", "144MHz", "-b", "5MHz", "-n", "3", "-r", "0.1")
LP = {"filter_type": "butterworth", "topology": "pi", "frequency": "10MHz"}
LP_ARGV = ("lp", "bw", "pi", "10MHz")
MODES = ["direct", "tee", "adjustable-tee"]
CHANGED_EXPORTS = {
    "json": ("--format", "json"),
    "csv": ("--format", "csv"),
    "spice-nominal": ("--format", "spice", "--spice-realization", "nominal-build"),
}
UNCHANGED_EXPORTS = {
    "spice-exact": ("--format", "spice", "--spice-realization", "exact"),
    "response-csv": ("--plot-data", "csv"),
}


@pytest.fixture(scope="module")
def client():
    with web_client() as test_client:
        yield test_client


def _flag(mode: str) -> tuple[str, str]:
    return ("--coupler-parts", mode)


# The page -------------------------------------------------------------------------------


def test_only_the_bandpass_form_offers_the_choice_starting_at_auto(client):
    page = client.get("/?category=bandpass").text

    for value, label in COUPLER_PARTS_OPTION_CHOICES:
        checked = " checked" if value == DEFAULT_COUPLER_PARTS else ""
        radio = f'name="coupler_parts" value="{value}"{checked} data-option="coupler_parts"'
        assert radio in page, value
        assert f"<span>{label}</span>" in page
    assert f'id="f-coupler_parts-label">{COUPLER_PARTS_LABEL}</span>' in page
    assert str(escape(COUPLER_PARTS_HELP)) in page
    # Among the capacitor choices, after the stray field and before the inductor detail.
    assert (
        page.index('name="stray_capacitance"')
        < page.index('name="coupler_parts"')
        < page.index('name="inductor_suggestions"')
    )
    for category in ("lowpass", "highpass"):
        assert not re.search(r'name="coupler_parts"', client.get(f"/?category={category}").text)


# Parsing --------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", COUPLER_PARTS_CHOICES)
def test_the_choice_maps_onto_the_design_request(mode):
    assert parse_design_form("bandpass", BP).request.coupler_parts == DEFAULT_COUPLER_PARTS
    request = parse_design_form("bandpass", {**BP, "coupler_parts": mode}).request

    assert request.coupler_parts == mode


def test_an_unknown_choice_is_refused_with_the_label():
    with pytest.raises(
        ValueError, match="^Coupler parts must be one of: auto, direct, tee, adjustable-tee$"
    ):
        parse_design_form("bandpass", {**BP, "coupler_parts": "pi"})


@pytest.mark.parametrize("path", ["/api/design/bandpass", "/export/bandpass/json"])
def test_without_standard_values_the_shared_message_is_returned(client, path):
    response = client.post(path, data={**BP, "coupler_parts": "tee", "eseries": "none"})

    assert (response.status_code, response.json()) == (
        400,
        {"error": needs_eseries_message(f'"{COUPLER_PARTS_LABEL}"')},
    )


# Ladders have no couplers between resonators -------------------------------------------


def test_a_ladder_form_with_the_choice_is_refused_with_the_request_message(
    monkeypatch, capsys, client
):
    response = client.post("/design/lowpass", data={**LP, "coupler_parts": "tee"}, headers=HTMX)

    assert response.status_code == 400
    message = escape(COUPLER_PARTS_BANDPASS_ONLY_MESSAGE)
    assert f'<p class="notice__message">{message}</p>' in response.text
    # The ladder commands have no such option.
    assert "error:" in cli_stderr(monkeypatch, capsys, *LP_ARGV, *_flag("tee"))


@pytest.mark.parametrize("path", ["/api/design/lowpass", "/export/lowpass/json"])
def test_a_ladder_request_with_the_choice_is_refused_with_the_request_message(client, path):
    response = client.post(path, data={**LP, "coupler_parts": "tee"})

    assert (response.status_code, response.json()) == (
        400,
        {"error": COUPLER_PARTS_BANDPASS_ONLY_MESSAGE},
    )


def test_a_ladder_request_carrying_the_field_is_refused_even_at_auto(client):
    # The ladder command has no --coupler-parts and the ladder form never offers it.
    response = client.post("/api/design/lowpass", data={**LP, "coupler_parts": "auto"})

    assert (response.status_code, response.json()) == (
        400,
        {"error": COUPLER_PARTS_BANDPASS_ONLY_MESSAGE},
    )


# Documents ------------------------------------------------------------------------------


def test_direct_and_tee_give_different_designs(monkeypatch, capsys):
    """So the parity tests below notice a dropped choice: Direct part differs from Auto
    (the default, here the same as Capacitor T)."""
    direct, tee, auto = (
        cli_stdout(monkeypatch, capsys, *BP_ARGV, *flags)
        for flags in (_flag("direct"), _flag("tee"), ())
    )

    assert direct != tee
    assert auto == tee


@pytest.mark.parametrize("mode", MODES)
def test_table_is_the_cli_output(monkeypatch, capsys, client, mode):
    expected = cli_stdout(monkeypatch, capsys, *BP_ARGV, *_flag(mode))

    response = client.post("/design/bandpass", data={**BP, "coupler_parts": mode}, headers=HTMX)

    assert response.status_code == 200
    assert output_text(response.text) + "\n" == expected


@pytest.mark.parametrize("mode", MODES)
def test_the_design_json_route_is_the_cli_output(monkeypatch, capsys, client, mode):
    expected = cli_stdout(monkeypatch, capsys, *BP_ARGV, *_flag(mode), "--format", "json")

    response = client.post("/api/design/bandpass", data={**BP, "coupler_parts": mode})

    assert response.status_code == 200
    assert response.text == expected


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("kind", list(CHANGED_EXPORTS))
def test_downloads_it_changes_match_the_cli_flag(monkeypatch, capsys, client, kind, mode):
    expected = cli_stdout(monkeypatch, capsys, *BP_ARGV, *CHANGED_EXPORTS[kind], *_flag(mode))

    response = client.post(f"/export/bandpass/{kind}", data={**BP, "coupler_parts": mode})

    assert response.status_code == 200
    assert response.content.decode() == expected


@pytest.mark.parametrize("kind", list(UNCHANGED_EXPORTS))
def test_downloads_of_calculated_values_leave_it_out(monkeypatch, capsys, client, kind):
    """The CLI refuses the flag here; the form is shared, so the choice is ignored."""
    expected = cli_stdout(monkeypatch, capsys, *BP_ARGV, *UNCHANGED_EXPORTS[kind])

    response = client.post(f"/export/bandpass/{kind}", data={**BP, "coupler_parts": "direct"})

    assert response.status_code == 200
    assert response.content.decode() == expected


# Where it cannot apply ------------------------------------------------------------------


def test_the_design_view_refuses_it_where_it_cannot_apply(monkeypatch, capsys, client):
    """Values only shows no capacitor choice; the page disables the control there."""
    sent = {**BP, "output_format": "quiet", "coupler_parts": "tee"}

    response = client.post("/design/bandpass", data=sent, headers=HTMX)

    assert response.status_code == 400
    reason = option_reason(OutputChoices(output_format="quiet"), COUPLER_PARTS)
    assert reason is not None
    assert f'<p class="notice__message">{escape(reason)}</p>' in response.text
    assert "error:" in cli_stderr(monkeypatch, capsys, *BP_ARGV, "-q", *_flag("tee"))


def test_auto_is_never_refused_because_it_is_the_cli_default(monkeypatch, capsys, client):
    sent = {**BP, "output_format": "quiet", "coupler_parts": "auto"}

    response = client.post("/design/bandpass", data=sent, headers=HTMX)

    assert response.status_code == 200
    assert output_text(response.text) + "\n" == cli_stdout(monkeypatch, capsys, *BP_ARGV, "-q")


def test_a_disabled_choice_reaches_the_json_download_but_not_the_result(
    monkeypatch, capsys, client
):
    """Values only: the page sends the visible choice as ``visible.coupler_parts``."""
    sent = {**BP, "output_format": "quiet", "visible.coupler_parts": "direct"}

    fragment = client.post("/design/bandpass", data=sent, headers=HTMX).text
    body = client.post("/export/bandpass/json", data=sent).text

    assert output_text(fragment) + "\n" == cli_stdout(monkeypatch, capsys, *BP_ARGV, "-q")
    assert body == cli_stdout(monkeypatch, capsys, *BP_ARGV, *_flag("direct"), "--format", "json")
