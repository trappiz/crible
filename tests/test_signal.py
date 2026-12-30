"""The invest signal of the API is the one of the drawer."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from crible.signal import invest_signal

GOLDEN = json.loads((Path(__file__).parents[1] / "ui/src/signal-golden.json").read_text())


def test_the_golden_cases_shared_with_the_interface() -> None:
    cases = GOLDEN["cases"]
    rows = pd.DataFrame([{**GOLDEN["base"], **case["change"]} for case in cases])
    found = dict(zip([c["name"] for c in cases], invest_signal(rows), strict=True))
    assert found == {c["name"]: c["signal"] for c in cases}


def test_an_infinite_value_is_a_missing_one() -> None:
    rows = pd.DataFrame([{**GOLDEN["base"], "altman_z": sign * float("inf")} for sign in (1, -1)])
    assert list(invest_signal(rows)) == ["mixed"] * 2  # 7 of 12: neither a pass nor a fail


def test_a_snapshot_without_the_columns_is_not_rated() -> None:
    assert list(invest_signal(pd.DataFrame({"symbol": ["A", "B"]}))) == ["not_rated"] * 2
