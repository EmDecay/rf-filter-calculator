"""Mounted Textual journeys through the low-pass, high-pass, and band-pass design forms.

Each journey starts at the Welcome screen of a real ``FilterWizardApp`` and drives the
composed widgets by keyboard, so a renamed widget id, a changed default selection, or a
broken Enter/Escape chain fails here even though the direct-handler unit tests (which stub
``query_one``) would still pass.
"""

from __future__ import annotations

import asyncio

from textual.widgets import Button, Checkbox, Input, RadioButton, RadioSet, Select, Static

from filter_lib.shared.eseries import SUB_PF_OPTION_LABEL
from filter_lib.wizard.app import FilterWizardApp
from filter_lib.wizard.screens.bandpass import BandpassScreen
from filter_lib.wizard.screens.highpass import HighpassScreen
from filter_lib.wizard.screens.lowpass import LowpassScreen
from filter_lib.wizard.screens.output_options import OutputOptionsScreen
from filter_lib.wizard.screens.results import ResultsScreen
from filter_lib.wizard.screens.welcome import WelcomeScreen


def _record_notifications(app: FilterWizardApp) -> list[tuple[str, str]]:
    """Capture (severity, message) for every notification while still showing it."""
    notes: list[tuple[str, str]] = []
    show = app.notify

    def record(message, **kwargs):
        notes.append((kwargs.get("severity", "information"), message))
        return show(message, **kwargs)

    app.notify = record  # type: ignore[method-assign]
    return notes


def _radio_labels(screen, radio_set_id: str) -> dict[str, str]:
    radio_set = screen.query_one(f"#{radio_set_id}", RadioSet)
    return {button.id: str(button.label) for button in radio_set.query(RadioButton)}


def _pressed(screen, radio_set_id: str) -> str:
    return screen.query_one(f"#{radio_set_id}", RadioSet).pressed_button.id


async def _assert_design_field_validators(pilot, screen, count_id: str) -> None:
    """The ripple and count fields are styled invalid exactly when Next rejects them."""
    ripple = screen.query_one("#ripple", Input)
    count = screen.query_one(f"#{count_id}", Input)
    for value, valid in (("0.005", True), ("3.5", False), ("0.5", True)):
        ripple.value = value
        await pilot.pause()
        assert ripple.is_valid is valid, value
    for value, valid in (("3.5", False), ("10", False), ("3", True)):
        count.value = value
        await pilot.pause()
        assert count.is_valid is valid, value


def test_lowpass_keyboard_journey_blocks_even_chebyshev_then_stores_design() -> None:
    async def exercise() -> None:
        app = FilterWizardApp()
        notes = _record_notifications(app)
        async with app.run_test(size=(120, 80)) as pilot:
            await pilot.pause()
            assert isinstance(app.screen, WelcomeScreen)
            await pilot.press("enter")  # first option: Low-Pass
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, LowpassScreen)
            assert _radio_labels(screen, "filter-type")["bessel"] == (
                "Bessel - Maximally flat group delay, gentle cutoff"
            )
            assert _radio_labels(screen, "topology") == {
                "pi": "Pi (shunt first) - C, then alternating L/C",
                "t": "T (series first) - L, then alternating C/L",
            }
            ripple_section = screen.query_one("#ripple-section")
            assert screen.query_one("#filter-type", RadioSet).has_focus
            assert ripple_section.display is False

            # Space selects inside a RadioSet; Enter advances through the form.
            await pilot.press("down", "space")
            await pilot.pause()
            assert ripple_section.display is True
            assert "odd only" in str(screen.query_one("#order-label", Static).render())
            await pilot.press("enter", "down", "space", "enter")
            # The web form's order: ripple (Chebyshev) sits with the response, then the
            # cutoff, the number of components, and the impedance.
            ripple = screen.query_one("#ripple", Input)
            assert ripple.has_focus
            # Field styling and Next share one contract: 0 < ripple <= 3.0 dB and an
            # integer order, so a field is red exactly when Next would reject it.
            ripple.value = "0.005"
            await pilot.pause()
            assert ripple.is_valid
            await pilot.press("enter")
            # Then the band preset; Tab keeps "Custom" and moves on to the cutoff.
            band = screen.query_one("#band", Select)
            assert band.has_focus and band.value == "custom"
            await pilot.press("tab")
            # Values are entered directly (Input.Changed still fires); Enter drives
            # each field's Submitted handler along the documented focus chain.
            for field_id, value in (("frequency", "7.1MHz"), ("order", "4"), ("impedance", "75")):
                field = screen.query_one(f"#{field_id}", Input)
                assert field.has_focus
                field.value = value
                await pilot.press("enter")
            assert screen.query_one("#next-btn", Button).has_focus
            order = screen.query_one("#order", Input)
            order.value = "3.5"
            await pilot.pause()
            assert not order.is_valid
            order.value = "4"
            await pilot.pause()
            assert order.is_valid
            await pilot.press("enter")
            await pilot.pause()

            assert app.screen is screen
            assert notes == [
                (
                    "warning",
                    "Chebyshev needs an odd order (3, 5, 7, or 9) for equal "
                    "source and load impedance",
                )
            ]
            assert screen.query_one("#order", Input).has_focus
            assert app.filter_state.frequency_hz == 0.0

            screen.query_one("#order", Input).value = "5"
            # Button.press() rather than Enter: the Enter binding is ignored while the
            # previous press's active effect is still showing.
            screen.query_one("#next-btn", Button).press()
            await pilot.pause()
            assert isinstance(app.screen, OutputOptionsScreen)
            state = app.filter_state
            assert (state.category, state.filter_type, state.topology) == (
                "lowpass",
                "chebyshev",
                "t",
            )
            assert state.frequency_hz == 7.1e6
            assert state.impedance == 75.0
            assert state.order == 5
            assert state.ripple_db == 0.005

    asyncio.run(exercise())


