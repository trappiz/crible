"""Insider trades and short positions of Swedish companies, from the public
registers of Finansinspektionen. Keyless, Sweden only, off until it is asked
for (``crible fetch-fi``).

What is kept is one row per ISIN with three totals. The names of the people who
traded are in the register; they are counted and never written.
"""

from __future__ import annotations

import csv
import html
import io
import logging
import os
import re
import time
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

log = logging.getLogger("crible.fi")

INSIDER_URL = "https://marknadssok.fi.se/Publiceringsklient/sv-SE/Search/Search"
SHORTS_URL = "https://www.fi.se/sv/vara-register/fis-marknadsregister/blankning/register/"
WINDOW_DAYS = 90
# an export stops at this many rows, the oldest left out, and does not say so
EXPORT_CAP = 1000
PAUSE_S = 1.0
ATTEMPTS = 3
FI_COLUMNS = ("insider_net_eur_90d", "insider_buyers_90d", "short_interest")
_SIGN = {"Förvärv": 1, "Avyttring": -1}


class RegisterError(RuntimeError):
    pass


def register_path(data_dir: Path | str) -> Path:
    # not one of the stores a bootstrap replaces: it stays when the dataset changes
    return Path(data_dir) / "registers" / "finansinspektionen.parquet"


def load_register(data_dir: Path | str) -> pd.DataFrame:
    try:
        table = pd.read_parquet(register_path(data_dir))
    except (OSError, ValueError):
        return pd.DataFrame(columns=["isin", *FI_COLUMNS])
    return table if {"isin", *FI_COLUMNS} <= set(table.columns) else table.iloc[0:0]


def _number(text: str | None) -> float:
    try:
        return float((text or "").replace("\xa0", "").replace(" ", "").replace(",", "."))
    except ValueError:
        return float("nan")


def parse_insider(body: bytes) -> list[dict]:
    text = body.decode("utf-16-le", errors="strict").lstrip("\ufeff")
    rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
    if not text.startswith("Publiceringsdatum;") or (rows and "Karaktär" not in rows[0]):
        raise RegisterError("the insider register answered something else than its export")
    return rows


def parse_shorts(page: str) -> dict[str, float]:
    """LEI → the sum of the short positions, as a fraction of the shares."""
    out = {}
    for row in re.findall(r"<tr.*?</tr>", page, re.S):
        cells = [
            html.unescape(re.sub(r"<[^>]+>", " ", c)).strip()
            for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        ]
        if len(cells) == 4 and re.fullmatch(r"[A-Z0-9]{20}", cells[1]):
            percent = _number(cells[3])
            if percent == percent:
                out[cells[1]] = percent / 100
    if not out:
        raise RegisterError("no short position found on the register's page: it may have changed")
    return out


def _get(http, url: str, sleep: Callable[[float], None], **request):
    for attempt in range(ATTEMPTS):
        try:
            response = http.get(url, **request)
            response.raise_for_status()
            return response
        except Exception as exc:  # noqa: BLE001 — whatever the client raises
            if attempt == ATTEMPTS - 1:
                raise
            log.info("register: %s, asked again", type(exc).__name__)
            sleep(5.0 * (attempt + 1))


def fetch_insider(http, start: date, end: date, sleep: Callable[[float], None] = time.sleep) -> list[dict]:
    """Every notification published from ``start`` to ``end``, both included.
    A window that comes back full is asked again in halves."""
    response = _get(
        http,
        INSIDER_URL,
        sleep,
        params={
            "SearchFunctionType": "Insyn",
            "button": "export",
            "Page": "1",
            "Publiceringsdatum.From": start.isoformat(),
            "Publiceringsdatum.To": end.isoformat(),
        },
    )
    rows = parse_insider(response.content)
    sleep(PAUSE_S)
    if len(rows) < EXPORT_CAP:
        return rows
    if start == end:
        log.warning("insider register: more than %d notifications on %s, some are missing", EXPORT_CAP, start)
        return rows
    middle = start + (end - start) // 2
    return fetch_insider(http, start, middle, sleep) + fetch_insider(
        http, middle + timedelta(days=1), end, sleep
    )


