"""The wizard's results: the summary first, the full report one key or button away.

The results worker renders both levels of a table from one design and publishes them under
one calculation revision; the results screen opens every new result on the summary, and
the F key and a button switch levels. "Text (as shown)" saves the level on screen when Save
was pressed, also when the save waits for another design.
"""

from __future__ import annotations

import asyncio
from unittest.mock import Mock

import pytest
from textual.widgets import Button, Static

import filter_lib.wizard.filter_type_calculators as calculators
from filter_lib.design import design
from filter_lib.shared.report_detail import FULL, FULL_REPORT_LABEL, SUMMARY, SUMMARY_LABEL
from filter_lib.wizard.app import FilterWizardApp
from filter_lib.wizard.calculation_handler import calculate_and_format
from filter_lib.wizard.screens.results import NOTHING_TO_EXPORT_MESSAGE, ResultsScreen, nav_hint
from filter_lib.wizard.state import CalculationOutcome, FilterState
from tests.cli_parity_helpers import cli_stdout, wizard_screen_text
from tests.test_wizard_results_screen import (
    _export_widgets,
    _results_screen,
    _running_calculation,
    _worker_event,
)

LOWPASS = dict(
    category="lowpass",
    filter_type="butterworth",
    topology="pi",
    frequency_hz=10e6,
    order=3,
    show_plot=False,
    eseries="E24",
)
LOWPASS_DESIGN = ("lp", "bw", "pi", "10MHz", "-n", "3")
LOWPASS_ARGV = (*LOWPASS_DESIGN, "-e", "E24")
BANDPASS = dict(
    category="bandpass",
    filter_type="butterworth",
    topology="top",
    frequency_hz=14.175e6,
    bandwidth_hz=350e3,
    order=3,
    show_plot=False,
    eseries="E24",
)
BANDPASS_ARGV = ("bp", "bw", "top", "-f", "14.175MHz", "-b", "350kHz", "-n", "3", "-e", "E24")
BUILD = dict(build_analysis_enabled=True, build_grid_points=51, build_sample_count=2)
BUILD_FLAGS = ("--sim-build", "--analysis-points", "51", "--sample-count", "2")

# (id, wizard state, CLI arguments of the same table, whether it has a build)
TABLES = [
    ("lowpass", LOWPASS, LOWPASS_ARGV, False),
    ("lowpass-build", {**LOWPASS, **BUILD}, (*LOWPASS_ARGV, *BUILD_FLAGS), True),
    ("lowpass-raw", {**LOWPASS, "raw_units": True}, (*LOWPASS_DESIGN, "--raw"), False),
    ("bandpass-plot", {**BANDPASS, "show_plot": True}, (*BANDPASS_ARGV, "--plot"), False),
    (
        "bandpass-build-full-suggestions",
        {**BANDPASS, **BUILD, "inductor_detail": "full"},
        (*BANDPASS_ARGV, *BUILD_FLAGS, "--inductor-suggestions", "full"),
        True,
    ),
]


def _published(**fields) -> FilterState:
    """A state whose current revision holds the results worker's published outcome."""
    state = FilterState(**fields)
    revision = state.begin_calculation()
    outcome = calculate_and_format(state)
    assert state.publish_success(
        revision,
        outcome.output_text,
        outcome.result,
        outcome.build_analysis,
        outcome.design,
        outcome.full_output_text,
    )
    return state


def _outcome(summary: str, full: str = "") -> CalculationOutcome:
    return CalculationOutcome(
        status="success", output_text=summary, result={"ok": 1}, full_output_text=full
    )


def _shown(view, outcome: CalculationOutcome) -> None:
    """Publish ``outcome`` through the screen's own worker event."""
    view.screen.on_worker_state_changed(_worker_event(view.worker, "SUCCESS", result=outcome))


