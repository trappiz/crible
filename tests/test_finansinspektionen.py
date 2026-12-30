"""The Swedish registers, from bodies in the shape they are served in."""

from __future__ import annotations

import zipfile
from datetime import date

import pandas as pd
import pytest

from crible import finansinspektionen as fi

HEAD = (
    "Publiceringsdatum;Emittent;LEI-kod;Anmälningsskyldig;Person i ledande ställning;Befattning;Närstående;"
    "Korrigering;Beskrivning av korrigering;Är förstagångsrapportering;Är kopplad till aktieprogram;Karaktär;"
    "Instrumenttyp;Instrumentnamn;ISIN;Transaktionsdatum;Volym;Volymsenhet;Pris;Valuta;Handelsplats;Status;"
)
LEI = "5493003S6Z6VI7WYFQ06"


def line(who="Anna", kind="Förvärv", volume="1000,0", price="11,00", status="Aktuell", **more) -> str:
    return (
        f"2026-12-30 10:00:00;Volvo AB;{LEI};{who};{who};VD;;;;Ja;{more.get('programme', '')};{kind};"
        f"{more.get('instrument', 'Aktie')};Volvo;SE1;2026-12-29 00:00:00;{volume};Antal;{price};"
        f"{more.get('currency', 'SEK')};NASDAQ;{status};"
    )


def body(*lines: str) -> bytes:
    return ("\ufeff" + "\r\n".join([HEAD, *lines])).encode("utf-16-le")


PAGE = f"""<table><tr><th>Emittentens namn</th><th>LEI</th><th>Datum</th><th>Summa</th></tr>
<tr><td><a href="#">Volvo AB</a></td><td>{LEI}</td><td>2026-12-30</td><td>3,36</td></tr></table>"""


def test_the_totals_count_what_an_insider_chose_to_do() -> None:
    rows = fi.parse_insider(
        body(
            line(),
            line(who="Bo", volume="2000,0"),
            line(who="Bo", volume="500,0"),
            line(who="Cia", kind="Avyttring", volume="1000,0"),
            line(who="Dan", kind="Tilldelning"),
            line(who="Eva", status="Reviderad"),
            line(who="Fia", programme="Ja"),
            line(who="Gun", instrument="Köpoption"),
            line(who="Hal", currency="XXX"),
        )
    )
    table = fi.summarise(rows, fi.parse_shorts(PAGE), {"SEK": 11.0})
    assert table.to_dict("records") == [
        {"isin": "SE1", "insider_net_eur_90d": 2500.0, "insider_buyers_90d": 2.0, "short_interest": 0.0336}
    ]


def test_a_short_position_needs_no_insider_trade_with_the_gleif_file(tmp_path, rates) -> None:
    path = tmp_path / "mirror" / "gleif" / "isin-lei.zip"
    path.parent.mkdir(parents=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("x.csv", f"LEI,ISIN\n{LEI},SE9\n{LEI},US9\n{'B' * 20},SE8\n")
    table = fi.fetch_register(tmp_path, http=Http(), sleep=lambda _: None).set_index("isin")
    assert table.loc["SE9", "short_interest"] == 0.0336
    assert "US9" not in table.index and "SE8" not in table.index


def test_another_answer_is_not_read_as_no_trades() -> None:
    with pytest.raises(fi.RegisterError):
        fi.parse_insider("<html>maintenance".encode("utf-16-le"))
    with pytest.raises(fi.RegisterError):
        fi.parse_shorts("<html>moved</html>")
    assert fi.parse_insider(body()) == []


class Http:
    """One notification a day, and an export cut at the cap."""

    def __init__(self, fail_after: int | None = None, hiccup: bool = False):
        self.windows, self.fail_after, self.hiccup = [], fail_after, hiccup

    def get(self, url, params=None):
        if params is None:
            return self.answer(text=PAGE)
        if self.hiccup:
            self.hiccup = False
            raise OSError("disconnected")
        if self.fail_after is not None and len(self.windows) >= self.fail_after:
            raise OSError("down")
        start, end = (date.fromisoformat(params[f"Publiceringsdatum.{k}"]) for k in ("From", "To"))
        self.windows.append((start, end))
        days = (end - start).days + 1
        return self.answer(content=body(*[line(volume="1,0", price="11,00")] * min(days, fi.EXPORT_CAP)))

    @staticmethod
    def answer(content=b"", text=""):
        return type("R", (), {"content": content, "text": text, "raise_for_status": lambda self: None})()


@pytest.fixture()
def rates(monkeypatch):
    monkeypatch.setattr("crible.providers.fx.load_rates", lambda _: {"SEK": 11.0})


def test_a_full_export_is_asked_again_in_halves(tmp_path, monkeypatch, rates) -> None:
    monkeypatch.setattr(fi, "EXPORT_CAP", 4)
    table = fi.fetch_register(tmp_path, http=Http(), today=date(2026, 12, 30), sleep=lambda _: None)
    assert table["insider_net_eur_90d"].tolist() == [90.0]  # each of the 90 days once
    assert fi.load_register(tmp_path).equals(table)


def test_a_failure_keeps_the_previous_file(tmp_path, rates) -> None:
    fi.fetch_register(tmp_path, http=Http(), sleep=lambda _: None)
    before = fi.register_path(tmp_path).read_bytes()
    with pytest.raises(fi.RegisterError):
        fi.fetch_register(tmp_path, http=Http(fail_after=3), sleep=lambda _: None)
    assert fi.register_path(tmp_path).read_bytes() == before


def test_a_dropped_connection_is_asked_again(tmp_path, rates) -> None:
    table = fi.fetch_register(tmp_path, http=Http(hiccup=True), sleep=lambda _: None)
    assert table["insider_net_eur_90d"].tolist() == [90.0]


def test_no_name_is_written(tmp_path, rates) -> None:
    fi.fetch_register(tmp_path, http=Http(), sleep=lambda _: None)
    assert list(pd.read_parquet(fi.register_path(tmp_path)).columns) == ["isin", *fi.FI_COLUMNS]
    assert b"Anna" not in fi.register_path(tmp_path).read_bytes()


def test_a_bootstrap_does_not_take_the_register_away() -> None:
    from crible.dataset import _DATASET_FILE

    assert not _DATASET_FILE.fullmatch("registers/finansinspektionen.parquet")
