"""How every surface takes a band preset: the request contract, the CLI, the wizard, the web.

A preset is one complete frequency method (plan decisions PD13 and PD16): the request takes
``band`` with every frequency field left ``None``; the CLI refuses ``--band`` beside any
frequency flag or argument, with one shared message; the wizard and the web offer the same
"Band preset" choice, "Custom" first, and read only the chosen method's fields.
"""

from __future__ import annotations

import json

import pytest

from filter_lib.design import DesignRequest, design
from filter_lib.design.design_request import FREQUENCY_REQUIRED_MESSAGE
from filter_lib.shared.band_presets import (
    BAND_EXCLUSIVE_MESSAGE,
    BAND_PRESET_LABEL,
    BANDWIDTH_IS_NOT_BAND_NOTE,
    band_choices,
    band_preset_names,
)
from filter_lib.wizard.bandpass_form import BandpassFormValues, parse_bandpass_form
from filter_lib.wizard.calculation_handler import calculate_and_format
from filter_lib.wizard.state import JSON_DOCUMENT, FilterState
from tests.cli_parity_helpers import cli_stderr, cli_stdout

# -- The request contract (PD16) -------------------------------------------------------------


def test_a_preset_request_passes_none_for_the_frequency_positionally():
    request = DesignRequest("lowpass", "chebyshev", "pi", None, 50.0, 5, 0.1, band="2m")

    assert (request.frequency_hz, request.band) == (None, "2m")


def test_the_preset_field_is_keyword_only_on_the_request_and_the_wizard_state():
    """Adding ``band`` must not shift any positional argument (PD16: a keyword field)."""
    import inspect

    for cls in (DesignRequest, FilterState):
        assert inspect.signature(cls).parameters["band"].kind is inspect.Parameter.KEYWORD_ONLY


def test_a_positional_request_without_a_preset_is_unchanged():
    request = DesignRequest("bandpass", "butterworth", "top", 14.175e6, 50.0, 3, None, 350e3)

    assert (request.frequency_hz, request.bandwidth_hz, request.band) == (14.175e6, 350e3, None)


def test_an_edge_request_still_carries_its_derived_centre_and_bandwidth():
    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        14.175e6,
        50.0,
        3,
        0.1,
        350e3,
        requested_f_low_hz=14e6,
        requested_f_high_hz=14.35e6,
    )

    assert request.requested_f_low_hz == 14e6 and request.band is None


@pytest.mark.parametrize(
    "fields",
    [
        {"frequency_hz": 144e6},
        {"bandwidth_hz": 4e6},
        {"requested_f_low_hz": 144e6},
        {"requested_f_high_hz": 148e6},
    ],
)
def test_a_preset_excludes_every_frequency_field(fields):
    values = {"frequency_hz": None, **fields}
    with pytest.raises(ValueError, match=f"^{BAND_EXCLUSIVE_MESSAGE}$"):
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            impedance=50.0,
            order=3,
            ripple_db=0.1,
            band="2m",
            **values,
        )


def test_the_preset_rule_runs_before_the_bandwidth_rule():
    request = DesignRequest("bandpass", "butterworth", "top", None, 50.0, 3, band="2m")

    assert request.bandwidth_hz is None
    with pytest.raises(ValueError, match="^Bandwidth is required$"):
        DesignRequest("bandpass", "butterworth", "top", 14e6, 50.0, 3)
    with pytest.raises(ValueError, match=f"^{FREQUENCY_REQUIRED_MESSAGE}$"):
        DesignRequest("lowpass", "butterworth", "pi", None, 50.0, 5)


@pytest.mark.parametrize("band", ["3m", "", "custom", 2, True])
def test_an_unknown_preset_is_a_plain_value_error(band):
    with pytest.raises(ValueError, match="^Unknown band preset"):
        DesignRequest("lowpass", "butterworth", "pi", None, 50.0, 5, band=band)


