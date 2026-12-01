"""Turn a submitted design form into the shared request, render options, and build config.

Field names mirror the CLI flags (``frequency``, ``impedance``, ``components`` or
``resonators``, ``ripple``, ``bandwidth``, ``f_low``, ``f_high``, ``qu``, ``ql``,
``qc``, ``resonator_impedance``, ``resonator_inductance``, ``eseries``,
``allow_sub_pf``, ``capacitor_grade``, ``capacitor_tolerance_pct``, ``stray_capacitance``,
``coupler_parts`` and ``end_coupling`` (band-pass only), ``inductor_suggestions``, ``raw``,
``plot``, ``sim_build``, ``build_*``, ``build_inductors``). Units are parsed with the CLI's parsers
and labels (so a value the CLI would reject gets the CLI's message), defaults come from the
CLI's constants, and all cross-field rules are left to ``DesignRequest`` and
``RenderOptions`` so the web reports the CLI's messages. Messages only the form can
produce (a blank required field, a non-number) name the field's visible label.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..bandpass.input_validation import RESONATOR_COUNT_MESSAGE
from ..design import DesignRequest, RenderOptions, band_from_edges
from ..design.capacitor_policy_inputs import (
    CAPACITOR_GRADE_LABEL,
    parse_stray_field,
    parse_tolerance_field,
)
from ..design.coupler_option_inputs import COUPLER_PARTS_BANDPASS_ONLY_MESSAGE, COUPLER_PARTS_LABEL
from ..design.design_request import CATEGORIES
from ..design.end_coupling_option_inputs import (
    END_COUPLING_BANDPASS_ONLY_MESSAGE,
    END_COUPLING_LABEL,
)
from ..design.inductor_option_inputs import BUILD_INDUCTORS_LABEL, INDUCTOR_DETAIL_LABEL
from ..design.option_applicability import (
    ALLOW_SUB_PF,
    BUILD,
    BUILD_INDUCTORS,
    CAPACITOR_GRADE,
    CAPACITOR_TOLERANCE,
    COUPLER_PARTS,
    INDUCTOR_DETAIL,
    LOSS_Q,
    RAW_UNITS,
    STRAY_CAPACITANCE,
    TEXT_PLOT,
    OutputChoices,
    option_reason,
    require_applicable,
)
from ..design.render_options import BUILD_NEEDS_ESERIES_MESSAGE, ESERIES_OPTION_LABEL
from ..shared.band_presets import CUSTOM_BAND_VALUE, band_from_choice
from ..shared.build_types import BuildConfig
from ..shared.capacitor_grades import DEFAULT_GRADE, GRADE_NAMES
from ..shared.cli_aliases import (
    COMPONENT_COUNT_MESSAGE,
    DEFAULT_COMPONENTS,
    DEFAULT_ESERIES,
    DEFAULT_IMPEDANCE,
    DEFAULT_RESONATORS,
    DEFAULT_RIPPLE_DB,
    RIPPLE_RANGE_MESSAGE,
    resolve_filter_type,
)
from ..shared.cli_argument_parsers import require_count
from ..shared.cli_bandpass_output_validation import (
    CAPACITOR_Q_LABEL,
    INDUCTOR_Q_LABEL,
    QU_LABEL,
)
from ..shared.cli_helpers import FILTER_TYPE_CHOICES, validate_filter_args
from ..shared.coupler_tee import COUPLER_PARTS_CHOICES, DEFAULT_COUPLER_PARTS
from ..shared.end_coupling import DEFAULT_END_COUPLING, END_COUPLING_CHOICES
from ..shared.inductor_suggestion import (
    BUILD_INDUCTOR_CHOICES,
    DEFAULT_BUILD_INDUCTORS,
    DEFAULT_INDUCTOR_DETAIL,
    FORCED_KINDS,
    INDUCTOR_DETAILS,
    NON_DEFAULT_TABLE_DETAILS,
)
from ..shared.numeric import require_positive_finite
from ..shared.parsing import parse_frequency, parse_impedance, parse_inductance
from .build_form_parsing import BUILD_FIELD_DEFAULTS, parse_build_config
from .form_values import FormData, choice, flag, float_or, int_or, optional_float, required, text

FILTER_TYPES = tuple(FILTER_TYPE_CHOICES)
OUTPUT_FORMATS = ("table", "quiet", "json", "csv")
ESERIES_CHOICES = ("E12", "E24", "E96", "none")
BAND_SPECS = ("center", "edges")


@dataclass(frozen=True)
class DesignForm:
    """Everything one submission asks for.

    ``request.run_build_analysis`` is set only when the build simulation was requested;
    ``request.realization`` is what the build and the chosen-parts SPICE deck use: the
    submitted build controls when that section is enabled, the defaults otherwise.
    """

    request: DesignRequest
    options: RenderOptions
    svg_plot: bool
    # Whether a stray capacitance was typed (blank takes the default, like the CLI).
    stray_entered: bool = False

    def option_choices(self) -> OutputChoices:
        """The submitted choices, as the shared applicability rule judges them."""
        options = self.options
        request = self.request
        return OutputChoices(
            output_format=options.output_format,
            eseries=request.eseries,
            raw=options.raw,
            build=request.run_build_analysis,
            inductor_detail=request.inductor_suggestions,
        )

    def require_applicable_options(self) -> None:
        """Refuse a ticked option the submitted output cannot apply, as the CLI does.

        The page disables such controls, so only a hand-made request (or a browser
        without JavaScript) reaches this. The E-series is not checked: the form always
        sends one, so the server cannot tell a choice from the default. Resonator Q is
        refused with the shared message naming only the Q values sent.
        """
        options = self.options
        request = self.request
        selected = (
            (RAW_UNITS, options.raw),
            (TEXT_PLOT, options.show_plot),
            (INDUCTOR_DETAIL, request.inductor_suggestions in NON_DEFAULT_TABLE_DETAILS),
            (ALLOW_SUB_PF, request.allow_sub_pf),
            (CAPACITOR_GRADE, request.capacitor_grade != DEFAULT_GRADE),
            (CAPACITOR_TOLERANCE, request.capacitor_tolerance_pct is not None),
            (STRAY_CAPACITANCE, self.stray_entered),
            # Auto is what leaving the CLI flag out means; only another choice counts.
            (COUPLER_PARTS, request.coupler_parts != DEFAULT_COUPLER_PARTS),
            (BUILD, request.run_build_analysis),
            # "Calculated values" is what None means anyway; only a forced kind counts.
            (BUILD_INDUCTORS, request.build_inductors in FORCED_KINDS),
        )
        choices = self.option_choices()
        require_applicable(choices, [option for option, ticked in selected if ticked])
        if option_reason(choices, LOSS_Q) is not None:
            request.reject_loss_q()


# Example designs prefilled on a fresh page: the README examples, the same values the
# wizard uses (10 MHz low-pass Pi and high-pass T; the 20 m band for band-pass). The
# band edges are the -3 dB edges of 14.175 MHz / 350 kHz, rounded to the band limits.
EXAMPLE_FIELDS = {
    "lowpass": {"topology": "pi", "frequency": "10MHz"},
    "highpass": {"topology": "t", "frequency": "10MHz"},
    "bandpass": {
        "coupling": "top",
        "band_spec": "center",
        "frequency": "14.175MHz",
        "bandwidth": "350kHz",
        "f_low": "14MHz",
        "f_high": "14.35MHz",
    },
}


def form_defaults(category: str) -> dict[str, str]:
    """Field values for a fresh form, using the CLI's defaults and help examples.

    Checkbox names map to ``"on"`` when checked by default; the web shows the
    response plot by default, a deliberate choice of this surface. The build fields
    are filled with the CLI's defaults, "Inductors in the build" included. Only the
    band-pass form has "Coupler parts" and "End coupling".
    """
    category_fields = (
        {
            "resonators": str(DEFAULT_RESONATORS),
            "coupler_parts": DEFAULT_COUPLER_PARTS,
            "end_coupling": DEFAULT_END_COUPLING,
        }
        if category == "bandpass"
        else {"components": str(DEFAULT_COMPONENTS)}
    )
    return {
        "filter_type": "butterworth",
        "band": CUSTOM_BAND_VALUE,
        "impedance": DEFAULT_IMPEDANCE,
        "ripple": f"{DEFAULT_RIPPLE_DB:g}",
        "eseries": DEFAULT_ESERIES,
        "capacitor_grade": DEFAULT_GRADE,
        "inductor_suggestions": DEFAULT_INDUCTOR_DETAIL,
        "output_format": "table",
        "svg_plot": "on",
        **BUILD_FIELD_DEFAULTS,
        **category_fields,
        **EXAMPLE_FIELDS[require_category(category)],
    }


def require_category(category: str) -> str:
    if category not in CATEGORIES:
        raise ValueError("Unknown filter category")
    return category


def _eseries(form: FormData) -> str | None:
    eseries = choice(form, "eseries", ESERIES_CHOICES, DEFAULT_ESERIES, ESERIES_OPTION_LABEL)
    return None if eseries == "none" else eseries


def _render_options(form: FormData) -> RenderOptions:
    return RenderOptions(
        output_format=choice(form, "output_format", OUTPUT_FORMATS, "table", "Output format"),
        raw=flag(form, "raw"),
        show_plot=flag(form, "plot"),
    )


def _band(form: FormData) -> str | None:
    """The chosen band preset, or ``None`` for "Custom" (plan decision PD13).

    A preset is one more frequency method: with one chosen, no frequency field is read,
    whatever the form still carries in them.
    """
    return band_from_choice(text(form, "band", CUSTOM_BAND_VALUE))


def _ladder_request(category: str, form: FormData, filter_type: str) -> DesignRequest:
    band = _band(form)
    impedance = parse_impedance(text(form, "impedance", DEFAULT_IMPEDANCE))
    components = int_or(form, "components", "Order", DEFAULT_COMPONENTS)
    frequency_hz = None
    if band is None:
        frequency_hz = parse_frequency(required(form, "frequency", "Cutoff frequency"))
        validate_filter_args(frequency_hz, impedance, components)
    else:
        require_positive_finite(impedance, "Impedance")
        require_count(components, COMPONENT_COUNT_MESSAGE)
    return DesignRequest(
        category=category,
        filter_type=filter_type,
        topology=choice(form, "topology", ("pi", "t"), "pi", "Topology"),
        frequency_hz=frequency_hz,
        impedance=impedance,
        order=components,
        ripple_db=_ripple(form, filter_type),
        allow_sub_pf=flag(form, "allow_sub_pf"),
        band=band,
    )


def _ripple(form: FormData, filter_type: str) -> float:
    """Read ripple only for Chebyshev; other types hide the field and ignore it."""
    if resolve_filter_type(filter_type) != "chebyshev":
        return DEFAULT_RIPPLE_DB
    try:
        return float_or(form, "ripple", "Passband ripple", DEFAULT_RIPPLE_DB)
    except ValueError:
        # Text that is not a number gets the same range message as any other bad ripple.
        raise ValueError(RIPPLE_RANGE_MESSAGE) from None


def _bandpass_band(
    form: FormData,
) -> tuple[float | None, float | None, float | None, float | None]:
    """Return center, bandwidth, and the requested edges when given by edges.

    A band preset gives none of them: its frequencies come from the preset.
    """
    if _band(form) is not None:
        return None, None, None, None
    if choice(form, "band_spec", BAND_SPECS, "center", "Band specification") == "edges":
        f_low = parse_frequency(
            required(form, "f_low", "Lower edge"), label="Lower cutoff frequency"
        )
        f_high = parse_frequency(
            required(form, "f_high", "Upper edge"), label="Upper cutoff frequency"
        )
        return (*band_from_edges(f_low, f_high), f_low, f_high)
    f0 = parse_frequency(required(form, "frequency", "Center frequency"), label="Center frequency")
    bw = parse_frequency(required(form, "bandwidth", "Bandwidth"), label="Bandwidth")
    return f0, bw, None, None


def _bandpass_request(form: FormData, filter_type: str) -> DesignRequest:
    f0, bw, f_low, f_high = _bandpass_band(form)
    impedance = parse_impedance(text(form, "impedance", DEFAULT_IMPEDANCE))
    # The range is checked before the Chebyshev odd-count rule, in the CLI's order.
    resonators = require_count(
        int_or(form, "resonators", "Number of resonators", DEFAULT_RESONATORS),
        RESONATOR_COUNT_MESSAGE,
    )
    tank_impedance = text(form, "resonator_impedance")
    tank_inductance = text(form, "resonator_inductance")
    return DesignRequest(
        category="bandpass",
        filter_type=filter_type,
        topology=choice(form, "coupling", ("top",), "top", "Coupling"),
        frequency_hz=f0,
        impedance=impedance,
        order=resonators,
        ripple_db=_ripple(form, filter_type),
        bandwidth_hz=bw,
        requested_f_low_hz=f_low,
        requested_f_high_hz=f_high,
        qu=optional_float(form, "qu", QU_LABEL),
        ql=optional_float(form, "ql", INDUCTOR_Q_LABEL),
        qc=optional_float(form, "qc", CAPACITOR_Q_LABEL),
        resonator_impedance=(
            parse_impedance(tank_impedance, label="Resonator impedance") if tank_impedance else None
        ),
        resonator_inductance=(
            parse_inductance(tank_inductance, label="Resonator inductance")
            if tank_inductance
            else None
        ),
        allow_sub_pf=flag(form, "allow_sub_pf"),
        band=_band(form),
        end_coupling=choice(
            form, "end_coupling", END_COUPLING_CHOICES, DEFAULT_END_COUPLING, END_COUPLING_LABEL
        ),
    )


# The download that uses the build's part Q, Q frequency, simulation resistances and inductors
# whether or not the build is ticked, as the CLI's ``--format spice`` does.
CHOSEN_PARTS_DECK = "spice-nominal"


def parse_design_form(category: str, form: FormData, document: str | None = None) -> DesignForm:
    """Validate a submission for ``category`` and return what it asks for.

    ``document`` is the download being made (``None`` for the result itself). The
    chosen-parts deck reads the build fields it uses even when the build is not ticked;
    every other output reads them only while it is.
    """
    require_category(category)
    filter_type = choice(form, "filter_type", FILTER_TYPES, "butterworth", "Response")
    if category == "bandpass":
        request = _bandpass_request(form, filter_type)
    else:
        request = _ladder_request(category, form, filter_type)
    if category != "bandpass":
        # Only the band-pass form offers "Coupler parts" and "End coupling", as only the
        # band-pass command has --coupler-parts and --end-coupling: a ladder request that
        # carries either is refused, Auto included.
        if "coupler_parts" in form:
            raise ValueError(COUPLER_PARTS_BANDPASS_ONLY_MESSAGE)
        if "end_coupling" in form:
            raise ValueError(END_COUPLING_BANDPASS_ONLY_MESSAGE)
    options = _render_options(form)
    # The request checks the standard values that sub-pF parts, the capacitor policy and
    # the build need, so every download gives the same answer.
    stray_text = text(form, "stray_capacitance")
    request = replace(
        request,
        eseries=_eseries(form),
        capacitor_grade=choice(
            form, "capacitor_grade", GRADE_NAMES, DEFAULT_GRADE, CAPACITOR_GRADE_LABEL
        ),
        capacitor_tolerance_pct=parse_tolerance_field(text(form, "capacitor_tolerance_pct")),
        stray_capacitance_f=parse_stray_field(stray_text),
        coupler_parts=choice(
            form, "coupler_parts", COUPLER_PARTS_CHOICES, DEFAULT_COUPLER_PARTS, COUPLER_PARTS_LABEL
        ),
    )
    detail = choice(
        form,
        "inductor_suggestions",
        INDUCTOR_DETAILS,
        DEFAULT_INDUCTOR_DETAIL,
        INDUCTOR_DETAIL_LABEL,
    )
    run_build = flag(form, "sim_build")
    build_inductors = DEFAULT_BUILD_INDUCTORS
    if run_build:
        # Whether the chosen output can show the build is checked by each route against
        # the document it actually produces.
        if request.eseries is None:
            raise ValueError(BUILD_NEEDS_ESERIES_MESSAGE)
        realization = parse_build_config(
            form,
            resonator_q_supplied=any(q is not None for q in (request.qu, request.ql, request.qc)),
        )
        build_inductors = choice(
            form,
            "build_inductors",
            BUILD_INDUCTOR_CHOICES,
            DEFAULT_BUILD_INDUCTORS,
            BUILD_INDUCTORS_LABEL,
        )
    elif document == CHOSEN_PARTS_DECK:
        # The deck uses part Q, the Q frequency, the simulation resistances and "Inductors in
        # the build" whether or not the build runs (the CLI's --format spice takes them alone).
        realization = parse_build_config(
            form,
            resonator_q_supplied=any(q is not None for q in (request.qu, request.ql, request.qc)),
            deck_only=True,
        )
        build_inductors = choice(
            form,
            "build_inductors",
            BUILD_INDUCTOR_CHOICES,
            DEFAULT_BUILD_INDUCTORS,
            BUILD_INDUCTORS_LABEL,
        )
    else:
        # Every other output reads the build fields only while the build is ticked.
        realization = BuildConfig()
    return DesignForm(
        request=replace(
            request,
            inductor_suggestions=detail,
            build_inductors=build_inductors,
            realization=realization,
            run_build_analysis=run_build,
        ),
        options=options,
        svg_plot=flag(form, "svg_plot"),
        stray_entered=bool(stray_text.strip()),
    )
