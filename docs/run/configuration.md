[Docs home](../README.md) › Running crible

# Settings

Every variable that crible reads, what it does, and what happens without it.

**You need none of them.** crible works with an empty environment, and no setting is a key to a paid service.

## Where to set them

- **Docker Compose**: in a file named `.env` next to `docker-compose.yml` (`cp .env.example .env`), then
  `docker compose up -d`. Compose passes on only the variables marked « yes » below. For another one, add it
  under `environment:` in a file named `docker-compose.override.yml`.
- **Kubernetes**: the [chart](kubernetes.md) has its own names for the common ones and for the sign-in. Any other
  goes in `extraEnv` or `envFrom`.
- **Command line**: in your shell, `export CRIBLE_DATA_DIR=~/.crible-data`, or in front of the command.

## Data

| Variable | Default | Compose | What it does |
|---|---|---|---|
| `CRIBLE_DATA_DIR` | `data`, in the current folder (`/data` in the image) | fixed to `/data` | Where the dataset is. `crible --data-dir` wins over it |
| `CRIBLE_DATA_REPO` | `maxgfr/crible` | yes | The GitHub repository that `crible bootstrap` downloads from. `--repo` wins over it |

## Crawl and compute

| Variable | Default | Compose | What it does |
|---|---|---|---|
| `CRIBLE_BUDGET_PER_HOUR` | `330` | yes | Requests to Yahoo per hour, at most. Too many, and Yahoo blocks you for a while |
| `CRIBLE_FETCH_TIMEOUT` | `60` | no | Seconds before a request that hangs is given up |
| `CRIBLE_BOOTSTRAP_SAMPLE` | the CAC 40, the DAX 40 and large American companies | yes | The first companies to fetch on a new install: symbols with commas, such as `AIR.PA,SAP.DE,AAPL` |
| `CRIBLE_SEC_USER_AGENT` | `crible-screener` | yes | How you introduce yourself to the SEC: a name and an e-mail address, `crible you@example.com`. **No web address in it**: the SEC refuses those, and crible removes them. Without an address, the SEC refuses its list of symbols; crible then reads a copy of it elsewhere |
| `CRIBLE_EDGAR_BULK` | off | yes | Set to `1`, the crawler downloads the accounts of every American company each week, about 1.4 GB. Any value turns it on, even `0`: leave it empty for off |
| `CRIBLE_COMPUTE_WORKERS` | `1` | yes | Processes that share a full rebuild of the snapshot. Each takes about 1 GB of memory |
| `CRIBLE_ACCEPT_REASSIGNED` | off | no | Set to `1` for one run, to accept that many symbols changed company at once. Only when the status says `left_out`: [why](../DATA-SOURCES.md#the-local-first-data-plane-srccribleingestmirrorpy) |

## Web server and Docker

| Variable | Default | Read by | What it does |
|---|---|---|---|
| `CRIBLE_PORT` | `8000` | Compose | The port on your machine. `127.0.0.1:8000` allows this machine only |
| `CRIBLE_IMAGE` | `ghcr.io/maxgfr/crible:latest` | Compose | The image of both services, to stay on one version for example |
| `CRIBLE_UI_DIST` | `ui/dist` | the API | The folder of the built web page. Without that folder, the API runs alone |

## Sign-in

Off when all of them are empty: then **anyone who can reach crible can use it**. When only some of the needed ones are
set, or one is wrong, the API refuses to start and says which. Compose passes all of them on, to the API only. How to
set it up, step by step: [Single sign-on](../SSO.md).

| Variable | Default | What it does |
|---|---|---|
| `CRIBLE_OIDC_ISSUER` | none, needed | The address of your OpenID Connect provider, exactly as it writes it |
| `CRIBLE_OIDC_CLIENT_ID` | none, needed | The client ID it gave you |
| `CRIBLE_PUBLIC_URL` | none, needed | The address where people open crible, without a path |
| `CRIBLE_OIDC_CLIENT_SECRET` | none | The client secret. None for a public client |
| `CRIBLE_OIDC_CLIENT_SECRET_FILE` | none | The same, read from this file |
| `CRIBLE_SESSION_SECRET` | a new one at each start | Signs the cookies, 32 bytes or more. Without it, a restart signs everyone out |
| `CRIBLE_SESSION_SECRET_FILE` | none | The same, read from this file |
| `CRIBLE_SESSION_HOURS` | `12` | How long a sign-in lasts, in whole hours, 8760 at most |
| `CRIBLE_OIDC_ALLOWED_EMAILS` | everyone the provider lets in | Who may come in, by e-mail address, with commas |
| `CRIBLE_OIDC_ALLOWED_GROUPS` | everyone the provider lets in | Who may come in, by group, with commas |
| `CRIBLE_OIDC_SCOPES` | `openid profile email` | What to ask the provider for, with spaces. `groups` is added when you set a list of groups |

## Alerts

| Variable | Default | Compose | What it does |
|---|---|---|---|
| `CRIBLE_ALERT_URL` | none | no | Where [`crible alert`](alerts.md) sends its message. `--url` wins over it |

## Building the web page

These are read when the page is **built**, not when it runs. The ready-made image is built without them.

| Variable | Default | What it does |
|---|---|---|
| `VITE_LIVE_QUOTE` | off | `1`: the company panel asks Yahoo for a recent quote when the published price is not from today. Yahoo then sees which company you open |
| `VITE_LIVE_QUOTE_PROXY` | off | `1`: the same, and if Yahoo does not answer, through the public relays corsproxy.io and allorigins.win, which see it too |
| `VITE_DATA_MODE` | `api` | `static`: the hosted screener, which reads files in the browser instead of an API |
| `VITE_BASE` | `/` | The folder the site is served from |
| `VITE_SITE_URL` | the address of the hosted screener | The public address of your own site, for search engines and link previews. It does not matter on a private network |

## Publishing a dataset

Only for those who run `scripts/publish-data-release.sh`. The script refuses to publish a dataset that is
poorer than the one online. Set to `1`, each of these lifts one refusal, for one run, when you know why.

| Variable | What it accepts |
|---|---|
| `CRIBLE_ALLOW_DIVERGED` | The release has changed since you restored your copy: yours would undo that work |
| `CRIBLE_ALLOW_SHRINK` | Clearly fewer companies than online |
| `CRIBLE_ALLOW_LOSS` | A part of the dataset, or the amounts in euros, is missing |

## Building an image

`CRIBLE_IMAGE` has a second use: `scripts/docker-image.sh`, which the workflows on GitHub run, takes from it the name of
the image to publish, **without** a tag. `CRIBLE_IMAGE_PLATFORMS` (`linux/amd64,linux/arm64`) says what to build it for.
In your own copy these are variables of the repository, next to a few others: [Run the workflows in your own
copy](../FORKING.md#variables).

## Next

- [Run with Docker](docker.md)
- [Keep the data fresh](keeping-data-fresh.md)
- [Troubleshooting](troubleshooting.md)
