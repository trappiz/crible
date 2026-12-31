# crible

[![ci](https://github.com/maxgfr/crible/actions/workflows/ci.yml/badge.svg)](https://github.com/maxgfr/crible/actions/workflows/ci.yml)
[![pages](https://github.com/maxgfr/crible/actions/workflows/pages.yml/badge.svg)](https://github.com/maxgfr/crible/actions/workflows/pages.yml)
[![release](https://img.shields.io/github/v/release/maxgfr/crible)](https://github.com/maxgfr/crible/releases)
[![license: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**The fundamental stock screener that runs on your own machine — zero API keys, zero subscription, forever.**

[![Demo: 43,000 stocks filtered down to 77 profitable French companies with little debt, then one opened to read its scores and accounts](docs/img/demo.webp)](https://crible.maxgfr.fr/)

**[Open the screener →](https://crible.maxgfr.fr/)** — the real one, running entirely in your browser. Nothing to install.

A stock screener turns a long list of companies into a short one. You say what you are looking
for — profitable, little debt, not too expensive — and crible keeps the companies whose accounts
say so. It knows about 150,000 listings worldwide (Europe in most depth), and every number can be
followed back to the source it came from.

```bash
# the same filter language on the web page, the command line and the API
crible screen "return_on_equity > 0.15 AND piotroski_f >= 7 AND country IN ('FR','DE')"
crible screen "magic_formula_rank >= 80 AND zmijewski_score < 0 AND montier_c <= 1"
```

New to this? Start with **[your first screen](docs/guide/getting-started.md)**. All the pages are in
the **[documentation](docs/README.md)**.

## Why crible

Serious fundamental screening is usually a paid service: Stockopedia costs €550 a year for Europe
(€725 with the US), TIKR and Simply Wall St are monthly subscriptions. The open-source tools you can
host yourself follow a portfolio (Ghostfolio) or are research terminals (OpenBB). **None of them is a
ready-to-use fundamental screener that you host yourself.** crible is that missing piece.

| | crible | Stockopedia | TIKR | Simply Wall St | OpenBB | Ghostfolio |
|---|---|---|---|---|---|---|
| Self-hosted | ✅ | ❌ | ❌ | ❌ | terminal only | ✅ |
| No API key / no subscription | ✅ | ❌ €550+/yr | ❌ | ❌ freemium | partial | ✅ |
| Fundamental screener (full universe) | ✅ | ✅ | ✅ | partial | ❌ | ❌ |
| Transparent scores → provenance | ✅ | ✅ | ✅ | ❌ | — | — |
| Your data, your machine | ✅ | ❌ | ❌ | ❌ | ✅ | ✅ |

_Honest comparison: the paid tools have deeper history, analyst estimates and polish. crible's
bet is ownership, transparency and zero cost for the fundamental-screening job._

## Quickstart (self-host)

**With Docker** — the web page, the API and a crawler that keeps the data fresh:

```bash
git clone https://github.com/maxgfr/crible && cd crible
docker compose pull                               # the ready-made image (or: docker compose build)
docker compose run --rm ingest crible bootstrap   # optional: start from the published dataset (2 GB)
docker compose up -d                              # then open http://localhost:8000
```

Without the `bootstrap` line, crible collects its own data, starting with about 100 large companies.
More in [Run with Docker](docs/run/docker.md) and [Run on a NAS](docs/run/nas.md).

**On Kubernetes** — a Helm chart that follows the published dataset, with ArgoCD or without:

```sh
helm install crible oci://ghcr.io/maxgfr/charts/crible --namespace crible --create-namespace
```

More in [Run on Kubernetes](docs/run/kubernetes.md), also for a sign-in, a chart from git and the image of your fork.
Every setting is in the [chart's README](charts/crible/README.md).

**As a command line tool** — no clone, no server:

```bash
brew install maxgfr/tap/crible                            # or: uv tool install git+https://github.com/maxgfr/crible
crible --data-dir ~/.crible-data bootstrap --light        # the published snapshot, 170 MB
crible --data-dir ~/.crible-data screen "piotroski_f >= 7" --listings main
```

More in [Use the command line](docs/run/cli.md).

> **Keep it on a private network.** crible asks for **no sign-in unless you turn it on**: [single
> sign-on](docs/SSO.md) works with your own provider, such as Pocket-ID, Authelia, Authentik or Keycloak. Even then,
> put a reverse proxy with https in front, and do not open port 8000 to the internet. See [Security](docs/SECURITY.md).

## What it does

- **[Filters](docs/guide/screening.md)** on more than 300 columns: type a filter, or build it with menus.
- **[Ready-made screens](docs/guide/presets.md)**: more than 30 presets, each showing the filter behind it. Save
  your own, and keep them on [a storage of yours](docs/guide/presets.md#keep-them-on-your-own-storage) if you like.
- **[Scores](docs/guide/scores.md)** known from finance research — Piotroski F, Altman Z, Ohlson O,
  Zmijewski, Beneish M, Montier C, Dechow F, Mohanram G, Greenblatt's magic formula, the Graham number —
  each one taken apart into the figures it is made of.
- **[A panel for each company](docs/guide/company-panel.md)**: accounts over the years, ratios, ranks, price
  chart, where the figures come from, and [the growth that the price
  expects](docs/guide/company-panel.md#growth-implied-by-the-market-value).
- **[A watchlist with your notes](docs/guide/watchlist-and-compare.md)**, and up to four companies side by side.
- **[Text size and colours](docs/guide/appearance.md)** of your choice, dark or light.
- **Links and CSV**: the address of the page holds your screen, and any result can be exported.
- **[Agents](docs/agents.md)**: a read-only MCP server and a skill, so that an AI agent can run your screens.
- **[Open data, no key](docs/DATA-SOURCES.md)**: audited filings first (SEC, ESEF, Companies House, CVM,
  TWSE), then mostly Yahoo Finance. The published dataset is refreshed every night.
- **Fast**: DuckDB over Parquet files, a screen of everything takes milliseconds.

**On your own crible**, there is more than on the hosted screener:

- **[Alerts](docs/run/alerts.md)**: a message, on your phone with ntfy for example, when a company enters or
  leaves a screen.
- **[Among its peers](docs/guide/company-panel.md#among-its-peers)**: each company next to the middle of its region
  and sector.
- **[More filters](docs/guide/screening.md#fields-of-your-own-crible)**: how much a share trades, how old its price
  is, and the [invest signal](docs/guide/scores.md#the-invest-signal-thirteen-checks-in-one-word).
- **[Swedish companies](docs/guide/swedish-stocks.md)**: insider trades and short positions from
  Finansinspektionen, if you turn them on.
- **[Sign-in](docs/SSO.md)** with OpenID Connect, a **[Helm chart](charts/crible/README.md)**, and [workflows that run
  in your own fork](docs/FORKING.md).

A missing figure stays empty: crible never makes one up. And it does not give investment advice:
a score is a reason to go and read about a company, not a reason to buy it.

## Documentation

| | |
|---|---|
| **Using crible** | [First screen](docs/guide/getting-started.md) · [Filters](docs/guide/screening.md) · [Company panel](docs/guide/company-panel.md) · [Watchlist and comparison](docs/guide/watchlist-and-compare.md) · [Swedish example](docs/guide/swedish-stocks.md) · [Scores](docs/guide/scores.md) · [Glossary](docs/guide/glossary.md) |
| **Running crible** | [Docker](docs/run/docker.md) · [Kubernetes](docs/run/kubernetes.md) · [Command line](docs/run/cli.md) · [Fresh data](docs/run/keeping-data-fresh.md) · [Alerts](docs/run/alerts.md) · [Sign-in](docs/SSO.md) · [Settings](docs/run/configuration.md) · [Troubleshooting](docs/run/troubleshooting.md) |
| **Reference** | [Indicators and formulas (EN/FR)](docs/INDICATORS.md) · [Data sources](docs/DATA-SOURCES.md) · [How it works](docs/how-it-works.md) · [HTTP API](docs/api.md) |
| **Project** | [Contributing](docs/CONTRIBUTING.md) · [Your own fork](docs/FORKING.md) · [Security](docs/SECURITY.md) · [Changelog](docs/CHANGELOG.md) |

## Development

```bash
uv sync                           # Python 3.12 environment and dependencies
uv run pytest                     # test suite
cd ui && npm i && npm run dev     # web page on :5173, sends /api to :8000
```

See [Contributing](docs/CONTRIBUTING.md).

## License

[MIT](LICENSE)
