"""Insider trades and short positions of Swedish companies, from the public
registers of Finansinspektionen. Keyless, Sweden only, off until it is asked
for (``crible fetch-fi``), and to be fetched again on a schedule.

What is kept is one row per ISIN with three totals and the day of the fetch. The
names of the people who traded are in the register; they are counted and never
written.
"""

from __future__ import annotations

import csv
import html
import io
import logging
import os
import re
import time
from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

log = logging.getLogger("crible.fi")

INSIDER_URL = "https://marknadssok.fi.se/Publiceringsklient/sv-SE/Search/Search"
SHORTS_URL = "https://www.fi.se/sv/vara-register/fis-marknadsregister/blankning/register/"
WINDOW_DAYS = 90
# totals fetched longer ago than this are not those of the last 90 days any more
MAX_AGE_DAYS = 7
# an export stops at this many rows, the oldest left out, and does not say so
EXPORT_CAP = 1000
PAUSE_S = 1.0
ATTEMPTS = 3
FI_COLUMNS = ("insider_net_eur_90d", "insider_buyers_90d", "short_interest")
# not one of the stores a bootstrap replaces: it stays when the dataset changes
REGISTER_FILE = "registers/finansinspektionen.parquet"
_SIGN = {"Förvärv": 1, "Avyttring": -1}


class RegisterError(RuntimeError):
    pass


def register_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / REGISTER_FILE


def load_register(data_dir: Path | str, today: date | None = None) -> pd.DataFrame:
    """The table of the last fetch, empty when there is none or it is too old."""
    columns = ["isin", *FI_COLUMNS, "fetched"]
    try:
        table = pd.read_parquet(register_path(data_dir), columns=columns)
    except (OSError, ValueError):
        return pd.DataFrame(columns=columns)
    oldest = (today or date.today()) - timedelta(days=MAX_AGE_DAYS)
    return table[table["fetched"] >= oldest.isoformat()]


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


def parse_shorts(page: str) -> dict[str, tuple[str, float]]:
    """LEI → the issuer's name and the sum of the net short positions above
    0.1% of the capital, as a fraction of it."""
    out = {}
    for row in re.findall(r"<tr.*?</tr>", page, re.S):
        cells = [
            html.unescape(re.sub(r"<[^>]+>", " ", c)).strip()
            for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        ]
        if len(cells) == 4 and re.fullmatch(r"[A-Z0-9]{20}", cells[1]):
            percent = _number(cells[3])
            if percent == percent:
                out[cells[1]] = (cells[0], percent / 100)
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


def _known_leis(data_dir: Path | str) -> dict[str, str]:
    """Swedish ISIN → LEI, from the GLEIF file when this machine has it. The
    insider register only knows the ISINs in its notifications: without this, a
    company that is sold short and has none is left out."""
    from crible.providers.gleif import load_mapping

    mapping, _, outage = load_mapping(data_dir, frozenset({"SE"}))
    if outage:
        log.warning("register: %s", outage)
    return mapping or {}


def _issuer_name(name: str | None) -> str:
    """A name to compare: Aktiebolaget Volvo (publ) and Volvo AB are the same."""
    from crible.ingest.enrich.backfill import normalize_company_name

    words = normalize_company_name(re.sub(r"\bpubl\b|\.", "", name or "", flags=re.I)).split()
    return " ".join(w for w in words if w not in ("AB", "AKTIEBOLAG", "AKTIEBOLAGET"))


def _issuers(
    filed: list[tuple[str, str, str]], shorts: dict[str, tuple[str, float]], known: dict[str, str]
) -> tuple[dict[str, tuple], Callable[[str, str], tuple]]:
    """The issuer of each ISIN, and that of a (LEI, name) pair, from the (ISIN,
    LEI, name) of the notifications. Some are filed under the LEI of another
    company, so a LEI counts alone only when GLEIF gives it for the ISIN.
    Otherwise the name has to agree too, with that of the short register or with
    that of the company's other shares."""
    pairs = Counter((lei, name) for _, lei, name in filed if lei and name)
    sure = {(lei, _issuer_name(name)) for lei, (name, _) in shorts.items()}
    sure |= {(lei, name) for isin, lei, name in filed if lei and known.get(isin) == lei}

    def issuer(lei: str, name: str) -> tuple:
        return (lei,) if (lei, name) in sure else (lei, name)

    names: dict[str, Counter] = {}
    leis: dict[str, set[str]] = {}
    for isin, lei, name in filed:
        if isin and isin not in known:
            names.setdefault(isin, Counter())[name] += 1
            leis.setdefault(isin, set()).add(lei)
    out: dict[str, tuple] = {isin: (lei,) for isin, lei in known.items()}
    for isin, found in names.items():
        (name, most), *others = found.most_common(2)
        candidates = [(lei, name) for lei in leis[isin] if (lei, name) in pairs]
        if not candidates or (others and others[0][1] == most):
            out[isin] = ("isin", isin)  # nothing to tell whose it is: its trades are its own
            continue
        only = next(iter(leis[isin])) if len(leis[isin]) == 1 else ""
        first = name.split(" ")[0]
        if first and any((only, n) in sure and n.split(" ")[0] == first for n in found):
            out[isin] = (only,)  # one LEI all along and much the same name: a former one
            continue
        out[isin] = issuer(*max(candidates, key=lambda pair: (pair in sure, pairs[pair], pair)))
    return out, issuer


