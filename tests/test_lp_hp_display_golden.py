"""Golden LP/HP display output for order-3 designs (10 MHz LP, 1 MHz HP, 50 ohm).

The table strings are exact layout snapshots. Their component values are not merely
whatever the code emitted: ``test_golden_component_values_match_published_prototypes``
re-derives every tabulated value from published g-values without calling production code.
The JSON and CSV strings predate the recommendation fields; those fields are checked
against an independent statement of the worst-case rule
(``tests/capacitor_interval_oracle.py``), not against production code.
"""

import csv
import json
import math
import re
from copy import deepcopy
from fractions import Fraction
from io import StringIO

import pytest

from filter_lib.highpass import display as hp_display
from filter_lib.highpass.calculations import calculate_butterworth as hp_butterworth
from filter_lib.highpass.calculations import calculate_chebyshev as hp_chebyshev
from filter_lib.lowpass import display as lp_display
from filter_lib.lowpass.calculations import calculate_butterworth as lp_butterworth
from filter_lib.lowpass.calculations import calculate_chebyshev as lp_chebyshev
from filter_lib.shared.formatting import format_capacitance
from filter_lib.shared.lp_hp_display import CAPACITOR_MATCH, LpHpRenderOptions, render_results_lines
from tests.capacitor_interval_oracle import best_choice
from tests.parts_helpers import parts_for


def _make_result(category: str, filter_type: str, topology: str) -> dict:
    freq_hz = 10e6 if category == "lowpass" else 1e6
    impedance = 50.0
    order = 3

    if category == "lowpass":
        if filter_type == "butterworth":
            caps, inds, actual_order = lp_butterworth(freq_hz, impedance, order, topology)
            ripple = None
        else:
            caps, inds, actual_order = lp_chebyshev(freq_hz, impedance, 0.5, order, topology)
            ripple = 0.5
        return {
            "filter_type": filter_type,
            "freq_hz": freq_hz,
            "impedance": impedance,
            "capacitors": caps,
            "inductors": inds,
            "order": actual_order,
            "ripple": ripple,
            "topology": topology,
        }

    if filter_type == "butterworth":
        inds, caps, actual_order = hp_butterworth(freq_hz, impedance, order, topology)
        ripple = None
    else:
        inds, caps, actual_order = hp_chebyshev(freq_hz, impedance, 0.5, order, topology)
        ripple = 0.5
    return {
        "filter_type": filter_type,
        "freq_hz": freq_hz,
        "impedance": impedance,
        "capacitors": caps,
        "inductors": inds,
        "order": actual_order,
        "ripple": ripple,
        "topology": topology,
    }


def _parts(category: str, result: dict):
    """E24 capacitor choices without inductor suggestions."""
    return parts_for(result, category, "E24", inductor_detail="none")


def _table_output(module, category: str, result: dict) -> str:
    """The table document as the CLI prints it: the lines, then a final newline."""
    config = (
        module.LOWPASS_DISPLAY_CONFIG if category == "lowpass" else module.HIGHPASS_DISPLAY_CONFIG
    )
    options = LpHpRenderOptions(config, _parts(category, result), match=CAPACITOR_MATCH)
    return "\n".join(render_results_lines(result, options)) + "\n"


