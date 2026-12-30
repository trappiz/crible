"""The shared runtime: readers (CLI screen / API) touch ONLY published Parquet
(snapshot + universe) — never the ingest-owned DuckDB file (ADR-0003, single
writer per layer). One implementation of screening for CLI, API and UI.
"""

from __future__ import annotations

import json
import threading
import time
import weakref
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd

from crible import config
from crible.compute.snapshot import SNAPSHOT_NAME
from crible.dataset import is_light, light_marker
from crible.dsl.compiler import field_kind
from crible.dsl.parser import DslError
from crible import derived, store
from crible.store import field_types_from_relation, screen_with_total


class SnapshotMissingError(RuntimeError):
    """No snapshot has been computed yet — run `crible ingest` then `crible compute`."""


def latest_select(relation: str) -> str:
    """One row per symbol, its latest period — the ONE definition of what a
    screen runs on: here for the CLI and the API, at export time for the
    hosted site (site_export)."""
    return f"""
    SELECT * EXCLUDE (_rn) FROM (
        SELECT s.*, row_number() OVER (PARTITION BY s.symbol ORDER BY s.period DESC) AS _rn
        FROM {relation} s
    ) WHERE _rn = 1
"""


IDENTITY = ("symbol", "name", "country", "sector")
# a company read over its periods, when nobody named the fields
COMPANY_FIELDS = (
    "reporting_currency",
    "revenue",
    "net_income",
    "free_cash_flow",
    "gross_margin",
    "net_profit_margin",
    "return_on_equity",
    "roic",
    "debt_to_equity_ratio",
    "piotroski_f",
    "altman_z",
    "market_cap",
    "price_to_earnings_ratio",
)
DEFAULT_FIELDS = ("composite_rank", "piotroski_f", "altman_z", "beneish_m", "return_on_equity")

# The latest-period table is materialised ONCE per published snapshot (keyed
# on its path + mtime + size) instead of re-running the row_number() window
# over the whole parquet on every request — twice (rows + count) before.
_BASE = "main.snapshot_base"
_LATEST_SQL = f"CREATE TABLE {_BASE} AS {latest_select('read_parquet(?)')}"
_latest_lock = threading.Lock()
_latest_cache: dict[str, _Latest] = {}


class _Latest:
    """The latest rows of one snapshot, and the fields derived from them. Those
    change with the day and the census: each version is a small table and a view
    in a schema of its own, so that the base table is neither rebuilt nor copied,
    and a request that has begun keeps the version it began with."""

    def __init__(self, snapshot: Path, stamp: tuple) -> None:
        self.stamp = stamp
        self.con = duckdb.connect()
        self.con.execute(_LATEST_SQL, [snapshot.as_posix()])
        self.derived_stamp: tuple | None = None
        self.versions = 0
        self.schema = ""
        self.types: dict[str, str] = {}
        self.readers: dict[str, weakref.WeakSet] = {}  # schema → the cursors on it

    def refresh(self, data_dir: Path) -> None:
        stamp = derived.stamp(data_dir)
        if stamp == self.derived_stamp:
            return
        self.versions += 1
        schema = f"derived_{self.versions}"
        derived.attach(self.con, _BASE, schema, data_dir)
        self.types = field_types_from_relation(self.con, f"{schema}.snapshot_latest")
        self.schema, self.derived_stamp = schema, stamp
        for old in [name for name, cursors in self.readers.items() if not cursors]:
            self.con.execute(f"DROP SCHEMA {old} CASCADE")
            del self.readers[old]
        self.readers[schema] = weakref.WeakSet()

    def cursor(self) -> duckdb.DuckDBPyConnection:
        cursor = self.con.cursor()
        cursor.execute(f"SET schema = '{self.schema}'")
        self.readers[self.schema].add(cursor)
        return cursor


