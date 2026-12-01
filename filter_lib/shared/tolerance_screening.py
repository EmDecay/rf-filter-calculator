"""Deterministic corners, seeded samples, and summaries for build screening."""

import math
import random
from collections.abc import Callable, Collection, Iterator
from dataclasses import replace

from .build_loss_models import derive_series_resistance
from .build_response import measure_circuit, measure_mask
from .build_types import (
    BuildConfig,
    CancellationCheck,
    CaseTuning,
    CircuitMeasurement,
    MetricSummary,
    ScreeningCase,
    TrimmerSetting,
    raise_if_cancelled,
)
from .circuit_model import CircuitElement, NamedCircuit
from .tank_tuning import TuningPlan, tune

MetricExtractor = Callable[[CircuitMeasurement], float | None]


def screened_elements(circuit: NamedCircuit) -> tuple[tuple[str, float], ...]:
    """Return ``(name, fractional tolerance)`` of each part the tolerance cases vary.

    Fixed elements (assumed parasitics, trimmers, and a capacitor held at its calculated
    value because its tolerance is unavailable, ``fixed_reason``) are left out, so adding one
    never changes the case list or the seeded draws of the real parts.
    """
    screened = []
    for element in circuit.elements:
        if element.fixed:
            continue
        if element.tolerance is None:
            raise ValueError(f"{element.name} has no tolerance for the tolerance cases")
        screened.append((element.name, element.tolerance))
    return tuple(screened)


def perturb_circuit(circuit: NamedCircuit, factors: tuple[tuple[str, float], ...]) -> NamedCircuit:
    """Apply one factor per varied part and keep its loss model coherent.

    A fixed element (an assumed parasitic) keeps its value even if a factor names it, and
    so does an element without a factor.
    """
    factor_by_name = dict(factors)
    perturbed: list[CircuitElement] = []
    for element in circuit.elements:
        if element.fixed or element.name not in factor_by_name:
            perturbed.append(element)
            continue
        value = element.value * factor_by_name[element.name]
        series_resistance = element.series_resistance_ohm
        if element.quality_factor is not None:
            series_resistance = derive_series_resistance(
                element.kind,
                value,
                element.quality_factor,
                element.loss_reference_frequency_hz,
            )
        perturbed.append(replace(element, value=value, series_resistance_ohm=series_resistance))
    return replace(circuit, elements=tuple(perturbed))


def iter_case_factors(
    physical_elements: tuple[tuple[str, float], ...], config: BuildConfig
) -> Iterator[tuple[str, tuple[tuple[str, float], ...]]]:
    """Deterministic cases, then stable seeded uniform samples, one case at a time.

    ``physical_elements`` pairs each varied part with its own fractional tolerance. A sample
    gives each part ``1 + u * tolerance`` with ``u`` uniform on [-1, 1] from that part's own
    generator, seeded with the seed and the part's name: a part's draws never depend on the
    other parts, so two builds of one design (a fixed and an adjustable T, say) give every part
    they share the same draw in every case. The samples are drawn as they are asked for, so a
    caller that stops early (a cancelled build) never draws the rest.
    """
    nominal = tuple((name, 1.0) for name, _tolerance in physical_elements)
    yield "nominal", nominal
    for direction, sign in (("low", -1.0), ("high", 1.0)):
        yield (
            f"coherent:{direction}",
            tuple((name, 1.0 + sign * tolerance) for name, tolerance in physical_elements),
        )
    for selected_name, tolerance in physical_elements:
        for direction, sign in (("low", -1.0), ("high", 1.0)):
            yield (
                f"one:{selected_name}:{direction}",
                tuple(
                    (name, 1.0 + sign * tolerance if name == selected_name else 1.0)
                    for name, _tolerance in physical_elements
                ),
            )
    generators = [
        (name, tolerance, random.Random(f"{config.seed}:{name}"))
        for name, tolerance in physical_elements
    ]
    for sample_index in range(1, config.sample_count + 1):
        yield (
            f"sample:{sample_index:04d}",
            tuple(
                (name, 1.0 + generator.uniform(-1.0, 1.0) * tolerance)
                for name, tolerance, generator in generators
            ),
        )


def case_factors(
    physical_elements: tuple[tuple[str, float], ...], config: BuildConfig
) -> list[tuple[str, tuple[tuple[str, float], ...]]]:
    """Every case of ``iter_case_factors``, as a list."""
    return list(iter_case_factors(physical_elements, config))


def percentile(values: list[float], quantile: float) -> float:
    """Return a linearly interpolated order statistic."""
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = quantile * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + fraction * (ordered[upper] - ordered[lower])


