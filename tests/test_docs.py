"""The documentation keeps up with the code: links lead somewhere, every page
can be found, every setting is listed and every example is valid.

What a page has to do to be checked:
- a ```sql block holds filters, one per line, and each must compile;
- a `crible …` line of a ```bash block must be a real command with real
  options, and the filter, the sort and the columns it names must exist;
- in docs/guide/, `code_with_underscores` is the name of a field.
"""

from __future__ import annotations

import os
import re
import shlex
import textwrap
import unicodedata
from datetime import datetime, timezone
from functools import cache
from pathlib import Path
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import pytest
import typer
import yaml

from crible.cli import app
from crible.dsl.compiler import compile_query, compile_sort, field_kind
from crible.dsl.parser import DslError, parse
from crible.presets import PRESETS

ROOT = Path(__file__).parents[1]
DOCS = ROOT / "docs"
HOME = DOCS / "README.md"
CONFIGURATION = DOCS / "run" / "configuration.md"
PAGES = [ROOT / "README.md", *sorted(DOCS.rglob("*.md")), *sorted((ROOT / "skills").rglob("*.md"))]
# our own files, named by their address on GitHub (the skill is read outside a clone)
OWN = re.compile(r"https://github\.com/maxgfr/crible/(?:blob|tree)/main/([^#]+)(#.*)?$")

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'][^)]*)?\)")
_REFERENCE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*<?(\S+?)>?(?:\s|$)", re.MULTILINE)
_HTML_LINK = re.compile(r"(?:href|src)=\"([^\"]+)\"")
_HTML_ANCHOR = re.compile(r"<a\s[^>]*(?:id|name)=\"([^\"]+)\"")
_VARIABLE = re.compile(r"\bCRIBLE_[A-Z0-9_]*[A-Z0-9]\b")


def _name(page: Path) -> str:
    return page.relative_to(ROOT).as_posix()


def split_blocks(text: str) -> tuple[str, list[tuple[str, str]]]:
    """(the text without its fenced blocks, [(language, block), …])."""
    prose: list[str] = []
    blocks: list[tuple[str, str]] = []
    fence, language, held = "", "", []
    for line in text.splitlines():
        mark = _FENCE.match(line)
        if fence:
            # closed by the same character, at least as many times, alone
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= len(fence) and not mark[2].strip():
                blocks.append((language, "\n".join(held)))
                fence = ""
            else:
                held.append(line)
        elif mark:
            fence, held = mark[1], []
            language = (mark[2].split() or [""])[0]
        else:
            prose.append(line)
    assert not fence, "a code block is never closed"
    return "\n".join(prose), blocks


def without_code(prose: str) -> str:
    return re.sub(r"(`+)(?!`).+?(?<!`)\1(?!`)", "", prose)


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading: its text in lower case, without
    punctuation, a hyphen for each space. Accents and other letters stay."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)  # a link is its text
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"(\*+)(\S(?:.*?\S)?)\1", r"\2", text)
    kept = (c for c in text.strip().lower() if c in " -_" or unicodedata.category(c)[0] in "LMN")
    return "".join(kept).replace(" ", "-")


def anchors_of(text: str) -> set[str]:
    """Every anchor of a page; a heading seen before gets -1, -2…"""
    prose, _ = split_blocks(text)
    found = set(_HTML_ANCHOR.findall(without_code(prose)))
    seen: dict[str, int] = {}
    for heading in re.findall(r"^ {0,3}#{1,6}[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", prose, re.MULTILINE):
        base = anchor = slug(heading)
        while anchor in seen:
            seen[base] += 1
            anchor = f"{base}-{seen[base]}"
        seen[anchor] = 0
        found.add(anchor)
    return found


def links_of(text: str) -> list[str]:
    prose = without_code(split_blocks(text)[0])
    return _LINK.findall(prose) + _REFERENCE.findall(prose) + _HTML_LINK.findall(prose)


@cache
def _anchors(page: Path) -> set[str]:
    return anchors_of(page.read_text(encoding="utf-8"))


