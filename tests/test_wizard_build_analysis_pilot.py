"""Real Textual pilot coverage for the optional realized-build wizard path."""

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace

import pytest
from textual.widgets import Button, Checkbox, Input, RadioSet

import filter_lib.shared.tolerance_screening as tolerance_screening
import filter_lib.wizard.screens.results as results_module
from filter_lib.shared.build_types import BuildConfig
from filter_lib.wizard.app import FilterWizardApp
from filter_lib.wizard.screens import OutputOptionsScreen, ResultsScreen
from filter_lib.wizard.state import FilterState


def test_advanced_build_controls_are_keyboard_accessible() -> None:
    async def exercise() -> None:
        app = FilterWizardApp()
        async with app.run_test(size=(120, 80)) as pilot:
            await pilot.pause()
            app.push_screen(OutputOptionsScreen())
            await pilot.pause()

            toggle = app.screen.query_one("#build-analysis-enabled", Checkbox)
            options = app.screen.query_one("#build-analysis-options")
            assert toggle.value is False
            assert options.display is False
            # Pre-filled with the CLI defaults (BuildConfig()), as on the web (D10).
            defaults = BuildConfig()
            expected = {
                # Blank: each inductor's own tolerance (10 % for toroids and calculated values).
                "#build-inductor-tolerance": "",
                "#build-inductor-q": "",
                "#build-capacitor-q": "",
                "#build-reference-frequency": "",
                "#build-source-resistance": "",
                "#build-load-resistance": "",
                "#build-sample-count": str(defaults.sample_count),
                "#build-seed": str(defaults.seed),
                "#build-grid-points": str(defaults.grid_points),
            }
            assert {
                selector: app.screen.query_one(selector, Input).value for selector in expected
            } == expected
            build_inductors = app.screen.query_one("#build-inductors", RadioSet)
            assert build_inductors.pressed_button.id == "build-inductors-auto"
            # "Inductor Q from" starts at the "Inductor Q" field, as on the web.
            q_mode = app.screen.query_one("#build-inductor-q-mode", RadioSet)
            assert q_mode.pressed_button.id == "build-inductor-q-mode-entered"
            # Resonator Q is entered on the band-pass design screen, not here (D5).
            assert not app.screen.query("#build-resonator-q")

            toggle.focus()
            await pilot.press("space")
            await pilot.pause()
            first = app.screen.query_one("#build-inductor-tolerance", Input)
            assert toggle.value is True
            assert options.display is True
            assert first.has_focus

            await pilot.press("enter")
            assert app.screen.query_one("#build-inductor-q", Input).has_focus
            await pilot.press("enter")
            assert q_mode.has_focus
            # Arrow and Space choose; the choice reaches the state as shown.
            await pilot.press("down", "space")
            await pilot.pause()
            assert q_mode.pressed_button.id == "build-inductor-q-mode-stated"
            assert app.filter_state.build_inductor_q_mode == "stated"
            await pilot.press("enter")
            assert app.screen.query_one("#build-capacitor-q", Input).has_focus
            # Enter moved on without changing the choice.
            assert q_mode.pressed_button.id == "build-inductor-q-mode-stated"

            await pilot.press("enter")
            assert app.screen.query_one("#build-reference-frequency", Input).has_focus

            app.screen.query_one("#build-grid-points", Input).focus()
            await pilot.press("enter")
            assert build_inductors.has_focus
            await pilot.press("enter")
            assert app.screen.query_one("#results-btn").has_focus

    asyncio.run(exercise())


def test_realized_build_worker_completes_in_running_app() -> None:
    async def exercise() -> None:
        app = FilterWizardApp()
        app.filter_state = FilterState(
            category="lowpass",
            filter_type="butterworth",
            frequency_hz=10e6,
            impedance=50.0,
            order=3,
            topology="pi",
            output_format="table",
            show_plot=False,
            eseries="E24",
            build_analysis_enabled=True,
            build_grid_points=51,
            build_inductors="calculated",
        )
        async with app.run_test(size=(120, 45)) as pilot:
            await pilot.pause()
            app.push_screen(ResultsScreen())
            await pilot.pause()
            await app.workers.wait_for_complete()
            await pilot.pause()

            state = app.filter_state
            assert state.calculation_status == "success"
            assert state.build_analysis is not None
            for text in (state.output_text, state.full_output_text):
                assert "Ideal values:" in text
                assert "Chosen parts:" in text
            # The full report lists the tolerance cases; the summary gives their spread.
            assert "Tolerance cases:" in state.full_output_text
            assert "Tolerance cases (13): -3 dB cutoff " in state.output_text
            assert app.screen.query_one("#export-btn", Button).disabled is False

    asyncio.run(exercise())


