"""The web "Inductor Q from" choice: page, parsing, refusals, and CLI parity.

The CLI's one ``--inductor-q`` option takes a number or the word ``stated``. The web form
shows it as the "Inductor Q" number field and, right after it, the named choice
``build_inductor_q_mode``: the field's value (the default) or each built part's stated
minimum Q (``BuildConfig(inductor_q_mode="stated")``). Like every build field it is read
only while the build is ticked; a result or download that uses it is byte-identical to
``filter-calc ... --inductor-q stated``.
"""

from __future__ import annotations

import json
import re

import pytest

pytest.importorskip("fastapi")

from markupsafe import escape  # noqa: E402

from filter_lib.design.inductor_q_option_inputs import (  # noqa: E402
    DEFAULT_INDUCTOR_Q_MODE,
    INDUCTOR_Q_MODE_CHOICES,
    INDUCTOR_Q_MODE_HELP,
    INDUCTOR_Q_MODE_LABEL,
)
from filter_lib.design.option_applicability import OPTIONS  # noqa: E402
from filter_lib.shared.build_types import (  # noqa: E402
    INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE,
    RESONATOR_AND_COMPONENT_Q_MESSAGE,
    STATED_INDUCTOR_Q,
    BuildConfig,
)
from filter_lib.web.download_inputs import FIELD_OPTIONS  # noqa: E402
from filter_lib.web.form_parsing import form_defaults, parse_design_form  # noqa: E402
from filter_lib.web.option_states import OPTION_STATES_JSON  # noqa: E402
from tests.cli_parity_helpers import (  # noqa: E402
    cli_error_message,
    cli_stderr,
    cli_stdout,
)
from tests.web_helpers import HTMX, output_text, web_client  # noqa: E402

# A 100 MHz low-pass whose build uses a Q 95 air coil for L1 and L3 and a Q 32 chip for L2,
# so stated Q gives two different series resistances.
LOWPASS = (
    {
        "filter_type": "chebyshev",
        "topology": "t",
        "frequency": "100MHz",
        "components": "5",
        "ripple": "0.1",
        "eseries": "E24",
    },
    ("lp", "ch", "t", "100MHz", "-n", "5", "-r", "0.1", "-e", "E24"),
)
# The 2 m band preset, three resonators: each tank inductor is built with its stated Q.
BANDPASS = (
    {
        "filter_type": "chebyshev",
        "band": "2m",
        "resonators": "3",
        "ripple": "0.1",
        "eseries": "E24",
    },
    ("bp", "ch", "top", "--band", "2m", "-n", "3", "-r", "0.1", "-e", "E24"),
)
DESIGNS = {"lowpass": LOWPASS, "bandpass": BANDPASS}
STATED = {"sim_build": "on", "build_inductor_q_mode": STATED_INDUCTOR_Q}
STATED_FLAGS = ("--sim-build", "--inductor-q", "stated")
NOMINAL_SPICE_FLAGS = ("--format", "spice", "--spice-realization", "nominal-build")
# The refusal of each address, as the routes answer it.
API_PATHS = ("/api/design/{category}", "/export/{category}/json")


@pytest.fixture(scope="module")
def client():
    with web_client() as test_client:
        yield test_client


def _refused(client, category: str, form: dict) -> list[tuple[int, object]]:
    """The status and message of the result view and of each JSON address."""
    answers = []
    view = client.post(f"/design/{category}", data=form, headers=HTMX)
    message = re.search(r'<p class="notice__message">(.*?)</p>', view.text, re.S)
    answers.append((view.status_code, message.group(1) if message else view.text[:300]))
    for path in API_PATHS:
        response = client.post(path.format(category=category), data=form)
        answers.append((response.status_code, response.json()))
    return answers


def _expect_refusal(message: str) -> list[tuple[int, object]]:
    return [(400, str(escape(message)))] + [(400, {"error": message})] * len(API_PATHS)


# The page -------------------------------------------------------------------------------


@pytest.mark.parametrize("category", ["lowpass", "highpass", "bandpass"])
def test_the_choice_follows_the_inductor_q_field_starting_at_the_field(client, category):
    page = client.get(f"/?category={category}").text

    for value, label in INDUCTOR_Q_MODE_CHOICES:
        checked = " checked" if value == DEFAULT_INDUCTOR_Q_MODE else ""
        # No data-option: no output disables it (it is read with the build, like Inductor Q).
        assert f'name="build_inductor_q_mode" value="{value}"{checked}>' in page, value
        assert f"<span>{escape(label)}</span>" in page
    assert f'id="f-build_inductor_q_mode-label">{INDUCTOR_Q_MODE_LABEL}</span>' in page
    assert str(escape(INDUCTOR_Q_MODE_HELP)) in page
    assert (
        page.index('name="build_inductor_q"')
        < page.index('name="build_inductor_q_mode"')
        < page.index('name="build_capacitor_q"')
    )


