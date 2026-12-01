"""The wizard's "Inductor Q from" choice: parsing, state mapping, and CLI parity.

The CLI's one ``--inductor-q`` option takes a number or the word ``stated``. The wizard,
like the web, shows the "Inductor Q" number field and, right after it, the choice of where
the Q comes from: the field (the default) or each built part's stated minimum Q. A result
that uses it is the CLI's ``--inductor-q stated`` output. The wizard saves no SPICE, so
the choice reaches only the build simulation here. Screen handling (focus, refusals on
Show results) is in ``test_wizard_output_options.py``.
"""

from __future__ import annotations

import json

import pytest

from filter_lib.design.inductor_q_option_inputs import (
    DEFAULT_INDUCTOR_Q_MODE,
    INDUCTOR_Q_MODE_VALUES,
)
from filter_lib.design.render import BUILD_TARGET_NOTE
from filter_lib.shared.build_output_formatting import BUILD_SIMULATION_HEADING
from filter_lib.shared.build_types import (
    INDUCTOR_Q_MODE_MESSAGE,
    INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE,
    RESONATOR_AND_COMPONENT_Q_MESSAGE,
    STATED_INDUCTOR_Q,
    BuildConfig,
)
from filter_lib.wizard.build_options import (
    BuildOptionError,
    BuildOptionValues,
    apply_build_config,
    parse_build_config,
)
from filter_lib.wizard.calculation_handler import calculate_and_format
from filter_lib.wizard.state import FilterState
from filter_lib.wizard.state_design_inputs import build_inductor_q_mode
from tests.cli_parity_helpers import cli_stdout

STATED_FLAGS = ("--sim-build", "--inductor-q", "stated")
# A 100 MHz low-pass whose build uses a Q 95 air coil for L1 and L3 and a Q 32 chip for L2.
LOWPASS_ARGV = ("lp", "ch", "t", "100MHz", "-n", "5", "-r", "0.1", "-e", "E24")
# The 2 m band preset, three resonators: each tank inductor is built with its stated Q.
BANDPASS_ARGV = ("bp", "ch", "top", "--band", "2m", "-n", "3", "-r", "0.1", "-e", "E24")


def _lowpass(**overrides) -> FilterState:
    values = dict(
        category="lowpass",
        filter_type="chebyshev",
        topology="t",
        frequency_hz=100e6,
        order=5,
        ripple_db=0.1,
        eseries="E24",
        build_analysis_enabled=True,
        build_inductor_q_mode=STATED_INDUCTOR_Q,
    )
    return FilterState(**{**values, **overrides})


def _bandpass(**overrides) -> FilterState:
    values = dict(
        category="bandpass",
        filter_type="chebyshev",
        topology="top",
        band="2m",
        order=3,
        ripple_db=0.1,
        eseries="E24",
        build_analysis_enabled=True,
        build_inductor_q_mode=STATED_INDUCTOR_Q,
    )
    return FilterState(**{**values, **overrides})


DESIGNS = {"lowpass": (_lowpass, LOWPASS_ARGV), "bandpass": (_bandpass, BANDPASS_ARGV)}


def _wizard_output(state: FilterState) -> str:
    outcome = calculate_and_format(state)
    assert outcome.succeeded, outcome.error
    return outcome.output_text


def _screen_text(cli_table: str) -> str:
    """The CLI's table with a build as the wizard shows it: without the one line feed
    ``print`` adds, and with ``BUILD_TARGET_NOTE`` between the ideal design and the build."""
    text = cli_table.removesuffix("\n")
    cli_gap = f"\n\n{BUILD_SIMULATION_HEADING}\n"
    assert text.count(cli_gap) == 1
    return text.replace(cli_gap, f"\n\n{BUILD_TARGET_NOTE}\n\n{BUILD_SIMULATION_HEADING}\n")


# Parsing --------------------------------------------------------------------------------


def test_the_default_is_the_inductor_q_field():
    assert FilterState().build_inductor_q_mode == DEFAULT_INDUCTOR_Q_MODE == "entered"
    assert BuildOptionValues().inductor_q_mode == DEFAULT_INDUCTOR_Q_MODE
    assert FilterState().make_build_config() == BuildConfig()


@pytest.mark.parametrize("choice", INDUCTOR_Q_MODE_VALUES)
def test_each_choice_maps_onto_the_build_config(choice):
    expected = BuildConfig(inductor_q_mode=None if choice == "entered" else STATED_INDUCTOR_Q)

    assert parse_build_config(BuildOptionValues(inductor_q_mode=choice)) == expected
    assert build_inductor_q_mode(choice) == expected.inductor_q_mode


def test_an_unknown_choice_is_refused_by_the_shared_contract():
    with pytest.raises(BuildOptionError, match=INDUCTOR_Q_MODE_MESSAGE) as caught:
        parse_build_config(BuildOptionValues(inductor_q_mode="datasheet"))

    assert caught.value.field_id == "build-inductor-q-mode"


