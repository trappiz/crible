"""Fields worked out when the snapshot is read, not when it is computed.

A self-hosted instance often runs on the published dataset, which another
machine computed: a column added to the compute would not be in it. These come
from what any dataset holds (the date of the price, the cap census) and from
registers this machine fetched, and are joined to the latest row of a listing.
A snapshot that has a column of the same name keeps its own.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from crible.finansinspektionen import FI_COLUMNS, load_register, register_path
from crible.signal import CHECKED, MIN_CHECKS, SIGNAL_INPUTS, invest_signal

DERIVED_FIELDS = ("price_age_days", "avg_turnover_eur", "invest_signal", *FI_COLUMNS)
_INPUTS = ("symbol", "isin", "company_group", "price_asof", *SIGNAL_INPUTS)


def stamp(data_dir: Path | str) -> tuple:
    """What these fields depend on besides the snapshot: a table built
    yesterday, or before the last fetch, is out of date."""
    parts: list = [date.today().isoformat()]
    for file in (register_path(data_dir), Path(data_dir) / "caps" / "tradingview.parquet"):
        try:
            stat = file.stat()
            parts.append((stat.st_mtime_ns, stat.st_size))
        except OSError:
            parts.append(None)
    return tuple(parts)


def _by_isin(rows: pd.DataFrame, values: pd.Series) -> pd.Series:
    """The registers are by ISIN: a company's other listings and share classes
    have the figures of the one that is in there."""
    found = rows["isin"].map(values)
    if "company_group" in rows:
        found = found.fillna(found.groupby(rows["company_group"]).transform("first"))
    return found.astype(float)


def derive(rows: pd.DataFrame, data_dir: Path | str, today: date | None = None) -> pd.DataFrame:
    """symbol + those of DERIVED_FIELDS this dataset has the source of, for the
    latest rows (one per symbol). A field that nothing can fill is left out: a
    filter on it is refused, not silently empty."""
    from crible.compute.listings import turnover

    out = pd.DataFrame({"symbol": rows["symbol"]})
    if "price_asof" in rows:
        age = pd.Timestamp(today or date.today()) - pd.to_datetime(rows["price_asof"], errors="coerce")
        out["price_age_days"] = age.dt.days.clip(lower=0).astype(float)
    traded = turnover(data_dir)
    if not traded.empty:
        out["avg_turnover_eur"] = rows["symbol"].map(traded).astype(float)
    if len(rows.columns.intersection(CHECKED)) >= MIN_CHECKS:
        out["invest_signal"] = invest_signal(rows)
    register = load_register(data_dir)
    if not register.empty and "isin" in rows:
        register = register.set_index("isin")
        for column in FI_COLUMNS:
            out[column] = _by_isin(rows, register[column])
    return out


def attach(con, data_dir: Path | str) -> None:
    """Add the derived fields to the ``snapshot_latest`` table of ``con``."""
    present = {name for name, *_ in con.execute("DESCRIBE snapshot_latest").fetchall()}
    inputs = ", ".join(f'"{c}"' for c in _INPUTS if c in present)
    derived = derive(con.execute(f"SELECT {inputs} FROM snapshot_latest").fetchdf(), data_dir)
    added = [c for c in derived.columns if c not in present]
    if not added:
        return
    con.register("_derived", derived)
    try:
        con.execute(
            "CREATE OR REPLACE TABLE snapshot_latest AS SELECT s.*, "
            + ", ".join(f'd."{c}"' for c in added)
            + " FROM snapshot_latest s LEFT JOIN _derived d USING (symbol)"
        )
    finally:
        con.unregister("_derived")
