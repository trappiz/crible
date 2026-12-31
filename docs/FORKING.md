[Docs home](README.md) › Project

# Run the workflows in your own copy

The same workflow files run in the source repository and in your copy. You
never edit them: you set **repository variables**. That way you can still pull
from the source repository without conflicts.

Set them in your repository under **Settings → Secrets and variables →
Actions**. Variables and secrets have their own tab there.

## What runs in a fork

| What | Workflow | In a fork | Turn it on or off |
|---|---|---|---|
| Tests | `ci` | on | |
| Images `latest`, `main` and `sha-…` after a green push to `main` | `release` | on | |
| Image of one branch | `branch-image` | by hand | |
| Versions, GitHub releases, CLI files, `vX.Y.Z` images | `release` | **off** | `CRIBLE_RELEASE` |
| The website on GitHub Pages | `pages` | **off** | `CRIBLE_PAGES` |
| Building and publishing the dataset | `refresh-data`, `crawl-marathon`, `import-prices` | **off** | `CRIBLE_DATA_PIPELINE` |
| Weekly test with the newest packages | `latest-deps` | **off** | none, start it by hand |

Three things to know:

- **`true` is on, `false` is off.** With no value, or any other text, a switch is
  on in a normal repository and off in a fork.
- **A copy that is not a fork has everything on.** GitHub only calls it a fork if
  you made it with the Fork button. If you pushed the code to a new repository
  of your own, set the three switches to `false` first.
- **The button always works.** The switches are about what starts by itself.
  *Actions → a workflow → Run workflow* runs it, whatever the switch says. So the
  button of `release` can make a release, and the button of `pages` puts a site
  online.

## Before the first run

1. Open the **Actions** tab and allow the workflows. GitHub stops them in a new
   fork. Scheduled ones may have to be enabled one by one, in the list on the left.
2. For the website: **Settings → Pages → Source: GitHub Actions**. The workflow
   cannot do this for you with the token it has.
3. After the first image: open the package on your GitHub profile. If it is
   private, make it public in its settings, or log in before you pull it.

## Variables

All of them are optional.

| Variable | What it does | With no value |
|---|---|---|
| `CRIBLE_IMAGE` | Full image name, **without** a tag: `docker.io/user/crible` | `ghcr.io/<owner>/<repository>` |
| `CRIBLE_IMAGE_PLATFORMS` | What the image is built for: `linux/amd64` is much faster than both | `linux/amd64,linux/arm64` |
| `REGISTRY_USERNAME` | Login of another registry. Can also be a secret, see below | the GitHub user who started the run |
| `CRIBLE_RELEASE` | `true` or `false`, see above | on, off in a fork |
| `CRIBLE_PAGES` | `true` or `false`, see above | on, off in a fork |
| `CRIBLE_DATA_PIPELINE` | `true` or `false`, see above | on, off in a fork |
| `CRIBLE_DATA_REPO` | The repository whose dataset the website shows | your own repository |
| `CRIBLE_SITE_URL` | Address of the website, for search engines and link previews | the address GitHub Pages gives |
| `CRIBLE_SEC_USER_AGENT` | How you present yourself to the SEC: `crible you@example.com`. No web address in it, the SEC refuses those | `crible-screener` |

Capitals in an image name become small letters, because Docker refuses them.

## Secrets

| Secret | What it does |
|---|---|
| `REGISTRY_PASSWORD` | Password or access token of the other registry |
| `REGISTRY_USERNAME` | The login, if you do not want it as a variable |

`ghcr.io` needs neither. Any other registry needs both: the token of GitHub is
never sent to it, and the job stops with a message if they are missing.

Prefer the **variable** for the login. GitHub hides the text of a secret
everywhere. If your login is also in the image name (`docker.io/user/crible`), a
later job that asks for that name would get nothing.

## Recipes

### Only the images

Nothing to set. Push to `main`, wait for `ci`, then:

```bash
docker pull ghcr.io/<owner>/crible:latest
```

To run it with compose, put the image in `.env`. Here the tag is part of the name:

```bash
CRIBLE_IMAGE=ghcr.io/<owner>/crible:latest
```

