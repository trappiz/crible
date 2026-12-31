[Docs home](../README.md) › Using crible

# Ready-made screens

The presets that come with crible, the question each one asks, and how to keep your own.

Pick one in the **Presets** menu of the web page, or name it on [the command line](../run/cli.md):

```bash
crible screen --preset quality --listings main
crible presets        # all of them, with their filter
```

A preset is an ordinary filter, shown in full, plus the columns that go with it. Pick one, then change it: the
thresholds are published starting points, not truths. None of them is advice.

## Is the company healthy?

| Preset | Name in the menu | What it keeps |
|---|---|---|
| `piotroski-strong` | Piotroski strong | Accounts that improve: at least 7 points of 9 |
| `altman-safe` | Altman safe zone | Far from bankruptcy, by the classic score |
| `altman-z2-safe` | Altman Z″ safe zone | The same, for companies that are not manufacturers |
| `zmijewski-safe` | Zmijewski safe | Less than one chance in two of distress, by that model |
| `ohlson-safe` | Ohlson safe | The same, by a model with nine measures |
| `top-quality` | Top quality | A quality rank of 80 or more: sounder than most of its peers |

## Can I trust the accounts?

| Preset | Name in the menu | What it keeps |
|---|---|---|
| `montier-clean` | Montier clean books | At most one of six accounting warnings |
| `dechow-low-risk` | Dechow low risk | Less than the usual risk of misstated accounts |
| `low-accruals` | Low accruals | Profits mostly made of cash |
| `cash-quality` | Cash quality | Good margins, and at least as much free cash as profit |

## Is it a good business?

| Preset | Name in the menu | What it keeps |
|---|---|---|
| `quality` | Quality | More than 15 % on the owners' money, with little debt |
| `quality-compounders` | Quality compounders | A high return on all the money invested, without making many new shares |
| `cash-compounders` | Cash compounders | A high cash return, steady margins, and growth it can pay for itself |
| `consistent-cash` | Consistent free cash flow | Free cash in at least 4 of the last 5 years |
| `rule-of-40` | Rule of 40 | Growth plus free cash margin of 40 % or more |
| `mohanram-growth` | Mohanram growth quality | Growing companies that do better than their peers |

## Is it cheap?

| Preset | Name in the menu | What it keeps |
|---|---|---|
| `classic-value` | Classic value | Cheap for its profit and for its book value |
| `magic-formula` | Magic formula | A rank of 80 or more for good and cheap at once |
| `greenblatt-factors` | Greenblatt factors | The same two measures, against fixed thresholds |
| `graham-defensive` | Graham margin of safety | Priced below the Graham number |
| `graham-net-net` | Graham net-net | Priced under two thirds of what it could pay out if it stopped |
| `net-cash-value` | Net cash value | A lot of cash, and a low price for the rest |
| `garp` | GARP (PEG ≤ 1) | A price that its growth can explain |
| `top-value` | Top value | A value rank of 80 or more: cheaper than most of its peers |

## Does it look after its owners?

| Preset | Name in the menu | What it keeps |
|---|---|---|
| `dividend-safety` | Dividend safety | A dividend that the profit pays at least twice |
| `shareholder-yield` | Shareholder yield | 5 % or more given back, in dividends and buybacks |
| `net-buybacks` | Net buybacks | Fewer shares than a year ago |

## How does it compare, and where does the price go?

| Preset | Name in the menu | What it keeps |
|---|---|---|
| `top-ranked` | Top ranked | A composite rank of 80 or more: quality, value and momentum together |
| `top-momentum` | Top momentum | The top fifth of its peers for the last six months |
| `momentum-12-1` | Momentum 12-1 | Up 20 % or more over a year, without counting the last month |

## Warning signs

These look for trouble, not for bargains.

| Preset | Name in the menu | What it keeps |
|---|---|---|
| `beneish-red-flags` | Beneish red flags | Accounts that look like those of companies that manipulated them |
| `short-cash-runway` | Short cash runway | Burning cash, with less than 18 months of it left |
| `bloated-balance-sheet` | Bloated balance sheet | Profits that have run ahead of the cash for years |

## Everything at once

| Preset | Name in the menu | What it keeps |
|---|---|---|
| `all-indicators` | All indicators | Every threshold together. So strict that it may find nobody: remove parts of it |

## Save your own

Type a filter, open **Presets**, give it a name in « Save current query as… » and press **Save**. It appears
under **Custom**, and remembers whether **All listings** was ticked. The same name again replaces it. **×**
deletes it.

A saved preset stays in this browser. Clear the browser's data, and it is gone, unless you do what follows.

## Keep them on your own storage

**Presets → Your own storage…** keeps your saved presets in a place that belongs to you, and shares them
between your devices: GitHub, GitLab, Codeberg, S3, WebDAV, or a folder, synced by Google Drive or iCloud for
example. It works on the hosted screener and on your own.

- **It is off until you set it up**, and nothing of it is loaded before.
- **It is encrypted on your device first**, by [localkeep](https://github.com/maxgfr/localkeep). The storage
  only sees unreadable data.
- **Only saved presets go there.** The [watchlist](watchlist-and-compare.md) and its notes, recent filters, the
  theme and the settings of the company panel stay on each device.
- **Changed on two devices at once?** One version shows, and the panel keeps the other for you.
- **The setup code** that connects another device holds the access to your storage and the key. Keep it as you
  would a password.

## Hear about changes

A preset can also be followed: [an alert](../run/alerts.md) tells you which companies are new in it. That needs your
own crible or the command line. An alert takes the name of a preset from this page. For one that you saved
yourself, give it the filter, because saved presets live in the browser.

## Next

- [Writing filters](screening.md) — change a preset, or write your own
- [Understanding the scores](scores.md) — what these names stand for