def test_highpass_defaults_reach_results_and_a_later_edit_invalidates_them() -> None:
    async def exercise() -> None:
        app = FilterWizardApp()
        async with app.run_test(size=(120, 80)) as pilot:
            await pilot.pause()
            await pilot.press("down", "enter")  # second option: High-Pass
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, HighpassScreen)
            assert _pressed(screen, "filter-type") == "butterworth"
            # High-pass defaults to the series-first ladder, unlike low-pass, but lists
            # Pi first as the web form does.
            assert _pressed(screen, "topology") == "t"
            assert _radio_labels(screen, "topology") == {
                "pi": "Pi (shunt first) - L, then alternating C/L",
                "t": "T (series first) - C, then alternating L/C",
            }
            assert list(_radio_labels(screen, "topology")) == ["pi", "t"]
            assert _radio_labels(screen, "filter-type")["bessel"] == (
                "Bessel - Gentle cutoff; the high-pass form does not keep flat group delay"
            )
            await _assert_design_field_validators(pilot, screen, "order")

            # An empty cutoff falls back to the visible 10MHz placeholder.
            screen.query_one("#next-btn").focus()
            await pilot.press("enter")
            await pilot.pause()
            options = app.screen
            assert isinstance(options, OutputOptionsScreen)
            state = app.filter_state
            assert (state.category, state.filter_type, state.topology) == (
                "highpass",
                "butterworth",
                "t",
            )
            assert (state.frequency_hz, state.impedance, state.order) == (10e6, 50.0, 3)
            labels = _radio_labels(options, "eseries")
            assert labels == {
                "E12": "E12 - 12 standard values per decade",
                "E24": "E24 - 24 standard values per decade (default)",
                "E96": "E96 - 96 standard values per decade",
                "none": "None - show calculated values only",
            }
            assert list(labels) == ["E12", "E24", "E96", "none"]  # the web form's order
            assert _pressed(options, "eseries") == "E24"
            # The sub-pF option sits with the standard values, off by default.
            sub_pf = options.query_one("#allow-sub-pf", Checkbox)
            assert str(sub_pf.label) == SUB_PF_OPTION_LABEL == "Allow capacitors below 1 pF"
            assert sub_pf.value is False

            options.query_one("#results-btn").focus()
            await pilot.press("enter")
            await pilot.pause()
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, ResultsScreen)
            assert state.calculation_status == "success"
            assert "High-Pass" in state.output_text

            await pilot.press("escape", "escape")
            await pilot.pause()
            assert app.screen is screen
            revision = state.calculation_revision
            screen.query_one("#frequency", Input).value = "7MHz"
            await pilot.pause()
            assert state.calculation_revision > revision
            assert state.calculation_status == "idle"
            assert state.result == {}
            assert state.output_text == ""

    asyncio.run(exercise())