def _exists(path: Path) -> bool:
    """With the very same capitals: macOS forgives, GitHub does not."""
    if not path.is_relative_to(ROOT) or not path.exists():
        return False
    parts = path.relative_to(ROOT).parts
    return all(part in os.listdir(ROOT.joinpath(*parts[:i])) for i, part in enumerate(parts))


def _target(page: Path, link: str) -> tuple[Path, str] | None:
    """(file, anchor) of a link into the repository; None for another site."""
    if own := OWN.match(link):
        path, anchor = ROOT / unquote(own[1]), own[2] or ""
    elif re.match(r"[a-z][a-z0-9+.-]*:|//", link, re.IGNORECASE):
        return None
    else:
        file, _, anchor = link.partition("#")
        path = page.parent / unquote(file) if file else page
    return Path(os.path.normpath(path)), unquote(anchor.lstrip("#"))


def broken_link(page: Path, link: str) -> str | None:
    target = _target(page, link)
    if target is None:
        return None
    path, anchor = target
    if not _exists(path):
        return f"{link}: no such file"
    if anchor and (path.suffix != ".md" or anchor not in _anchors(path)):
        return f"{link}: no such heading"
    return None


# ------------------------------------------------------------------ the rules


def test_slugs_are_those_of_github():
    assert slug("Summary · Récapitulatif") == "summary--récapitulatif"
    assert slug("26. Altman Z″ — `altman_z_double_prime`") == "26-altman-z--altman_z_double_prime"
    assert slug("What's *new* in [1.0](x.md)?") == "whats-new-in-10"
    text = "# Same\n## Same\n## Same-1\n### Same ###\n```\n# not a heading\n```\n"
    assert anchors_of(text) == {"same", "same-1", "same-1-1", "same-2"}


def test_links_in_code_are_not_links():
    text = "[a](b.md) `[c](d.md)` [`e`](f.md#g 'title')\n```\n[h](i.md)\n```\n[j]: k.md\n"
    assert links_of(text) == ["b.md", "f.md#g", "k.md"]


@pytest.mark.parametrize("page", PAGES, ids=_name)
def test_every_link_leads_somewhere(page: Path):
    links = links_of(page.read_text(encoding="utf-8"))
    broken = [problem for link in links if (problem := broken_link(page, link))]
    assert not broken, f"{_name(page)}: {broken}"


def test_every_page_can_be_reached_from_the_home():
    reached, todo = {HOME}, [HOME]
    while todo:
        page = todo.pop()
        for link in links_of(page.read_text(encoding="utf-8")):
            target = _target(page, link)
            if target and target[0].suffix == ".md" and target[0].is_relative_to(DOCS):
                if target[0] not in reached and target[0].exists():
                    reached.add(target[0])
                    todo.append(target[0])
    lost = {_name(page) for page in DOCS.rglob("*.md")} - {_name(page) for page in reached}
    assert not lost, f"no link leads to {sorted(lost)}: add them to docs/README.md"


def test_wiki_pages_lead_back_to_the_home():
    """The older pages in capitals are read on their own; the others are a wiki."""
    for page in DOCS.rglob("*.md"):
        if page.stem.isupper():
            continue
        lines = [line for line in page.read_text(encoding="utf-8").splitlines() if line.strip()]
        first = _target(page, (links_of(lines[0]) or ["none"])[0])
        assert first and first[0] == HOME, f"{_name(page)}: the first line is the link to the docs home"
        assert lines[1].startswith("# "), f"{_name(page)}: then its title"


def _variables(*places: str) -> set[str]:
    files = [
        f
        for place in places
        for f in ([ROOT / place] if (ROOT / place).is_file() else (ROOT / place).rglob("*"))
    ]
    text = "\n".join(
        f.read_text(encoding="utf-8", errors="ignore")
        for f in files
        if f.is_file() and "__pycache__" not in f.parts
    )
    return set(_VARIABLE.findall(text))


def test_every_setting_is_documented():
    page = set(_VARIABLE.findall(CONFIGURATION.read_text(encoding="utf-8")))
    used = _variables("src", "scripts", "docker-compose.yml")
    assert not used - page, f"not in docs/run/configuration.md: {sorted(used - page)}"
    assert not page - used, f"in docs/run/configuration.md, but nothing reads them: {sorted(page - used)}"
    assert not (offered := _variables(".env.example")) - used, f".env.example: {sorted(offered - used)}"


