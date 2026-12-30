"""Fields worked out when the snapshot is read, not when it is computed.

A self-hosted instance often runs on the published dataset, which another
machine computed: a column added to the compute would not be in it. These are
joined to the latest row of a listing, for the API, the CLI and the MCP server.
The Swedish ones need a register this machine fetched (``crible fetch-fi``).
``price_age_days`` needs the snapshot alone. ``avg_turnover_eur`` needs the cap
census too, which the light dataset does not have. ``invest_signal`` needs the
score columns (``crible.signal``). The hosted site reads the parquet files in the
browser and has none of them. A snapshot that has a column of the same name keeps
its own.
census too, which the light dataset does not have. The hosted site reads the
parquet files in the browser and has none. A snapshot that has a column of
the same name keeps its own.

To add one: name it in DERIVED_FIELDS, the snapshot columns it reads in INPUTS,
the files in FILES, and fill it in ``derive``.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from crible.signal import CHECKED, MIN_CHECKS, SIGNAL_INPUTS, invest_signal

DERIVED_FIELDS = ("price_age_days", "avg_turnover_eur", "invest_signal")
INPUTS = ("symbol", "price_asof", *SIGNAL_INPUTS)
FILES = ("caps/tradingview.parquet", "mirror/fx/rates.json")
from crible.finansinspektionen import FI_COLUMNS, REGISTER_FILE, load_register

DERIVED_FIELDS = ("price_age_days", "avg_turnover_eur", *FI_COLUMNS)
INPUTS = ("symbol", "price_asof", "isin", "company_group")
FILES = ("caps/tradingview.parquet", "mirror/fx/rates.json", REGISTER_FILE)


def stamp(data_dir: Path | str) -> tuple:
    """What these fields depend on besides the snapshot: the day and FILES."""

    def version(path: Path) -> tuple[int, int] | None:
        try:
            stat = path.stat()
        except OSError:
            return None
        return stat.st_mtime_ns, stat.st_size

    return date.today().isoformat(), *(version(Path(data_dir) / name) for name in FILES)


def _isins(rows: pd.DataFrame) -> pd.Series:
    """The ISIN of each row. ``company_group`` is that of the cap census where
    the universe has none, or "sym:" + symbol, which no register has."""
    isins = pd.Series(None, index=rows.index, dtype=object)
    for column in ("isin", "company_group"):
        if column in rows:
            isins = isins.where(isins.notna(), rows[column])
    return isins


def derive(rows: pd.DataFrame, data_dir: Path | str, today: date | None = None) -> pd.DataFrame:
    """symbol + those of DERIVED_FIELDS this dataset has the source of, for the
    latest rows (one per symbol). A field that nothing can fill is left out: a
    filter on it is refused, not silently empty. Which ones are there depends on
    the dataset, never on the rows: a company, read alone, has those of a screen."""
    from crible.compute.listings import turnover

    out = pd.DataFrame({"symbol": rows["symbol"]})
    if "price_asof" in rows:
        age = pd.Timestamp(today or date.today()) - pd.to_datetime(rows["price_asof"], errors="coerce")
        out["price_age_days"] = age.dt.days.clip(lower=0).astype(float)
    traded = turnover(data_dir)
    if traded.notna().any():
        out["avg_turnover_eur"] = rows["symbol"].map(traded).astype(float)
    # with fewer of these columns no company could be rated
    if len(rows.columns.intersection(CHECKED)) >= MIN_CHECKS:
        out["invest_signal"] = invest_signal(rows)
    register = load_register(data_dir, today).set_index("isin")
    for column in FI_COLUMNS:
        if register[column].notna().any():
            out[column] = _isins(rows).map(register[column]).astype(float)
    return out


def attach(con, base: str, schema: str, data_dir: Path | str) -> None:
    """Create ``schema`` with the ``snapshot_latest`` a screen reads: a view of
    the ``base`` table and, next to it, the fields it does not have."""
    present = {name for name, *_ in con.execute(f"DESCRIBE {base}").fetchall()}
    inputs = ", ".join(f'"{c}"' for c in INPUTS if c in present)
    derived = derive(con.execute(f"SELECT {inputs} FROM {base}").fetchdf(), data_dir)
    added = [c for c in derived.columns if c not in present]
    con.execute(f"CREATE SCHEMA {schema}")
    if not added:
        con.execute(f"CREATE VIEW {schema}.snapshot_latest AS SELECT * FROM {base}")
        return
    con.register("_derived", derived[["symbol", *added]])
    try:
        con.execute(f"CREATE TABLE {schema}.derived AS SELECT * FROM _derived")
    finally:
        con.unregister("_derived")
    con.execute(
        f"CREATE VIEW {schema}.snapshot_latest AS SELECT s.*, "
        + ", ".join(f'd."{c}"' for c in added)
        + f" FROM {base} s LEFT JOIN {schema}.derived d USING (symbol)"
    )
