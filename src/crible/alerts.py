"""Tell what is new in a screen since the last time it was looked at.

One file per alert under ``data/alerts``: what it watches, and the symbols it
had. The message goes to a URL as plain text: ntfy takes it, a chat webhook that
wants JSON does not.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

SHOWN = 20
NAME_MAX = 100


@dataclass(frozen=True)
class AlertChange:
    name: str
    total: int
    added: dict[str, str]  # symbol → company
    removed: dict[str, str]
    first: bool
    main_only: bool = True

    @property
    def changed(self) -> bool:
        return self.first or bool(self.added or self.removed)

    def message(self) -> str:
        def lines(title: str, sign: str, companies: dict[str, str]) -> list[str]:
            if not companies:
                return []
            shown = [f"{sign} {company} ({symbol})" for symbol, company in list(companies.items())[:SHOWN]]
            more = len(companies) - SHOWN
            return [f"{title}:", *shown, *([f"… and {more} more"] if more > 0 else [])]

        one, many = ("company", "companies") if self.main_only else ("listing", "listings")
        head = f"{self.name}: " + (f"1 {one} matches" if self.total == 1 else f"{self.total} {many} match")
        body = lines("Now matching" if self.first else "New", "+", self.added)
        body += lines("No longer matching", "-", self.removed)
        if not body and not self.first:
            body = ["No change"]
        return "\n".join([head, *body])


def _file(data_dir: Path | str, name: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not slug:
        raise ValueError("an alert needs a name with letters or digits")
    if len(slug) > NAME_MAX:  # a file name has a limit, found out once the message is sent
        raise ValueError(f"the name of an alert has {NAME_MAX} letters and digits at most")
    return Path(data_dir) / "alerts" / f"{slug}.json"


def _known(file: Path, name: str, query: str, main_only: bool) -> dict[str, str] | None:
    """The symbols remembered for this very alert, None when it has to start over."""
    try:
        before = json.loads(file.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None
    if not isinstance(before, dict) or not isinstance(before.get("symbols"), dict):
        return None
    if before.get("name") != name:
        raise ValueError(f"{file} is the state of the alert {before.get('name')!r}: choose another name")
    # the differences with another query or other listings would be theirs
    same = before.get("query") == query and before.get("main_only") == main_only
    return before["symbols"] if same else None


def _drop_moves(added: dict[str, str], removed: dict[str, str]) -> None:
    """A company whose main listing went to another exchange neither came nor
    left. The snapshot has no company id: the same name on both sides tells it."""
    for old, company in list(removed.items()):
        new = next((symbol for symbol, other in added.items() if other == company), None)
        if new is not None:
            del added[new], removed[old]


def compare(
    data_dir: Path | str, name: str, query: str, matching: dict[str, str], main_only: bool = True
) -> AlertChange:
    """What changed since the last ``remembering``. Another query, or other
    listings, under the same name start over."""
    known = _known(_file(data_dir, name), name, query, main_only)
    first = known is None
    known = known or {}
    added = {s: c for s, c in matching.items() if s not in known}
    removed = {s: c for s, c in known.items() if s not in matching}
    if main_only:
        _drop_moves(added, removed)
    return AlertChange(name, len(matching), added, removed, first, main_only)


@contextmanager
def remembering(
    data_dir: Path | str, name: str, query: str, matching: dict[str, str], main_only: bool = True
) -> Iterator[None]:
    """Remember these symbols once the block, which sends the message, is done.
    Written before it: a full or read-only disk must stop the alert, not repeat
    it at every run."""
    target = _file(data_dir, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".tmp-{uuid.uuid4().hex}.json")  # two runs may overlap
    state = {"name": name, "query": query, "main_only": main_only, "symbols": matching}
    try:
        temporary.write_text(json.dumps(state), encoding="utf-8")
        yield
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def send(url: str, message: str, http=None) -> None:
    import httpx

    headers = {"Content-Type": "text/plain; charset=utf-8"}
    response = (http or httpx).post(url, content=message.encode(), headers=headers, timeout=30)
    response.raise_for_status()