def test_the_figures_the_docs_repeat_are_those_of_the_code():
    from crible import config
    from crible.providers.yfinance_provider import YFinanceProvider

    settings = CONFIGURATION.read_text(encoding="utf-8")
    assert f"| `CRIBLE_BUDGET_PER_HOUR` | `{config.DEFAULT_BUDGET_PER_HOUR}` |" in settings
    assert f"| `CRIBLE_FETCH_TIMEOUT` | `{config.DEFAULT_FETCH_TIMEOUT:g}` |" in settings

    pace = config.DEFAULT_BUDGET_PER_HOUR // YFinanceProvider.requests_per_fetch // 10 * 10
    for page, said in {
        "run/keeping-data-fresh.md": f"about {pace} companies",
        "run/docker.md": f"about {pace} an hour",
        "CONTRIBUTING.md": f"~{pace} symbols/hour",
    }.items():
        assert said in (DOCS / page).read_text(encoding="utf-8"), page


def test_a_rank_of_80_is_not_called_the_top_fifth():
    """Only the momentum rank is a percentile. The others are averages of
    percentiles: fewer than one company in five reaches 80."""
    lines = (DOCS / "guide" / "presets.md").read_text(encoding="utf-8").splitlines()
    assert [line.split("`")[1] for line in lines if "top fifth" in line] == ["top-momentum"]
    assert [p.id for p in PRESETS.values() if "quintile" in p.description] == ["top-momentum"]


def test_every_preset_is_in_the_guide():
    page = (DOCS / "guide" / "presets.md").read_text(encoding="utf-8")
    listed = dict(re.findall(r"^\| `([a-z0-9-]+)` \| (.+?) \|", page, re.MULTILINE))
    assert listed == {preset.id: preset.name for preset in PRESETS.values()}


def test_the_scheduled_examples_run_after_the_nightly_sync():
    """Both say so, and an hour in Paris or Stockholm is another one in UTC in
    summer: 7:30 there is half an hour before the sync."""
    chart = ROOT / "charts" / "crible"
    sync = yaml.safe_load((chart / "values.yaml").read_text(encoding="utf-8"))["sync"]
    assert sync["timeZone"] == "Etc/UTC"
    checked = 0
    for page in (chart / "README.md", DOCS / "run" / "kubernetes.md"):
        for block in re.findall(r"^ *```yaml\n(.*?)^ *```$", page.read_text(encoding="utf-8"), re.M | re.S):
            jobs = yaml.safe_load(textwrap.dedent(block)).get("cronJobs") or {}
            for name, job in jobs.items():
                minute, hour = map(int, job["schedule"].split()[:2])
                for month in (1, 7):
                    local = datetime(2026, month, 5, hour, minute, tzinfo=ZoneInfo(job["timeZone"]))
                    at = local.astimezone(timezone.utc)
                    checked += 1
                    assert at.hour > int(sync["schedule"].split()[1]), (
                        f"{_name(page)}: {name} in month {month}"
                    )
    assert checked >= 10


# --------------------------------------------------------------- the examples


@pytest.fixture(scope="module")
def types(tmp_path_factory) -> dict[str, str]:
    """Field → kind, of a snapshot the engine computed. The columns it takes
    from the list of companies and from the exchange rates are empty in that
    one, and those worked out when it is read are not in it: they get a value
    here, hence their type."""
    import duckdb

    from crible.compute.snapshot import UNIVERSE_COLUMNS
    from crible.derived import DERIVED_FIELDS
    from crible.providers.fx import FX_FIELDS

    from tests.test_fr009_presets import _computed_snapshot

    other = {"top10k": True, "primary_listing": True, "cap_eur": 1.0, "cap_rank_global": 1}
    frame = _computed_snapshot(tmp_path_factory.mktemp("docs"))
    frame = frame.assign(
        **{name: other.get(name, "text") for name in UNIVERSE_COLUMNS},
        **{f"{name}_eur": 1.0 for name in FX_FIELDS},
        **dict.fromkeys(("reporting_currency", "audited_fields", "missing_inputs"), "text"),
        **{name: "text" if name == "invest_signal" else 1.0 for name in DERIVED_FIELDS},
    )
    con = duckdb.connect()
    con.register("snapshot", frame)
    return {name: field_kind(kind) for name, kind, *_ in con.execute("DESCRIBE snapshot").fetchall()}


