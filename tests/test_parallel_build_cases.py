"""A build's tolerance cases measured in worker processes are the cases measured in this process.

Worker processes measure a build's cases when it has at least ``PARALLEL_MIN_CASES`` of them
and more than one CPU is available (``tolerance_screening.case_workers``). Each case runs the
same function either way, so the whole build analysis must be equal. A cancel stops every
worker at once, and a case's error is raised here as it would be in this process.
"""

from __future__ import annotations

import multiprocessing
import time

import pytest

from filter_lib.design import DesignCancelled, DesignRequest, design
from filter_lib.shared import tolerance_screening
from filter_lib.shared.build_types import BuildConfig

pytestmark = pytest.mark.case_workers

FAST = BuildConfig(grid_points=201)
R1 = dict(
    category="bandpass",
    filter_type="chebyshev",
    topology="top",
    frequency_hz=144e6,
    impedance=50.0,
    order=3,
    ripple_db=0.1,
    bandwidth_hz=5e6,
    eseries="E24",
    run_build_analysis=True,
)
DESIGNS = {
    "lowpass-random-cases": DesignRequest(
        "lowpass",
        "chebyshev",
        "pi",
        146e6,
        50.0,
        5,
        ripple_db=0.1,
        eseries="E24",
        realization=BuildConfig(grid_points=201, sample_count=20, seed=3),
        run_build_analysis=True,
    ),
    "capacitor-tees": DesignRequest(**R1, realization=FAST),
    "tapped-ends": DesignRequest(
        **{**R1, "frequency_hz": 435e6, "bandwidth_hz": 10e6}, realization=FAST
    ),
    "adjustable-tees-and-ends": DesignRequest(
        **R1,
        realization=FAST,
        coupler_parts="adjustable-tee",
        end_coupling="adjustable-tapped",
    ),
    "band-preset-measured": DesignRequest(
        **{**R1, "frequency_hz": None, "bandwidth_hz": None}, band="2m", realization=FAST
    ),
    "stated-inductor-q": DesignRequest(
        **{**R1, "frequency_hz": None, "bandwidth_hz": None},
        band="2m",
        realization=BuildConfig(grid_points=201, inductor_q_mode="stated"),
    ),
}


def _workers(monkeypatch, count: int) -> list[int]:
    """Let ``count`` workers measure the cases; returns the worker counts each build used."""
    monkeypatch.setattr(tolerance_screening, "_available_cpus", lambda: max(count, 1))
    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", count)
    used: list[int] = []
    real = tolerance_screening._screen_in_workers

    def counting(inputs, items, workers, should_cancel):
        used.append(workers)
        return real(inputs, items, workers, should_cancel)

    monkeypatch.setattr(tolerance_screening, "_screen_in_workers", counting)
    return used


@pytest.mark.parametrize("name", list(DESIGNS))
def test_workers_measure_exactly_the_cases_this_process_measures(monkeypatch, name):
    used = _workers(monkeypatch, 2)
    in_workers = design(DESIGNS[name]).build_analysis

    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 1)
    here = design(DESIGNS[name]).build_analysis

    assert used == [2]
    assert len(here.cases) >= tolerance_screening.PARALLEL_MIN_CASES
    assert in_workers == here
    assert multiprocessing.active_children() == []


def test_how_many_workers_measure_the_cases(monkeypatch):
    smallest = tolerance_screening.PARALLEL_MIN_CASES
    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", None)
    monkeypatch.setattr(tolerance_screening, "_available_cpus", lambda: 8)

    assert tolerance_screening.case_workers(smallest - 1) == 1
    assert tolerance_screening.case_workers(smallest) == 8
    assert tolerance_screening.case_workers(10_000) == 8
    monkeypatch.setattr(tolerance_screening, "_available_cpus", lambda: 64)
    assert tolerance_screening.case_workers(smallest) == smallest
    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 3)
    assert tolerance_screening.case_workers(10_000) == 3
    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 1)
    assert tolerance_screening.case_workers(10_000) == 1
    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", None)
    monkeypatch.setattr(tolerance_screening, "_available_cpus", lambda: 1)
    assert tolerance_screening.case_workers(10_000) == 1


