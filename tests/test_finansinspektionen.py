"""The Swedish registers, from bodies in the shape they are served in."""

from __future__ import annotations

import zipfile
from datetime import date, timedelta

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
        f"2026-12-30 10:00:00;{more.get('issuer', 'Volvo AB')};{more.get('lei', LEI)};{who};{who};VD;;;;Ja;{more.get('programme', '')};{kind};"
        f"{more.get('instrument', 'Aktie')};Volvo;{more.get('isin', 'SE1')};2026-12-29 00:00:00;{volume};Antal;{price};"
        f"{more.get('currency', 'SEK')};NASDAQ;{status};"
    )


def body(*lines: str) -> bytes:
    return ("\ufeff" + "\r\n".join([HEAD, *lines])).encode("utf-16-le")


PAGE = f"""<table><tr><th>Emittentens namn</th><th>LEI</th><th>Datum</th><th>Summa</th></tr>
<tr><td><a href="#">Aktiebolaget Volvo (publ)</a></td><td>{LEI}</td><td>2026-12-30</td><td>3,36</td></tr></table>"""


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


def summary(*lines: str, known=None) -> dict:
    table = fi.summarise(fi.parse_insider(body(*lines)), fi.parse_shorts(PAGE), {"SEK": 11.0}, known)
    return {isin: tuple(None if v != v else v for v in row) for isin, *row in table.itertuples(index=False)}


def test_a_notification_under_the_lei_of_another_company_stays_with_its_own_shares() -> None:
    wrong = dict(issuer="Karnell Group AB", isin="SE2")
    assert summary(line(), line(who="Bo", volume="5000,0", **wrong)) == {
        "SE1": (1000.0, 1.0, 0.0336),
        "SE2": (5000.0, 1.0, None),
    }
    # the other way round: Volvo's own shares, once under a LEI that is not Volvo's
    assert summary(line(), line(who="Bo", lei="B" * 20), line(who="Cia", lei="B" * 20))["SE1"] == (
        3000.0,
        3.0,
        0.0336,
    )


def test_the_share_classes_of_a_company_have_the_same_totals() -> None:
    other = dict(isin="SE2", issuer="VOLVO, AB")
    both = (2000.0, 2.0, 0.0336)
    assert summary(line(), line(who="Bo", **other)) == {"SE1": both, "SE2": both}
    # not sold short, and the second class only has an allotment
    unshorted = dict(lei="C" * 20, issuer="Inission AB")
    assert summary(line(**unshorted), line(kind="Tilldelning", isin="SE2", **unshorted)) == {
        "SE1": (1000.0, 1.0, None),
        "SE2": (1000.0, 1.0, None),
    }


def test_a_company_that_changed_its_name_keeps_its_short_position() -> None:
    before = [line(issuer="Volvo i Dalstorp AB", who=who) for who in ("Anna", "Bo", "Cia")]
    assert summary(*before, line(who="Dan"), line(who="Eva")) == {"SE1": (5000.0, 5.0, 0.0336)}


def test_another_company_filed_under_one_lei_does_not_take_the_short_position() -> None:
    wrong = [line(issuer="Karnell Group AB", isin="SE2", who=who) for who in ("Anna", "Bo", "Cia")]
    assert summary(*wrong, line(isin="SE2", who="Dan"))["SE2"] == (4000.0, 4.0, None)


def test_an_isin_filed_as_often_under_two_names_is_nobody_elses() -> None:
    assert summary(line(), line(isin="SE2"), line(isin="SE2", issuer="Saab AB", who="Bo")) == {
        "SE1": (1000.0, 1.0, 0.0336),
        "SE2": (2000.0, 2.0, None),
    }


def test_a_trade_without_an_isin_goes_to_its_issuer_when_lei_and_name_agree() -> None:
    assert summary(line(), line(isin="", who="Bo"), line(isin="", issuer="Nyab AB", who="Cia")) == {
        "SE1": (2000.0, 2.0, 0.0336)
    }


def test_gleif_gives_the_other_share_classes_and_overrules_the_notification() -> None:
    known = {"SE1": "C" * 20, "SE2": "C" * 20, "SE3": LEI, "SE4": "D" * 20}
    assert summary(line(), known=known) == {
        "SE1": (1000.0, 1.0, None),
        "SE2": (1000.0, 1.0, None),
        "SE3": (None, None, 0.0336),
    }


def test_trades_that_cancel_out_make_zero_and_those_at_no_price_do_not_count() -> None:
    lines = [line(volume="1,0", price=p) for p in ("1,1", "2,2")]
    lines.append(line(kind="Avyttring", volume="1,0", price="3,3"))
    assert summary(*lines)["SE1"][0] == 0
    assert summary(line(price="0,0"), line(kind="Avyttring", price="0,0"))["SE1"] == (None, None, 0.0336)


@pytest.mark.parametrize("where", ["mirror/gleif/isin-lei.zip", "isin-lei.zip"])  # fetched, or the operator's
def test_a_short_position_needs_no_insider_trade_with_the_gleif_file(tmp_path, rates, where) -> None:
    path = tmp_path / where
    path.parent.mkdir(parents=True, exist_ok=True)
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
    monkeypatch.setattr("crible.providers.fx.fetch_rates", lambda _: {"SEK": 11.0})
    monkeypatch.setattr("crible.providers.fx.load_rates", lambda _: {"SEK": 1.0})  # of long ago


def test_a_full_export_is_asked_again_in_halves(tmp_path, monkeypatch, rates) -> None:
    monkeypatch.setattr(fi, "EXPORT_CAP", 4)
    table = fi.fetch_register(tmp_path, http=Http(), today=date(2026, 12, 30), sleep=lambda _: None)
    assert table["insider_net_eur_90d"].tolist() == [90.0]  # each of the 90 days once
    assert fi.load_register(tmp_path, date(2026, 12, 30)).equals(table)


def test_the_totals_expire_a_week_after_the_fetch(tmp_path, rates) -> None:
    fetched = date(2026, 12, 30)
    fi.fetch_register(tmp_path, http=Http(), today=fetched, sleep=lambda _: None)
    assert len(fi.load_register(tmp_path, fetched + timedelta(days=7))) == 1
    assert fi.load_register(tmp_path, fetched + timedelta(days=8)).empty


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
    assert list(pd.read_parquet(fi.register_path(tmp_path)).columns) == [
        "isin",
        *fi.FI_COLUMNS,
        "fetched",
    ]
    assert b"Anna" not in fi.register_path(tmp_path).read_bytes()


def test_a_bootstrap_does_not_take_the_register_away() -> None:
    from crible.dataset import _DATASET_FILE

    assert not _DATASET_FILE.fullmatch(fi.REGISTER_FILE)