def test_bandpass_journey_updates_fbw_feedback_and_stores_tank_inductance() -> None:
    async def exercise() -> None:
        app = FilterWizardApp()
        async with app.run_test(size=(120, 80)) as pilot:
            await pilot.pause()
            await pilot.press("down", "down", "enter")  # third option: Band-Pass
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, BandpassScreen)
            assert _radio_labels(screen, "coupling") == {
                "top": "Top-coupled - series capacitors couple the resonators"
            }
            assert _radio_labels(screen, "filter-type")["bessel"] == (
                "Bessel - Gentle skirts; the band-pass form does not keep flat group delay"
            )
            await _assert_design_field_validators(pilot, screen, "resonators")

            await pilot.press("down", "down", "space", "enter", "enter")
            assert _pressed(screen, "filter-type") == "bessel"
            assert screen.query_one("#ripple-section").display is False
            # The band preset comes first, as on the web; Tab keeps "Custom".
            assert screen.query_one("#band", Select).has_focus
            await pilot.press("tab")
            # Then the band choice; Enter accepts center and width.
            assert screen.query_one("#band-spec", RadioSet).has_focus
            assert _radio_labels(screen, "band-spec") == {
                "center": "Center and width",
                "edges": "Band edges",
            }
            await pilot.press("enter")
            assert screen.query_one("#frequency", Input).has_focus

            fbw = screen.query_one("#fbw-display", Static)
            screen.query_one("#frequency", Input).value = "14.2MHz"
            await pilot.press("enter")
            bandwidth = screen.query_one("#bandwidth", Input)
            assert bandwidth.has_focus
            bandwidth.value = "5MHz"
            await pilot.pause()
            assert str(fbw.render()).startswith(
                "Fractional bandwidth 35.2% is above the 25% this design method was tested up to."
            )
            assert fbw.has_class("fbw-warning")
            bandwidth.value = "500kHz"
            await pilot.pause()
            assert str(fbw.render()).startswith(
                "Fractional bandwidth 3.5% is within the 25% this design method was tested up to."
            )
            assert fbw.has_class("fbw-display")
            assert not fbw.has_class("fbw-warning")

            # End coupling follows the source and load impedance, as on the web form.
            screen.query_one("#impedance", Input).focus()
            await pilot.press("enter")
            assert screen.query_one("#end-coupling", RadioSet).has_focus
            assert _radio_labels(screen, "end-coupling") == {
                "end-auto": "Auto (default)",
                "end-series": "Series capacitor",
                "end-tapped": "Tapped capacitors",
                "end-adjustable-tapped": "Adjustable tapped capacitors",
            }
            await pilot.press("down", "down", "space", "enter")
            assert _pressed(screen, "end-coupling") == "end-tapped"
            assert screen.query_one("#resonator-impedance", Input).has_focus

            inductance = screen.query_one("#resonator-inductance", Input)
            inductance.focus()
            inductance.value = "1uH"
            await pilot.press("enter")
            # Resonator Q follows the resonator size, as in the web form's section.
            qu = screen.query_one("#qu", Input)
            assert qu.has_focus
            qu.value = "200"
            await pilot.press("enter", "enter", "enter")
            assert screen.query_one("#next-btn", Button).has_focus
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, OutputOptionsScreen)
            state = app.filter_state
            assert (state.category, state.filter_type, state.topology) == (
                "bandpass",
                "bessel",
                "top",
            )
            assert (state.frequency_hz, state.bandwidth_hz) == (14.2e6, 500e3)
            assert (state.requested_f_low_hz, state.requested_f_high_hz) == (None, None)
            assert state.order == 3
            assert state.resonator_inductance == 1e-6
            assert state.resonator_impedance is None
            assert (state.qu, state.ql, state.qc) == (200.0, None, None)
            assert state.end_coupling == "tapped"

            # Ctrl+C exits from any screen whose focused widget does not claim it.
            assert app.return_code is None
            await pilot.press("ctrl+c")
            await pilot.pause()
            assert app.return_code == 0

    asyncio.run(exercise())


def test_choosing_a_band_preset_hides_the_cutoff_and_stores_the_preset() -> None:
    """Keyboard only: open the list, take the first preset, and the form moves on."""

    async def exercise() -> None:
        app = FilterWizardApp()
        async with app.run_test(size=(120, 80)) as pilot:
            await pilot.pause()
            await pilot.press("enter")  # Low-Pass
            await pilot.pause()
            screen = app.screen
            band = screen.query_one("#band", Select)
            band.focus()
            await pilot.pause()
            await pilot.press("enter", "down", "enter")
            await pilot.pause()
            assert band.value == "160m"
            assert screen.query_one("#cutoff-fields").display is False
            assert screen.query_one("#order", Input).has_focus
            screen.query_one("#next-btn", Button).press()
            await pilot.pause()
            assert isinstance(app.screen, OutputOptionsScreen)
            assert app.filter_state.band == "160m"
            assert app.filter_state.to_design_request().frequency_hz is None

    asyncio.run(exercise())