GOLDENS = {
    "lowpass_butterworth_pi": {
        "category": "lowpass",
        "filter_type": "butterworth",
        "topology": "pi",
        "table": "\n"
        "Butterworth Pi Low-Pass Filter\n"
        "==================================================\n"
        "Cutoff Frequency:    10 MHz\n"
        "Impedance Z₀:        50 Ω\n"
        "Order:               3\n"
        "==================================================\n"
        "\n"
        "Topology:\n"
        "  IN ───┬───┤ L1 ├───┬─── OUT\n"
        "        │            │       \n"
        "       ===          ===      \n"
        "       C1           C2       \n"
        "        │            │       \n"
        "       GND          GND      \n"
        "\n"
        "                 Component Values                 \n"
        "┌────────────────────────┬────────────────────────┐\n"
        "│       Capacitors       │       Inductors        │\n"
        "├────────────────────────┼────────────────────────┤\n"
        "│ C1: 318.31 pF          │ L1: 1.59 µH            │\n"
        "│ C2: 318.31 pF          │                        │\n"
        "└────────────────────────┴────────────────────────┘\n"
        "Inductors: no standard values; use the calculated value.\n"
        "\n"
        "E24 Standard Capacitor Values\n"
        "──────────────────────────────────────────────────\n"
        "E24 = 24 standard values per decade; it does not set the part tolerance.\n"
        "Each capacitor gets the single part or parallel pair whose worst case (each part at\n"
        "either end of its tolerance, plus the assumed stray across a pair) is closest to\n"
        "the calculated value; a pair only if it is at least 0.5 percentage points closer.\n"
        "Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),\n"
        "±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).\n"
        "Without a sourced part a value varies by the larger of 5% and its grade floor:\n"
        "±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),\n"
        "the looser between ranges.\n"
        "Stray: 0.2 pF across the second part of a pair (an assumption).\n"
        "\n"
        "C1 calculated 318.31 pF\n"
        "  Use:            47.00 pF || 270.00 pF (-0.4%)\n"
        "  Nearest single: 330.00 pF (+3.7%)\n"
        "C2 calculated 318.31 pF\n"
        "  Use:            47.00 pF || 270.00 pF (-0.4%)\n"
        "  Nearest single: 330.00 pF (+3.7%)\n"
        "\n",
        "json": "{\n"
        '  "filter_type": "butterworth",\n'
        '  "cutoff_frequency_hz": 10000000.0,\n'
        '  "impedance_ohms": 50.0,\n'
        '  "order": 3,\n'
        '  "components": {\n'
        '    "capacitors": [\n'
        "      {\n"
        '        "name": "C1",\n'
        '        "value_farads": 3.1830988618379065e-10,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 3.3e-10,\n'
        '            "error_pct": 3.6725575684631835\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 4.7e-11\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 2.7e-10\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 3.17e-10,\n'
        '            "error_pct": -0.41151288120353385\n'
        "          }\n"
        "        }\n"
        "      },\n"
        "      {\n"
        '        "name": "C2",\n'
        '        "value_farads": 3.1830988618379065e-10,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 3.3e-10,\n'
        '            "error_pct": 3.6725575684631835\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 4.7e-11\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 2.7e-10\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 3.17e-10,\n'
        '            "error_pct": -0.41151288120353385\n'
        "          }\n"
        "        }\n"
        "      }\n"
        "    ],\n"
        '    "inductors": [\n'
        "      {\n"
        '        "name": "L1",\n'
        '        "value_henries": 1.5915494309189533e-06\n'
        "      }\n"
        "    ]\n"
        "  },\n"
        '  "topology": "pi"\n'
        "}",
        "csv": "Component,Value,Unit,NearestStdValue,NearestStdUnit,NearestStdErrorPct,ParallelStdValues,ParallelStdErrorPct,Eseries\n"
        "C1,318.31,pF,330.00,pF,3.7,47.00 pF || 270.00 pF,-0.4,E24\n"
        "C2,318.31,pF,330.00,pF,3.7,47.00 pF || 270.00 pF,-0.4,E24\n"
        "L1,1.59,µH,,,,,,",
    },
    "lowpass_butterworth_t": {
        "category": "lowpass",
        "filter_type": "butterworth",
        "topology": "t",
        "table": "\n"
        "Butterworth T Low-Pass Filter\n"
        "==================================================\n"
        "Cutoff Frequency:    10 MHz\n"
        "Impedance Z₀:        50 Ω\n"
        "Order:               3\n"
        "==================================================\n"
        "\n"
        "Topology:\n"
        "  IN ───┤L1├───┬───┤L2├─── OUT\n"
        "               │              \n"
        "              ===             \n"
        "              C1              \n"
        "               │              \n"
        "              GND             \n"
        "\n"
        "                 Component Values                 \n"
        "┌────────────────────────┬────────────────────────┐\n"
        "│       Inductors        │       Capacitors       │\n"
        "├────────────────────────┼────────────────────────┤\n"
        "│ L1: 795.77 nH          │ C1: 636.62 pF          │\n"
        "│ L2: 795.77 nH          │                        │\n"
        "└────────────────────────┴────────────────────────┘\n"
        "Inductors: no standard values; use the calculated value.\n"
        "\n"
        "E24 Standard Capacitor Values\n"
        "──────────────────────────────────────────────────\n"
        "E24 = 24 standard values per decade; it does not set the part tolerance.\n"
        "Each capacitor gets the single part or parallel pair whose worst case (each part at\n"
        "either end of its tolerance, plus the assumed stray across a pair) is closest to\n"
        "the calculated value; a pair only if it is at least 0.5 percentage points closer.\n"
        "Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),\n"
        "±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).\n"
        "Without a sourced part a value varies by the larger of 5% and its grade floor:\n"
        "±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),\n"
        "the looser between ranges.\n"
        "Stray: 0.2 pF across the second part of a pair (an assumption).\n"
        "\n"
        "C1 calculated 636.62 pF\n"
        "  Use:            75.00 pF || 560.00 pF (-0.3%)\n"
        "  Nearest single: 620.00 pF (-2.6%)\n"
        "\n",
        "json": "{\n"
        '  "filter_type": "butterworth",\n'
        '  "cutoff_frequency_hz": 10000000.0,\n'
        '  "impedance_ohms": 50.0,\n'
        '  "order": 3,\n'
        '  "components": {\n'
        '    "inductors": [\n'
        "      {\n"
        '        "name": "L1",\n'
        '        "value_henries": 7.957747154594766e-07\n'
        "      },\n"
        "      {\n"
        '        "name": "L2",\n'
        '        "value_henries": 7.957747154594766e-07\n'
        "      }\n"
        "    ],\n"
        '    "capacitors": [\n'
        "      {\n"
        '        "name": "C1",\n'
        '        "value_farads": 6.366197723675814e-10,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 6.2e-10,\n'
        '            "error_pct": -2.610627738716414\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 7.5e-11\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 5.6e-10\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 6.35e-10,\n'
        '            "error_pct": -0.25443324852407717\n'
        "          }\n"
        "        }\n"
        "      }\n"
        "    ]\n"
        "  },\n"
        '  "topology": "t"\n'
        "}",
        "csv": "Component,Value,Unit,NearestStdValue,NearestStdUnit,NearestStdErrorPct,ParallelStdValues,ParallelStdErrorPct,Eseries\n"
        "L1,795.77,nH,,,,,,\n"
        "L2,795.77,nH,,,,,,\n"
        "C1,636.62,pF,620.00,pF,-2.6,75.00 pF || 560.00 pF,-0.3,E24",
    },
    "lowpass_chebyshev_pi": {
        "category": "lowpass",
        "filter_type": "chebyshev",
        "topology": "pi",
        "table": "\n"
        "Chebyshev Pi Low-Pass Filter\n"
        "==================================================\n"
        "Cutoff Frequency:    10 MHz\n"
        "Impedance Z₀:        50 Ω\n"
        "Ripple:              0.5 dB\n"
        "Order:               3\n"
        "==================================================\n"
        "Note: The Chebyshev cutoff is the ripple-band edge, where loss equals the 0.5 dB ripple.\n"
        "      The -3 dB point lies beyond it, toward the stopband (listed with the response plot).\n"
        "\n"
        "Topology:\n"
        "  IN ───┬───┤ L1 ├───┬─── OUT\n"
        "        │            │       \n"
        "       ===          ===      \n"
        "       C1           C2       \n"
        "        │            │       \n"
        "       GND          GND      \n"
        "\n"
        "                 Component Values                 \n"
        "┌────────────────────────┬────────────────────────┐\n"
        "│       Capacitors       │       Inductors        │\n"
        "├────────────────────────┼────────────────────────┤\n"
        "│ C1: 508.11 pF          │ L1: 872.72 nH          │\n"
        "│ C2: 508.11 pF          │                        │\n"
        "└────────────────────────┴────────────────────────┘\n"
        "Inductors: no standard values; use the calculated value.\n"
        "\n"
        "E24 Standard Capacitor Values\n"
        "──────────────────────────────────────────────────\n"
        "E24 = 24 standard values per decade; it does not set the part tolerance.\n"
        "Each capacitor gets the single part or parallel pair whose worst case (each part at\n"
        "either end of its tolerance, plus the assumed stray across a pair) is closest to\n"
        "the calculated value; a pair only if it is at least 0.5 percentage points closer.\n"
        "Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),\n"
        "±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).\n"
        "Without a sourced part a value varies by the larger of 5% and its grade floor:\n"
        "±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),\n"
        "the looser between ranges.\n"
        "Stray: 0.2 pF across the second part of a pair (an assumption).\n"
        "\n"
        "C1 calculated 508.11 pF\n"
        "  Use:            510.00 pF (+0.4%)\n"
        "C2 calculated 508.11 pF\n"
        "  Use:            510.00 pF (+0.4%)\n"
        "\n",
        "json": "{\n"
        '  "filter_type": "chebyshev",\n'
        '  "cutoff_frequency_hz": 10000000.0,\n'
        '  "impedance_ohms": 50.0,\n'
        '  "order": 3,\n'
        '  "components": {\n'
        '    "capacitors": [\n'
        "      {\n"
        '        "name": "C1",\n'
        '        "value_farads": 5.081117254341799e-10,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 5.1e-10,\n'
        '            "error_pct": 0.37162585929434255\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 1.2e-10\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 3.9e-10\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 5.1e-10,\n'
        '            "error_pct": 0.37162585929434255\n'
        "          }\n"
        "        }\n"
        "      },\n"
        "      {\n"
        '        "name": "C2",\n'
        '        "value_farads": 5.081117254341798e-10,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 5.1e-10,\n'
        '            "error_pct": 0.371625859294363\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 1.2e-10\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 3.9e-10\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 5.1e-10,\n'
        '            "error_pct": 0.371625859294363\n'
        "          }\n"
        "        }\n"
        "      }\n"
        "    ],\n"
        '    "inductors": [\n'
        "      {\n"
        '        "name": "L1",\n'
        '        "value_henries": 8.727195466182308e-07\n'
        "      }\n"
        "    ]\n"
        "  },\n"
        '  "topology": "pi",\n'
        '  "ripple_db": 0.5\n'
        "}",
        "csv": "Component,Value,Unit,NearestStdValue,NearestStdUnit,NearestStdErrorPct,ParallelStdValues,ParallelStdErrorPct,Eseries\n"
        "C1,508.11,pF,510.00,pF,0.4,120.00 pF || 390.00 pF,0.4,E24\n"
        "C2,508.11,pF,510.00,pF,0.4,120.00 pF || 390.00 pF,0.4,E24\n"
        "L1,872.72,nH,,,,,,",
    },
    # C1: 110 + 240 pF and 150 + 200 pF are both exactly 350 pF; the balanced pair wins.
    "lowpass_chebyshev_t": {
        "category": "lowpass",
        "filter_type": "chebyshev",
        "topology": "t",
        "table": "\n"
        "Chebyshev T Low-Pass Filter\n"
        "==================================================\n"
        "Cutoff Frequency:    10 MHz\n"
        "Impedance Z₀:        50 Ω\n"
        "Ripple:              0.5 dB\n"
        "Order:               3\n"
        "==================================================\n"
        "Note: The Chebyshev cutoff is the ripple-band edge, where loss equals the 0.5 dB ripple.\n"
        "      The -3 dB point lies beyond it, toward the stopband (listed with the response plot).\n"
        "\n"
        "Topology:\n"
        "  IN ───┤L1├───┬───┤L2├─── OUT\n"
        "               │              \n"
        "              ===             \n"
        "              C1              \n"
        "               │              \n"
        "              GND             \n"
        "\n"
        "                 Component Values                 \n"
        "┌────────────────────────┬────────────────────────┐\n"
        "│       Inductors        │       Capacitors       │\n"
        "├────────────────────────┼────────────────────────┤\n"
        "│ L1: 1.27 µH            │ C1: 349.09 pF          │\n"
        "│ L2: 1.27 µH            │                        │\n"
        "└────────────────────────┴────────────────────────┘\n"
        "Inductors: no standard values; use the calculated value.\n"
        "\n"
        "E24 Standard Capacitor Values\n"
        "──────────────────────────────────────────────────\n"
        "E24 = 24 standard values per decade; it does not set the part tolerance.\n"
        "Each capacitor gets the single part or parallel pair whose worst case (each part at\n"
        "either end of its tolerance, plus the assumed stray across a pair) is closest to\n"
        "the calculated value; a pair only if it is at least 0.5 percentage points closer.\n"
        "Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),\n"
        "±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).\n"
        "Without a sourced part a value varies by the larger of 5% and its grade floor:\n"
        "±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),\n"
        "the looser between ranges.\n"
        "Stray: 0.2 pF across the second part of a pair (an assumption).\n"
        "\n"
        "C1 calculated 349.09 pF\n"
        "  Use:            150.00 pF || 200.00 pF (+0.3%)\n"
        "  Nearest single: 360.00 pF (+3.1%)\n"
        "\n",
        "json": "{\n"
        '  "filter_type": "chebyshev",\n'
        '  "cutoff_frequency_hz": 10000000.0,\n'
        '  "impedance_ohms": 50.0,\n'
        '  "order": 3,\n'
        '  "components": {\n'
        '    "inductors": [\n'
        "      {\n"
        '        "name": "L1",\n'
        '        "value_henries": 1.2702793135854499e-06\n'
        "      },\n"
        "      {\n"
        '        "name": "L2",\n'
        '        "value_henries": 1.2702793135854497e-06\n'
        "      }\n"
        "    ],\n"
        '    "capacitors": [\n'
        "      {\n"
        '        "name": "C1",\n'
        '        "value_farads": 3.490878186472923e-10,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 3.6e-10,\n'
        '            "error_pct": 3.125912956513969\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 1.5e-10\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 2e-10\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 3.5e-10,\n'
        '            "error_pct": 0.2613042632774796\n'
        "          }\n"
        "        }\n"
        "      }\n"
        "    ]\n"
        "  },\n"
        '  "topology": "t",\n'
        '  "ripple_db": 0.5\n'
        "}",
        "csv": "Component,Value,Unit,NearestStdValue,NearestStdUnit,NearestStdErrorPct,ParallelStdValues,ParallelStdErrorPct,Eseries\n"
        "L1,1.27,µH,,,,,,\n"
        "L2,1.27,µH,,,,,,\n"
        "C1,349.09,pF,360.00,pF,3.1,150.00 pF || 200.00 pF,0.3,E24",
    },
    "highpass_butterworth_pi": {
        "category": "highpass",
        "filter_type": "butterworth",
        "topology": "pi",
        "table": "\n"
        "Butterworth Pi High-Pass Filter\n"
        "==================================================\n"
        "Cutoff Frequency:    1 MHz\n"
        "Impedance Z₀:        50 Ω\n"
        "Order:               3\n"
        "==================================================\n"
        "\n"
        "Topology:\n"
        "  IN ───┬───┤ C1 ├───┬─── OUT\n"
        "        │            │       \n"
        "       ===          ===      \n"
        "       L1           L2       \n"
        "        │            │       \n"
        "       GND          GND      \n"
        "\n"
        "                 Component Values                 \n"
        "┌────────────────────────┬────────────────────────┐\n"
        "│       Inductors        │       Capacitors       │\n"
        "├────────────────────────┼────────────────────────┤\n"
        "│ L1: 7.96 µH            │ C1: 1.59 nF            │\n"
        "│ L2: 7.96 µH            │                        │\n"
        "└────────────────────────┴────────────────────────┘\n"
        "Inductors: no standard values; use the calculated value.\n"
        "\n"
        "E24 Standard Capacitor Values\n"
        "──────────────────────────────────────────────────\n"
        "E24 = 24 standard values per decade; it does not set the part tolerance.\n"
        "Each capacitor gets the single part or parallel pair whose worst case (each part at\n"
        "either end of its tolerance, plus the assumed stray across a pair) is closest to\n"
        "the calculated value; a pair only if it is at least 0.5 percentage points closer.\n"
        "Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),\n"
        "±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).\n"
        "Without a sourced part a value varies by the larger of 5% and its grade floor:\n"
        "±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),\n"
        "the looser between ranges.\n"
        "Stray: 0.2 pF across the second part of a pair (an assumption).\n"
        "\n"
        "C1 calculated 1.59 nF\n"
        "  Use:            1.60 nF (+0.5%)\n"
        "\n",
        "json": "{\n"
        '  "filter_type": "butterworth",\n'
        '  "cutoff_frequency_hz": 1000000.0,\n'
        '  "impedance_ohms": 50.0,\n'
        '  "order": 3,\n'
        '  "components": {\n'
        '    "inductors": [\n'
        "      {\n"
        '        "name": "L1",\n'
        '        "value_henries": 7.957747154594769e-06\n'
        "      },\n"
        "      {\n"
        '        "name": "L2",\n'
        '        "value_henries": 7.957747154594769e-06\n'
        "      }\n"
        "    ],\n"
        '    "capacitors": [\n'
        "      {\n"
        '        "name": "C1",\n'
        '        "value_farads": 1.5915494309189535e-09,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 1.6e-09,\n'
        '            "error_pct": 0.5309649148733911\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 3.9e-10\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 1.2e-09\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 1.59e-09,\n'
        '            "error_pct": -0.09735361584457833\n'
        "          }\n"
        "        }\n"
        "      }\n"
        "    ]\n"
        "  },\n"
        '  "topology": "pi"\n'
        "}",
        "csv": "Component,Value,Unit,NearestStdValue,NearestStdUnit,NearestStdErrorPct,ParallelStdValues,ParallelStdErrorPct,Eseries\n"
        "L1,7.96,µH,,,,,,\n"
        "L2,7.96,µH,,,,,,\n"
        "C1,1.59,nF,1.60,nF,0.5,390.00 pF || 1.20 nF,-0.1,E24",
    },
    "highpass_butterworth_t": {
        "category": "highpass",
        "filter_type": "butterworth",
        "topology": "t",
        "table": "\n"
        "Butterworth T High-Pass Filter\n"
        "==================================================\n"
        "Cutoff Frequency:    1 MHz\n"
        "Impedance Z₀:        50 Ω\n"
        "Order:               3\n"
        "==================================================\n"
        "\n"
        "Topology:\n"
        "  IN ───┤C1├───┬───┤C2├─── OUT\n"
        "               │              \n"
        "              ===             \n"
        "              L1              \n"
        "               │              \n"
        "              GND             \n"
        "\n"
        "                 Component Values                 \n"
        "┌────────────────────────┬────────────────────────┐\n"
        "│       Capacitors       │       Inductors        │\n"
        "├────────────────────────┼────────────────────────┤\n"
        "│ C1: 3.18 nF            │ L1: 3.98 µH            │\n"
        "│ C2: 3.18 nF            │                        │\n"
        "└────────────────────────┴────────────────────────┘\n"
        "Inductors: no standard values; use the calculated value.\n"
        "\n"
        "E24 Standard Capacitor Values\n"
        "──────────────────────────────────────────────────\n"
        "E24 = 24 standard values per decade; it does not set the part tolerance.\n"
        "Each capacitor gets the single part or parallel pair whose worst case (each part at\n"
        "either end of its tolerance, plus the assumed stray across a pair) is closest to\n"
        "the calculated value; a pair only if it is at least 0.5 percentage points closer.\n"
        "Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),\n"
        "±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).\n"
        "Without a sourced part a value varies by the larger of 5% and its grade floor:\n"
        "±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),\n"
        "the looser between ranges.\n"
        "Stray: 0.2 pF across the second part of a pair (an assumption).\n"
        "\n"
        "C1 calculated 3.18 nF\n"
        "  Use:            470.00 pF || 2.70 nF (-0.4%)\n"
        "  Nearest single: 3.30 nF (+3.7%)\n"
        "C2 calculated 3.18 nF\n"
        "  Use:            470.00 pF || 2.70 nF (-0.4%)\n"
        "  Nearest single: 3.30 nF (+3.7%)\n"
        "\n",
        "json": "{\n"
        '  "filter_type": "butterworth",\n'
        '  "cutoff_frequency_hz": 1000000.0,\n'
        '  "impedance_ohms": 50.0,\n'
        '  "order": 3,\n'
        '  "components": {\n'
        '    "capacitors": [\n'
        "      {\n"
        '        "name": "C1",\n'
        '        "value_farads": 3.183098861837908e-09,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 3.3e-09,\n'
        '            "error_pct": 3.6725575684631457\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 4.7e-10\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 2.7e-09\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 3.17e-09,\n'
        '            "error_pct": -0.4115128812035759\n'
        "          }\n"
        "        }\n"
        "      },\n"
        "      {\n"
        '        "name": "C2",\n'
        '        "value_farads": 3.183098861837908e-09,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 3.3e-09,\n'
        '            "error_pct": 3.6725575684631457\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 4.7e-10\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 2.7e-09\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 3.17e-09,\n'
        '            "error_pct": -0.4115128812035759\n'
        "          }\n"
        "        }\n"
        "      }\n"
        "    ],\n"
        '    "inductors": [\n'
        "      {\n"
        '        "name": "L1",\n'
        '        "value_henries": 3.9788735772973834e-06\n'
        "      }\n"
        "    ]\n"
        "  },\n"
        '  "topology": "t"\n'
        "}",
        "csv": "Component,Value,Unit,NearestStdValue,NearestStdUnit,NearestStdErrorPct,ParallelStdValues,ParallelStdErrorPct,Eseries\n"
        "C1,3.18,nF,3.30,nF,3.7,470.00 pF || 2.70 nF,-0.4,E24\n"
        "C2,3.18,nF,3.30,nF,3.7,470.00 pF || 2.70 nF,-0.4,E24\n"
        "L1,3.98,µH,,,,,,",
    },
    # C1: 1.1 + 1.8 nF and 1.3 + 1.6 nF are both exactly 2.9 nF; the balanced pair wins.
    "highpass_chebyshev_pi": {
        "category": "highpass",
        "filter_type": "chebyshev",
        "topology": "pi",
        "table": "\n"
        "Chebyshev Pi High-Pass Filter\n"
        "==================================================\n"
        "Cutoff Frequency:    1 MHz\n"
        "Impedance Z₀:        50 Ω\n"
        "Ripple:              0.5 dB\n"
        "Order:               3\n"
        "==================================================\n"
        "Note: The Chebyshev cutoff is the ripple-band edge, where loss equals the 0.5 dB ripple.\n"
        "      The -3 dB point lies beyond it, toward the stopband (listed with the response plot).\n"
        "\n"
        "Topology:\n"
        "  IN ───┬───┤ C1 ├───┬─── OUT\n"
        "        │            │       \n"
        "       ===          ===      \n"
        "       L1           L2       \n"
        "        │            │       \n"
        "       GND          GND      \n"
        "\n"
        "                 Component Values                 \n"
        "┌────────────────────────┬────────────────────────┐\n"
        "│       Inductors        │       Capacitors       │\n"
        "├────────────────────────┼────────────────────────┤\n"
        "│ L1: 4.99 µH            │ C1: 2.90 nF            │\n"
        "│ L2: 4.99 µH            │                        │\n"
        "└────────────────────────┴────────────────────────┘\n"
        "Inductors: no standard values; use the calculated value.\n"
        "\n"
        "E24 Standard Capacitor Values\n"
        "──────────────────────────────────────────────────\n"
        "E24 = 24 standard values per decade; it does not set the part tolerance.\n"
        "Each capacitor gets the single part or parallel pair whose worst case (each part at\n"
        "either end of its tolerance, plus the assumed stray across a pair) is closest to\n"
        "the calculated value; a pair only if it is at least 0.5 percentage points closer.\n"
        "Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),\n"
        "±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).\n"
        "Without a sourced part a value varies by the larger of 5% and its grade floor:\n"
        "±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),\n"
        "the looser between ranges.\n"
        "Stray: 0.2 pF across the second part of a pair (an assumption).\n"
        "\n"
        "C1 calculated 2.90 nF\n"
        "  Use:            1.30 nF || 1.60 nF (-0.1%)\n"
        "  Nearest single: 3.00 nF (+3.4%)\n"
        "\n",
        "json": "{\n"
        '  "filter_type": "chebyshev",\n'
        '  "cutoff_frequency_hz": 1000000.0,\n'
        '  "impedance_ohms": 50.0,\n'
        '  "order": 3,\n'
        '  "components": {\n'
        '    "inductors": [\n'
        "      {\n"
        '        "name": "L1",\n'
        '        "value_henries": 4.985182321651755e-06\n'
        "      },\n"
        "      {\n"
        '        "name": "L2",\n'
        '        "value_henries": 4.985182321651756e-06\n'
        "      }\n"
        "    ],\n"
        '    "capacitors": [\n'
        "      {\n"
        '        "name": "C1",\n'
        '        "value_farads": 2.902455434708526e-09,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 3e-09,\n'
        '            "error_pct": 3.3607601386400003\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 1.3e-09\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 1.6e-09\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 2.9e-09,\n'
        '            "error_pct": -0.08459853264800143\n'
        "          }\n"
        "        }\n"
        "      }\n"
        "    ]\n"
        "  },\n"
        '  "topology": "pi",\n'
        '  "ripple_db": 0.5\n'
        "}",
        "csv": "Component,Value,Unit,NearestStdValue,NearestStdUnit,NearestStdErrorPct,ParallelStdValues,ParallelStdErrorPct,Eseries\n"
        "L1,4.99,µH,,,,,,\n"
        "L2,4.99,µH,,,,,,\n"
        "C1,2.90,nF,3.00,nF,3.4,1.30 nF || 1.60 nF,-0.1,E24",
    },
    "highpass_chebyshev_t": {
        "category": "highpass",
        "filter_type": "chebyshev",
        "topology": "t",
        "table": "\n"
        "Chebyshev T High-Pass Filter\n"
        "==================================================\n"
        "Cutoff Frequency:    1 MHz\n"
        "Impedance Z₀:        50 Ω\n"
        "Ripple:              0.5 dB\n"
        "Order:               3\n"
        "==================================================\n"
        "Note: The Chebyshev cutoff is the ripple-band edge, where loss equals the 0.5 dB ripple.\n"
        "      The -3 dB point lies beyond it, toward the stopband (listed with the response plot).\n"
        "\n"
        "Topology:\n"
        "  IN ───┤C1├───┬───┤C2├─── OUT\n"
        "               │              \n"
        "              ===             \n"
        "              L1              \n"
        "               │              \n"
        "              GND             \n"
        "\n"
        "                 Component Values                 \n"
        "┌────────────────────────┬────────────────────────┐\n"
        "│       Capacitors       │       Inductors        │\n"
        "├────────────────────────┼────────────────────────┤\n"
        "│ C1: 1.99 nF            │ L1: 7.26 µH            │\n"
        "│ C2: 1.99 nF            │                        │\n"
        "└────────────────────────┴────────────────────────┘\n"
        "Inductors: no standard values; use the calculated value.\n"
        "\n"
        "E24 Standard Capacitor Values\n"
        "──────────────────────────────────────────────────\n"
        "E24 = 24 standard values per decade; it does not set the part tolerance.\n"
        "Each capacitor gets the single part or parallel pair whose worst case (each part at\n"
        "either end of its tolerance, plus the assumed stray across a pair) is closest to\n"
        "the calculated value; a pair only if it is at least 0.5 percentage points closer.\n"
        "Tolerance (standard grade, Murata GRM1885C1H…A01): ±0.1 pF (0.5–0.9 pF),\n"
        "±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (10–10000 pF).\n"
        "Without a sourced part a value varies by the larger of 5% and its grade floor:\n"
        "±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), ±5% (from 10 pF),\n"
        "the looser between ranges.\n"
        "Stray: 0.2 pF across the second part of a pair (an assumption).\n"
        "\n"
        "C1 calculated 1.99 nF\n"
        "  Use:            2.00 nF (+0.3%)\n"
        "C2 calculated 1.99 nF\n"
        "  Use:            2.00 nF (+0.3%)\n"
        "\n",
        "json": "{\n"
        '  "filter_type": "chebyshev",\n'
        '  "cutoff_frequency_hz": 1000000.0,\n'
        '  "impedance_ohms": 50.0,\n'
        '  "order": 3,\n'
        '  "components": {\n'
        '    "capacitors": [\n'
        "      {\n"
        '        "name": "C1",\n'
        '        "value_farads": 1.994072928660702e-09,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 2e-09,\n'
        '            "error_pct": 0.2972344318058163\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 3.9e-10\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 1.6e-09\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 1.99e-09,\n'
        '            "error_pct": -0.20425174035320065\n'
        "          }\n"
        "        }\n"
        "      },\n"
        "      {\n"
        '        "name": "C2",\n'
        '        "value_farads": 1.9940729286607027e-09,\n'
        '        "standard_match": {\n'
        '          "series": "E24",\n'
        '          "nearest": {\n'
        '            "value_farads": 2e-09,\n'
        '            "error_pct": 0.2972344318057747\n'
        "          },\n"
        '          "parallel": {\n'
        '            "components": [\n'
        "              {\n"
        '                "value_farads": 3.9e-10\n'
        "              },\n"
        "              {\n"
        '                "value_farads": 1.6e-09\n'
        "              }\n"
        "            ],\n"
        '            "value_farads": 1.99e-09,\n'
        '            "error_pct": -0.20425174035324203\n'
        "          }\n"
        "        }\n"
        "      }\n"
        "    ],\n"
        '    "inductors": [\n'
        "      {\n"
        '        "name": "L1",\n'
        '        "value_henries": 7.256138586771314e-06\n'
        "      }\n"
        "    ]\n"
        "  },\n"
        '  "topology": "t",\n'
        '  "ripple_db": 0.5\n'
        "}",
        "csv": "Component,Value,Unit,NearestStdValue,NearestStdUnit,NearestStdErrorPct,ParallelStdValues,ParallelStdErrorPct,Eseries\n"
        "C1,1.99,nF,2.00,nF,0.3,390.00 pF || 1.60 nF,-0.2,E24\n"
        "C2,1.99,nF,2.00,nF,0.3,390.00 pF || 1.60 nF,-0.2,E24\n"
        "L1,7.26,µH,,,,,,",
    },
}


