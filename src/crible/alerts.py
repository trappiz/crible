"""Tell what is new in a screen since the last time it was looked at.

One file per alert under ``data/alerts``: the symbols it had. The message goes
to a URL as plain text, which is what ntfy, and most webhooks, take.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

SHOWN = 20


@dataclass(frozen=True)
class AlertChange:
    name: str
    total: int
    added: dict[str, str]  # symbol → company
    removed: dict[str, str]
    first: bool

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

        head = f"{self.name}: {self.total} companies match"
        body = lines("Now matching" if self.first else "New", "+", self.added)
        body += lines("No longer matching", "-", self.removed)
        return "\n".join([head, *(body or ["No change"])])


def _file(data_dir: Path | str, name: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not slug:
        raise ValueError("an alert needs a name with letters or digits")
    return Path(data_dir) / "alerts" / f"{slug}.json"


def compare(data_dir: Path | str, name: str, query: str, matching: dict[str, str]) -> AlertChange:
    """What changed since the last ``remember``. Another query under the same
    name starts over: its differences would be those of the filters."""
    remembered = _file(data_dir, name)
    try:
        before = json.loads(remembered.read_text())
        known = before["symbols"] if before["query"] == query else None
    except (OSError, ValueError, KeyError, TypeError):
        known = None
    first = known is None
    known = known or {}
    return AlertChange(
        name=name,
        total=len(matching),
        added={s: c for s, c in matching.items() if s not in known},
        removed={s: c for s, c in known.items() if s not in matching},
        first=first,
    )


def remember(data_dir: Path | str, name: str, query: str, matching: dict[str, str]) -> None:
    target = _file(data_dir, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps({"query": query, "symbols": matching}, ensure_ascii=False))
    os.replace(temporary, target)


def send(url: str, message: str, http=None) -> None:
    import httpx

    response = (http or httpx).post(url, content=message.encode(), timeout=30)
    response.raise_for_status()
