"""`crible alert`: what is new in a screen since the last run."""

from __future__ import annotations

import pandas as pd
import pytest
from typer.testing import CliRunner

from crible import alerts
from crible.cli import app
from crible.compute.snapshot import publish_snapshot

QUERY = "piotroski_f >= 7"


@pytest.fixture()
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("CRIBLE_DATA_DIR", str(tmp_path))
    sent: list[str] = []
    monkeypatch.setattr(alerts, "send", lambda url, message: sent.append(message))

    def call(scores: dict[str, int], *args: str):
        publish_snapshot(
            pd.DataFrame(
                {
                    "symbol": list(scores),
                    "period": "2025",
                    "name": [f"{s} AB" for s in scores],
                    "piotroski_f": list(scores.values()),
                    "main_listing": True,
                }
            ),
            tmp_path,
        )
        return CliRunner().invoke(app, ["alert", "value", *(args or (QUERY, "--url", "http://x"))])

    call.sent = sent
    return call


def test_it_tells_what_came_and_what_left_once(run) -> None:
    assert "Now matching:\n+ A AB (A)" in run({"A": 8, "B": 5}).output
    run({"A": 8, "B": 5})
    assert len(run.sent) == 1  # nothing changed, nothing sent
    said = run({"A": 5, "B": 9}).output
    assert "New:\n+ B AB (B)" in said and "No longer matching:\n- A AB (A)" in said
    assert len(run.sent) == 2


def test_an_alert_that_was_not_sent_is_told_again(run, monkeypatch) -> None:
    def down(url, message):
        raise OSError("secret-topic")

    monkeypatch.setattr(alerts, "send", down)
    failed = run({"A": 8})
    assert failed.exit_code == 1 and "secret-topic" not in failed.output
    monkeypatch.setattr(alerts, "send", lambda url, message: run.sent.append(message))
    run({"A": 8})
    assert len(run.sent) == 1


def test_another_query_starts_over(run) -> None:
    run({"A": 8, "B": 5})
    assert "Now matching" in run({"A": 8, "B": 5}, "piotroski_f >= 5").output


def test_what_cannot_be_watched_is_refused(run) -> None:
    assert run({"A": 8}, "--url", "http://x").exit_code == 1  # no query: everything
    assert run({"A": 8}, "nope > 1").exit_code == 1
    with pytest.raises(ValueError):
        alerts.compare("/tmp", "///", QUERY, {})


def test_a_long_list_is_cut() -> None:
    many = {f"S{i}": f"C{i}" for i in range(50)}
    message = alerts.AlertChange("x", 50, many, {}, False).message()
    assert "… and 30 more" in message and len(message.splitlines()) == 23