def _compile(query: str, types: dict[str, str]) -> str | None:
    try:
        compile_query(parse(query), set(types), types)
    except DslError as exc:
        return f"{query}: {exc}"
    return None


def test_every_filter_of_the_docs_compiles(types):
    problems, checked = [], 0
    for page in PAGES:
        for language, block in split_blocks(page.read_text(encoding="utf-8"))[1]:
            if language != "sql":
                continue
            for query in filter(str.strip, block.splitlines()):
                checked += 1
                if problem := _compile(query, types):
                    problems.append(f"{_name(page)}: {problem}")
    assert checked > 10, "the ```sql blocks of the guide are no longer found"
    assert not problems, problems


def _commands(block: str) -> list[list[str]]:
    """The arguments of each `crible …` of a shell block, whatever stands
    before it (« uv run », « docker compose run … ingest », « mcp add … -- »)."""
    out = []
    for line in re.sub(r"\\\n\s*", " ", block).splitlines():
        for command in re.split(r"\s(?:&&|\|)\s", line):
            words = shlex.split(command, comments=True)
            if "crible" not in words:
                continue
            last = len(words) - 1 - words[::-1].index("crible")
            if words[last + 1 :]:  # nothing follows in « cd crible », « brew uninstall crible »
                out.append(words[last + 1 :])
    return out


def test_every_command_of_the_docs_exists(types):
    group = typer.main.get_command(app)
    problems, checked = [], 0
    for page in PAGES:
        if page.stem in ("CHANGELOG", "LAUNCH"):  # what was true when it was written
            continue
        for language, block in split_blocks(page.read_text(encoding="utf-8"))[1]:
            if language != "bash":
                continue
            for words in _commands(block):
                if words[0] == "--data-dir":
                    words = words[2:]
                if not words or words[0] in ("--help", "--version"):
                    continue
                shown = f"{_name(page)}: crible {shlex.join(words)}"
                checked += 1
                command = group.commands.get(words[0])
                if command is None:
                    problems.append(f"{shown}: no such command")
                    continue
                try:
                    given = command.make_context(words[0], words[1:]).params
                except Exception as exc:  # click's own, which typer may bring along under another name
                    if hasattr(exc, "format_message"):
                        problems.append(f"{shown}: {exc.format_message()}")
                    elif type(exc).__name__ != "Exit":  # that one is --help
                        raise
                    continue
                if given.get("query") and (problem := _compile(given["query"], types)):
                    problems.append(f"{shown}: {problem}")
                named = [*(given.get("fields") or []), *filter(None, (given.get("columns") or "").split(","))]
                problems += [f"{shown}: no field {name}" for name in named if name not in types]
                if given.get("preset") and given["preset"] not in PRESETS:
                    problems.append(f"{shown}: no such preset")
                try:
                    compile_sort(given.get("sort"), set(types))
                except DslError as exc:
                    problems.append(f"{shown}: {exc}")
    assert checked > 20, "the ```bash blocks of the docs are no longer found"
    assert not problems, "\n".join(problems)


def test_every_field_the_guide_names_exists(types):
    problems = set()
    for page in sorted((DOCS / "guide").glob("*.md")):
        prose, _ = split_blocks(page.read_text(encoding="utf-8"))
        for code in re.findall(r"`([^`\n]+)`", prose):
            if re.fullmatch(r"[a-z][a-z0-9]*(_[a-z0-9]+)+", code) and code not in types:
                problems.add(f"{_name(page)}: {code}")
            elif re.search(r" (>=?|<=?|=|!=|IN) ", code) and (problem := _compile(code, types)):
                problems.add(f"{_name(page)}: {problem}")
    assert not problems, sorted(problems)