On Kubernetes, give it to the chart: [The image of your fork](run/kubernetes.md#the-image-of-your-fork).

### An image of a branch

*Actions → branch-image → Run workflow*, and pick the branch. The branch
`feat/login` gives two tags: `feat-login` and `sha-<short commit>`. `latest` and
`main` do not move. A branch called `main`, `latest`, `v1…` or `sha-…` gets the
`sha-` tag only.

The list shows the button once the workflow is on your default branch. The branch
needs the file too: if it is older, merge `main` into it.

### Your own registry

| Name | Kind | Value |
|---|---|---|
| `CRIBLE_IMAGE` | variable | `docker.io/user/crible`, or `registry.example.com:5000/team/crible` |
| `REGISTRY_USERNAME` | variable | your login |
| `REGISTRY_PASSWORD` | secret | an access token that may push |

GitHub's machines must be able to reach the registry.

### The website, with the dataset of the source repository

| Variable | Value |
|---|---|
| `CRIBLE_PAGES` | `true` |
| `CRIBLE_DATA_REPO` | `maxgfr/crible` |

The dataset is copied when the site is built. To get newer figures, press the
button of `pages`, or push to `main`.

The site works at `https://<owner>.github.io/crible/` and at a domain of your own
(set it in Settings → Pages, then run `pages` again). It does not get the about
pages, the sitemap and the preview image: those belong to the original site.

### Everything

| Variable | Value |
|---|---|
| `CRIBLE_RELEASE` | `true` |
| `CRIBLE_PAGES` | `true` |
| `CRIBLE_DATA_PIPELINE` | `true` |
| `CRIBLE_SEC_USER_AGENT` | `crible you@example.com` |

Then start `refresh-data` by hand once. It takes hours. The other two data
workflows need its result and fail before it exists. Turn on **Issues** in the
settings as well: a failing data workflow opens one. Without them you only get a
warning in the log.

## When something does not run

- **No image after "Sync fork".** GitHub skips `ci` when the newest commit says
  `[skip ci]`, as the release commits of the source repository do. Push a commit of
  your own on top.
- **"could not be read" on the first image.** Some registries answer "denied"
  instead of "not found" for an image that never existed. Run `branch-image` once,
  or create the repository in the registry, then run the failed job again.
- **Schedules stopped.** GitHub turns them off in a public repository after 60 days
  without activity. Enable them again in the Actions tab.
- **A schedule runs in a fork.** The workflows ask GitHub whether the repository is
  a fork. GitHub does not promise that answer for scheduled runs; without it, a
  switch with no value counts as on. `CRIBLE_DATA_PIPELINE=false` settles it.

## What cannot be a variable

GitHub reads these as plain text. They keep pointing at the source repository
unless you edit them:

- the badges and links in `README.md` and the other pages of the docs;
- the links in `.github/ISSUE_TEMPLATE/` (the security contact, the hosted site);
- the branch name `main`, in the triggers of `ci`, `pages` and `release`, and in the
  release settings of `pyproject.toml`. Keep `main` as your branch for these. The data
  workflows use your default branch, whatever its name;
- the times of the schedules.

Some values are defaults of the program, not of the workflows:

- `crible bootstrap` restores the dataset of `maxgfr/crible`. Set `CRIBLE_DATA_REPO`
  where it runs (in `.env` for compose) to use yours.
- `docker-compose.yml` uses the image of `maxgfr/crible`. Set `CRIBLE_IMAGE` in `.env`.
- The page inside the Docker image names the original site as its address. This only
  matters if you put it on the public web: build with `VITE_SITE_URL` then
  (`VITE_SITE_URL=https://… npm --prefix ui run build`).

Three places in the workflows ask whether this is `maxgfr/crible`: the contact
address for the SEC, the address of the website, and the extra pages of the website.

## For maintainers: the name of the image in another job

`scripts/docker-image.sh` works out the image, the registry and the platforms.
A job that needs the name runs the script itself, as the job `chart` of `release.yml`
does. Do not take it from the output of another job: GitHub empties an output that holds
the text of a secret, such as a login that is also in the name of the image. The tests in `tests/test_portable_workflows.py`
check that no owner is written in a workflow and that every publishing job has its
switch.

## Next

- [Contributing](CONTRIBUTING.md) — tests, style, and how the source repository makes its releases
- [Run on Kubernetes](run/kubernetes.md) — use the image of your copy