def _latest(snapshot: Path) -> tuple[duckdb.DuckDBPyConnection, dict[str, str]]:
    """(a cursor on the materialised snapshot_latest, field → kind)."""
    try:
        stat = snapshot.stat()
    except FileNotFoundError:
        raise SnapshotMissingError(
            "no snapshot yet — run `crible bootstrap --light` for the published one (about 170 MB),"
            " or `crible ingest` then `crible compute` for your own"
        ) from None
    key, stamp = str(snapshot.resolve()), (stat.st_mtime_ns, stat.st_size)
    with _latest_lock:
        cached = _latest_cache.get(key)
        if cached is None or cached.stamp != stamp:
            # the previous connection is left to the GC: a request may still
            # hold a cursor on it
            cached = _latest_cache[key] = _Latest(snapshot, stamp)
        cached.refresh(snapshot.parent.parent)
        return cached.cursor(), cached.types


@dataclass
class Runtime:
    data_dir: Path

    @classmethod
    def from_env(cls) -> "Runtime":
        return cls(data_dir=config.data_dir())

    # ------------------------------------------------------------- plumbing

    def snapshot_path(self) -> Path:
        return self.data_dir / "snapshot" / SNAPSHOT_NAME

    def universe_path(self) -> Path:
        return self.data_dir / "universe.parquet"

    # -------------------------------------------------------------- surface

    def screen(
        self,
        query: str,
        *,
        sort: str | None = None,
        limit: int = 100,
        offset: int = 0,
        main_only: bool = False,
        columns: list[str] | None = None,
    ) -> tuple[pd.DataFrame, int]:
        """``main_only``: one row per company, its main listing. ``columns``:
        those only, instead of all 308."""
        con, types = _latest(self.snapshot_path())
        try:
            return screen_with_total(
                con,
                query,
                whitelist=set(types),
                sort=sort,
                limit=limit,
                offset=offset,
                types=types,
                main_only=main_only,
                columns=columns,
            )
        finally:
            con.close()

    def shown_columns(
        self, query: str = "", sort: str | None = None, more: Iterable[str] | None = None
    ) -> list[str]:
        """What to show when nobody said: who the company is, the fields the
        screen is about (a few well-known scores when it names none) and the
        date of the price."""
        con, types = _latest(self.snapshot_path())
        con.close()
        about = [f for f in store.named_fields(query, sort) if f in types]
        about += more or ()
        about = about if set(about) - set(IDENTITY) else DEFAULT_FIELDS
        wanted = [*IDENTITY, *(f for f in about if f != "price_asof"), "price_asof"]
        return [c for c in dict.fromkeys(wanted) if c in types]

    def stats(
        self, fields: list[str], *, query: str = "", symbol: str | None = None, main_only: bool = False
    ) -> dict | None:
        """Distribution of numeric fields over a peer group — the DSL `query`,
        else `symbol`'s region×sector (the percentile ranks' rule), else the
        universe — plus the symbol's value and percentile. None when the
        symbol is not in the snapshot."""
        from crible.compute.ranks import MIN_PEERS

        con, types = _latest(self.snapshot_path())
        try:
            return store.stats(
                con,
                fields,
                query=query,
                symbol=symbol,
                whitelist=set(types),
                types=types,
                min_peers=MIN_PEERS,
                main_only=main_only,
            )
        finally:
            con.close()

    def fields(self) -> list[dict]:
        """Snapshot columns with coarse types — the query builder's field list.

        Always derived from the live schema (DESCRIBE), never a hand-kept
        list, so the builder can only offer fields the DSL whitelist accepts.
        Empty (never an error) while no snapshot exists.
        """
        try:
            con, _ = _latest(self.snapshot_path())
        except SnapshotMissingError:
            return []
        try:
            described = con.execute("DESCRIBE snapshot_latest").fetchall()
        finally:
            con.close()
        return [
            {
                "name": name,
                "type": kind if (kind := field_kind(col_type)) in ("string", "boolean") else "number",
            }
            for name, col_type, *_ in described
        ]

    def _read(self, sql: str, params: list | None = None) -> pd.DataFrame:
        """Read the snapshot file itself, as ``snap``: a screen needs the latest
        row of every listing in memory, one company does not."""
        con = duckdb.connect()
        try:
            return con.execute(
                f"WITH snap AS (SELECT * FROM read_parquet(?)) {sql}",
                [self.snapshot_path().as_posix(), *(params or [])],
            ).fetchdf()
        finally:
            con.close()

    def _stored(self) -> list[str]:
        """The snapshot's own columns, without the derived ones."""
        return list(self._read("SELECT * FROM snap LIMIT 0").columns)

    def main_figures(self) -> list[str]:
        """What to show of a company when nobody named the fields."""
        if not self.snapshot_path().exists():
            return []
        stored = self._stored()
        return [c for c in COMPANY_FIELDS if c in stored]

    def latest(self, symbol: str, fields: Iterable[str]) -> dict:
        """Those of ``fields``, columns of the snapshot, the latest period of a
        symbol has a value for."""
        stored = self._stored()
        columns = store.projection([f for f in fields if f in stored], set(stored))
        rows = self._read(
            f"SELECT {columns} FROM snap WHERE symbol = ? ORDER BY period DESC LIMIT 1", [symbol]
        )
        return {k: v for k, v in rows.iloc[0].items() if not pd.isna(v)} if len(rows) else {}

    def _periods(self, symbol: str, fields: list[str] | None) -> list[dict]:
        """The periods of a symbol, newest first, with every field or those asked
        for (refused when there is no such field) and who the company is."""
        stored = self._stored()
        columns, asked = "*", fields or []
        if fields is not None:
            needed = [*asked, *IDENTITY, "region", *derived.INPUTS]
            columns = store.projection([c for c in needed if c in stored], set(stored))
        history = self._read(f"SELECT {columns} FROM snap WHERE symbol = ? ORDER BY period DESC", [symbol])
        periods = json.loads(history.to_json(orient="records"))
        if fields is None or not set(asked) <= set(stored):
            # what they say is of the day, not of a period: the latest row has them
            more = derived.derive(history.head(1), self.data_dir)
            more = more[["symbol", *(c for c in more.columns if c not in stored)]]
            store.projection(asked, {*stored, *more.columns})
            if periods:
                periods[0] |= json.loads(more.to_json(orient="records"))[0]
        return periods

    def company(self, symbol: str, fields: list[str] | None = None) -> dict | None:
        """Profile (universe) + full period history (snapshot) for one symbol,
        with every field or those asked for."""
        asked = None if fields is None else list(dict.fromkeys(["symbol", "period", *fields]))
        periods = self._periods(symbol, asked) if self.snapshot_path().exists() else []
        profile: dict | None = None
        if self.universe_path().exists():
            con = duckdb.connect()
            try:
                rows = con.execute(
                    "SELECT * FROM read_parquet(?) WHERE symbol = ?",
                    [self.universe_path().as_posix(), symbol],
                ).fetchdf()
            finally:
                con.close()
            if len(rows):
                profile = rows.iloc[0].to_dict()
        if profile is None and periods:
            profile = {k: periods[0].get(k) for k in ("symbol", "name", "country", "region", "sector")}
        if profile is None:
            return None
        if asked is not None:
            periods = [{k: row.get(k) for k in asked} for row in periods]
        clean_profile = {k: (None if pd.isna(v) else v) for k, v in profile.items()}
        return {"profile": clean_profile, "periods": periods}

    def prices(self, symbol: str) -> list[dict]:
        """Published daily bars for one symbol, oldest first — [] when the
        symbol has no series (the drawer chart hides; never an error)."""
        from crible.price_series import load_symbol_series

        series = load_symbol_series(self.data_dir, symbol)
        if series.empty:
            return []
        series = series.assign(date=series["date"].dt.strftime("%Y-%m-%d"))
        return json.loads(series.drop(columns=["symbol"]).to_json(orient="records"))

    def search(self, q: str, limit: int = 20) -> list[dict]:
        """Symbol/name substring search over the universe — the way a 161k-row
        universe stays browsable before (and beyond) crawl coverage."""
        needle = q.strip()
        if not needle or not self.universe_path().exists():
            return []
        # the needle is a literal substring: LIKE's own % and _ are escaped
        pattern = "%" + needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        path = self.universe_path().as_posix()
        con = duckdb.connect()
        try:

            def columns(parquet: str) -> set[str]:
                described = con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [parquet])
                return {r[0] for r in described.fetchall()}

            # a company can have twenty listings: the symbol typed in full, then
            # the main listing of the largest, comes before the alphabet. The
            # snapshot says which one is the main; primary_listing, one per
            # ISIN, can be a line over the counter (EADSF before AIR.PA). A
            # dataset older than these columns does without
            ranking, mains = "", []
            snapshot = self.snapshot_path()
            if snapshot.exists() and "main_listing" in columns(snapshot.as_posix()):
                ranking = "symbol IN (SELECT symbol FROM read_parquet(?) WHERE main_listing) DESC, "
                mains = [snapshot.as_posix()]
            known = columns(path)
            if "primary_listing" in known:
                ranking += "coalesce(primary_listing, FALSE) DESC, "
            if "cap_rank_global" in known:
                ranking += "cap_rank_global NULLS LAST, "
            rows = con.execute(
                "SELECT symbol, name, country, sector FROM read_parquet(?)"
                " WHERE symbol ILIKE ? ESCAPE '\\' OR name ILIKE ? ESCAPE '\\'"
                f" ORDER BY upper(symbol) = upper(?) DESC, {ranking}symbol LIMIT ?",
                [path, pattern, pattern, needle, *mains, limit],
            ).fetchall()
        finally:
            con.close()
        return [{"symbol": s, "name": n, "country": c, "sector": sec} for s, n, c, sec in rows]

    def _snapshot_facts(self) -> dict:
        """How many listings can be screened, and how old their prices are."""
        path = self.snapshot_path().as_posix()
        con = duckdb.connect()
        try:
            columns = {r[0] for r in con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [path]).fetchall()}
            asof = "max(price_asof)" if "price_asof" in columns else "NULL"
            symbols, newest = con.execute(
                f"SELECT count(DISTINCT symbol), {asof} FROM read_parquet(?)", [path]
            ).fetchone()
        finally:
            con.close()
        return {"snapshot_symbols": symbols, "price_asof": None if newest is None else str(newest)[:10]}

    def status(self) -> dict:
        out: dict = {"data_dir": str(self.data_dir)}
        if self.universe_path().exists():
            con = duckdb.connect()
            try:
                path = self.universe_path().as_posix()
                out["universe"] = con.execute("SELECT count(*) FROM read_parquet(?)", [path]).fetchone()[0]
                out["by_region"] = dict(
                    con.execute(
                        "SELECT region, count(*) FROM read_parquet(?) GROUP BY region", [path]
                    ).fetchall()
                )
            finally:
                con.close()
        heartbeat = self.data_dir / "status.json"
        if heartbeat.exists():
            try:
                out["ingest"] = json.loads(heartbeat.read_text())
            except json.JSONDecodeError:
                out["ingest"] = {"error": "unreadable heartbeat"}
        out["snapshot"] = self.snapshot_path().exists()
        if out["snapshot"]:
            out.update(self._snapshot_facts())
        if is_light(self.data_dir):
            out["dataset"] = "light"
            out["published_at"] = light_marker(self.data_dir).get("published_at")
        out["generated_at"] = time.time()
        return out


__all__ = ["Runtime", "SnapshotMissingError", "DslError"]
