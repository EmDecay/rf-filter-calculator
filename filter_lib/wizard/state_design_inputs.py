"""What the wizard's result and saved files use, by the shared applicability rule.

``FilterState`` holds every control's visible value; this mixin turns those values into
the shared ``DesignRequest`` and ``RenderOptions`` for the result shown and for each
saved document. A control the rule (``filter_lib.design.option_applicability``) disables
is left out of the result, as the CLI does without the flag, and reaches each saved
document it applies to (``document_options``, the web downloads' mapping).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from filter_lib.design.inductor_q_option_inputs import INDUCTOR_Q_ENTERED
from filter_lib.design.option_applicability import (
    ALLOW_SUB_PF,
    BUILD,
    BUILD_INDUCTORS,
    CAPACITOR_GRADE,
    CAPACITOR_TOLERANCE,
    COUPLER_PARTS,
    ESERIES,
    INDUCTOR_DETAIL,
    LOSS_Q,
    LOSS_Q_NOT_SHOWN_MESSAGE,
    OPTIONS,
    RAW_UNITS,
    RESPONSE_DOCUMENTS,
    STRAY_CAPACITANCE,
    TEXT_PLOT,
    OutputChoices,
    document_options,
    document_reason,
    inapplicable_options,
)
from filter_lib.shared.build_types import BuildConfig
from filter_lib.shared.capacitor_grades import DEFAULT_GRADE
from filter_lib.shared.cli_aliases import DEFAULT_ESERIES
from filter_lib.shared.coupler_tee import DEFAULT_COUPLER_PARTS
from filter_lib.shared.end_coupling import DEFAULT_END_COUPLING
from filter_lib.shared.eseries import DEFAULT_STRAY_CAPACITANCE_F
from filter_lib.shared.inductor_suggestion import (
    DEFAULT_BUILD_INDUCTORS,
    DEFAULT_INDUCTOR_DETAIL,
    FORCED_KINDS,
    NON_DEFAULT_TABLE_DETAILS,
)

if TYPE_CHECKING:
    from filter_lib.design import DesignRequest, DesignResult, RenderOptions

# Saved CSV refuses a build simulation that was shown (the CSV has no place for it).
CSV_WITH_BUILD_MESSAGE = "CSV cannot include the build simulation. Save as Text or JSON."
# Other documents a result can be saved as (``DOCUMENT_FORMATS`` keys).
JSON_DOCUMENT = "json"
CSV_DOCUMENT = "csv"
# The response data file (``--plot-data``) is one of the shared ``RESPONSE_DOCUMENTS``.


def build_inductor_q_mode(choice: str) -> str | None:
    """``BuildConfig.inductor_q_mode`` for an "Inductor Q from" choice.

    The entered value (the default) is no mode, as without ``--inductor-q stated``; any
    other choice is passed on, so ``BuildConfig`` refuses one it does not know.
    """
    return None if choice == INDUCTOR_Q_ENTERED else choice


class DesignInputsMixin:
    """Option rules and shared design inputs for ``FilterState`` (see the module)."""

    # -- Which options apply (the shared rule) --------------------------------------

    @property
    def shown_format(self) -> str:
        """The output format of the result: table, quiet (Values only), json, or csv."""
        if self.output_format == "table" and self.quiet:
            return "quiet"
        return self.output_format

    @property
    def has_resonator_q(self) -> bool:
        """Whether a resonator Q (Qu, inductor Q, or capacitor Q) is entered (band-pass only)."""
        return self.category == "bandpass" and any(
            value is not None for value in (self.qu, self.ql, self.qc)
        )

    def option_choices(self) -> OutputChoices:
        """The choices the shared rule judges, as shown."""
        return OutputChoices(
            output_format=self.shown_format,
            eseries=None if self.eseries == "none" else self.eseries,
            raw=self.raw_units,
            build=self.build_analysis_enabled,
            inductor_detail=self.inductor_detail,
        )

    def option_reasons(self) -> dict[str, str]:
        """``{option: reason}`` for each option the shown output cannot apply."""
        return inapplicable_options(self.option_choices())

    def set_options(self) -> frozenset[str]:
        """The options the user set. A standard-values choice is always set."""
        chosen = {
            ESERIES: True,
            ALLOW_SUB_PF: self.allow_sub_pf,
            CAPACITOR_GRADE: self.capacitor_grade != DEFAULT_GRADE,
            CAPACITOR_TOLERANCE: bool(self.capacitor_tolerance_text.strip()),
            STRAY_CAPACITANCE: bool(self.stray_capacitance_text.strip()),
            # Auto is what leaving the CLI flag out means; only band-pass has the control.
            COUPLER_PARTS: (
                self.category == "bandpass" and self.coupler_parts != DEFAULT_COUPLER_PARTS
            ),
            INDUCTOR_DETAIL: self.inductor_detail in NON_DEFAULT_TABLE_DETAILS,
            TEXT_PLOT: self.show_plot,
            RAW_UNITS: self.raw_units,
            BUILD: self.build_analysis_enabled,
            # Only a forced kind is an option the rule can disable; Auto and Calculated
            # values always apply (see _build_inductors_for).
            BUILD_INDUCTORS: self.build_inductors in FORCED_KINDS,
            LOSS_Q: self.has_resonator_q,
        }
        return frozenset(option for option in OPTIONS if chosen[option])

    def applied_options(self) -> frozenset[str]:
        """The options the result uses: those set, less those the rule disables."""
        return self.set_options().difference(self.option_reasons())

    def document_options(self, document: str) -> frozenset[str]:
        """The options a saved ``document`` (``DOCUMENT_FORMATS`` key) uses.

        A saved JSON or CSV keeps the options the result used (a CSV may then refuse
        one, see ``document_refusal``). The response data file is the ideal response,
        like the web's response downloads: every option is judged by that document's
        rule alone, so resonator Q and the build are left out of it, never refused.
        """
        applied = self.applied_options()
        if document in RESPONSE_DOCUMENTS:
            applied = frozenset()
        return document_options(
            self.option_choices(),
            document,
            applied=applied,
            visible=self.set_options().difference(applied),
        )

    @property
    def runs_build(self) -> bool:
        """Whether the result shown includes the build simulation."""
        return BUILD in self.applied_options()

    def document_refusal(self, document: str) -> str | None:
        """Why ``document`` cannot be saved for the result shown, or ``None``.

        Only a CSV refuses: it has no place for a build simulation or for resonator Q
        that the result used (the CLI refuses those flags there too). A disabled control
        never blocks a document.
        """
        if document != CSV_DOCUMENT:
            return None
        applied = self.applied_options()
        if BUILD in applied:
            return CSV_WITH_BUILD_MESSAGE
        if LOSS_Q in applied and document_reason(document, LOSS_Q) is not None:
            # A refusal, in the CLI's words: the result used the values.
            return LOSS_Q_NOT_SHOWN_MESSAGE
        return None

    # -- Shared design inputs ----------------------------------------------------------

    def _eseries_for(self, options: frozenset[str]) -> str | None:
        """The standard values used: the choice when it applies, else the CLI default."""
        if ESERIES not in options:
            return DEFAULT_ESERIES
        return None if self.eseries == "none" else self.eseries

    def _build_inductors_for(self, options: frozenset[str], include_build: bool) -> str:
        """The build inductors used: only with the build; a forced kind where it applies."""
        if not include_build:
            return DEFAULT_BUILD_INDUCTORS
        if self.build_inductors in FORCED_KINDS and BUILD_INDUCTORS not in options:
            return DEFAULT_BUILD_INDUCTORS
        return self.build_inductors

    def _inductor_detail_for(self, options: frozenset[str]) -> str:
        """The inductor detail used: None on every output, full or compact where it applies."""
        if self.inductor_detail == "none" or INDUCTOR_DETAIL in options:
            return self.inductor_detail
        return DEFAULT_INDUCTOR_DETAIL

    def make_build_config(self) -> BuildConfig:
        """Return the shared build settings for the current controls."""
        return BuildConfig(
            inductor_tolerance_pct=self.build_inductor_tolerance_pct,
            inductor_q=self.build_inductor_q,
            inductor_q_mode=build_inductor_q_mode(self.build_inductor_q_mode),
            capacitor_q=self.build_capacitor_q,
            source_resistance_ohm=self.build_source_resistance_ohm,
            load_resistance_ohm=self.build_load_resistance_ohm,
            reference_frequency_hz=self.build_reference_frequency_hz,
            sample_count=self.build_sample_count,
            seed=self.build_seed,
            grid_points=self.build_grid_points,
        )

    def _design_request(self, options: frozenset[str], include_build: bool) -> DesignRequest:
        from filter_lib.design import DesignRequest

        bandpass = self.category == "bandpass"
        resonator_q = bandpass and LOSS_Q in options
        # A band preset gives every frequency itself (CLI --band without -f/-b/--fl/--fh).
        custom = self.band is None
        return DesignRequest(
            category=self.category,
            filter_type=self.filter_type,
            topology=self.topology,
            frequency_hz=self.frequency_hz if custom else None,
            impedance=self.impedance,
            order=self.order,
            ripple_db=self.ripple_db,
            bandwidth_hz=self.bandwidth_hz if bandpass and custom else None,
            requested_f_low_hz=self.requested_f_low_hz if bandpass and custom else None,
            requested_f_high_hz=self.requested_f_high_hz if bandpass and custom else None,
            band=self.band,
            qu=self.qu if resonator_q else None,
            ql=self.ql if resonator_q else None,
            qc=self.qc if resonator_q else None,
            resonator_impedance=self.resonator_impedance if bandpass else None,
            resonator_inductance=self.resonator_inductance if bandpass else None,
            # A design input, not an output option: no rule ever leaves it out.
            end_coupling=self.end_coupling if bandpass else DEFAULT_END_COUPLING,
            eseries=self._eseries_for(options),
            allow_sub_pf=ALLOW_SUB_PF in options,
            capacitor_grade=self.capacitor_grade if CAPACITOR_GRADE in options else DEFAULT_GRADE,
            capacitor_tolerance_pct=(
                self.capacitor_tolerance_pct if CAPACITOR_TOLERANCE in options else None
            ),
            stray_capacitance_f=(
                self.stray_capacitance_f
                if STRAY_CAPACITANCE in options
                else DEFAULT_STRAY_CAPACITANCE_F
            ),
            coupler_parts=(
                self.coupler_parts if COUPLER_PARTS in options else DEFAULT_COUPLER_PARTS
            ),
            inductor_suggestions=self._inductor_detail_for(options),
            # The wizard has no SPICE output, so the build settings matter only to a build.
            build_inductors=self._build_inductors_for(options, include_build),
            realization=self.make_build_config() if include_build else None,
            run_build_analysis=include_build,
        )

    def to_design_request(self) -> DesignRequest:
        """Return the shared design request for the result shown.

        ``order`` carries the component count for ladders and the resonator count for
        bandpass; ``topology`` carries the coupling id for bandpass. The build
        simulation is part of the request when the result shows it.
        """
        return self._design_request(self.applied_options(), include_build=self.runs_build)

    def document_request(self, document: str) -> DesignRequest:
        """The design request of a saved ``document`` (``DOCUMENT_FORMATS`` key).

        Only a saved JSON can carry the build. A build the result did not use was not
        checked when the result was shown; if its fields could not be read, the saved
        JSON reports why here. The response data file is the ideal response, which no
        standard-capacitor option, resonator Q or build changes, so it is always the
        result shown.
        """
        if document in RESPONSE_DOCUMENTS:
            return self.design_outcome.request if self.design_outcome else self.to_design_request()
        options = self.document_options(document)
        include_build = document == JSON_DOCUMENT and BUILD in options
        if include_build and self.build_input_error is not None:
            raise ValueError(self.build_input_error)
        typed = {CAPACITOR_TOLERANCE, STRAY_CAPACITANCE} & options
        if typed and self.capacitor_input_error is not None:
            raise ValueError(self.capacitor_input_error)
        return self._design_request(options, include_build=include_build)

    def needs_own_design(self, document: str) -> bool:
        """Whether a saved ``document`` needs a design the result shown cannot give.

        The result is reused only for an equal request (same inputs and the same build;
        the table-only inductor detail does not count, as no saved file shows it); any
        other document is designed when it is saved, unless that was already done.
        """
        outcome = self.design_outcome
        shown = outcome.request if outcome is not None else self.to_design_request()
        request = self.document_request(document)
        if _same_documents(request, shown):
            return False
        stored = self.document_designs.get(document)
        return stored is None or not _same_documents(stored.request, request)

    def to_render_options(self) -> RenderOptions:
        """Return the shared render options for the result shown.

        Unlike the CLI, the wizard ends its table without a blank line and adds a line
        telling the ideal design above from the build simulation below.
        """
        from filter_lib.design import RenderOptions

        applied = self.applied_options()
        return RenderOptions(
            output_format=self.shown_format,
            raw=RAW_UNITS in applied,
            show_plot=TEXT_PLOT in applied,
            trailing_blank=False,
            build_target_note=True,
        )

    def document_render_options(self, document: str) -> RenderOptions:
        """Render options of a saved JSON or CSV document (``--format json``/``csv``)."""
        from filter_lib.design import RenderOptions

        return RenderOptions(output_format=document)

    def design_result(self, document: str | None = None) -> DesignResult:
        """Return the shared ``DesignResult`` of the result shown, or of a saved document.

        A document reuses the result shown when its request is equal; otherwise it uses
        its own design, which the results screen calculates on Save.
        """
        from .state import INTERNAL_NO_RESULT_MESSAGE

        outcome = self.design_outcome
        if outcome is None:
            raise ValueError(INTERNAL_NO_RESULT_MESSAGE)
        if document is None:
            return outcome
        request = self.document_request(document)
        if _same_documents(request, outcome.request):
            return outcome
        stored = self.document_designs.get(document)
        if stored is None or not _same_documents(stored.request, request):
            raise ValueError(INTERNAL_NO_RESULT_MESSAGE)
        return stored


def _same_documents(first: DesignRequest, second: DesignRequest) -> bool:
    """Whether two requests give the same saved files (the table-only detail aside)."""
    return first.without_table_detail() == second.without_table_detail()