@pytest.mark.parametrize("case", GOLDENS.values(), ids=GOLDENS.keys())
def test_lp_hp_table_output_matches_golden(case: dict) -> None:
    module = lp_display if case["category"] == "lowpass" else hp_display
    result = _make_result(case["category"], case["filter_type"], case["topology"])

    assert _table_output(module, case["category"], result) == case["table"]


@pytest.mark.parametrize("case", GOLDENS.values(), ids=GOLDENS.keys())
def test_lp_hp_json_output_matches_golden(case: dict) -> None:
    module = lp_display if case["category"] == "lowpass" else hp_display
    result = _make_result(case["category"], case["filter_type"], case["topology"])

    actual = json.loads(module.format_json(result, _parts(case["category"], result)))
    expected = json.loads(case["json"])

    actual_core = deepcopy(actual)
    expected_core = deepcopy(expected)
    for capacitor in actual_core["components"]["capacitors"]:
        capacitor.pop("standard_match")
    for capacitor in expected_core["components"]["capacitors"]:
        capacitor.pop("standard_match")
    _assert_nested_approximately_equal(actual_core, expected_core)

    for actual_cap, expected_cap in zip(
        actual["components"]["capacitors"],
        expected["components"]["capacitors"],
        strict=True,
    ):
        actual_match = actual_cap["standard_match"]
        expected_match = expected_cap["standard_match"]
        assert actual_match["series"] == expected_match["series"]
        assert actual_match["nearest"] == pytest.approx(expected_match["nearest"], rel=1e-9, abs=0)
        assert actual_match["policy"] == EXPECTED_POLICY
        assert actual_match["status"] == "recommended"
        assert actual_match["tolerance_basis"] == "sourced"
        assert actual_match["warnings"] == []

        expected_parts = _oracle_parts(actual_cap["value_farads"])
        expected_kind = "single" if len(expected_parts) == 1 else "parallel"
        selected = actual_match["selected"]
        assert selected["kind"] == expected_kind
        assert [part["value_farads"] for part in selected["components"]] == pytest.approx(
            expected_parts, rel=1e-12, abs=0
        )
        assert selected["value_farads"] == pytest.approx(
            sum(component["value_farads"] for component in selected["components"]), rel=1e-9, abs=0
        )
        assert selected["error_pct"] == pytest.approx(
            (selected["value_farads"] / actual_cap["value_farads"] - 1.0) * 100.0, rel=1e-9, abs=0
        )

        if expected_kind == "single":
            assert "parallel" not in actual_match
            assert actual_match["reason"] in SINGLE_REASONS
        else:
            assert actual_match["parallel"]["components"] == selected["components"]
            assert actual_match["reason"] == "parallel_worst_case_materially_better"


