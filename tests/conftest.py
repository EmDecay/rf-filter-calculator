"""Shared result-dictionary fixtures for display and export formatting tests.

The component values are round synthetic numbers chosen to make formatted output easy to
read; they are not synthesized designs. Tests that check component values use the
calculators directly.
"""

import pytest


@pytest.fixture(autouse=True)
def _cases_in_this_process(request, monkeypatch):
    """Build cases are measured in this process unless a test asks for worker processes.

    The suite already runs on every core (pytest-xdist), and a test that patches a function
    a case calls must see its patch, which a worker process would not. The runtime-budget
    tests keep the default (workers on a multi-core machine), since they time what the CLI
    and web do; ``tests/test_parallel_build_cases.py`` checks that workers give the same
    cases.
    """
    if request.node.get_closest_marker("runtime_budget") or request.node.get_closest_marker(
        "case_workers"
    ):
        return
    from filter_lib.shared import tolerance_screening

    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 1)


@pytest.fixture
def lowpass_result():
    """Lowpass Pi result shape (order 5: C-L-C-L-C) with synthetic values."""
    return {
        "filter_type": "butterworth",
        "freq_hz": 10e6,
        "impedance": 50.0,
        "order": 5,
        "capacitors": [1e-10, 2e-10, 1e-10],  # 100pF, 200pF, 100pF
        "inductors": [1e-6, 1e-6],  # 1µH, 1µH
        "ripple": None,
        "topology": "pi",
    }


@pytest.fixture
def highpass_result():
    """Highpass T result shape (order 3: series C, shunt L, series C) with synthetic values."""
    return {
        "filter_type": "chebyshev",
        "freq_hz": 1e6,
        "impedance": 75.0,
        "order": 3,
        "capacitors": [5e-10, 5e-10],  # 500pF series caps
        "inductors": [2e-6],  # 2µH shunt inductor
        "ripple": 0.5,
        "topology": "t",
    }


@pytest.fixture
def lowpass_t_result():
    """Lowpass T result shape (order 5: L-C-L-C-L) with synthetic values."""
    return {
        "filter_type": "butterworth",
        "freq_hz": 10e6,
        "impedance": 50.0,
        "order": 5,
        "inductors": [1e-6, 1e-6, 1e-6],
        "capacitors": [1e-10, 2e-10],
        "ripple": None,
        "topology": "t",
    }


@pytest.fixture
def highpass_pi_result():
    """Highpass Pi result shape (order 3: shunt L, series C, shunt L) with synthetic values."""
    return {
        "filter_type": "butterworth",
        "freq_hz": 1e6,
        "impedance": 75.0,
        "order": 3,
        "inductors": [2e-6, 2e-6],  # shunt inductors
        "capacitors": [5e-10],  # series capacitor
        "ripple": None,
        "topology": "pi",
    }


@pytest.fixture
def bandpass_result():
    """Three-resonator bandpass result shape (20 m band) with synthetic component values."""
    return {
        "filter_type": "butterworth",
        "f0": 14.175e6,
        "bw": 350e3,
        "z0": 50.0,
        "n_resonators": 3,
        "coupling": "top",
        "fbw": 350e3 / 14.175e6,
        # -3 dB edges of this band: f_high - f_low = bw and f_low * f_high = f0**2.
        "f_low": 14001080.205755044,
        "f_high": 14351080.205755046,
        "L_resonant": 1e-6,
        "c_tank": [100e-12, 100e-12, 100e-12],
        "c_coupling": [10e-12, 10e-12],
        "qe_in": 50.0,
        "qe_out": 50.0,
        "q_min": 100,
        "q_safety": 2.0,
        "ripple_db": None,
        "warnings": [],
    }


# CI splits each Python version's suite into shards (``--shard K/N``), one runner each.
def pytest_addoption(parser):
    parser.addoption(
        "--shard",
        default=None,
        metavar="K/N",
        help="run only shard K of N (1-based); each test is placed by a stable hash of its id",
    )


def parse_shard(text: str) -> tuple[int, int]:
    """``"K/N"`` as (K, N), 1 <= K <= N; anything else raises ``ValueError``."""
    index, _slash, count = text.partition("/")
    try:
        index_number, count_number = int(index), int(count)
    except ValueError:
        raise ValueError(f"--shard must be K/N, such as 1/2, not {text!r}") from None
    if not 1 <= index_number <= count_number:
        raise ValueError(f"--shard must be K/N with 1 <= K <= N, not {text!r}")
    return index_number, count_number


def shard_of(nodeid: str, count: int) -> int:
    """The shard (1-based) of a test id: a stable hash, the same on every machine and run."""
    import zlib

    return zlib.crc32(nodeid.encode("utf-8")) % count + 1


def pytest_collection_modifyitems(config, items):
    """Keep only this shard's tests when ``--shard K/N`` is given."""
    shard = config.getoption("--shard")
    if shard is None:
        return
    try:
        index, count = parse_shard(shard)
    except ValueError as error:
        raise pytest.UsageError(str(error)) from None
    kept = [item for item in items if shard_of(item.nodeid, count) == index]
    deselected = [item for item in items if shard_of(item.nodeid, count) != index]
    if deselected:
        config.hook.pytest_deselected(items=deselected)
    items[:] = kept
