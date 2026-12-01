"""Tests for wizard state management."""

from copy import deepcopy
from dataclasses import replace

import pytest

from filter_lib.design import design
from filter_lib.shared.build_simulation import BuildConfig
from filter_lib.wizard.state import FilterState


class TestFilterState:
    """Tests for FilterState dataclass."""

    def test_default_values(self):
        """Test FilterState has correct default values."""
        state = FilterState()
        assert state.category == ""
        assert state.filter_type == "butterworth"
        assert state.topology == "pi"
        assert state.frequency_hz == 0.0
        assert state.bandwidth_hz == 0.0
        assert state.impedance == 50.0
        assert state.order == 3
        assert state.ripple_db == 0.5
        assert state.eseries == "E24"
        assert state.output_format == "table"
        assert state.show_plot is False
        assert state.export_format is None
        assert state.raw_units is False
        assert state.quiet is False
        assert state.inductor_detail == "best"
        assert state.build_analysis_enabled is False
        defaults = BuildConfig()
        assert state.build_inductor_tolerance_pct == defaults.inductor_tolerance_pct is None
        assert (state.capacitor_grade, state.capacitor_tolerance_pct) == ("standard", None)
        assert (state.capacitor_tolerance_text, state.stray_capacitance_text) == ("", "")
        assert state.coupler_parts == "auto"
        assert state.end_coupling == "auto"
        assert state.build_inductor_q is None
        assert state.build_capacitor_q is None
        assert state.build_reference_frequency_hz is None
        assert (state.qu, state.ql, state.qc) == (None, None, None)
        assert (state.requested_f_low_hz, state.requested_f_high_hz) == (None, None)
        assert state.build_source_resistance_ohm is None
        assert state.build_load_resistance_ohm is None
        assert state.build_sample_count == 0
        assert state.build_seed == 0
        assert state.build_grid_points == 601
        assert state.build_inductors == "auto"
        assert state.build_analysis is None
        assert state.resonator_impedance is None
        assert state.resonator_inductance is None
        assert state.calculation_status == "idle"
        assert state.calculation_error is None
        assert state.calculation_revision == 0
        assert state.result == {}
        assert state.output_text == ""

    def test_begin_calculation_clears_stale_result_synchronously(self):
        state = FilterState(
            result={"old": True},
            output_text="old output",
            calculation_status="success",
            calculation_error="old error",
            build_analysis={"old": True},
        )

        revision = state.begin_calculation()

        assert revision == 1
        assert state.calculation_status == "pending"
        assert state.calculation_error is None
        assert state.result == {}
        assert state.output_text == ""
        assert state.build_analysis is None
        assert not state.is_exportable

    def test_invalidate_calculation_makes_old_revision_stale(self):
        state = FilterState(
            result={"old": True},
            output_text="old output",
            calculation_status="success",
        )
        previous_revision = state.calculation_revision

        state.invalidate_calculation()

        assert state.calculation_revision == previous_revision + 1
        assert state.calculation_status == "idle"
        assert state.result == {}
        assert state.output_text == ""

    def test_calculation_copy_is_independent(self):
        state = FilterState(category="lowpass", result={"nested": {"value": 1}})
        snapshot = state.calculation_copy()

        snapshot.result["nested"]["value"] = 2
        snapshot.category = "highpass"

        assert state.category == "lowpass"
        assert state.result == {"nested": {"value": 1}}
        assert deepcopy(snapshot.result) != state.result

    def test_publish_outcome_rejects_stale_revision(self):
        state = FilterState()
        old_revision = state.begin_calculation()
        current_revision = state.begin_calculation()

        assert not state.publish_success(old_revision, "old", {"old": True})
        assert not state.publish_error(old_revision, "late failure")
        assert state.calculation_status == "pending"
        assert state.publish_success(current_revision, "current", {"current": True})
        assert state.calculation_status == "success"
        assert state.output_text == "current"
        assert state.result == {"current": True}
        assert state.is_exportable

    def test_a_published_revision_cannot_be_published_again(self):
        state = FilterState()
        revision = state.begin_calculation()
        assert state.publish_success(revision, "current", {"current": True})

        assert not state.publish_error(revision, "duplicate event")
        assert not state.publish_success(revision, "duplicate", {"duplicate": True})
        assert not state.cancel_calculation(revision)
        assert (state.calculation_status, state.output_text) == ("success", "current")

    def test_publish_failure_clears_previous_success(self):
        state = FilterState(
            result={"old": True},
            output_text="old output",
            calculation_status="success",
            build_analysis={"old": True},
        )
        revision = state.begin_calculation()

        assert state.publish_error(revision, "solver failed")
        assert state.calculation_status == "error"
        assert state.calculation_error == "solver failed"
        assert state.result == {}
        assert state.output_text == ""
        assert state.build_analysis is None
        assert not state.is_exportable

    @pytest.mark.parametrize(
        "output_text, result",
        [("", {}), (" \n ", {"ok": True}), ("table", {})],
        ids=["both-empty", "blank-text", "no-result"],
    )
    def test_empty_success_is_published_as_error_and_returns_false(self, output_text, result):
        state = FilterState()
        revision = state.begin_calculation()

        published = state.publish_success(revision, output_text, result)

        assert not published
        assert state.calculation_status == "error"
        assert (
            state.calculation_error
            == "Internal error: the calculation returned no result. Please report this."
        )
        assert not state.is_exportable

    def test_new_success_can_replace_a_previous_failure(self):
        state = FilterState()
        failed_revision = state.begin_calculation()
        state.publish_error(failed_revision, "first attempt failed")

        success_revision = state.begin_calculation()
        published = state.publish_success(success_revision, "new result", {"ok": True})

        assert published
        assert state.calculation_status == "success"
        assert state.calculation_error is None
        assert state.is_exportable

    def test_build_config_uses_wizard_advanced_values(self):
        state = FilterState(
            eseries="E96",
            capacitor_tolerance_pct=2.0,
            capacitor_tolerance_text="2",
            build_inductor_tolerance_pct=7.5,
            build_inductor_q=120.0,
            build_capacitor_q=500.0,
            build_source_resistance_ohm=25.0,
            build_load_resistance_ohm=100.0,
            build_sample_count=7,
            build_seed=42,
            build_grid_points=301,
            build_inductors="calculated",
        )

        config = state.make_build_config()

        assert isinstance(config, BuildConfig)
        request = replace(
            state, category="lowpass", frequency_hz=10e6, build_analysis_enabled=True
        ).to_design_request()
        assert (request.eseries, request.capacitor_tolerance_pct) == ("E96", 2.0)
        assert (request.realization, request.build_inductors) == (config, "calculated")
        assert config.inductor_tolerance_pct == 7.5
        assert config.inductor_q == 120.0
        assert config.capacitor_q == 500.0
        assert config.source_resistance_ohm == 25.0
        assert config.load_resistance_ohm == 100.0
        assert config.sample_count == 7
        assert config.seed == 42
        assert config.grid_points == 301

    def test_build_config_carries_the_q_reference_frequency(self):
        state = FilterState(eseries="E12", build_reference_frequency_hz=7e6)
        config = state.make_build_config()

        request = replace(state, category="lowpass", frequency_hz=10e6).to_design_request()
        assert (request.eseries, config.reference_frequency_hz) == ("E12", 7e6)
        assert config.resonator_q is None

    @pytest.mark.parametrize(
        "detail, build_inductors, requested, kind",
        [
            ("best", "auto", "auto", "toroid"),
            ("best", "calculated", "calculated", None),
            ("none", "auto", "auto", None),
            # A forced kind is disabled while suggestions are None (CLI refusal).
            ("none", "toroid", "auto", None),
        ],
    )
    def test_no_inductor_suggestions_also_leave_them_out_of_the_build(
        self, detail, build_inductors, requested, kind
    ):
        state = FilterState(
            category="lowpass",
            frequency_hz=10e6,
            inductor_detail=detail,
            build_analysis_enabled=True,
            build_inductors=build_inductors,
            build_grid_points=51,
        )

        request = state.to_design_request()
        inductors = design(request).parts.inductors.values()

        assert (request.inductor_suggestions, request.build_inductors) == (detail, requested)
        assert inductors
        for part in inductors:
            assert (None if part.build_pick is None else part.build_pick.kind) == kind

    def test_resonator_q_reaches_only_a_bandpass_request_whose_output_shows_it(self):
        state = FilterState(
            category="bandpass", frequency_hz=14.175e6, bandwidth_hz=350e3, qu=200.0
        )
        assert state.to_design_request().qu == 200.0

        state.output_format = "csv"
        assert state.to_design_request().qu is None
        assert state.document_request("json").qu == 200.0

    @pytest.mark.parametrize("output_format", ["table", "quiet", "json", "csv"])
    def test_end_coupling_reaches_every_bandpass_request(self, output_format):
        """A design input: the result shown and every saved file use it, whatever the format."""
        state = FilterState(
            category="bandpass",
            frequency_hz=14.175e6,
            bandwidth_hz=350e3,
            output_format=output_format,
            end_coupling="tapped",
        )

        assert state.to_design_request().end_coupling == "tapped"
        for document in ("json", "csv", "response-json", "response-csv"):
            assert state.document_request(document).end_coupling == "tapped", document

    def test_a_ladder_request_never_carries_the_end_coupling(self):
        """A value left from a band-pass design does not reach a ladder (which has no ends)."""
        state = FilterState(category="lowpass", frequency_hz=10e6, end_coupling="tapped")

        assert state.to_design_request().end_coupling == "auto"
        assert state.document_request("json").end_coupling == "auto"

    @pytest.mark.parametrize("detail", ["best", "full", "compact", "none"])
    def test_inductor_choices_map_to_the_cli_values(self, detail):
        state = FilterState(category="lowpass", frequency_hz=10e6, inductor_detail=detail)

        assert state.to_design_request().inductor_suggestions == detail

    def test_a_detail_the_output_cannot_show_falls_back_to_the_cli_default(self):
        state = FilterState(
            category="lowpass", frequency_hz=10e6, inductor_detail="full", output_format="json"
        )

        assert state.to_design_request().inductor_suggestions == "best"
        # None is not a table detail: it leaves the suggestions out of every output.
        state.inductor_detail = "none"
        assert state.to_design_request().inductor_suggestions == "none"

    def test_build_analysis_is_required_for_exportable_build_success(self):
        state = FilterState(build_analysis_enabled=True)
        revision = state.begin_calculation()

        assert state.publish_success(revision, "result", {"ok": True})
        assert not state.is_exportable

    def test_build_analysis_publishes_and_clears_with_result_lifecycle(self):
        state = FilterState(build_analysis_enabled=True)
        revision = state.begin_calculation()
        analysis = {"same_worker_analysis": True}

        assert state.publish_success(revision, "result", {"ok": True}, analysis)
        assert state.build_analysis == analysis
        assert state.is_exportable

        state.invalidate_calculation()
        assert state.build_analysis is None
        assert not state.is_exportable
