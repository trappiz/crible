[Docs home](../README.md) › Running crible

# Run with Docker

The web page, the API and the crawler on your own machine, in one command and without any key.

You need Docker with Compose, and about 7 GB of free disk if you want the complete published dataset.

## Start

```bash
git clone https://github.com/maxgfr/crible && cd crible
docker compose pull      # the ready-made image; or build it yourself: docker compose build
docker compose up -d
```

Open <http://localhost:8000>.

Two services run from one image and share one volume, `crible-data`:

| Service | What it does |
|---|---|
| `ingest` | Collects accounts and prices, computes the ratios and publishes a new snapshot after each round |
| `api` | Serves the web page and the [HTTP API](../api.md). It only reads |

## With data at once, or not

**On its own**, a new install downloads the list of companies, then collects about 100 large European and
American ones, about 40 an hour, publishing as it goes. Then it continues with the others, Europe first. The
page shows the progress until the first rows land. It does **not** download the published dataset.

**To begin with everything**, restore the published dataset once, into the empty volume, before the first
`up`. It needs the image, so pull or build first:

```bash
docker compose run --rm ingest crible bootstrap   # once: about 2 GB, 4.5 GB unpacked
docker compose up -d                              # the crawl goes on from there
```

It can be screened at once; no `crible compute` is needed.

Two things not to do:

- **Do not make `bootstrap` the command of the `ingest` service.** It ends when it is done, so Docker would
  start it again and again, and it would refuse the dataset it has just restored
  (`/data already contains a dataset`). Leave the command as it is, `ingest --loop`.
- **Do not mix it up with `crible ingest --bootstrap`**, which only loads the list of companies.

On a volume that already has data, `bootstrap` replaces nothing unless you add `--force`: [what that
does](keeping-data-fresh.md#replace-what-you-have).

## Ready-made images

Each release comes with images for amd64 and arm64: servers, Apple Silicon, ARM NAS. `docker compose pull`
fetches the latest one. The image alone, without Compose:

```bash
docker pull ghcr.io/maxgfr/crible:latest     # or one version: ghcr.io/maxgfr/crible:vX.Y.Z
```

To stay on one version, set `CRIBLE_IMAGE=ghcr.io/maxgfr/crible:vX.Y.Z` in a file named `.env` next to
`docker-compose.yml`.

## Settings

Compose reads that `.env` file. Copy the example and remove the `#` of the lines you want:

```bash
cp .env.example .env
```

All of them are optional: see [Settings](configuration.md). Two are worth a look on the first day:

- `CRIBLE_SEC_USER_AGENT`, a name and an e-mail address. The SEC asks those who read its filings to say who
  they are.
- `CRIBLE_PORT`, if 8000 is taken.

## Keep it private

**crible asks for no sign-in unless you turn it on.** Until then, whoever reaches the port can use it. It is made for
one person on a private network:

- **Do not open port 8000 to the internet.** Put crible behind your reverse proxy or your VPN.
- To allow this machine only, set `CRIBLE_PORT=127.0.0.1:8000`.
- To ask who is there, turn on [single sign-on](../SSO.md) with a provider of yours, such as Pocket-ID or Authelia.
  It does not replace https: keep a reverse proxy in front.

[Security](../SECURITY.md) says what is protected and what is not.

## Day to day

```bash
docker compose ps                                   # both should be « healthy »
docker compose logs -f ingest                       # what the crawler is doing
docker compose exec api crible status               # coverage, freshness, age of the prices
docker compose exec api crible screen "piotroski_f >= 7" --limit 5
docker compose stop                                 # the crawler ends its work cleanly, within a minute
```

The **Status** view of the web page shows coverage, freshness, the request budget and the state of each source.

![The status view: coverage, freshness, request budget](../img/ui-status-dark.png)

`ingest` is « healthy » when it reported in the last two hours. It has 15 minutes for its very first round.

## Remove it

```bash
docker compose down       # stops it, keeps the data
docker compose down -v    # deletes the data too
```

## Next

- [Keep the data fresh](keeping-data-fresh.md) — what the crawler does, and the other ways
- [Run on a NAS](nas.md) — the same on a small server
- [Alerts](alerts.md) — a message when a screen changes
- [Run on Kubernetes](kubernetes.md) — the same with a Helm chart
- [Upgrade](upgrading.md) — move to a new version