@pytest.mark.parametrize("case", GOLDENS.values(), ids=GOLDENS.keys())
def test_lp_hp_csv_output_matches_golden(case: dict) -> None:
    module = lp_display if case["category"] == "lowpass" else hp_display
    result = _make_result(case["category"], case["filter_type"], case["topology"])

    actual_reader = csv.DictReader(
        StringIO(module.format_csv(result, _parts(case["category"], result)))
    )
    expected_reader = csv.DictReader(StringIO(case["csv"]))
    actual_rows = list(actual_reader)
    expected_rows = list(expected_reader)

    assert actual_reader.fieldnames == [
        "Component",
        "Value",
        "Unit",
        "NearestStdValue",
        "NearestStdUnit",
        "NearestStdErrorPct",
        "ParallelStdValues",
        "ParallelStdErrorPct",
        "Eseries",
        "RecommendedStdKind",
        "RecommendedStdValues",
        "RecommendedStdErrorPct",
        "RecommendationStatus",
        "RecommendationReason",
        "RecommendationWarnings",
        "RecommendationPolicy",
    ]
    assert len(actual_rows) == len(expected_rows)

    unchanged_columns = {
        "Component",
        "Value",
        "Unit",
        "NearestStdValue",
        "NearestStdUnit",
        "NearestStdErrorPct",
        "Eseries",
    }
    for actual_row, expected_row in zip(actual_rows, expected_rows, strict=True):
        assert {key: actual_row[key] for key in unchanged_columns} == {
            key: expected_row[key] for key in unchanged_columns
        }

        if not actual_row["Component"].startswith("C"):
            assert all(
                not actual_row[key]
                for key in actual_reader.fieldnames
                if key not in {"Component", "Value", "Unit"}
            )
            continue

        assert actual_row["RecommendationStatus"] == "recommended"
        assert actual_row["RecommendationWarnings"] == ""
        assert actual_row["RecommendationPolicy"] == EXPECTED_POLICY_SUMMARY
        # The CSV value is rounded for display; the oracle needs the calculated value.
        value = result["capacitors"][int(actual_row["Component"].removeprefix("C")) - 1]
        expected_parts = _oracle_parts(value)
        formatted = " || ".join(format_capacitance(part) for part in expected_parts)
        assert actual_row["RecommendedStdValues"] == formatted
        if len(expected_parts) == 1:
            assert actual_row["RecommendedStdKind"] == "single"
            assert actual_row["ParallelStdValues"] == ""
            assert actual_row["ParallelStdErrorPct"] == ""
            assert actual_row["RecommendationReason"] in SINGLE_REASONS
        else:
            assert actual_row["RecommendedStdKind"] == "parallel"
            assert actual_row["ParallelStdValues"] == formatted
            assert actual_row["RecommendedStdErrorPct"] == actual_row["ParallelStdErrorPct"]
            assert actual_row["RecommendationReason"] == "parallel_worst_case_materially_better"