def _known_isins(data_dir: Path | str) -> dict[str, set[str]]:
    """LEI → Swedish ISINs, from the GLEIF file when this machine has it. The
    insider register only knows the ISINs of those who traded: without this, a
    company that is sold short and has no insider trade is left out."""
    from crible.providers.gleif import load_isin_lei_map

    path = Path(data_dir) / "mirror" / "gleif" / "isin-lei.zip"
    out: dict[str, set[str]] = {}
    if path.exists():
        for isin, lei in load_isin_lei_map(path, frozenset({"SE"})).items():
            out.setdefault(lei, set()).add(isin)
    return out


def summarise(
    rows: list[dict],
    shorts: dict[str, float],
    rates: dict[str, float],
    known: dict[str, set[str]] | None = None,
) -> pd.DataFrame:
    """One row per ISIN. Shares bought and sold only: an allotment, a gift or a
    pledge says nothing of what an insider thinks of the price. A notification
    that was revised or withdrawn is left out, and so is a share programme."""
    rates = {"EUR": 1.0, **rates}
    isins = {lei: set(found) for lei, found in (known or {}).items() if lei in shorts}
    net: dict[str, float] = {}
    buyers: dict[str, set[str]] = {}
    for row in rows:
        lei, isin = (row.get("LEI-kod") or "").strip(), (row.get("ISIN") or "").strip()
        if not lei:
            continue
        if isin and row.get("Instrumenttyp") == "Aktie":
            isins.setdefault(lei, set()).add(isin)
        sign = _SIGN.get(row.get("Karaktär") or "")
        if (
            sign is None
            or row.get("Status") != "Aktuell"
            or row.get("Instrumenttyp") != "Aktie"
            or row.get("Volymsenhet") != "Antal"
            or row.get("Är kopplad till aktieprogram") == "Ja"
        ):
            continue
        rate = rates.get(row.get("Valuta") or "")
        value = _number(row.get("Volym")) * _number(row.get("Pris"))
        if not rate or value != value:
            continue
        net[lei] = net.get(lei, 0.0) + sign * value / rate
        if sign > 0:
            buyers.setdefault(lei, set()).add(row.get("Person i ledande ställning") or "")
    table = [
        {
            "isin": isin,
            "insider_net_eur_90d": net.get(lei),
            "insider_buyers_90d": float(len(buyers.get(lei, ()))) if lei in net else None,
            "short_interest": shorts.get(lei),
        }
        for lei, found in isins.items()
        for isin in found
    ]
    return pd.DataFrame(table, columns=["isin", *FI_COLUMNS]).drop_duplicates("isin")


def fetch_register(
    data_dir: Path | str,
    http=None,
    today: date | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> pd.DataFrame:
    """Fetch both registers and put the totals in place. Whatever fails, the
    previous file stays: half a window would read as insiders who stopped."""
    from crible.providers.fx import fetch_rates, load_rates

    owned = http is None
    if owned:
        import httpx

        # the server closes a connection it has kept for a while without saying so
        http = httpx.Client(
            timeout=60,
            follow_redirects=True,
            headers={"User-Agent": "crible-screener"},
            limits=httpx.Limits(max_keepalive_connections=0),
        )
    today = today or date.today()
    try:
        rates = load_rates(data_dir) or fetch_rates(data_dir)
        if "SEK" not in rates:
            raise RegisterError("no exchange rate for the krona")
        rows: list[dict] = []
        start = today - timedelta(days=WINDOW_DAYS - 1)
        while start <= today:
            end = min(start + timedelta(days=6), today)
            rows += fetch_insider(http, start, end, sleep)
            start = end + timedelta(days=1)
        page = _get(http, SHORTS_URL, sleep)
        table = summarise(rows, parse_shorts(page.text), rates, _known_isins(data_dir))
    except RegisterError:
        raise
    except Exception as exc:  # noqa: BLE001 — network and format failures surface as one error
        raise RegisterError(f"the registers could not be read — {exc}") from exc
    finally:
        if owned:
            http.close()
    if table.empty:
        raise RegisterError("the insider register came back empty")
    target = register_path(data_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    table.to_parquet(temporary, index=False)
    os.replace(temporary, target)
    return table
