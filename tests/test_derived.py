"""Fields added when the snapshot is read: age of the price, turnover and invest signal."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd
import pytest

from crible import derived
from crible import runtime as runtime_module
from crible.compute.snapshot import publish_snapshot
from crible.dsl.parser import DslError
from crible.finansinspektionen import FI_COLUMNS, register_path
from crible.runtime import Runtime
from crible.signal import CHECKED, MIN_CHECKS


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
                "sector": ["Industrials", "Industrials", "Industrials", "Financials"],
                "piotroski_f": [8, 8, 8, 8],
                "zmijewski_score": [-1.0, 1.0, -1.0, -1.0],
                "ohlson_o": [-1.0] * 4,
                "montier_c": [1] * 4,
                "dechow_f": [0.5] * 4,
            }
        ),
        tmp_path,
    )
    (tmp_path / "caps").mkdir()
    pd.DataFrame(
        {"symbol": ["VOLV-B.ST"], "volume": [1000.0], "close": [22.0], "currency": ["EUR"]}
    ).to_parquet(tmp_path / "caps" / "tradingview.parquet")
    return Runtime(data_dir=tmp_path)


def _register(tmp_path, isins: list[str], days_ago: int = 0) -> None:
    path = register_path(tmp_path)
    path.parent.mkdir(exist_ok=True)
    fetched = (date.today() - timedelta(days=days_ago)).isoformat()
    pd.DataFrame(
        {
            "isin": isins,
            "insider_net_eur_90d": 5e4,
            "insider_buyers_90d": 2.0,
            "short_interest": 0.02,
            "fetched": fetched,
        }
    ).to_parquet(path)


def _symbols(runtime, query: str) -> list[str]:
    return sorted(runtime.screen(query)[0]["symbol"])


def test_they_are_screened_like_any_field(runtime) -> None:
    assert _symbols(runtime, "price_age_days <= 7") == ["VOLV-B.ST"]
    assert _symbols(runtime, "price_age_days > 7") == ["VOLV-A.ST"]  # no price date: neither
    assert _symbols(runtime, "avg_turnover_eur >= 22000") == ["VOLV-B.ST"]
    assert _symbols(runtime, "invest_signal = 'unfavorable'") == ["VOLV-B.ST"]
    assert _symbols(runtime, "invest_signal IN ('mixed', 'favorable')") == ["VOLV-A.ST"]
    assert _symbols(runtime, "invest_signal = 'not_rated'") == ["SAP.DE"]
    assert set(derived.DERIVED_FIELDS) - set(FI_COLUMNS) <= {f["name"] for f in runtime.fields()}
    assert set(derived.DERIVED_FIELDS) - set(FI_COLUMNS) <= {f["name"] for f in runtime.fields()}


def test_a_field_without_its_source_is_refused_until_it_arrives(runtime, tmp_path) -> None:
    census = tmp_path / "caps" / "tradingview.parquet"
    census.rename(tmp_path / "away")
    with pytest.raises(DslError):  # not an empty screen: there is nothing to filter on
        runtime.screen("avg_turnover_eur > 0")
    (tmp_path / "away").rename(census)
    assert _symbols(runtime, "avg_turnover_eur > 0") == ["VOLV-B.ST"]


def test_the_register_is_read_when_it_arrives_and_until_it_is_a_week_old(runtime, tmp_path) -> None:
    query = "short_interest > 0 AND insider_buyers_90d >= 2 AND insider_net_eur_90d > 0"
    with pytest.raises(DslError):
        runtime.screen(query)
    _register(tmp_path, ["SE1"])
    assert _symbols(runtime, query) == ["VOLV-B.ST"]
    assert set(derived.DERIVED_FIELDS) <= {f["name"] for f in runtime.fields()}
    assert runtime.company("VOLV-B.ST")["periods"][0]["short_interest"] == 0.02
    _register(tmp_path, ["SE1", "SE2"], days_ago=7)
    assert _symbols(runtime, query) == ["VOLV-A.ST", "VOLV-B.ST"]
    _register(tmp_path, ["SE1"], days_ago=8)
    with pytest.raises(DslError):  # not the figures of another season, shown as today's
        runtime.screen(query)


def test_the_register_uses_the_isin_of_the_census_where_the_universe_has_none(tmp_path) -> None:
    _register(tmp_path, ["SE1"])
    rows = pd.DataFrame(
        {
            "symbol": ["A.ST", "B.ST", "C.ST", "D.ST"],
            "isin": ["SE1", None, None, "SE4"],
            "company_group": ["SE1", "SE1", "sym:C.ST", "SE4"],
        }
    )
    assert derived.derive(rows, tmp_path)["short_interest"].fillna(-1).tolist() == [0.02, 0.02, -1, -1]


def test_a_company_has_them_on_its_latest_period_only(runtime) -> None:
    latest, before = runtime.company("VOLV-B.ST")["periods"]
    assert latest["avg_turnover_eur"] == 22000 and latest["price_age_days"] == 0
    assert "avg_turnover_eur" not in before
    asked = runtime.company("VOLV-B.ST", ["avg_turnover_eur", "piotroski_f"])["periods"]
    assert [p["avg_turnover_eur"] for p in asked] == [22000, None]
    json.dumps(asked)


def test_a_company_has_its_signal(runtime) -> None:
    assert [p.get("invest_signal") for p in runtime.company("VOLV-B.ST")["periods"]] == ["unfavorable", None]
    # the columns it is made of are read, not returned
    asked = runtime.company("SAP.DE", ["invest_signal"])["periods"]
    assert asked == [{"symbol": "SAP.DE", "period": "2025", "invest_signal": "not_rated"}]


def test_too_few_checks_to_rate_anybody_is_no_source(tmp_path) -> None:
    checks = {column: [1.0] for column in CHECKED[: MIN_CHECKS - 1]}
    publish_snapshot(pd.DataFrame({"symbol": ["A"], "period": ["2025"], **checks}), tmp_path)
    with pytest.raises(DslError, match="unknown field"):
        Runtime(data_dir=tmp_path).screen("invest_signal = 'not_rated'")


def test_an_unavailable_field_of_a_company_is_refused_like_an_unknown_one(runtime, tmp_path) -> None:
    (tmp_path / "caps" / "tradingview.parquet").unlink()
    for name in ("avg_turnover_eur", "nope"):
        with pytest.raises(DslError, match="unknown field"):
            runtime.company("VOLV-B.ST", [name])
    assert "avg_turnover_eur" not in runtime.company("VOLV-B.ST")["periods"][0]


def test_a_census_without_one_turnover_is_no_source(runtime, tmp_path) -> None:
    pd.DataFrame({"symbol": ["SAP.DE"], "volume": [1.0], "close": [1.0], "currency": ["CLP"]}).to_parquet(
        tmp_path / "caps" / "tradingview.parquet"
    )
    with pytest.raises(DslError):
        runtime.screen("avg_turnover_eur > 0")


def test_a_company_does_not_load_every_listing(runtime, monkeypatch) -> None:
    def refuse(snapshot):
        raise AssertionError("snapshot_latest was built")

    monkeypatch.setattr(runtime_module, "_latest", refuse)
    assert runtime.company("VOLV-B.ST")["periods"][0]["avg_turnover_eur"] == 22000
    asked = runtime.company("VOLV-A.ST", ["price_age_days"])["periods"]  # price_asof is read, not returned
    assert asked == [{"symbol": "VOLV-A.ST", "period": "2025", "price_age_days": 30}]
    assert runtime.main_figures() == ["piotroski_f"]
    assert runtime.latest("VOLV-B.ST", ["name", "isin", "nope"]) == {
        "symbol": "VOLV-B.ST",
        "name": "Volvo",
        "isin": "SE1",
    }


def test_rates_that_arrive_later_count(runtime, tmp_path) -> None:
    pd.DataFrame(
        {
            "symbol": ["VOLV-B.ST", "SAP.DE"],
            "volume": [1000.0, 1000.0],
            "close": [22.0, 22.0],
            "currency": ["USD", "EUR"],
        }
    ).to_parquet(tmp_path / "caps" / "tradingview.parquet")
    assert _symbols(runtime, "avg_turnover_eur > 0") == ["SAP.DE"]
    rates = tmp_path / "mirror" / "fx" / "rates.json"
    rates.parent.mkdir(parents=True)
    rates.write_text('{"rates": {"USD": 1.1}}')
    assert _symbols(runtime, "avg_turnover_eur > 0") == ["SAP.DE", "VOLV-B.ST"]


def test_a_new_census_keeps_the_table_and_the_requests_under_way(runtime, tmp_path) -> None:
    snapshot, census = runtime.snapshot_path(), tmp_path / "caps" / "tradingview.parquet"
    held = runtime_module._latest_cache
    under_way, _ = runtime_module._latest(snapshot)
    table = held[str(snapshot.resolve())]
    count = "SELECT count(avg_turnover_eur) FROM snapshot_latest"
    assert under_way.execute(count).fetchone() == (1,)
    census.unlink()  # the field is gone for the next request, not for this one
    after, types = runtime_module._latest(snapshot)
    assert "avg_turnover_eur" not in types
    assert held[str(snapshot.resolve())] is table
    assert under_way.execute(count).fetchone() == (1,)
    under_way.close()
    after.close()
    del under_way, after
    for volume in (1.0, 20.0, 300.0):
        pd.DataFrame(
            {"symbol": ["SAP.DE"], "volume": [volume], "close": [1.0], "currency": ["EUR"]}
        ).to_parquet(census)
        assert _symbols(runtime, f"avg_turnover_eur = {volume}") == ["SAP.DE"]
    assert len(table.readers) <= 2  # the versions nobody reads are dropped


def test_a_new_day_makes_the_prices_older(runtime, monkeypatch) -> None:
    assert _symbols(runtime, "price_age_days <= 7") == ["VOLV-B.ST"]

    class Later(date):
        @classmethod
        def today(cls):
            return date.fromordinal(date.toordinal(date(2100, 1, 1)))

    monkeypatch.setattr(derived, "date", Later)
    assert _symbols(runtime, "price_age_days <= 7") == []


def test_a_snapshot_keeps_its_own_column(tmp_path) -> None:
    publish_snapshot(pd.DataFrame({"symbol": ["A"], "period": ["2025"], "price_age_days": [0.5]}), tmp_path)
    assert _symbols(Runtime(data_dir=tmp_path), "price_age_days = 0.5") == ["A"]


def test_a_snapshot_keeps_its_own_column_on_every_period(tmp_path) -> None:
    rows = {"symbol": ["A", "A"], "period": ["2024", "2025"], "price_age_days": [3.0, 0.5]}
    publish_snapshot(pd.DataFrame(rows), tmp_path)
    for asked in (None, ["price_age_days"]):
        periods = Runtime(data_dir=tmp_path).company("A", asked)["periods"]
        assert [p["price_age_days"] for p in periods] == [0.5, 3.0]