def _minutes_long_build_state() -> FilterState:
    """A realized-build analysis of 10 000 samples on a 5001-point grid (minutes of work)."""
    return FilterState(
        category="lowpass",
        filter_type="butterworth",
        frequency_hz=10e6,
        order=3,
        topology="pi",
        show_plot=False,
        eseries="E24",
        build_analysis_enabled=True,
        build_sample_count=10_000,
        build_grid_points=5001,
        build_inductors="calculated",
    )


def _track_worker(monkeypatch) -> SimpleNamespace:
    """Record the Results worker thread, when screening starts, and when it returns."""
    tracker = SimpleNamespace(
        threads=[], outcomes=[], screening=threading.Event(), finished=threading.Event()
    )
    real_calculate = results_module.calculate_and_format
    real_measure = tolerance_screening.measure_circuit

    def calculate(snapshot, *args, **kwargs):
        tracker.threads.append(threading.current_thread())
        try:
            outcome = real_calculate(snapshot, *args, **kwargs)
            tracker.outcomes.append(outcome)
            return outcome
        finally:
            tracker.finished.set()

    def measure(*args, **kwargs):
        tracker.screening.set()
        return real_measure(*args, **kwargs)

    monkeypatch.setattr(results_module, "calculate_and_format", calculate)
    monkeypatch.setattr(tolerance_screening, "measure_circuit", measure)
    return tracker


def _run_then_join_worker_threads(exercise, tracker: SimpleNamespace) -> None:
    """Run ``exercise`` on its own loop and require its worker thread to have stopped.

    ``asyncio.run`` joins executor threads before returning, which would turn a worker
    that ignores cancellation into a silent multi-minute wait. Here the calculation must
    return within 5 s of the app closing; only then is the executor shut down.
    """
    threads_before = set(threading.enumerate())
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(exercise())
        assert tracker.finished.wait(timeout=5), "the calculation kept running after quit"
        loop.run_until_complete(loop.shutdown_default_executor())
    finally:
        loop.close()
    assert [outcome.error for outcome in tracker.outcomes] == ["Calculation stopped"]
    assert [thread for thread in threading.enumerate() if thread not in threads_before] == []


def test_quitting_during_a_long_build_analysis_stops_its_worker_thread(monkeypatch) -> None:
    tracker = _track_worker(monkeypatch)

    async def exercise() -> None:
        app = FilterWizardApp()
        app.filter_state = _minutes_long_build_state()
        async with app.run_test(size=(120, 45)) as pilot:
            await pilot.pause()
            app.push_screen(ResultsScreen())
            assert await asyncio.to_thread(tracker.screening.wait, 10)
            await pilot.press("q")

    _run_then_join_worker_threads(exercise, tracker)


@pytest.mark.parametrize("leave_by", ["escape", "design another"])
def test_leaving_results_during_a_long_build_analysis_stops_its_worker_thread(
    monkeypatch, leave_by
) -> None:
    tracker = _track_worker(monkeypatch)

    async def exercise() -> None:
        app = FilterWizardApp()
        app.filter_state = _minutes_long_build_state()
        async with app.run_test(size=(120, 45)) as pilot:
            await pilot.pause()
            app.push_screen(OutputOptionsScreen())
            await pilot.pause()
            app.push_screen(ResultsScreen())
            assert await asyncio.to_thread(tracker.screening.wait, 10)

            if leave_by == "escape":
                await pilot.press("escape")
            else:
                app.screen.query_one("#another-btn", Button).press()
            # The app is still running, so only the worker's own cancellation can stop it.
            assert await asyncio.to_thread(tracker.finished.wait, 5)
            await pilot.pause()

            assert not isinstance(app.screen, ResultsScreen)
            assert (app.filter_state.calculation_status, app.filter_state.output_text) == (
                "idle",
                "",
            )
            assert app.return_code is None

    _run_then_join_worker_threads(exercise, tracker)