def test_a_cancel_stops_every_worker_at_once(monkeypatch):
    """Cancelled half a second after the workers start, the build stops within a few polls
    and leaves no worker running."""
    _workers(monkeypatch, 2)
    started: dict[str, float] = {}
    real = tolerance_screening._screen_in_workers

    def timed(inputs, items, workers, should_cancel):
        started["workers"] = time.perf_counter()
        return real(inputs, items, workers, should_cancel)

    monkeypatch.setattr(tolerance_screening, "_screen_in_workers", timed)

    def should_cancel() -> bool:
        return "workers" in started and time.perf_counter() - started["workers"] > 0.5

    request = DesignRequest(**R1, realization=BuildConfig(sample_count=200))
    with pytest.raises(DesignCancelled):
        design(request, should_cancel=should_cancel)
    stopped = time.perf_counter() - started["workers"] - 0.5

    assert stopped < 1.0
    assert multiprocessing.active_children() == []


def test_a_case_error_is_raised_as_in_this_process(monkeypatch):
    """A case that cannot be measured (here: frequencies out of order) raises the same error
    from a worker as from this process."""
    analysis = design(DESIGNS["lowpass-random-cases"]).build_analysis
    circuit = analysis.nominal_realization.circuit
    result = design(DESIGNS["lowpass-random-cases"]).result
    config = BuildConfig(sample_count=30)

    def run():
        return tolerance_screening.run_screening_cases(
            circuit, result, "lowpass", [2e8, 1e8], 50.0, 50.0, config
        )

    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 1)
    with pytest.raises(ValueError) as here:
        run()
    used = _workers(monkeypatch, 2)
    with pytest.raises(ValueError) as in_workers:
        run()

    assert used == [2]
    assert str(in_workers.value) == str(here.value)
    assert multiprocessing.active_children() == []


def _fail_in_a_worker():
    raise RuntimeError("this object cannot be rebuilt in a worker")


class _FailsInAWorker:
    """Kept as is in this process; rebuilding it in a worker raises, so the worker cannot
    start (its inputs never arrive)."""

    def __reduce__(self):
        return (_fail_in_a_worker, ())


def test_workers_that_cannot_start_leave_the_cases_to_this_process(monkeypatch):
    analysis = design(DESIGNS["lowpass-random-cases"]).build_analysis
    circuit = analysis.nominal_realization.circuit
    result = {**design(DESIGNS["lowpass-random-cases"]).result, "unrelated": _FailsInAWorker()}
    config = BuildConfig(grid_points=201, sample_count=30, seed=3)

    def run():
        return tolerance_screening.run_screening_cases(
            circuit, result, "lowpass", [10e6 * 1.02**k for k in range(301)], 50.0, 50.0, config
        )

    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 1)
    here = run()
    used = _workers(monkeypatch, 2)
    fallen_back = run()

    assert used == [2]
    assert fallen_back == here
    assert multiprocessing.active_children() == []


def test_a_program_without_a_file_to_import_measures_in_this_process(monkeypatch):
    """A worker imports the program's main module from its file; a program read from
    standard input has none, so its cases are measured here."""
    import sys

    monkeypatch.setattr(tolerance_screening, "_available_cpus", lambda: 8)
    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", None)
    smallest = tolerance_screening.PARALLEL_MIN_CASES
    main = sys.modules["__main__"]

    monkeypatch.setattr(main, "__file__", "<stdin>", raising=False)
    assert tolerance_screening.case_workers(smallest) == 1
    monkeypatch.delattr(main, "__file__", raising=False)
    assert tolerance_screening.case_workers(smallest) == 8