# The results worker -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "argv", "build"), [t[1:] for t in TABLES], ids=[t[0] for t in TABLES]
)
def test_both_texts_equal_the_cli_at_their_level(monkeypatch, capsys, fields, argv, build):
    outcome = calculate_and_format(FilterState(**fields))

    assert outcome.succeeded
    summary = cli_stdout(monkeypatch, capsys, *argv)
    full = cli_stdout(monkeypatch, capsys, *argv, "--detail", "full")
    assert outcome.output_text == wizard_screen_text(summary, build)
    assert outcome.full_output_text == wizard_screen_text(full, build)


@pytest.mark.parametrize("output_format", ["json", "csv", "quiet"])
def test_other_formats_have_no_full_report(output_format):
    outcome = calculate_and_format(FilterState(**LOWPASS, output_format=output_format))

    assert outcome.succeeded
    assert outcome.full_output_text == ""


def test_an_outcome_without_a_design_result_has_no_full_report(monkeypatch):
    def calculate(state, should_cancel=None):
        state.result = {"ok": 1}
        return ["table"]

    monkeypatch.setattr(calculators, "calculate_lowpass", calculate)

    outcome = calculate_and_format(FilterState(**LOWPASS))

    assert (outcome.output_text, outcome.full_output_text) == ("table", "")


def test_both_texts_are_published_and_cleared_together():
    state = _published(**LOWPASS)
    assert state.output_text and state.full_output_text

    state.begin_calculation()
    assert (state.output_text, state.full_output_text) == ("", "")

    state = _published(**LOWPASS)
    state.invalidate_calculation()
    assert (state.output_text, state.full_output_text) == ("", "")

    state = FilterState()
    revision = state.begin_calculation()
    assert state.publish_success(revision, "summary", {"ok": 1}, full_output_text="full")
    assert state.full_output_text == "full"
    revision = state.begin_calculation()
    assert state.publish_error(revision, "failed")
    assert (state.output_text, state.full_output_text) == ("", "")


# The results screen -----------------------------------------------------------------------


def test_a_result_opens_on_the_summary_and_the_key_and_button_switch_levels(monkeypatch):
    state = FilterState()
    view = _running_calculation(monkeypatch, state)
    button, hint, text = view.w["#detail-btn"], view.w["#nav-hint"], view.w["#results-text"]

    _shown(view, _outcome("summary", "full report"))

    text.update.assert_called_with("summary")
    assert button.display is True and button.label == FULL_REPORT_LABEL
    hint.update.assert_called_with(nav_hint(FULL))
    assert "F: full report" in nav_hint(FULL)
    assert view.screen.check_action("show_detail", (FULL,)) is True
    assert view.screen.check_action("show_detail", (SUMMARY,)) is False

    view.screen.action_show_detail(FULL)

    text.update.assert_called_with("full report")
    assert button.label == SUMMARY_LABEL
    hint.update.assert_called_with(nav_hint(SUMMARY))
    assert "F: summary" in nav_hint(SUMMARY)
    assert view.screen.check_action("show_detail", (SUMMARY,)) is True
    assert view.screen.check_action("show_detail", (FULL,)) is False

    view.screen.on_button_pressed(Mock(button=Mock(id="detail-btn")))

    text.update.assert_called_with("summary")
    assert button.label == FULL_REPORT_LABEL

    # A new result always opens on the summary, whatever the last one showed.
    view.screen.action_show_detail(FULL)
    view.screen._calculation_revision = state.begin_calculation()
    _shown(view, _outcome("new summary", "new full report"))

    text.update.assert_called_with("new summary")
    assert button.label == FULL_REPORT_LABEL


def _assert_key_and_button_do_nothing(view) -> None:
    """Neither the key nor the button changes the text on screen. They judge the result when
    pressed, so this holds before the controls are refreshed."""
    view.w["#results-text"].update.reset_mock()
    for detail in (FULL, SUMMARY):
        assert view.screen.check_action("show_detail", (detail,)) is False
        view.screen.action_show_detail(detail)
    view.screen.on_button_pressed(Mock(button=Mock(id="detail-btn")))
    view.w["#results-text"].update.assert_not_called()