# The worst-case rule's policy as the JSON and CSV state it (standard grade, defaults).
EXPECTED_POLICY = {
    "rule": "worst_case_interval",
    "capacitor_series": "Murata GRM1885C1H…A01",
    "capacitor_grade": "standard",
    "grade_tolerances": "±0.1 pF (0.5–0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), "
    "±5% (10–10000 pF)",
    "tolerance_override_pct": None,
    "assumed_tolerance_pct_when_not_sourced": 5.0,
    "grade_floors": "±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF), ±0.5 pF (5.1–9.9 pF), "
    "±5% (from 10 pF)",
    "smallest_sourced_capacitance_f": 5e-13,
    "stray_capacitance_f": 2e-13,
    "stray_capacitance_basis": "assumption",
    "min_parallel_improvement_pct_points": 0.5,
    "minimum_capacitance_f": 1e-12,
    "allow_sub_pf": False,
}
EXPECTED_POLICY_SUMMARY = (
    "worst-case;grade=standard;grade-tolerance=0.5-0.9pF:0.1pF/1-5pF:0.25pF/5.1-9.9pF:0.5pF/10-10000pF:5%;"
    "part-tolerance=larger-of-grade-and-override;"
    "tolerance-override=none;not-sourced-tolerance=5%(assumed);"
    "not-sourced-floor=<=0.9pF:0.1pF/1-5pF:0.25pF/5.1-9.9pF:0.5pF/>=10pF:5%;"
    "stray=0.2pF(assumed);parallel-improvement>=0.5pp;minimum-cap=1pF"
)
SINGLE_REASONS = {
    "single_worst_case_is_best",
    "parallel_worst_case_improvement_below_policy_threshold",
}


