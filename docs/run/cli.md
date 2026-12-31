[Docs home](../README.md) › Running crible

# Use the command line

Install the `crible` command, screen from a terminal, and remove it if you want to.

There is no server and no crawler here: you download the published dataset and ask it questions.

## Install

```bash
brew install maxgfr/tap/crible                          # macOS and Linux
uv tool install git+https://github.com/maxgfr/crible    # with uv, the latest code
```

crible needs Python 3.12. Homebrew takes care of it, and so does uv when it installs from the repository. From
the wheel of a release, uv has to be told, because it ignores the version limit of a wheel:

```bash
uv tool install --python 3.12 <the .whl URL of a release>    # one exact release
```

To try it without installing: `uvx --from git+https://github.com/maxgfr/crible crible …`. Every
[release](https://github.com/maxgfr/crible/releases) has its wheel and its source archive, and the Homebrew
formula follows them, with the exact dependencies crible was tested with.

In a clone of the repository, run `uv sync` once and write `uv run crible` instead of `crible`.

## Get the data

```bash
crible --data-dir ~/.crible-data bootstrap --light
```

170 MB, enough for every screen. Run it again whenever you like: it downloads only when there is something
newer.

`--data-dir` says where the data is, and goes **before** the command. Without it, crible looks in `./data`,
under the folder you are in. To avoid typing it, set the variable once in your shell:

```bash
export CRIBLE_DATA_DIR=~/.crible-data
```

The examples below leave it out.

## Screen

```bash
crible screen "price_to_earnings_ratio <= 15 AND region = 'europe'" --listings main
crible screen --preset quality --listings main --sort -composite_rank --limit 20
crible screen "piotroski_f >= 7" --columns name,roic,cap_eur --format json
crible screen "piotroski_f >= 7" --limit 0      # only count them
crible export "altman_z > 2.99" --out results.csv
```

| Option | What it does |
|---|---|
| `--listings main` | One row per company, as on the web page. Without it, one per exchange ([why](../guide/screening.md#one-row-per-company)) |
| `--sort` | A field, with `-` in front for the largest first. Several with commas |
| `--limit`, `--offset` | How many rows (50 by default), and where to begin |
| `--columns` | The fields to print. In a table, those of your filter by default; in CSV and JSON, all of them |
| `--format` | `table`, `csv` or `json` |
| `--preset` | A [ready-made screen](../guide/presets.md) |

`export` writes a CSV file of up to 10,000 rows, and warns when some are left out.

The filter goes between double quotes, and text inside it between single quotes. [Writing
filters](../guide/screening.md) teaches the language.

## Look things up

```bash
crible search airbus                      # the symbol of a company
crible company AIR.PA                     # its main figures over the years
crible company AIR.PA revenue roic        # only these
crible fields                             # every field you can use, with its type
crible fields | grep margin               # the ones about margins
crible presets                            # the ready-made screens
crible status                             # what the data covers, and its age
```

## Compare a company with its peers

```bash
crible stats --symbol MC.PA roic gross_margin --listings main
crible stats net_profit_margin --query "sector = 'Industrials' AND region = 'europe'"
```

For each field, `stats` shows how the values are spread in a group: how many there are, the middle one
(median), and the values below which 10, 25, 75 and 90 % of the group stand. `--format json` adds the mean,
the lowest and the highest. With `--symbol`, it gives the value of that company and its percentile.

The group is your `--query` if you give one. Otherwise it is the region and sector of the symbol, when they
have at least 5 rows; otherwise, everything. [The ranks](../guide/scores.md#the-ranks-how-a-company-compares)
follow the same rule.

## Follow a screen

```bash
crible alert good-value "piotroski_f >= 7 AND price_to_earnings_ratio < 12" --dry-run
```

`alert` says which companies are new in a screen, and which left it, since its last run. It can send that to your
phone: see [Alerts](alerts.md). Unlike `screen`, it counts one row per company unless you add `--listings all`.

## All the commands

| Command | What it does |
|---|---|
| `screen`, `export`, `stats` | Ask questions |
| `search`, `company`, `fields`, `presets`, `status` | Look things up |
| `alert` | Tell [what is new in a screen](alerts.md) |
| `bootstrap` | Download the published dataset |
| `fetch-fi` | Fetch insider trades and short positions of [Swedish companies](keeping-data-fresh.md#swedish-registers) |
| `ingest`, `refresh`, `compute` | Collect data yourself and work out the ratios: [Keep the data fresh](keeping-data-fresh.md) |
| `import-prices`, `import-fundamentals`, `stooq-download`, `solve-captcha` | Bring in other files: [Data sources](../DATA-SOURCES.md#imported-price-dumps--published-series-2026-07-13) |
| `export-site`, `check-coverage` | Used to publish the hosted screener |
| `mcp` | Serve [AI agents](../agents.md) |
| `clean` | Delete the data |

`crible <command> --help` lists the options of each one.

## Uninstall

`clean` deletes the data directory, with the memory of your [alerts](alerts.md) and the Swedish registers in it. It first
checks that crible made it, so that a typing mistake never deletes another folder. Then remove the tool:

```bash
crible --data-dir ~/.crible-data clean    # add --yes to skip the question
uv tool uninstall crible                  # or: brew uninstall crible, or: pipx uninstall crible
claude mcp remove crible                  # if you had registered it with an agent
```

With Codex, `codex mcp remove crible`. With OpenCode, take it out of `opencode.json`.

## Next

- [Writing filters](../guide/screening.md) — the language, with examples
- [Keep the data fresh](keeping-data-fresh.md) — light or complete, and how to update
- [AI agents](../agents.md) — let an agent run these commands
