"""`crible alert`: what is new in a screen since the last run."""

from __future__ import annotations

import json

import httpx
import pandas as pd
import pytest
from typer.testing import CliRunner

from crible import alerts
from crible.cli import app
from crible.compute.snapshot import publish_snapshot

QUERY = "piotroski_f >= 7"
SEND = alerts.send  # the fixture replaces it


@pytest.fixture()
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("CRIBLE_DATA_DIR", str(tmp_path))
    sent: list[str] = []
    monkeypatch.setattr(alerts, "send", lambda url, message: sent.append(message))

    def call(scores: dict[str, int], *args: str, name: str = "value", company=None, **columns):
        publish_snapshot(
            pd.DataFrame(
                {
                    "symbol": list(scores),
                    "period": "2025",
                    "name": company or [f"{s} AB" for s in scores],
                    "piotroski_f": list(scores.values()),
                    "main_listing": True,
                    **columns,
                }
            ),
            tmp_path,
        )
        return CliRunner().invoke(app, ["alert", name, *(args or (QUERY, "--url", "http://x"))])

    call.sent = sent
    call.state = tmp_path / "alerts" / "value.json"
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
    assert run({"A": 8}, "  ").exit_code == 1
    assert run({"A": 8}, "nope > 1").exit_code == 1
    with pytest.raises(ValueError):
        alerts.compare("/tmp", "///", QUERY, {})


def test_a_long_list_is_cut() -> None:
    many = {f"S{i}": f"C{i}" for i in range(50)}
    message = alerts.AlertChange("x", 50, many, {}, False).message()
    assert "… and 30 more" in message and len(message.splitlines()) == 23


def test_a_dry_run_leaves_the_change_to_the_scheduled_run(run) -> None:
    run({"A": 8, "B": 5})
    looked = run({"A": 8, "B": 9}, QUERY, "--url", "http://x", "--dry-run")
    assert "+ B AB (B)" in looked.output and len(run.sent) == 1
    run({"A": 8, "B": 9})
    assert "+ B AB (B)" in run.sent[1]


def test_other_listings_start_over(run) -> None:
    two = {"company": "A", "main_listing": [True, False]}
    run({"A.PA": 8, "A.DE": 8}, **two)
    every = run({"A.PA": 8, "A.DE": 8}, QUERY, "--listings", "all", **two).output
    assert "value: 2 listings match\nNow matching:" in every
    main = run({"A.PA": 8, "A.DE": 8}, **two).output
    assert "value: 1 company matches\nNow matching:" in main and "No longer" not in main


def test_a_main_listing_that_moves_is_no_news(run) -> None:
    scores = {"A.PA": 8, "A.DE": 8}
    run(scores, company="A", main_listing=[True, False])
    moved = run(scores, company="A", main_listing=[False, True])
    assert "No change" in moved.output and len(run.sent) == 1
    assert list(json.loads(run.state.read_text())["symbols"]) == ["A.DE"]
    run({"A.PA": 8, "A.DE": 5}, company="A", main_listing=[False, True])
    assert "- A (A.DE)" in run.sent[1]


def test_every_listing_counts_when_all_are_followed(run) -> None:
    follow = (QUERY, "--listings", "all")
    run({"A.PA": 8, "A.DE": 5}, *follow, company="A")
    said = run({"A.PA": 5, "A.DE": 8}, *follow, company="A").output
    assert "+ A (A.DE)" in said and "- A (A.PA)" in said


def test_two_names_do_not_share_a_state(run) -> None:
    run({"A": 8}, name="value")
    taken = run({"A": 8}, name="Value!")
    assert taken.exit_code == 1 and "choose another name" in taken.output
    assert len(run.sent) == 1


def test_nothing_is_sent_that_cannot_be_remembered(run, tmp_path) -> None:
    (tmp_path / "alerts").write_text("")  # no directory can be made there
    failed = run({"A": 8})
    assert failed.exit_code == 1 and "error: " in failed.output
    assert run({"A": 8}, name="x" * 300).exit_code == 1
    assert run.sent == []


def test_a_state_that_cannot_be_written_stops_the_alert(run, monkeypatch) -> None:
    def full(*_, **__):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(alerts.Path, "write_text", full)
    failed = run({"A": 8})
    assert failed.exit_code == 1 and "could not be remembered" in failed.output
    assert run.sent == []


@pytest.mark.parametrize("state", ['{"query": "%s", "symbols": ["A"]}' % QUERY, "[]", "{"])
def test_a_damaged_state_starts_over(run, state) -> None:
    run.state.parent.mkdir()
    run.state.write_text(state)
    assert "Now matching" in run({"A": 8}).output
    assert "No change" in run({"A": 8}).output


def test_overlapping_runs_do_not_write_the_same_file(tmp_path) -> None:
    with alerts.remembering(tmp_path, "value", QUERY, {"A": "A"}):
        with alerts.remembering(tmp_path, "value", QUERY, {"B": "B"}):
            pass
    assert [f.name for f in (tmp_path / "alerts").iterdir()] == ["value.json"]
    assert not alerts.compare(tmp_path, "value", QUERY, {"A": "A"}).changed


def test_a_first_run_without_a_match_has_no_change_to_tell(run) -> None:
    assert run({"A": 5}).output == "value: 0 companies match\n"


def test_a_preset_can_be_watched(run) -> None:
    assert run({"A": 8}, "--preset", "nope").exit_code == 1
    seen = run({"A": 8}, "--preset", "piotroski-strong")
    assert seen.exit_code == 0, seen.output


def _http(status: int, seen: list) -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status)

    return httpx.Client(transport=httpx.MockTransport(answer))


def test_the_message_is_posted_as_utf8_text() -> None:
    seen: list[httpx.Request] = []
    alerts.send("http://x/topic", "+ Société Générale", http=_http(200, seen))
    assert seen[0].method == "POST" and seen[0].content.decode("utf-8") == "+ Société Générale"
    assert seen[0].headers["content-type"] == "text/plain; charset=utf-8"


def test_a_refused_message_gives_the_status_and_not_the_url(run, monkeypatch) -> None:
    def refused(url, message):
        SEND(url, message, http=_http(500, []))

    monkeypatch.setattr(alerts, "send", refused)
    failed = run({"A": 8}, QUERY, "--url", "http://x/secret-topic")
    assert failed.exit_code == 1 and "HTTPStatusError, HTTP 500" in failed.output
    assert "secret-topic" not in failed.output and not run.state.exists()


def test_a_name_too_long_for_a_file_is_refused_before_anything_is_sent(run) -> None:
    refused = run({"A": 8}, QUERY, "--url", "http://x", name="x" * 300)
    assert refused.exit_code == 1 and "100" in refused.output
    assert run.sent == []