def test_stated_with_a_number_is_refused_at_the_number():
    values = BuildOptionValues(inductor_q="120", inductor_q_mode=STATED_INDUCTOR_Q)

    with pytest.raises(BuildOptionError) as caught:
        parse_build_config(values)

    assert str(caught.value) == INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE
    assert caught.value.field_id == "build-inductor-q"


def test_stated_with_resonator_q_is_refused_at_the_choice():
    values = BuildOptionValues(inductor_q_mode=STATED_INDUCTOR_Q)

    with pytest.raises(BuildOptionError) as caught:
        parse_build_config(values, resonator_q_supplied=True)

    assert str(caught.value) == RESONATOR_AND_COMPONENT_Q_MESSAGE
    assert caught.value.field_id == "build-inductor-q-mode"
    # Capacitor Q is still refused at its own field, as before.
    with pytest.raises(BuildOptionError) as caught:
        parse_build_config(BuildOptionValues(capacitor_q="300"), resonator_q_supplied=True)
    assert caught.value.field_id == "build-capacitor-q"


@pytest.mark.parametrize(
    "typed, message",
    [
        ("stated", "Inductor Q must be a number"),
        ("abc", "Inductor Q must be a number"),
        ("nan", "Inductor Q must be between 0.01 and 1e9"),
        ("inf", "Inductor Q must be between 0.01 and 1e9"),
        ("1e10", "Inductor Q must be between 0.01 and 1e9"),
        ("0.009", "Inductor Q must be between 0.01 and 1e9"),
    ],
)
@pytest.mark.parametrize("choice", INDUCTOR_Q_MODE_VALUES)
def test_a_malformed_number_is_refused_at_its_field_whatever_the_choice(choice, typed, message):
    with pytest.raises(BuildOptionError) as caught:
        parse_build_config(BuildOptionValues(inductor_q=typed, inductor_q_mode=choice))

    assert (str(caught.value), caught.value.field_id) == (message, "build-inductor-q")


@pytest.mark.parametrize("typed, value", [("0.01", 0.01), ("1e9", 1e9)])
def test_the_range_ends_are_accepted(typed, value):
    assert parse_build_config(BuildOptionValues(inductor_q=typed)).inductor_q == value


@pytest.mark.parametrize("mode", [None, STATED_INDUCTOR_Q])
def test_a_config_restores_the_choice(mode):
    state = FilterState(build_inductor_q_mode="stated" if mode is None else "entered")

    apply_build_config(state, True, BuildConfig(inductor_q_mode=mode))

    assert state.build_inductor_q_mode == ("entered" if mode is None else "stated")
    assert state.make_build_config() == BuildConfig(inductor_q_mode=mode)


# CLI parity -----------------------------------------------------------------------------


@pytest.mark.parametrize("category", list(DESIGNS))
def test_the_table_is_the_cli_output(monkeypatch, capsys, category):
    make_state, argv = DESIGNS[category]
    expected = cli_stdout(monkeypatch, capsys, *argv, *STATED_FLAGS)

    assert _wizard_output(make_state()) == _screen_text(expected)


@pytest.mark.parametrize("category", list(DESIGNS))
def test_the_json_is_the_cli_document(monkeypatch, capsys, category):
    make_state, argv = DESIGNS[category]
    expected = cli_stdout(monkeypatch, capsys, *argv, *STATED_FLAGS, "--format", "json")

    wizard = _wizard_output(make_state(output_format="json"))

    assert wizard == expected.removesuffix("\n")
    model = json.loads(wizard)["build_model"]["effective_loss_model"]
    assert model["source"] == "stated_minimum_q"
    losses = model["physical_elements_with_series_loss"]
    if category == "lowpass":
        # The air coils and the chip each carry their own stated Q.
        assert [(e["physical_element_name"], e["quality_factor_at_reference"]) for e in losses] == [
            ("L1", 95.0),
            ("L2", 32.0),
            ("L3", 95.0),
        ]
        assert len({e["series_resistance_ohm"] for e in losses}) == 2
    else:
        assert [e["physical_element_name"] for e in losses] == ["LT1", "LT2", "LT3"]


def test_the_entered_choice_is_the_cli_number(monkeypatch, capsys):
    """The default keeps --inductor-q <number>: the stated parity above is not a no-op."""
    state = _lowpass(build_inductor_q_mode="entered", build_inductor_q=120.0, output_format="json")
    expected = cli_stdout(
        monkeypatch, capsys, *LOWPASS_ARGV, "--sim-build", "--inductor-q", "120", "--format", "json"
    )
    stated = cli_stdout(monkeypatch, capsys, *LOWPASS_ARGV, *STATED_FLAGS, "--format", "json")

    wizard = _wizard_output(state)

    assert wizard == expected.removesuffix("\n")
    assert wizard != stated.removesuffix("\n")