def test_the_fresh_form_has_the_default_and_no_rule_disables_it():
    for category in ("lowpass", "highpass", "bandpass"):
        assert form_defaults(category)["build_inductor_q_mode"] == DEFAULT_INDUCTOR_Q_MODE
    # A build field like "Inductor Q": not an option of the shared rule, so the page's table
    # never names it and downloads take it as sent (no visible.<name> mirror).
    assert "build_inductor_q_mode" not in OPTIONS
    assert "build_inductor_q_mode" not in OPTION_STATES_JSON
    assert "build_inductor_q_mode" not in FIELD_OPTIONS


# Parsing --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sent, mode",
    [
        ({}, None),
        ({"build_inductor_q_mode": ""}, None),
        ({"build_inductor_q_mode": "entered"}, None),
    ]
    + [({"build_inductor_q_mode": STATED_INDUCTOR_Q}, STATED_INDUCTOR_Q)],
    ids=["missing", "blank", "entered", "stated"],
)
def test_the_choice_maps_onto_the_build_config(sent, mode):
    form = {**LOWPASS[0], "sim_build": "on", **sent}

    realization = parse_design_form("lowpass", form).request.realization

    assert realization == BuildConfig(inductor_q_mode=mode)


def test_the_entered_choice_keeps_the_number():
    form = {**LOWPASS[0], "sim_build": "on", "build_inductor_q_mode": "entered"}

    request = parse_design_form("lowpass", {**form, "build_inductor_q": "120"}).request

    assert request.realization == BuildConfig(inductor_q=120.0)


@pytest.mark.parametrize(
    "sent",
    [
        {"build_inductor_q_mode": STATED_INDUCTOR_Q},
        {"build_inductor_q_mode": STATED_INDUCTOR_Q, "build_inductor_q": "120"},
        {"build_inductor_q_mode": "datasheet"},
    ],
    ids=["stated", "stated-with-number", "unknown"],
)
def test_without_the_build_the_page_ignores_the_choice_like_every_build_field(sent):
    request = parse_design_form("lowpass", {**LOWPASS[0], **sent}).request

    assert request.realization == BuildConfig()
    assert request.run_build_analysis is False


# Refusals -------------------------------------------------------------------------------


@pytest.mark.parametrize("category", list(DESIGNS))
def test_stated_with_a_number_is_refused(client, category):
    form = {**DESIGNS[category][0], **STATED, "build_inductor_q": "120"}

    assert _refused(client, category, form) == _expect_refusal(INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE)


@pytest.mark.parametrize("field", ["qu", "ql", "qc"])
def test_stated_with_resonator_q_is_refused_with_the_shared_message(
    monkeypatch, capsys, client, field
):
    """The CLI and the form refuse the two together with the one shared message, which names
    both the controls and the flags."""
    form = {**BANDPASS[0], **STATED, field: "200"}
    cli = cli_stderr(monkeypatch, capsys, *BANDPASS[1], f"--{field}", "200", *STATED_FLAGS)

    assert RESONATOR_AND_COMPONENT_Q_MESSAGE in cli
    assert _refused(client, "bandpass", form) == _expect_refusal(RESONATOR_AND_COMPONENT_Q_MESSAGE)


def test_an_unknown_choice_is_refused_with_the_label(client):
    form = {**LOWPASS[0], "sim_build": "on", "build_inductor_q_mode": "datasheet"}

    assert _refused(client, "lowpass", form) == _expect_refusal(
        f"{INDUCTOR_Q_MODE_LABEL} must be one of: entered, stated"
    )


@pytest.mark.parametrize("typed", ["stated", "abc"])
def test_text_in_the_number_field_is_refused_as_before(client, typed):
    """The word belongs to the choice: typed into "Inductor Q" it is not a number."""
    form = {**LOWPASS[0], "sim_build": "on", "build_inductor_q": typed}

    assert _refused(client, "lowpass", form) == _expect_refusal("Inductor Q must be a number")


@pytest.mark.parametrize("typed", ["nan", "inf", "1e10", "0.009"])
def test_a_number_outside_the_range_gets_the_cli_message(monkeypatch, capsys, client, typed):
    form = {**LOWPASS[0], "sim_build": "on", "build_inductor_q": typed}
    cli = cli_error_message(monkeypatch, capsys, *LOWPASS[1], "--sim-build", "--inductor-q", typed)

    assert cli == "Inductor Q must be between 0.01 and 1e9"
    assert _refused(client, "lowpass", form) == _expect_refusal(cli)


