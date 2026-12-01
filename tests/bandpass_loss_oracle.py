"""Independent loss figures of a band-pass cell: the Qu needed and the stated-Q scenario rows.

Spec section 11 (W5). Nothing here reuses the product's circuit builders, nodal solvers, loss
models or bisection. The circuit is an ABCD cascade of the documented Top-C diagram (a tapped
end's part to ground at the port, then its part to the tank; a series end capacitor; each tank
``Cp_i || L_i``; a series coupler between tanks), evaluated from the exact design's values. A
uniform resonator Qu is one series resistance ``2*pi*f0*L/Qu`` in each tank inductor (the
model the product's loss block names), and the added centre loss is the lossless centre gain
less the lossy one, both at ``f0`` between the design's equal ports.

- **Qu needed** for 1, 2 and 3 dB: bisection in log Qu over the bracket 1 to 1e9, after the
  loss has been seen to fall strictly over the bracket on a dense log grid; "unavailable" when
  the bracket does not hold the target, the loss is not monotonic, or the residual exceeds
  0.001 dB.
- **Scenario rows**, one per distinct best pick: the added centre loss at uniform Qu equal to
  the part's stated minimum Q (capacitors lossless), with the maker's test frequency and the
  model frequency (``f0``). A part whose maker states no Q (a toroid winding) has no figure.

The stated Q is read from the packaged catalog file itself (``chip_inductor_data.json``) by
the pick's family and catalog inductance, and compared with the design JSON's record.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

QU_BRACKET = (1.0, 1e9)
RESIDUAL_DB = 0.001
TARGETS_DB = (1, 2, 3)
LOSS_LIMIT_DB = 1.5
_MONOTONIC_POINTS = 400
_CATALOG = Path(__file__).parent.parent / "filter_lib" / "shared" / "chip_inductor_data.json"


def transducer_gain(result: dict, frequency: float, qu: float | None = None) -> float:
    """|S21|^2 of the exact design between equal ports; ``qu`` loads each tank inductor."""
    omega = 2 * math.pi * frequency
    z0 = result["z0"]
    inductance = result["L_resonant"]
    series_r = 0.0 if qu is None else 2 * math.pi * result["f0"] * inductance / qu
    a, b, c, d = 1 + 0j, 0j, 0j, 1 + 0j

    def series(impedance: complex) -> None:
        nonlocal b, d
        b, d = a * impedance + b, c * impedance + d

    def shunt(admittance: complex) -> None:
        nonlocal a, c
        a, c = a + b * admittance, c + d * admittance

    if result.get("c_tap_in") is not None:
        shunt(1j * omega * result["c_tap_in"])
    series(1 / (1j * omega * result["c_end_in"]))
    for index, tank in enumerate(result["c_tank"]):
        shunt(1j * omega * tank + 1 / (series_r + 1j * omega * inductance))
        if index < len(result["c_coupling"]):
            series(1 / (1j * omega * result["c_coupling"][index]))
    series(1 / (1j * omega * result["c_end_out"]))
    if result.get("c_tap_out") is not None:
        shunt(1j * omega * result["c_tap_out"])
    return abs(2 / (a + b / z0 + c * z0 + d)) ** 2


def added_centre_loss_db(result: dict, qu: float) -> float:
    f0 = result["f0"]
    lossless = 10 * math.log10(transducer_gain(result, f0))
    return lossless - 10 * math.log10(transducer_gain(result, f0, qu))


def _monotonic(result: dict) -> bool:
    low, high = (math.log10(q) for q in QU_BRACKET)
    grid = [
        10 ** (low + (high - low) * i / (_MONOTONIC_POINTS - 1)) for i in range(_MONOTONIC_POINTS)
    ]
    losses = [added_centre_loss_db(result, q) for q in grid]
    return all(b < a for a, b in zip(losses, losses[1:]))


def qu_needed(result: dict, target_db: float) -> float | None:
    """The uniform Qu giving ``target_db`` of added centre loss, or ``None`` (unavailable)."""
    low, high = QU_BRACKET
    for end in (low, high):
        if added_centre_loss_db(result, end) == target_db:
            return end
    if not added_centre_loss_db(result, low) > target_db > added_centre_loss_db(result, high):
        return None
    log_low, log_high = math.log(low), math.log(high)
    for _ in range(200):
        middle = (log_low + log_high) / 2
        if added_centre_loss_db(result, math.exp(middle)) > target_db:
            log_low = middle
        else:
            log_high = middle
        if log_high - log_low < 1e-14:
            break
    qu = math.exp((log_low + log_high) / 2)
    if abs(added_centre_loss_db(result, qu) - target_db) > RESIDUAL_DB:
        return None
    return qu


def catalog_q(part_number: str) -> tuple[float, float]:
    """The stated minimum Q and its test frequency (Hz) of a catalog part, from the data file.

    The file lists each part number with ``_`` where the tolerance code goes.
    """
    data = json.loads(_CATALOG.read_text(encoding="utf-8"))
    rows = [
        row
        for row in data["parts"]
        if re.fullmatch(re.escape(row["part_number"]).replace("_", "[A-Z]"), part_number)
    ]
    assert len(rows) == 1, (part_number, rows)
    return float(rows[0]["q_min"]), float(rows[0]["q_test_frequency_mhz"]) * 1e6


def best_picks(design_json: dict) -> list[dict]:
    """Each distinct best pick of the resonator inductors (as the design JSON lists it)."""
    picks: dict[str, dict] = {}
    for item in design_json["components"]["inductors"]:
        record = item["inductor_suggestions"]
        best = record["best"]
        if best is None:
            picks.setdefault("", {"part": None, "inductors": []})["inductors"].append(item["name"])
            continue
        kind = next(group for group in record["kinds"] if group["kind"] == best["kind"])
        suggestion = kind["suggestions"][best["rank"] - 1]
        entry = picks.setdefault(
            suggestion["part_name"], {"suggestion": suggestion, "inductors": []}
        )
        entry["inductors"].append(item["name"])
    return list(picks.values())


def loss_value(result: dict, design_json: dict) -> dict:
    """The fixture's ``loss`` value of a band-pass cell (rounded to 0.01 in Q and in dB)."""
    needed = {}
    monotonic = _monotonic(result)
    for target in TARGETS_DB:
        qu = qu_needed(result, target) if monotonic else None
        needed[str(target)] = None if qu is None else round(qu, 2)
    picks = best_picks(design_json)
    assert len(picks) == 1, "every matrix band-pass resonator shares one inductance and pick"
    [pick] = picks
    value = {"qu_for_added_loss_db": needed, "tolerance": "0.01 in Q, 0.01 dB"}
    if pick.get("part") is None and "suggestion" not in pick:
        value["scenario"] = {"part": None, "not_checked": "no inductor part is chosen"}
        return value
    suggestion = pick["suggestion"]
    if suggestion["kind"] == "toroid":
        value["scenario"] = {
            "part": suggestion["part_name"],
            "not_checked": "its maker states no Q",
        }
        return value
    build = suggestion["build"]
    q_min, q_frequency = catalog_q(build["part_number"])
    assert q_min == build["q_min"] and q_frequency == build["q_test_frequency_hz"], build
    loss = added_centre_loss_db(result, q_min)
    value["scenario"] = {
        "part": suggestion["part_name"],
        "stated_q_min": int(q_min) if q_min == int(q_min) else q_min,
        "q_test_frequency_mhz": round(q_frequency / 1e6, 6),
        "added_loss_db": round(loss, 2),
        "q_at_f0_stated": q_frequency == result["f0"],
        "meets_loss_limit_1_5_db": loss <= LOSS_LIMIT_DB,
    }
    return value