def _oracle_parts(value_farads: float) -> list[float]:
    """The independent oracle's choice, in farads, for a capacitor of ``value_farads``."""
    parts, _score = best_choice(Fraction(value_farads) * 10**12)
    return [float(part) * 1e-12 for part in parts]


# Published normalized prototypes (Matthaei/Zverev), equal terminations, n=3.
_PROTOTYPE_G = {"butterworth": (1.0, 2.0, 1.0), "chebyshev": (1.5963, 1.0967, 1.5963)}
_UNIT_SCALE = {"pF": 1e-12, "nF": 1e-9, "nH": 1e-9, "µH": 1e-6}


def _textbook_ladder(category: str, filter_type: str, topology: str) -> dict[str, float]:
    """Element values from g-values: LP C=g/(Z*w), L=g*Z/w; HP C=1/(g*Z*w), L=Z/(g*w)."""
    omega = 2 * math.pi * (10e6 if category == "lowpass" else 1e6)
    impedance = 50.0
    values: dict[str, float] = {}
    for position, g in enumerate(_PROTOTYPE_G[filter_type], start=1):
        shunt = (position % 2 == 1) == (topology == "pi")
        is_capacitor = shunt == (category == "lowpass")
        prefix = "C" if is_capacitor else "L"
        name = f"{prefix}{sum(key.startswith(prefix) for key in values) + 1}"
        if category == "lowpass":
            values[name] = g / (impedance * omega) if is_capacitor else g * impedance / omega
        else:
            values[name] = 1 / (g * impedance * omega) if is_capacitor else impedance / (g * omega)
    return values


