"""The response check's texts: each failed check named from its own measurement, in place.

A check that passed is never given as the reason; above the tested range the passband shape is
"Not checked" on a line of its own, apart from any failure.
"""

from __future__ import annotations

import pytest

from filter_lib.bandpass.calculations import calculate_bandpass_filter
from filter_lib.bandpass.display import format_header_lines, response_check_lines
from filter_lib.bandpass.response_check_text import (
    SHAPE_NOT_CHECKED_TEXT,
    failed_check_text,
    failed_check_texts,
    response_check_findings,
)


def _validation(**overrides) -> dict:
    """A validation record whose every measurement is inside its limit."""
    record = {
        "connected_region_count": 1,
        "outer_lower_edge_error_rel": 1e-5,
        "outer_upper_edge_error_rel": -1e-5,
        "max_passband_shape_error_db": 0.12,
        "measured_passband_variation_db": 0.15,
        "max_stopband_sample_error_db": 2.0,
        "failed_checks": [],
    }
    return {**record, **overrides}


def test_a_split_passband_with_its_shape_inside_the_limit_names_only_the_split():
    validation = _validation(connected_region_count=3, failed_checks=["single_passband"])

    assert failed_check_texts(validation, 0.1) == [
        "single passband not confirmed: the response is above -3 dB in 3 separate ranges"
    ]


@pytest.mark.parametrize(
    ("check", "overrides", "ripple_db", "text"),
    [
        (
            "passband_shape",
            {"max_passband_shape_error_db": 0.5141},
            None,
            "passband shape not confirmed: shape error 0.51 dB (limit 0.30 dB)",
        ),
        (
            "ripple",
            {"measured_passband_variation_db": 0.8151},
            0.5,
            "passband ripple not confirmed: ripple 0.82 dB (limit 0.70 dB, the requested 0.5 dB "
            "plus 0.2 dB)",
        ),
        (
            "near_stopband",
            {"max_stopband_sample_error_db": 11.47},
            None,
            "response just outside the passband not confirmed: 11.47 dB from the ideal response "
            "(limit 8.00 dB)",
        ),
        (
            "outer_edges",
            {"outer_lower_edge_error_rel": -0.0012},
            None,
            "outer -3 dB edges not confirmed: 0.12% from the calculated edges (limit 0.10%)",
        ),
    ],
)
def test_each_check_names_its_own_figure_and_limit(check, overrides, ripple_db, text):
    assert failed_check_text(check, _validation(**overrides), ripple_db) == text


@pytest.mark.parametrize(
    ("measured", "shown"), [(0.30004, "0.30004"), (0.3049, "0.305"), (0.301, "0.301")]
)
def test_a_value_just_over_its_limit_never_prints_as_the_limit(measured, shown):
    text = failed_check_text(
        "passband_shape", _validation(max_passband_shape_error_db=measured), None
    )

    assert text == f"passband shape not confirmed: shape error {shown} dB (limit 0.30 dB)"


def test_a_limit_that_two_decimals_would_round_is_printed_in_full():
    text = failed_check_text("ripple", _validation(measured_passband_variation_db=0.5), 0.125)

    assert "ripple 0.50 dB (limit 0.325 dB, the requested 0.125 dB plus 0.2 dB)" in text


def test_a_limit_never_rounds_below_a_failing_value():
    """A requested ripple with many digits: the limit is printed in full, not rounded up."""
    validation = _validation(measured_passband_variation_db=0.3211118454909569)

    assert failed_check_text("ripple", validation, 0.1211117) == (
        "passband ripple not confirmed: ripple 0.321112 dB (limit 0.3211117 dB, the requested "
        "0.1211117 dB plus 0.2 dB)"
    )


def test_a_value_just_over_a_limit_two_decimals_round_up_gets_the_limit_in_full():
    """0.30 cannot read above "limit 0.30"; it can above the limit in full."""
    validation = _validation(measured_passband_variation_db=0.2999999999998)

    text = failed_check_text("ripple", validation, 0.0999999999997)

    assert text.startswith(
        "passband ripple not confirmed: ripple 0.30 dB (limit 0.2999999999997 dB,"
    )


def test_an_unknown_check_is_refused():
    with pytest.raises(ValueError, match="unknown response check 'shape'"):
        failed_check_text("shape", _validation(), None)


def test_above_the_tested_range_the_shape_is_not_checked_apart_from_any_failure():
    result = calculate_bandpass_filter(10e6, 3e6, 50, 3, "chebyshev", "top", ripple_db=3.0)

    assert SHAPE_NOT_CHECKED_TEXT == (
        "Not checked: passband shape. The bandwidth is wider than the range the calculator has "
        "validated (25%)."
    )
    assert response_check_findings(result) == [
        SHAPE_NOT_CHECKED_TEXT,
        "Single passband not confirmed: the response is above -3 dB in 2 separate ranges",
    ]
    # Each finding starts its own header line.
    assert response_check_lines("Response Check", result, "Passed") == [
        "Response Check:      Not checked: passband shape. The bandwidth is wider than the range the",
        "                     calculator has validated (25%).",
        "                     Single passband not confirmed: the response is above -3 dB in 2 separate",
        "                     ranges",
    ]


def test_a_validated_design_keeps_its_one_line():
    result = calculate_bandpass_filter(10e6, 0.5e6, 50, 3, "butterworth", "top")

    assert response_check_findings(result) == []
    assert (
        "Response Check:      Passed (simulated circuit matches the requested response)"
        in format_header_lines(result)
    )
