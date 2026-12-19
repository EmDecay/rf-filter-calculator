"""Deterministic corners, seeded samples, and summaries for build screening."""

import math
import multiprocessing
import os
import random
import sys
import threading
from collections.abc import Callable, Collection, Iterator
from concurrent.futures import FIRST_EXCEPTION, Future, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from contextlib import contextmanager
from dataclasses import dataclass, replace
from itertools import islice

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

    With at least ``PARALLEL_MIN_CASES`` cases and more than one CPU, worker processes
    measure the cases (``case_workers``). Each case is measured exactly as in this process,
    so the cases are identical; the cancel check is then polled every ``_CANCEL_POLL_S``
    seconds and stops every worker at once.
    """
    preset = result.get("band_preset")
    inputs = _CaseInputs(
        circuit,
        result,
        category,
        tuple(freqs),
        source,
        load,
        passband_top_hz,
        peak_range_hz,
        tuning,
        tuple(nominal_settings),
        None if preset is None else tuple(preset["band_hz"]),
    )
    held = {
        element.name
        for element in circuit.elements
        if element.name in hold or (element.logical_name or element.name) in hold
    }
    physical_elements = screened_elements(circuit)

    def case_items() -> Iterator[tuple[str, tuple[tuple[str, float], ...]]]:
        for case_id, factors in iter_case_factors(physical_elements, config):
            yield (
                (
                    case_id,
                    tuple((name, 1.0 if name in held else value) for name, value in factors),
                )
                if held
                else (case_id, factors)
            )

    case_count = 3 + 2 * len(physical_elements) + config.sample_count
    workers = case_workers(case_count)
    if workers > 1:
        cases = _screen_in_workers(inputs, case_items(), workers, should_cancel)
        if cases is not None:
            return tuple(cases)
    return tuple(
        _screen_case(inputs, case_id, factors, should_cancel) for case_id, factors in case_items()
    )


@dataclass(frozen=True)
class _CaseInputs:
    """What every case of one build is measured with (sent once to each worker)."""

    circuit: NamedCircuit
    result: dict
    category: str
    freqs: tuple[float, ...]
    source: float
    load: float
    passband_top_hz: float | None
    peak_range_hz: tuple[float, float] | None
    tuning: TuningPlan | None
    nominal_settings: tuple[TrimmerSetting, ...]
    band: tuple[float, float] | None


def _screen_case(
    inputs: _CaseInputs,
    case_id: str,
    factors: tuple[tuple[str, float], ...],
    should_cancel: CancellationCheck | None,
) -> ScreeningCase:
    """Perturb, measure, retune and measure one case (the same in a worker as here)."""

    def measure(candidate: NamedCircuit) -> CircuitMeasurement:
        raise_if_cancelled(should_cancel)
        return measure_circuit(
            candidate,
            inputs.result,
            inputs.category,
            list(inputs.freqs),
            inputs.source,
            inputs.load,
            inputs.passband_top_hz,
            inputs.peak_range_hz,
        )

    perturbed = perturb_circuit(inputs.circuit, factors)
    measurement = measure(perturbed)
    case_tuning = None
    judged = perturbed
    if inputs.tuning is not None:
        if case_id == "nominal":
            case_tuning = CaseTuning(inputs.nominal_settings, measurement)
        else:
            raise_if_cancelled(should_cancel)
            judged, settings = tune(perturbed, inputs.tuning, should_cancel)
            case_tuning = CaseTuning(settings, measure(judged))
    mask = None
    if inputs.band is not None:
        mask = measure_mask(judged, inputs.band, inputs.source, inputs.load, should_cancel)
    return ScreeningCase(case_id, factors, measurement, case_tuning, mask)


# A build measures its cases in worker processes when it has at least this many and more
# than one CPU is available. A case runs the same arithmetic in a worker, so the cases are
# identical either way; a smaller build is quicker in this process than starting workers.
PARALLEL_MIN_CASES = 24
# The most worker processes a build starts; ``None`` uses every CPU this process may run
# on, and 1 measures every case in this process.
MAX_CASE_WORKERS: int | None = None
# How often (seconds) the build checks for a cancel while workers measure its cases.
_CANCEL_POLL_S = 0.05
# At most this many unstarted cases per worker are retained as futures. Case factors are
# produced one batch at a time, so cancellation does not materialize the remaining samples.
_PENDING_CASES_PER_WORKER = 2
# Workers start from a fresh server process, never by forking this one: the web and the
# wizard run threads, which a fork could copy mid-lock.
_START_METHOD = "forkserver" if "forkserver" in multiprocessing.get_all_start_methods() else "spawn"
# Every calculation thread in this process shares this child-process budget. Claims are
# atomic: two calculations cannot each reserve part of the budget and deadlock waiting for
# the remainder.
_CASE_WORKER_BUDGET = threading.Condition()
_active_case_workers = 0


def _available_cpus() -> int:
    """How many CPUs this process may run on."""
    counter = getattr(os, "process_cpu_count", None)
    if counter is not None:
        return counter() or 1
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0)) or 1
    return os.cpu_count() or 1


def _workers_can_start() -> bool:
    """Whether a worker can start: it imports this program's main module from its file,
    which a program read from standard input does not have."""
    path = getattr(sys.modules.get("__main__"), "__file__", None)
    return path is None or os.path.isfile(path)


def case_workers(cases: int) -> int:
    """How many worker processes measure ``cases`` cases (1: this process measures them)."""
    limit = _available_cpus()
    if MAX_CASE_WORKERS is not None:
        limit = min(limit, MAX_CASE_WORKERS)
    if cases < PARALLEL_MIN_CASES or limit < 2 or not _workers_can_start():
        return 1
    return min(limit, cases)


@contextmanager
def _reserve_case_workers(workers: int, should_cancel: CancellationCheck | None) -> Iterator[None]:
    """Reserve ``workers`` from one process-wide child-worker budget."""
    global _active_case_workers
    with _CASE_WORKER_BUDGET:
        while _active_case_workers + workers > _available_cpus():
            raise_if_cancelled(should_cancel)
            _CASE_WORKER_BUDGET.wait(_CANCEL_POLL_S)
        _active_case_workers += workers
    try:
        yield
    finally:
        with _CASE_WORKER_BUDGET:
            _active_case_workers -= workers
            _CASE_WORKER_BUDGET.notify_all()


_WORKER_INPUTS: _CaseInputs | None = None


def _set_worker_inputs(inputs: _CaseInputs) -> None:
    global _WORKER_INPUTS
    _WORKER_INPUTS = inputs


def _screen_in_worker(item: tuple[str, tuple[tuple[str, float], ...]]) -> ScreeningCase:
    case_id, factors = item
    assert _WORKER_INPUTS is not None
    return _screen_case(_WORKER_INPUTS, case_id, factors, None)


def _screen_in_workers(
    inputs: _CaseInputs,
    items: Iterator[tuple[str, tuple[tuple[str, float], ...]]],
    workers: int,
    should_cancel: CancellationCheck | None,
) -> list[ScreeningCase] | None:
    """Measure the cases in ``workers`` processes, in order; ``None`` when they cannot.

    This process checks ``should_cancel`` every ``_CANCEL_POLL_S`` seconds and, on a
    cancel, stops every worker at once. A case's error is raised here as it would be in
    this process: the first failing case's, in order. A worker that cannot start or stops
    (``BrokenProcessPool``) returns ``None``, and this process measures the cases instead.
    """
    raise_if_cancelled(should_cancel)
    with _reserve_case_workers(workers, should_cancel):
        executor = ProcessPoolExecutor(
            workers,
            mp_context=multiprocessing.get_context(_START_METHOD),
            initializer=_set_worker_inputs,
            initargs=(inputs,),
        )
        try:
            measured = []
            batch_size = workers * _PENDING_CASES_PER_WORKER
            while batch := list(islice(items, batch_size)):
                futures = [executor.submit(_screen_in_worker, item) for item in batch]
                _wait_in_order(futures, should_cancel)
                measured.extend(future.result() for future in futures)
            return measured
        except BrokenProcessPool:
            return None
        finally:
            _stop_workers(executor)


def _wait_in_order(futures: list[Future], should_cancel: CancellationCheck | None) -> None:
    """Wait until every case is measured, polling ``should_cancel``; raise the error of the
    first case that failed once every case before it is measured."""
    pending = set(futures)
    while pending:
        _done, pending = wait(pending, timeout=_CANCEL_POLL_S, return_when=FIRST_EXCEPTION)
        raise_if_cancelled(should_cancel)
        for future in futures:
            if not future.done():
                break
            error = future.exception()
            if error is not None:
                raise error


def _stop_workers(executor: ProcessPoolExecutor) -> None:
    """Stop every worker at once, drop the cases not started, and wait for the workers to
    exit (the process list is read first: shutting down clears it)."""
    terminate = getattr(executor, "terminate_workers", None)
    processes = list((getattr(executor, "_processes", None) or {}).values())
    if terminate is not None:
        terminate()  # Python 3.14
    else:
        for process in processes:
            process.terminate()
    executor.shutdown(wait=True, cancel_futures=True)
    for process in processes:
        process.join()


def tuned_cases(cases: tuple[ScreeningCase, ...]) -> tuple[ScreeningCase, ...]:
    """The cases as retuned (each with its tuned measurement); empty without trimmers."""
    return tuple(
        ScreeningCase(case.case_id, case.component_factors, case.tuning.measurement, mask=case.mask)
        for case in cases
        if case.tuning is not None
    )