def _metric_extractors(category: str) -> tuple[tuple[str, MetricExtractor, bool], ...]:
    common = (
        ("peak_transducer_gain_db", lambda item: item.peak_transducer_gain_db, False),
        ("worst_passband_db", lambda item: item.worst_passband_db, False),
    )
    if category in ("lowpass", "highpass"):
        return common + (("cutoff_hz", lambda item: item.ladder_cutoff(category), True),)
    return common + (
        ("f_low_hz", lambda item: item.f_low, True),
        ("f_high_hz", lambda item: item.f_high, True),
        ("f0_hz", lambda item: item.f0, True),
        ("bw_hz", lambda item: item.bw, True),
    )


def summarize_cases(cases: tuple[ScreeningCase, ...], category: str) -> tuple[MetricSummary, ...]:
    """Summarize finite, uncensored values while recording all omissions."""
    summaries: list[MetricSummary] = []
    for metric, extractor, exclude_grid_censored in _metric_extractors(category):
        grid_censored = sum(
            case.measurement.at_grid_edge for case in cases if exclude_grid_censored
        )
        values = [
            value
            for case in cases
            if case.measurement.measurement_converged
            if not (exclude_grid_censored and case.measurement.at_grid_edge)
            if (value := extractor(case.measurement)) is not None and math.isfinite(value)
        ]
        if not values:
            continue
        summaries.append(
            MetricSummary(
                metric,
                min(values),
                percentile(values, 0.05),
                percentile(values, 0.50),
                percentile(values, 0.95),
                max(values),
                len(values),
                len(cases) - len(values),
                grid_censored,
                sum(not case.measurement.measurement_converged for case in cases),
            )
        )
    return tuple(summaries)


def run_screening_cases(
    circuit: NamedCircuit,
    result: dict,
    category: str,
    freqs: list[float],
    source: float,
    load: float,
    config: BuildConfig,
    should_cancel: CancellationCheck | None = None,
    passband_top_hz: float | None = None,
    peak_range_hz: tuple[float, float] | None = None,
    tuning: TuningPlan | None = None,
    nominal_settings: tuple[TrimmerSetting, ...] = (),
    hold: Collection[str] = (),
) -> tuple[ScreeningCase, ...]:
    """Perturb and measure every configured case in deterministic order.

    ``should_cancel`` is polled before each measurement, so a cancelled caller waits for
    at most one circuit measurement; ``BuildAnalysisCancelled`` is raised when it
    reports true. ``passband_top_hz`` and ``peak_range_hz`` limit a high-pass build's
    figures (``build_response.highpass_passband_top`` and ``highpass_peak_range``).

    With ``tuning`` (a band-pass build with trimmers), every case is measured twice:
    with each trimmer at its nominal setting, and after retuning each trimmer for that
    case. The nominal case is already tuned (``nominal_settings``), so it is measured once.

    ``hold`` names parts held at nominal in every case (an element's name, or its logical
    name, which holds every part of it): the cases stay the same, each held part's factor is
    one. The cell definitions of spec sections 6 and 8 hold the couplers or the ends.

    A band preset's result gets each case's sourced band measured on the case as it is
    judged (after retuning, when it has trimmers; ``ScreeningCase.mask``), polling
    ``should_cancel`` before every evaluation.
    """
    cases: list[ScreeningCase] = []
    preset = result.get("band_preset")
    band = None if preset is None else tuple(preset["band_hz"])
    held = {
        element.name
        for element in circuit.elements
        if element.name in hold or (element.logical_name or element.name) in hold
    }

    def measure(candidate: NamedCircuit) -> CircuitMeasurement:
        raise_if_cancelled(should_cancel)
        return measure_circuit(
            candidate, result, category, freqs, source, load, passband_top_hz, peak_range_hz
        )

    for case_id, factors in iter_case_factors(screened_elements(circuit), config):
        if held:
            factors = tuple((name, 1.0 if name in held else value) for name, value in factors)
        perturbed = perturb_circuit(circuit, factors)
        measurement = measure(perturbed)
        case_tuning = None
        judged = perturbed
        if tuning is not None:
            if case_id == "nominal":
                case_tuning = CaseTuning(nominal_settings, measurement)
            else:
                raise_if_cancelled(should_cancel)
                judged, settings = tune(perturbed, tuning, should_cancel)
                case_tuning = CaseTuning(settings, measure(judged))
        mask = None
        if band is not None:
            mask = measure_mask(judged, band, source, load, should_cancel)
        cases.append(ScreeningCase(case_id, factors, measurement, case_tuning, mask))
    return tuple(cases)


def tuned_cases(cases: tuple[ScreeningCase, ...]) -> tuple[ScreeningCase, ...]:
    """The cases as retuned (each with its tuned measurement); empty without trimmers."""
    return tuple(
        ScreeningCase(case.case_id, case.component_factors, case.tuning.measurement, mask=case.mask)
        for case in cases
        if case.tuning is not None
    )
