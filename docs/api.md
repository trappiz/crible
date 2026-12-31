[Docs home](README.md) › Connecting other tools

# HTTP API

Run a screen or read a company from your own program.

The API comes with [Docker](run/docker.md), at the same address as the web page: `http://localhost:8000`. It
describes itself, with a form to try each call, at `/api/docs`. The hosted screener has no API: it runs in the
browser.

> It asks for **no sign-in** unless you turn on [single sign-on](SSO.md). Keep it on a private network:
> [Security](SECURITY.md). With the sign-in on, a script gets a 401, because there are no API keys: use [the command
> line](run/cli.md) where the data is.

## Run a screen

```bash
curl -s http://localhost:8000/api/screen \
  -H 'Content-Type: application/json' \
  -d '{"query": "piotroski_f >= 7", "sort": "-composite_rank", "page_size": 20, "listings": "main"}'
```

| Field | Default | Meaning |
|---|---|---|
| `query` | required | A [filter](guide/screening.md). Empty text means everything |
| `sort` | by symbol | A field, with `-` in front for the largest first |
| `page`, `page_size` | 1, 100 | 1,000 rows per page at most |
| `listings` | `all` | `main` for [one row per company](guide/screening.md#one-row-per-company) |

The answer has the `rows`, the `total` number of matches, the `page`, the time it took (`tookMs`) and the
`listings` that were really used. A row has every column, and an unknown figure is `null`.

The [fields of your own crible](guide/screening.md#fields-of-your-own-crible), such as `avg_turnover_eur` and
`invest_signal`, are in the rows and can be filtered on. `GET /api/fields` lists those that have their source.

## The other calls

| Call | What it gives |
|---|---|
| `GET /api/screen.csv?query=…` | The same as a CSV file, 10,000 rows at most. `columns` chooses them; the header `X-Crible-Truncated` gives the total when some were left out |
| `GET /api/company/{symbol}` | The profile of a listing and all its fiscal years |
| `GET /api/prices/{symbol}` | Its daily prices, or an empty list |
| `GET /api/stats?fields=roic,gross_margin&symbol=MC.PA` | How figures are spread among [its peers](run/cli.md#compare-a-company-with-its-peers), or in a group given by `query`. `listings=main` counts each company once. The web page uses it for [Among its peers](guide/company-panel.md#among-its-peers) |
| `GET /api/search?q=airbus` | Listings by name or symbol, 20 by default and 100 at most |
| `GET /api/fields` | Every field and its type |
| `GET /api/presets` | The [ready-made screens](guide/presets.md) |
| `GET /api/status` | Coverage, freshness, state of the crawl |
| `GET /api/providers` | The sources that the crawler asks company by company |
| `POST /api/fetch/{symbol}` | Asks the crawler to take this company at its next round |
| `GET /healthz` | Answers when the API is up |

## Errors

| Code | Why |
|---|---|
| 401 | The [sign-in](SSO.md) is on, and there is no session |
| 404 | Unknown symbol, or no snapshot yet |
| 409 | A fetch was asked on the light dataset, which nothing crawls |
| 422 | The filter is wrong. `detail` has the `error`, its `position` in the text, and a `hint` |
| 429 | Too many fetches are waiting |

Without a snapshot, `POST /api/screen` answers with no row and a `hint`, not with an error.

## Next

- [Writing filters](guide/screening.md)
- [AI agents](agents.md) — the same data for an agent
