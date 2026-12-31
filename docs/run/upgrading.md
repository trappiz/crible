[Docs home](../README.md) › Running crible

# Upgrade

How to move to a new version, and the few things to know before you do.

What changed is in the [changelog](../CHANGELOG.md) and on the [releases
page](https://github.com/maxgfr/crible/releases).

## How

```bash
git pull && docker compose pull && docker compose up -d    # Docker, with the ready-made image
git pull && docker compose build && docker compose up -d   # Docker, built by you
brew upgrade crible                                        # Homebrew
uv tool upgrade crible                                     # uv
```

On Kubernetes, change the version of the chart: [Upgrade](../../charts/crible/README.md#upgrade).

Your data stays. With `CRIBLE_IMAGE` set to one version, change it first.

## After an upgrade

A new version can bring new columns, or work out a figure better. The snapshot has them once it is computed
again:

- **With Docker**, the crawler does it at its next round.
- **With the light dataset**, run `crible bootstrap --light` again.
- **With a dataset you crawl yourself**, run `crible compute`.

A filter that says `unknown field` with the hint « recompute the snapshot » is that case.

The first compute may rebuild every company, one at a time. `CRIBLE_COMPUTE_WORKERS=4 crible compute` shares
the work between four processes, at about 1 GB of memory each.

## What the self-hosted extras change

The [first entry of the changelog](../CHANGELOG.md) lists them. Nothing has to be computed again: the new fields are
worked out when the data is read. What you may notice:

- **Fewer companies are « Favorable ».** The [invest signal](../guide/scores.md#the-invest-signal-thirteen-checks-in-one-word)
  asks for more figures and no loss, and does not rate Financials and Real Estate any more.
- **There is still no sign-in** until you [set one up](../SSO.md).
- **Swedish registers and alerts do nothing** until you put them on a timer: [registers](keeping-data-fresh.md#swedish-registers),
  [alerts](alerts.md).

## If several machines share the data

**Upgrade every machine that computes before you go on.** A newer crible leaves marks in the collected files
when a figure must not be used. An older one does not know them, and works out figures that had been refused,
such as a total debt without its loans. Reading and screening are not concerned.

## From old versions

- **From `v0.1.0`**: the image no longer runs as root, but as user 1000. A volume made by the old image needs
  this once:

  ```bash
  docker compose run --rm --user root api chown -R 1000:1000 /data
  ```

- **Up to `v0.19.0`**: `bootstrap` cannot read a dataset published in several parts and says that the archive
  is missing. Upgrade, and it can.

## Next

- [Troubleshooting](troubleshooting.md)
- [Settings](configuration.md)