@pytest.mark.parametrize("typed", ["0.01", "1e9"])
def test_the_range_ends_are_accepted_as_by_the_cli(monkeypatch, capsys, client, typed):
    form = {**LOWPASS[0], "sim_build": "on", "build_inductor_q": typed, "output_format": "json"}
    expected = cli_stdout(
        monkeypatch, capsys, *LOWPASS[1], "--sim-build", "--inductor-q", typed, "--format", "json"
    )

    response = client.post("/api/design/lowpass", data=form)

    assert response.status_code == 200
    assert response.content.decode() == expected


# Documents ------------------------------------------------------------------------------


def _stated_loss(document: str) -> list[tuple[str, float, float]]:
    """(part, Q, series resistance) of each inductor the build gives a loss."""
    model = json.loads(document)["build_model"]["effective_loss_model"]
    assert model["source"] == "stated_minimum_q"
    return [
        (
            element["physical_element_name"],
            element["quality_factor_at_reference"],
            element["series_resistance_ohm"],
        )
        for element in model["physical_elements_with_series_loss"]
    ]


@pytest.mark.parametrize("category", list(DESIGNS))
def test_the_table_is_the_cli_output(monkeypatch, capsys, client, category):
    fields, argv = DESIGNS[category]
    expected = cli_stdout(monkeypatch, capsys, *argv, *STATED_FLAGS)

    response = client.post(f"/design/{category}", data={**fields, **STATED}, headers=HTMX)

    assert response.status_code == 200
    assert output_text(response.text) + "\n" == expected


@pytest.mark.parametrize("category", list(DESIGNS))
def test_the_json_api_and_download_are_the_cli_document(monkeypatch, capsys, client, category):
    fields, argv = DESIGNS[category]
    expected = cli_stdout(monkeypatch, capsys, *argv, *STATED_FLAGS, "--format", "json")
    form = {**fields, **STATED, "output_format": "json"}

    api = client.post(f"/api/design/{category}", data=form)
    download = client.post(f"/export/{category}/json", data=form)

    assert api.status_code == download.status_code == 200
    assert api.content == download.content == expected.encode()
    losses = _stated_loss(expected)
    if category == "lowpass":
        # The air coils and the chip each carry their own stated Q.
        assert [(name, q) for name, q, _r in losses] == [("L1", 95.0), ("L2", 32.0), ("L3", 95.0)]
        assert len({resistance for _name, _q, resistance in losses}) == 2
    else:
        assert [name for name, _q, _r in losses] == ["LT1", "LT2", "LT3"]


def test_the_chosen_parts_deck_without_the_build_carries_the_stated_q(monkeypatch, capsys, client):
    """The chosen-parts deck reads the build fields it uses whether or not the build is
    ticked (owner, 2026-12-01), as the CLI's --format spice takes --inductor-q alone: the
    deck is the CLI's with --inductor-q stated, one loss resistance per coil."""
    fields, argv = LOWPASS
    expected = cli_stdout(
        monkeypatch, capsys, *argv, *NOMINAL_SPICE_FLAGS, "--inductor-q", "stated"
    )
    sent = {"build_inductor_q_mode": STATED_INDUCTOR_Q}

    response = client.post("/export/lowpass/spice-nominal", data={**fields, **sent})

    assert response.status_code == 200
    assert response.content.decode() == expected
    assert "RLOSSL1" in expected and "RLOSSL2" in expected


def test_the_chosen_parts_deck_without_the_build_refuses_stated_with_a_number(client):
    sent = {"build_inductor_q_mode": STATED_INDUCTOR_Q, "build_inductor_q": "120"}

    response = client.post("/export/lowpass/spice-nominal", data={**LOWPASS[0], **sent})

    assert response.status_code == 400
    assert response.json() == {"error": INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE}


def test_the_chosen_parts_deck_with_the_build_carries_the_stated_q(monkeypatch, capsys, client):
    fields, argv = LOWPASS
    expected = cli_stdout(
        monkeypatch, capsys, *argv, *NOMINAL_SPICE_FLAGS, "--inductor-q", "stated"
    )
    losses = _stated_loss(cli_stdout(monkeypatch, capsys, *argv, *STATED_FLAGS, "--format", "json"))

    response = client.post("/export/lowpass/spice-nominal", data={**fields, **STATED})

    assert response.status_code == 200
    assert response.content.decode() == expected
    # One series resistance per coil, each from that part's stated Q.
    for name, _q, resistance in losses:
        assert re.search(rf"^RLOSS{name} \S+ \S+ {resistance:.12g}$", expected, re.M), name
