[Docs home](../README.md) › Running crible

# Keep the data fresh

Where the data comes from, the three ways to keep it up to date, and which one to choose.

Every night, the project publishes its dataset as files of the [`data-latest`
release](https://github.com/maxgfr/crible/releases/tag/data-latest) on GitHub. You can use that one, collect
your own, or start with the first and go on with the second.

## Light or complete

| | `crible bootstrap --light` | `crible bootstrap` |
|---|---|---|
| Download | 170 MB | 2 GB |
| On disk | about the same | 4.5 GB, and 7 GB free while it unpacks |
| Screens, scores, companies | yes | yes |
| Price charts | no | yes |
| Crawl, compute, publish | no: these commands refuse | yes |
| Update | run it again | `crible bootstrap --force` |

If you only screen, take the light one.

## Three ways

**1. Do nothing: use Docker.** The `ingest` service of [Docker Compose](docker.md) works all the time. It
fetches companies within an hourly budget, asks the official sources, refreshes prices about once a day, and
publishes a new snapshot.

**2. Take the published dataset, regularly.** No crawling at all. The release changes every night, so once a
day is enough:

```bash
# in your crontab
30 6 * * * crible --data-dir ~/.crible-data bootstrap --light
```

Cron often has a short `PATH`: write the full path of `crible`, which `which crible` prints. With a complete
dataset, use `bootstrap --force`.

**3. Your own round, on your own timer.** One round with a time limit, the same command as the project's
nightly job:

```bash
# in your crontab
17 2 * * * cd crible && uv run crible refresh --deadline 9000
```

`--deadline` is the time given to the crawl, in seconds. `--max-minutes` limits the whole run, which still
computes and publishes at the end. What was not done is taken up next time.

## Why the crawl is slow

Yahoo Finance is free to read but slows down those who ask too much. crible keeps to 330 requests an hour,
which is about 40 companies. All of Europe takes weeks. That is by design, and the reason why the published
dataset is a good start.

You can change it with `CRIBLE_BUDGET_PER_HOUR`. Higher, and Yahoo may block you for a while.

A company you need now need not wait: press **Fetch this company now** in its panel, or

```bash
crible ingest --once --symbols OVH.PA,MC.PA
crible compute
```

## By hand, step by step

```bash
crible ingest --bootstrap          # the list of companies, once
crible ingest --once --limit 50    # one round of crawling
crible compute                     # ratios, scores, ranks, snapshot
```

`crible compute` is needed after any change of the collected data. It only rebuilds the companies that
changed. `refresh` and `ingest --loop` do it by themselves.

More sources can be added to a round: `--edgar-bulk` (every American company, 1.4 GB more), `--fsds-quarters`
(older American accounts), `--cvm-limit` (Brazil), `--twse-limit` (Taiwan). `crible refresh --help` describes
them, [Data sources](../DATA-SOURCES.md) says what they hold.

## Replace what you have

`crible bootstrap` refuses a directory that already holds crawled or imported data, with or without a
snapshot. `--force` replaces it:

- The new dataset is downloaded and checked **first**. The old one stays until the new one is in place, and
  comes back if anything fails.
- **All of it is replaced**, the companies you crawled and the prices you imported too, even when the new
  dataset has none.
- Files that crible did not write, such as notes or exports, stay where they are.
- Free space is checked before anything is downloaded.
- If it is stopped halfway, the next `crible` command finishes what it had started.

`bootstrap --light` never replaces a complete dataset: choose another `--data-dir`.

## The files behind it

The complete dataset is one file, `crible-data.tar.gz`. GitHub refuses files of 2 GiB, so beyond 2.0 GB it is
published in parts, and `crible-data.tar.gz.parts.json` gives their order and their SHA-256. `bootstrap` reads
both forms. Versions up to 0.19.0 only know the single file, and would say that the archive is missing:
[upgrade](upgrading.md). To join the parts by hand:

```bash
cat crible-data.tar.gz.part-* > crible-data.tar.gz
```

To take the dataset from another repository, a fork of yours for example, use `--repo owner/name` or
`CRIBLE_DATA_REPO`.

Publishing a dataset yourself is described in
[Contributing](../CONTRIBUTING.md#seeding-the-published-dataset-maintainers).

## Next

- [Settings](configuration.md) — the budget and the other variables
- [Data sources](../DATA-SOURCES.md) — what is collected, and its licence
- [How it works](../how-it-works.md) — from the source to the screen