def _assert_no_full_report(view) -> None:
    """The key and the button do nothing, and the button and the key hint are hidden."""
    _assert_key_and_button_do_nothing(view)
    assert view.w["#detail-btn"].display is False
    view.w["#nav-hint"].update.assert_called_with(nav_hint())
    assert "F:" not in nav_hint()


def test_a_pending_calculation_ignores_the_key(monkeypatch):
    view = _running_calculation(monkeypatch, FilterState())
    view.screen._refresh_detail_controls()

    _assert_no_full_report(view)


def test_a_failed_calculation_ignores_the_key(monkeypatch):
    view = _running_calculation(monkeypatch, FilterState())

    view.screen.on_worker_state_changed(
        _worker_event(view.worker, "ERROR", error=RuntimeError("solver exploded"))
    )

    _assert_no_full_report(view)


def test_a_cancelled_calculation_ignores_the_key(monkeypatch):
    state = FilterState()
    view = _running_calculation(monkeypatch, state)
    _shown(view, _outcome("summary", "full report"))

    view.screen.on_unmount()
    state.begin_calculation()
    view.screen._calculation_revision = state.calculation_revision
    view.screen.on_unmount()
    view.screen._refresh_detail_controls()

    assert state.calculation_status == "idle"
    _assert_no_full_report(view)


def test_a_result_with_one_level_ignores_the_key(monkeypatch):
    view = _running_calculation(monkeypatch, FilterState(output_format="json"))

    _shown(view, _outcome('{"json": 1}'))

    _assert_no_full_report(view)


def test_an_older_result_with_the_same_summary_is_not_current(monkeypatch, tmp_path):
    """Two revisions can share a summary and differ in their full reports: the screen judges
    by revision, so it neither switches to nor saves the newer result's text."""
    state = FilterState(category="lowpass")
    view = _running_calculation(monkeypatch, state)
    view.w.update({f"#{n.replace('_', '-')}": w for n, w in _export_widgets("export-txt").items()})
    _shown(view, _outcome("summary", "older full report"))
    monkeypatch.chdir(tmp_path)

    revision = state.begin_calculation()
    assert state.publish_success(revision, "summary", {"ok": 1}, full_output_text="newer")

    _assert_key_and_button_do_nothing(view)
    # Published outside the screen's worker: the screen hides its controls when it next
    # refreshes them.
    view.screen._refresh_detail_controls()
    _assert_no_full_report(view)
    view.screen.notify.reset_mock()
    view.screen._save_export()
    assert list(tmp_path.iterdir()) == []
    view.screen.notify.assert_called_once_with(NOTHING_TO_EXPORT_MESSAGE, severity="warning")


def test_a_replaced_state_with_the_same_revision_is_not_current(monkeypatch, tmp_path):
    """A new state counts its revisions from zero again: the screen judges by the state too,
    so it neither switches to nor saves another state's result with the same revision."""
    state = FilterState(category="lowpass")
    view = _running_calculation(monkeypatch, state)
    view.w.update({f"#{n.replace('_', '-')}": w for n, w in _export_widgets("export-txt").items()})
    _shown(view, _outcome("summary", "full report"))
    monkeypatch.chdir(tmp_path)

    other = FilterState(category="lowpass")
    revision = other.begin_calculation()
    assert revision == state.calculation_revision
    assert other.publish_success(revision, "other summary", {"ok": 1}, full_output_text="other")
    view.app.filter_state = other

    _assert_key_and_button_do_nothing(view)
    view.screen._refresh_detail_controls()
    _assert_no_full_report(view)
    view.screen.notify.reset_mock()
    view.screen._save_export()
    assert list(tmp_path.iterdir()) == []
    view.screen.notify.assert_called_once_with(NOTHING_TO_EXPORT_MESSAGE, severity="warning")


