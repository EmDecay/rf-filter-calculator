"""A build's tolerance cases measured in worker processes are the cases measured in this process.

Worker processes measure a build's cases when it has at least ``PARALLEL_MIN_CASES`` of them
and more than one CPU is available (``tolerance_screening.case_workers``). Each case runs the
same function either way, so the whole build analysis must be equal. A cancel stops every
worker at once, and a case's error is raised here as it would be in this process.
"""

from __future__ import annotations

import multiprocessing
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from filter_lib.design import DesignCancelled, DesignRequest, design
from filter_lib.shared import tolerance_screening
from filter_lib.shared.build_types import BuildAnalysisCancelled, BuildConfig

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


def test_case_worker_reservations_share_one_cpu_budget(monkeypatch):
    monkeypatch.setattr(tolerance_screening, "_available_cpus", lambda: 4)

    with tolerance_screening._reserve_case_workers(3, None):
        with tolerance_screening._reserve_case_workers(1, None):
            assert tolerance_screening._active_case_workers == 4
        with pytest.raises(BuildAnalysisCancelled):
            with tolerance_screening._reserve_case_workers(2, lambda: True):
                raise AssertionError("an over-budget reservation must not be admitted")

    assert tolerance_screening._active_case_workers == 0


def test_concurrent_builds_handoff_one_process_worker_budget(monkeypatch):
    monkeypatch.setattr(tolerance_screening, "_available_cpus", lambda: 2)
    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 2)
    first_pool_started = threading.Event()
    release_first_pool = threading.Event()
    second_reservation_attempted = threading.Event()
    second_admitted = threading.Event()
    labels: dict[int, str] = {}
    admissions = []
    lock = threading.Lock()
    real_reserve = tolerance_screening._reserve_case_workers

    @contextmanager
    def observed_reserve(workers, should_cancel):
        label = labels[threading.get_ident()]
        if label == "second":
            second_reservation_attempted.set()
        with real_reserve(workers, should_cancel):
            admissions.append(label)
            if label == "second":
                second_admitted.set()
            yield

    class Executor:
        def __init__(self, *_args, initargs, **_kwargs):
            self.inputs = initargs[0]
            self.label = labels[threading.get_ident()]
            self._processes = {}

        def submit(self, _work, item):
            if self.label == "first" and not first_pool_started.is_set():
                first_pool_started.set()
                assert release_first_pool.wait(5), "the first calculation was not released"
            future = Future()
            try:
                future.set_result(
                    tolerance_screening._screen_case(self.inputs, item[0], item[1], None)
                )
            except Exception as exc:
                future.set_exception(exc)
            return future

        def shutdown(self, **_kwargs):
            pass

    def calculate(label):
        with lock:
            labels[threading.get_ident()] = label
        return design(DESIGNS["lowpass-random-cases"]).build_analysis

    monkeypatch.setattr(tolerance_screening, "_reserve_case_workers", observed_reserve)
    monkeypatch.setattr(tolerance_screening, "ProcessPoolExecutor", Executor)
    with ThreadPoolExecutor(2, thread_name_prefix="budget-test") as pool:
        first = pool.submit(calculate, "first")
        assert first_pool_started.wait(5), "the first calculation did not reserve workers"
        second = pool.submit(calculate, "second")
        assert second_reservation_attempted.wait(5), "the second calculation did not contend"
        assert not second_admitted.is_set()
        assert tolerance_screening._active_case_workers == 2
        release_first_pool.set()
        first_result = first.result(timeout=30)
        second_result = second.result(timeout=30)

    assert admissions == ["first", "second"]
    assert first_result == second_result
    assert tolerance_screening._active_case_workers == 0


def test_worker_submission_is_bounded_and_ordered(monkeypatch):
    submitted_batches = []

    class Completed:
        def __init__(self, result):
            self._result = result

        def result(self):
            return self._result

    class Executor:
        def __init__(self, *_args, **_kwargs):
            self._processes = {}

        def submit(self, _work, item):
            return Completed(item)

        def shutdown(self, **_kwargs):
            pass

    def record_batch(futures, _should_cancel):
        submitted_batches.append(len(futures))

    monkeypatch.setattr(tolerance_screening, "_available_cpus", lambda: 2)
    monkeypatch.setattr(tolerance_screening, "ProcessPoolExecutor", Executor)
    monkeypatch.setattr(tolerance_screening, "_wait_in_order", record_batch)
    items = [(str(index), ()) for index in range(11)]

    measured = tolerance_screening._screen_in_workers(None, iter(items), 2, None)

    assert submitted_batches == [4, 4, 3]
    assert measured == items

    produced = []

    def many_items():
        for index in range(10_000):
            produced.append(index)
            yield str(index), ()

    def cancel_batch(_futures, _should_cancel):
        raise BuildAnalysisCancelled()

    monkeypatch.setattr(tolerance_screening, "_wait_in_order", cancel_batch)
    with pytest.raises(BuildAnalysisCancelled):
        tolerance_screening._screen_in_workers(None, many_items(), 2, None)

    assert produced == list(range(4))
    assert tolerance_screening._active_case_workers == 0
    monkeypatch.setattr(tolerance_screening, "_wait_in_order", record_batch)
    assert tolerance_screening._screen_in_workers(None, iter(items), 2, None) == items
    assert tolerance_screening._active_case_workers == 0


def test_seeded_results_and_case_order_do_not_depend_on_batch_size(monkeypatch):
    monkeypatch.setattr(tolerance_screening, "_available_cpus", lambda: 2)
    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 2)
    request = DESIGNS["lowpass-random-cases"]
    worker_results = []

    for pending_per_worker in (1, 5):
        monkeypatch.setattr(tolerance_screening, "_PENDING_CASES_PER_WORKER", pending_per_worker)
        worker_results.append(design(request).build_analysis.cases)

    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 1)
    serial = design(request).build_analysis.cases

    case_orders = [[case.case_id for case in cases] for cases in (*worker_results, serial)]
    assert case_orders[0] == case_orders[1] == case_orders[2]
    assert worker_results[0] == worker_results[1] == serial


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
    assert tolerance_screening._active_case_workers == 0
    with tolerance_screening._reserve_case_workers(2, None):
        assert tolerance_screening._active_case_workers == 2
    assert tolerance_screening._active_case_workers == 0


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
    assert tolerance_screening._active_case_workers == 0
    with tolerance_screening._reserve_case_workers(2, None):
        assert tolerance_screening._active_case_workers == 2
    assert tolerance_screening._active_case_workers == 0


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
