[Docs home](README.md) › Reference

# How it works

The way of a figure from its source to your screen, and how the hosted screener does without a server.

## From the source to the screen

```mermaid
flowchart LR
  subgraph Sources
    U["FinanceDatabase<br>the list of listings"]
    A["Official filings<br>SEC, ESEF, Companies House,<br>CVM, TWSE"]
    Y["Yahoo Finance<br>accounts and prices"]
    P["Price files<br>and market values"]
    E["ECB<br>exchange rates"]
  end
  U & A & Y & P & E --> R["Collected files<br>kept as they came"]
  R --> C["compute<br>one version of each figure,<br>then ratios, scores, ranks"]
  C --> S[("Snapshot<br>one Parquet file")]
  S --> W["Web page"]
  S --> L["Command line"]
  S --> I["HTTP API"]
  S --> M["AI agents"]
```

1. **Collect.** The crawler goes round the sources slowly and keeps what it receives as files, company by
   company. Large archives are copied to `data/mirror/` once, and asked for again only when they are old. When
   a source is down, or answers with half its data, the last good copy is used.
2. **Compute.** For each company and year, crible keeps one version of each figure. **Official filings win
   over Yahoo.** Then it works out the ratios and scores, and ranks companies among their peers. A missing
   figure leaves its results empty; nothing is estimated.
3. **Publish.** The result is one file, the snapshot, put in place in one go: a reader never sees half of it.
4. **Read.** The web page, the command line, the API and agents all run the same filter language on that file,
   with [DuckDB](https://duckdb.org). They never write, and a screen of everything takes milliseconds.

A few fields are worked out at that last step, when your own crible reads the snapshot: the turnover, the age of the
price, the invest signal, and the [Swedish registers](guide/swedish-stocks.md#insiders-and-short-sellers) once you
fetch them. So they work on the published dataset without computing it again. The hosted screener reads the files itself
and does not have these fields. It only shows the invest signal, in the company panel.

## The data

- **The list**: [FinanceDatabase](https://github.com/JerBouma/FinanceDatabase), 151,170 listings in 117
  countries in July 2026.
- **Official accounts**: the United States from [SEC
  EDGAR](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), with older years from
  its Financial Statement Data Sets; Europe from [filings.xbrl.org](https://filings.xbrl.org) (ESEF), matched
  to listings through the ISIN→LEI file of GLEIF; the United Kingdom from Companies House; Brazil from CVM;
  Taiwan from TWSE.
- **The rest**: Yahoo Finance, through [yfinance](https://github.com/ranaroussi/yfinance), for the accounts
  and prices that no official source gives.
- **Exchange rates** of the ECB, through [Frankfurter](https://frankfurter.dev), for the columns in euros
  (those that end in `_eur`).
- **Ratios**: more than 150, by [FinanceToolkit](https://github.com/JerBouma/FinanceToolkit). The scores are
  crible's own code, tested against examples worked out by hand.

None needs a key or an account. Each source, its licence, and what was refused and why: [Data
sources](DATA-SOURCES.md). It also explains the two kinds of data: free to publish again, and published at an
accepted risk.

## The hosted screener

[crible.maxgfr.fr](https://crible.maxgfr.fr/) is not a demo with sample data. It is the real screener, and it
**runs entirely in your browser**. There is no server that could see your filters.

```mermaid
flowchart LR
  N["Nightly job<br>on GitHub"] --> F["Parquet files<br>on GitHub Pages"]
  F -- "only the parts needed" --> D["DuckDB<br>in your browser"]
  D --> G["The table<br>and the company panel"]
```

- **The same filter language.** It is written twice, in Python and in TypeScript, and shared test cases keep
  the two equal.
- **Only what is needed.** The browser reads pieces of the files: a column when a screen names it, a few
  hundred rows when you open a company.
- **New data every night**, from the same free sources and the same code that you can run at home. The dataset
  can also be downloaded: `crible bootstrap`.
- **A bad night changes nothing.** If a refresh fails or covers too little, the site keeps the dataset it had,
  and its Status view shows the age.
- **Coverage.** Every listing can be searched from the start. Accounts cover the whole American market (about
  10,000 companies) and the European companies that file in ESEF, and grow with a crawl that begins with the
  CAC 40 and the DAX 40. Where Yahoo has given no price, only the figures that need none are there.
- **Daily prices** for about the last 400 days, worldwide, for the chart in the company panel.
- **Private.** Saved presets, the watchlist and settings stay in your browser. Saved presets can leave it if you
  choose [a storage of your own](guide/presets.md#keep-them-on-your-own-storage). One exception: when you open a
  company whose price is not from today, the page asks Yahoo for a recent quote, directly or through a public
  relay, which then sees the symbol.

Nothing is held back from those who host crible themselves: it is the same code, and it has more there. [Among its
peers](guide/company-panel.md#among-its-peers), the [fields above](guide/screening.md#fields-of-your-own-crible), alerts
and the sign-in need a crible of your own.

## How it is built

- **Tests first.** Each behaviour has a test named after its requirement: `tests/test_fr004_dsl.py` proves
  FR-004.
- **No key, ever.** The tests run with an empty environment. A feature that would need a key is not accepted.
- **One rule in one place.** The CLI, the API and the MCP server share one screening code. The web page takes
  its marks (✓ ! ✗) from one table.

The rules for contributors are in [Contributing](CONTRIBUTING.md).

## Next

- [Data sources](DATA-SOURCES.md) — the full audit
- [Indicators and scores](INDICATORS.md) — every formula
- [Keep the data fresh](run/keeping-data-fresh.md) — run this pipeline yourself