@pytest.mark.parametrize("case", GOLDENS.values(), ids=GOLDENS.keys())
def test_golden_component_values_match_published_prototypes(case: dict) -> None:
    tabulated = {
        name: float(number) * _UNIT_SCALE[unit]
        for name, number, unit in re.findall(r"│ ([CL]\d): ([\d.]+) (pF|nF|nH|µH)", case["table"])
    }
    expected = _textbook_ladder(case["category"], case["filter_type"], case["topology"])

    assert tabulated.keys() == expected.keys()
    for name, value in expected.items():
        # Two printed decimals plus the four-decimal rounding of published g-values.
        unit_scale = 1e-6 if value >= 1e-6 else (1e-9 if value >= 1e-9 else 1e-12)
        assert tabulated[name] == pytest.approx(value, rel=1e-4, abs=0.005 * unit_scale), name


def _assert_nested_approximately_equal(actual, expected) -> None:
    """Compare a decoded JSON tree while tolerating harmless float roundoff."""
    assert type(actual) is type(expected)
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for key in expected:
            _assert_nested_approximately_equal(actual[key], expected[key])
    elif isinstance(expected, list):
        assert len(actual) == len(expected)
        for actual_item, expected_item in zip(actual, expected, strict=True):
            _assert_nested_approximately_equal(actual_item, expected_item)
    elif isinstance(expected, float):
        # abs=0: component values are ~1e-10, below pytest's default 1e-12 absolute floor.
        assert actual == pytest.approx(expected, rel=1e-9, abs=0)
    else:
        assert actual == expected