# -- The CLI ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        ("bp", "ch", "top", "-f", "144MHz", "--band", "5MHz"),
        ("bp", "ch", "top", "--band", "2m", "-f", "144MHz", "-b", "5MHz"),
        ("bp", "ch", "top", "--band", "2m", "-b", "5MHz"),
        ("bp", "ch", "top", "--band", "2m", "--fl", "144MHz", "--fh", "148MHz"),
        ("bp", "ch", "top", "--band", "2m", "--fh", "148MHz"),
        ("lp", "ch", "pi", "10MHz", "--band", "2m"),
        ("lp", "ch", "pi", "--band", "2m", "--freq", "10MHz"),
        ("hp", "bw", "t", "--band", "2m", "-f", "10MHz"),
        # An explicitly given empty frequency (an unset shell variable) still counts.
        ("lp", "bw", "pi", "--band", "2m", "-f", ""),
        ("bp", "bw", "top", "--band", "2m", "-f", "", "-b", ""),
    ],
)
def test_the_cli_refuses_a_preset_beside_any_frequency(monkeypatch, capsys, argv):
    """``--band`` is an exact option now: ``--band 5MHz`` no longer abbreviates ``--bandwidth``."""
    error = cli_stderr(monkeypatch, capsys, *argv)

    assert error.rstrip().endswith(f"error: {BAND_EXCLUSIVE_MESSAGE}")


def test_the_cli_names_the_preset_among_the_frequency_methods(monkeypatch, capsys):
    assert "--band" in cli_stderr(monkeypatch, capsys, "bp", "bw", "top")
    assert "--band" in cli_stderr(monkeypatch, capsys, "lp", "bw", "pi")


@pytest.mark.parametrize("category", ["lp", "hp", "bp"])
def test_explain_refuses_a_preset(monkeypatch, capsys, category):
    error = cli_stderr(monkeypatch, capsys, category, "bw", "--explain", "--band", "2m")

    assert error.rstrip().endswith("remove --band")


def test_an_unknown_preset_is_refused_with_the_shared_message(monkeypatch, capsys):
    error = cli_stderr(monkeypatch, capsys, "lp", "bw", "pi", "--band", "3m")

    assert "Error: Unknown band preset '3m'; choose one of: 160m" in error


def test_the_help_says_what_a_preset_sets_and_that_band_is_exact(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["filter-calc", "bp", "--help"])
    with pytest.raises(SystemExit):
        from filter_lib import cli

        cli.main()
    text = " ".join(capsys.readouterr().out.split())

    assert "U.S. amateur band preset (U.S. (FCC Part 97) amateur allocations)" in text
    assert ", ".join(band_preset_names()) in text
    assert "the band plus 10% of its width on each side (the mask)" in text
    assert text.count(BANDWIDTH_IS_NOT_BAND_NOTE) == 2  # under --band and under --bandwidth


OUTPUTS = [
    (),
    ("-q",),
    ("--raw",),
    ("--format", "json"),
    ("--format", "csv"),
    ("--format", "spice"),
    ("--format", "spice", "--spice-realization", "chosen-parts"),
    ("--plot-data", "json"),
    ("--plot-data", "csv"),
    ("--plot",),
    ("--sim-build", "--sample-count", "0"),
]


@pytest.mark.parametrize("flags", OUTPUTS, ids=lambda flags: " ".join(flags) or "table")
@pytest.mark.parametrize(
    "design_argv",
    [("lp", "bw", "pi", "--band", "6m"), ("bp", "bw", "top", "--band", "40m")],
    ids=["lp", "bp"],
)
def test_a_preset_applies_to_every_output(monkeypatch, capsys, design_argv, flags):
    """Spec section 16: ``--band`` is a design input, so every output takes it."""
    output = cli_stdout(monkeypatch, capsys, *design_argv, *flags)

    assert output.strip()


# -- The wizard ------------------------------------------------------------------------------


def test_the_wizard_request_carries_the_preset_and_no_frequency():
    state = FilterState(
        category="bandpass",
        filter_type="chebyshev",
        topology="top",
        frequency_hz=14.175e6,
        bandwidth_hz=350e3,
        requested_f_low_hz=14e6,
        requested_f_high_hz=14.35e6,
        order=3,
        ripple_db=0.1,
        band="2m",
    )

    request = state.to_design_request()

    assert request.band == "2m"
    assert (request.frequency_hz, request.bandwidth_hz) == (None, None)
    assert (request.requested_f_low_hz, request.requested_f_high_hz) == (None, None)


