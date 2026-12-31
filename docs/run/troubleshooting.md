[Docs home](../README.md) › Running crible

# Troubleshooting

The messages and surprises you may meet, and what to do about them.

Start with `crible status` (with Docker, `docker compose exec api crible status`) or the **Status** view: they
say whether there is a snapshot and how much is covered. The command also gives the date of the prices.

## Screens

**`no snapshot yet`** — There is no data to screen. Run `crible bootstrap --light`, or, with Docker, wait for
the first round. On the command line, check `--data-dir`: without it crible looks in `./data`.

**« The first crawl is running »** — A new install collects its first companies. To have everything at once,
see [With data at once, or not](docker.md#with-data-at-once-or-not).

**No matching rows** — See [No result?](../guide/screening.md#no-result) The usual reasons: 15 written for 15
% instead of `0.15`, `'fr'` instead of `'FR'`, or a field that is empty for those companies.

**`unknown field`** — The message proposes the closest name. If it says to recompute the snapshot, see [After
an upgrade](upgrading.md#after-an-upgrade).

**The same company comes several times** — One row per exchange. Add `--listings main`, or untick **All
listings**.

**A company has no figures** — It is in the list, but nobody fetched its accounts yet. See [When a company has
no figures](../guide/company-panel.md#when-a-company-has-no-figures).

**A figure looks absurd** — It may be a one-off (a building sold) or a mistake in the source. Compare it with
the other years in the panel, and follow the link under Provenance. If crible got it wrong, [tell
us](https://github.com/maxgfr/crible/issues/new/choose).

**No price chart** — No series is known for this listing, or you have the light dataset, which has none.

**`unknown field` for `avg_turnover_eur`, `invest_signal`, `insider_buyers_90d`…** — These come [from your own
crible](../guide/screening.md#fields-of-your-own-crible), and each needs its source. The hosted screener has none of them,
the light dataset has no turnover, and the Swedish ones disappear 7 days after the last `crible fetch-fi`.

**« Among its peers » or « Trading » is not in the panel** — They need your own crible. « Among its peers » also needs at
least 5 companies in the same region and sector.

**The invest signal says « Not rated »** — A bank, an insurer or a property company, or too few figures:
[why](../guide/scores.md#the-invest-signal-thirteen-checks-in-one-word).

**My watchlist is empty** — It is in the browser where you made it. Another browser, a private window or another address
of the same crible has its own. [Move it with a file](../guide/watchlist-and-compare.md#it-lives-in-this-browser).

## Alerts

**No message comes** — Run the command by hand with `--dry-run`. « No change » is not sent. If the data is old, nothing can
change: look at `crible status`.

**A change was never sent** — Somebody ran the same alert without `--dry-run` and without the address. That run counted.

**`the alert could not be sent`** — The number after it is the answer of the server: 401 or 403 is a login, 404 a wrong
address. crible does not print the address, since it may be a secret. The next run tries again.

**`the registers could not be read`** (`fetch-fi`) — Finansinspektionen does not answer, or changed its page. The last
figures stay until they are 7 days old. Try again tomorrow.

## Sign-in

**crible does not start since I set it up**, **« This account may not open crible »** and the others: see [When it does not
work](../SSO.md#when-it-does-not-work).

**My script gets a 401** — With the sign-in on, the API is for signed-in browsers only: [no API
keys](../SSO.md#what-it-does-not-do).

## Data

**`already contains a dataset`** — `bootstrap` never replaces your data unasked. Read [Replace what you
have](keeping-data-fresh.md#replace-what-you-have) before you add `--force`.

**`holds the published snapshot only`** — The light dataset can be screened, not crawled or computed. Run
`crible bootstrap` for the complete one, or choose another `--data-dir`.

**`not enough disk space`** — The complete dataset needs about 7 GB free, in the data directory. Nothing was
downloaded. The light one needs 170 MB.

**`the … release … is being replaced`** — You came while the nightly dataset was being put online. Try again
in a few minutes.

**`another compute is running`** — The crawler is computing. Let it finish; it publishes too.

**`crible-data.tar.gz` is missing** — An old version meets a dataset in several parts:
[upgrade](upgrading.md#from-old-versions).

## Crawl

**It is slow** — On purpose: [why](keeping-data-fresh.md#why-the-crawl-is-slow).

**`nothing was crawled`** — Yahoo refuses for now, often because too much was asked. Wait an hour. If you
raised `CRIBLE_BUDGET_PER_HOUR`, lower it.

**`SEC refused company_tickers.json`** — Set `CRIBLE_SEC_USER_AGENT` to a name and an e-mail address, without
a web address. In the meantime crible reads a copy.

**« Nothing landed »** after « Fetch this company now » — Yahoo is limiting requests, or has nothing on this
company. Try later.

## Docker

**The page does not open** — `docker compose ps` should show `api` as healthy. If port 8000 is taken, set
`CRIBLE_PORT`.

**`Permission denied` on `/data`** — The volume was made by a very old image: [the one-time
fix](upgrading.md#from-old-versions).

**`ingest` starts again and again** — Its command was changed to `bootstrap`: [leave it as it
is](docker.md#with-data-at-once-or-not).

**`ingest` is « unhealthy »** — It has not reported for two hours. Look at `docker compose logs ingest`, then
`docker compose restart ingest`: it goes on where it was.

## Kubernetes

See [When something is wrong](kubernetes.md#when-something-is-wrong) on that page.

## The hosted screener

**« This device ran out of memory »** — The page runs a database in your browser. Close other tabs, show fewer
columns, or use a computer.

**« The screener's engine stopped »** — Phones put pages to sleep. Press **Try again**.

**My saved presets are gone** — They live in the browser, and go when its data is cleared. [Your own
storage](../guide/presets.md#keep-them-on-your-own-storage) keeps them safe.

## Still stuck

[Open an issue](https://github.com/maxgfr/crible/issues/new/choose) with the version (`crible --version`), the
command and the whole message. For a security problem, follow [Security](../SECURITY.md) instead.