def summarise(
    rows: list[dict],
    shorts: dict[str, tuple[str, float]],
    rates: dict[str, float],
    known: dict[str, str] | None = None,
) -> pd.DataFrame:
    """One row per ISIN, its trades and those of its issuer's other shares.
    Shares bought and sold only: an allotment, a gift or a pledge says nothing of
    what an insider thinks of the price, nor does a trade at no price. A
    notification that was revised or withdrawn is left out, and so is a share
    programme."""
    rates = {"EUR": 1.0, **rates}
    rows = [r for r in rows if r.get("Status") == "Aktuell" and r.get("Instrumenttyp") == "Aktie"]
    filed = [
        ((r.get("ISIN") or "").strip(), (r.get("LEI-kod") or "").strip(), _issuer_name(r.get("Emittent")))
        for r in rows
    ]
    issuers, issuer = _issuers(filed, shorts, known or {})
    net: dict[tuple, float] = {}
    buyers: dict[tuple, set[str]] = {}
    for row, (isin, lei, name) in zip(rows, filed, strict=True):
        sign = _SIGN.get(row.get("Karaktär") or "")
        if (
            sign is None
            or row.get("Volymsenhet") != "Antal"
            or row.get("Är kopplad till aktieprogram") == "Ja"
        ):
            continue
        rate = rates.get(row.get("Valuta") or "")
        value = _number(row.get("Volym")) * _number(row.get("Pris"))
        if not rate or not value > 0:
            continue
        whose = issuers[isin] if isin else issuer(lei, name)
        net[whose] = net.get(whose, 0.0) + sign * value / rate
        if sign > 0:
            buyers.setdefault(whose, set()).add(row.get("Person i ledande ställning") or "")
    table = []
    for isin, whose in sorted(issuers.items()):
        short = shorts.get(whose[0]) if len(whose) == 1 else None
        if whose in net or short:
            table.append(
                {
                    "isin": isin,
                    # rounded: purchases and sales that cancel out make 0, not 1e-11
                    "insider_net_eur_90d": round(net[whose], 2) + 0.0 if whose in net else None,
                    "insider_buyers_90d": float(len(buyers.get(whose, ()))) if whose in net else None,
                    "short_interest": short[1] if short else None,
                }
            )
    return pd.DataFrame(table, columns=["isin", *FI_COLUMNS]).astype(dict.fromkeys(FI_COLUMNS, float))


def fetch_register(
    data_dir: Path | str,
    http=None,
    today: date | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> pd.DataFrame:
    """Fetch both registers and put the totals in place. Whatever fails, the
    previous file stays: half a window would read as insiders who stopped."""
    from crible.universe_caps import _load_or_fetch_rates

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
        rates = _load_or_fetch_rates(data_dir)
        if "SEK" not in rates:
            raise RegisterError("no exchange rate for the krona")
        rows: list[dict] = []
        start = today - timedelta(days=WINDOW_DAYS - 1)
        while start <= today:
            end = min(start + timedelta(days=6), today)
            rows += fetch_insider(http, start, end, sleep)
            start = end + timedelta(days=1)
        page = _get(http, SHORTS_URL, sleep)
        table = summarise(rows, parse_shorts(page.text), rates, _known_leis(data_dir))
    except RegisterError:
        raise
    except Exception as exc:  # noqa: BLE001 — network and format failures surface as one error
        raise RegisterError(f"the registers could not be read — {exc}") from exc
    finally:
        if owned:
            http.close()
    if table.empty:
        raise RegisterError("nothing in the registers could be matched to an ISIN")
    table["fetched"] = today.isoformat()
    target = register_path(data_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    table.to_parquet(temporary, index=False)
    os.replace(temporary, target)
    return table