def test_the_wizard_band_form_reads_only_the_preset():
    values = BandpassFormValues(
        frequency="not a frequency",
        bandwidth="",
        impedance="50",
        resonators="3",
        ripple="0.1",
        resonator_impedance="",
        resonator_inductance="",
        filter_type="chebyshev",
        coupling="top",
        band="2m",
    )

    parsed = parse_bandpass_form(values)

    assert parsed.band == "2m"
    assert (parsed.frequency_hz, parsed.bandwidth_hz) == (None, None)


@pytest.mark.parametrize(
    ("state", "argv"),
    [
        (
            dict(category="lowpass", filter_type="bessel", topology="pi", order=5),
            ("lp", "bs", "pi", "--band", "20m", "-n", "5"),
        ),
        (
            dict(
                category="bandpass", filter_type="chebyshev", topology="top", order=3, ripple_db=0.1
            ),
            ("bp", "ch", "top", "--band", "20m", "-n", "3", "-r", "0.1"),
        ),
    ],
    ids=["lp", "bp"],
)
@pytest.mark.parametrize("output", ["table", "json"])
def test_the_wizard_shows_the_cli_document_for_a_preset(monkeypatch, capsys, state, argv, output):
    wizard = FilterState(**state, band="20m", output_format=output)
    flags = ("--format", "json") if output == "json" else ()
    expected = cli_stdout(monkeypatch, capsys, *argv, *flags)

    outcome = calculate_and_format(wizard)

    assert outcome.succeeded, outcome.error
    assert outcome.output_text.rstrip("\n") == expected.rstrip("\n")


def test_the_wizard_saves_a_second_document_from_the_stored_preset_result():
    state = FilterState(
        category="lowpass", filter_type="butterworth", topology="pi", order=5, band="2m"
    )
    outcome = calculate_and_format(state)
    assert outcome.succeeded
    state.design_outcome = outcome.design

    assert not state.needs_own_design(JSON_DOCUMENT)
    assert state.design_result(JSON_DOCUMENT) is outcome.design


# -- The web ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def client():
    pytest.importorskip("fastapi")
    from tests.web_helpers import web_client

    with web_client() as test_client:
        yield test_client


def _form(**fields) -> dict:
    return {"impedance": "50", "eseries": "E24", "output_format": "json", **fields}


def test_the_web_form_offers_the_preset_choice_custom_first(client):
    page = client.get("/?category=lowpass").text

    assert f'<label class="field__label" for="f-band">{BAND_PRESET_LABEL}</label>' in page
    options = page[page.index('name="band"') :].split("</select>")[0]
    for value, label in band_choices():
        assert f'<option value="{value}"' in options and label in options
    assert '<option value="custom" selected>' in options


def test_the_web_reads_only_the_preset_with_frequency_fields_present(monkeypatch, capsys, client):
    expected = cli_stdout(monkeypatch, capsys, "lp", "bw", "pi", "--band", "2m", "--format", "json")

    response = client.post(
        "/api/design/lowpass",
        data=_form(
            filter_type="butterworth", topology="pi", band="2m", frequency="10MHz", components="3"
        ),
    )

    assert response.status_code == 200
    assert response.content.decode() == expected
    assert json.loads(response.content)["band_preset"]["name"] == "2m"


def test_the_web_refuses_an_unknown_preset(client):
    response = client.post(
        "/api/design/bandpass",
        data=_form(filter_type="butterworth", band="3m", resonators="3"),
    )

    assert response.status_code == 400
    assert "Unknown band preset '3m'" in response.text


def test_a_preset_label_with_markup_is_shown_literally(monkeypatch, client):
    from filter_lib.shared import band_presets

    data = band_presets._data()
    monkeypatch.setitem(data, "label", "<b>U.S.</b> & allocations")
    response = client.post(
        "/design/lowpass",
        data=_form(
            filter_type="butterworth",
            topology="pi",
            band="2m",
            components="3",
            output_format="table",
        ),
    )

    assert response.status_code == 200
    assert "&lt;b&gt;U.S.&lt;/b&gt; &amp; allocations" in response.text
    assert "<b>U.S.</b>" not in response.text


def test_a_preset_design_and_its_request_stay_equal():
    request = DesignRequest("highpass", "bessel", "t", None, 50.0, 3, band="30m")

    assert design(request).request == request
