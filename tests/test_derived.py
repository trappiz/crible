"""Fields added when the snapshot is read: age of the price, turnover, signal,
Swedish registers."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd
import pytest

from crible import derived
from crible.compute.snapshot import publish_snapshot
from crible.dsl.parser import DslError
from crible.finansinspektionen import register_path
from crible.runtime import Runtime
from crible.signal import CHECKED


@pytest.fixture()
def runtime(tmp_path):
    old = (date.today() - timedelta(days=30)).isoformat()
    publish_snapshot(
        pd.DataFrame(
            {
                "symbol": ["VOLV-B.ST", "VOLV-B.ST", "VOLV-A.ST", "SAP.DE"],
                "period": ["2024", "2025", "2025", "2025"],
                "name": ["Volvo", "Volvo", "Volvo", "SAP"],
                "isin": ["SE1", "SE1", "SE2", "DE1"],
                "company_group": ["v", "v", "v", "s"],
                "price_asof": [None, date.today().isoformat(), old, None],
                **{column: [1.0] * 4 for column in CHECKED},
            }
        ),
        tmp_path,
    )
    (tmp_path / "caps").mkdir()
    pd.DataFrame(
        {"symbol": ["VOLV-B.ST"], "volume": [1000.0], "close": [22.0], "currency": ["EUR"]}
    ).to_parquet(tmp_path / "caps" / "tradingview.parquet")
    return Runtime(data_dir=tmp_path)


def _register(tmp_path, short: float) -> None:
    path = register_path(tmp_path)
    path.parent.mkdir(exist_ok=True)
    pd.DataFrame(
        {
            "isin": ["SE1"],
            "insider_net_eur_90d": [5e4],
            "insider_buyers_90d": [2.0],
            "short_interest": [short],
        }
    ).to_parquet(path)


def _symbols(runtime, query: str) -> list[str]:
    return sorted(runtime.screen(query)[0]["symbol"])


def test_they_are_screened_like_any_field(runtime) -> None:
    assert _symbols(runtime, "price_age_days <= 7") == ["VOLV-B.ST"]
    assert _symbols(runtime, "price_age_days > 7") == ["VOLV-A.ST"]  # no price date: neither
    assert _symbols(runtime, "avg_turnover_eur >= 22000") == ["VOLV-B.ST"]
    assert len(_symbols(runtime, "invest_signal = 'unfavorable'")) == 3


def test_the_register_is_read_when_it_arrives_and_covers_both_share_classes(runtime, tmp_path) -> None:
    with pytest.raises(DslError):  # not an empty screen: there is nothing to filter on
        runtime.screen("short_interest > 0")
    _register(tmp_path, 0.02)
    assert _symbols(runtime, "short_interest > 0 AND insider_buyers_90d >= 2") == ["VOLV-A.ST", "VOLV-B.ST"]
    assert set(derived.DERIVED_FIELDS) <= {f["name"] for f in runtime.fields()}


def test_a_company_has_them_on_its_latest_period_only(runtime) -> None:
    latest, before = runtime.company("VOLV-B.ST")["periods"]
    assert latest["avg_turnover_eur"] == 22000 and latest["price_age_days"] == 0
    assert "avg_turnover_eur" not in before
    asked = runtime.company("VOLV-B.ST", ["avg_turnover_eur", "piotroski_f"])["periods"]
    assert [p["avg_turnover_eur"] for p in asked] == [22000, None]
    json.dumps(asked)


def test_a_new_day_makes_the_prices_older(runtime, monkeypatch) -> None:
    assert _symbols(runtime, "price_age_days <= 7") == ["VOLV-B.ST"]

    class Later(date):
        @classmethod
        def today(cls):
            return date.fromordinal(date.toordinal(date(2100, 1, 1)))

    monkeypatch.setattr(derived, "date", Later)
    assert _symbols(runtime, "price_age_days <= 7") == []


def test_a_snapshot_keeps_its_own_column(tmp_path) -> None:
    publish_snapshot(pd.DataFrame({"symbol": ["A"], "period": ["2025"], "short_interest": [0.5]}), tmp_path)
    assert _symbols(Runtime(data_dir=tmp_path), "short_interest = 0.5") == ["A"]