@pytest.mark.parametrize("detail", [SUMMARY, FULL])
def test_text_as_shown_saves_the_level_on_screen(monkeypatch, tmp_path, detail):
    state = _published(**LOWPASS)
    monkeypatch.chdir(tmp_path)
    view = _results_screen(
        monkeypatch, state, results_text=Mock(spec=Static), **_export_widgets("export-txt")
    )
    view.screen._result_revision = state.calculation_revision
    view.screen.action_show_detail(detail)

    view.screen._save_export()

    [saved] = tmp_path.iterdir()
    shown = state.full_output_text if detail == FULL else state.output_text
    assert saved.read_text(encoding="utf-8") == shown + "\n"


@pytest.mark.parametrize(("pressed_on", "switched_to"), [(SUMMARY, FULL), (FULL, SUMMARY)])
def test_a_save_waiting_for_its_sidecar_saves_the_text_shown_when_save_was_pressed(
    monkeypatch, tmp_path, pressed_on, switched_to
):
    """A text save that waits for its response data file's own design writes the text that
    was on screen when Save was pressed, whatever is shown when the design arrives. (Today
    the response data file always reuses the result shown, so the wait is forced here.)"""
    state = _published(**LOWPASS, export_format="json")
    monkeypatch.setattr(state, "needs_own_design", lambda document: document == "response-json")
    monkeypatch.chdir(tmp_path)
    view = _results_screen(
        monkeypatch, state, results_text=Mock(spec=Static), **_export_widgets("export-txt")
    )
    view.screen._result_revision = state.calculation_revision
    view.screen._accept_worker_events = True
    worker = Mock(is_running=True)
    view.screen.run_worker = Mock(return_value=worker)  # type: ignore[assignment]
    view.screen.action_show_detail(pressed_on)

    view.screen._save_export()
    assert list(tmp_path.iterdir()) == []
    view.screen.action_show_detail(switched_to)
    designs = {"response-json": design(state.document_request("response-json"))}
    view.screen.run_worker.assert_called_once()
    view.screen.on_worker_state_changed(_worker_event(worker, "SUCCESS", result=designs))

    [text] = tmp_path.glob("lowpass-*[0-9].txt")
    [response] = tmp_path.glob("lowpass-*-response.json")
    shown = state.full_output_text if pressed_on == FULL else state.output_text
    assert text.read_text(encoding="utf-8") == shown + "\n"
    assert response.read_text(encoding="utf-8").startswith("{")


# One mounted journey ----------------------------------------------------------------------


def test_the_full_report_key_button_and_save_in_a_running_app(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    async def exercise() -> None:
        app = FilterWizardApp()
        app.filter_state = FilterState(**LOWPASS, **BUILD)
        async with app.run_test(size=(120, 60)) as pilot:
            await pilot.pause()
            app.push_screen(ResultsScreen())
            await pilot.pause()
            await app.workers.wait_for_complete()
            await pilot.pause()
            screen = app.screen
            state = app.filter_state
            text = screen.query_one("#results-text", Static)
            button = screen.query_one("#detail-btn", Button)
            hint = screen.query_one("#nav-hint", Static)
            assert state.calculation_status == "success"
            assert str(text.content) == state.output_text
            assert button.display and str(button.label) == FULL_REPORT_LABEL
            assert str(hint.content) == nav_hint(FULL)

            await pilot.press("f")
            await pilot.pause()
            assert str(text.content) == state.full_output_text
            assert str(button.label) == SUMMARY_LABEL
            assert str(hint.content) == nav_hint(SUMMARY)

            await pilot.click("#detail-btn")
            await pilot.pause()
            assert str(text.content) == state.output_text

            await pilot.press("f")
            await pilot.pause()
            await pilot.click("#export-btn")
            await pilot.pause()
            await pilot.click("#save-btn")
            await pilot.pause()
            [saved] = tmp_path.glob("lowpass-*.txt")
            assert saved.read_text(encoding="utf-8") == state.full_output_text + "\n"

    asyncio.run(exercise())
