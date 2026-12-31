[Docs home](../README.md) › Using crible

# The company panel

What every part of a company's page means, from top to bottom.

Click a row of the table, or pick a company in the search box, and the panel opens on the right. Drag its left
edge to make it wider, or press **Expand**. **Close** or `Esc` shuts it. The address of the page now points at
this company, so you can bookmark it or send it.

![The panel of an invented company: note, invest signal, ranks, trading and peers](../img/ui-company-dark.png)

## How to read the tables

- **One column per fiscal year**, the newest first. A price belongs to today, not to a past year, so
  everything that uses the price is only in the first column.
- **—** is a figure that is not known. crible never estimates one.
- **✓ good, ! careful, ✗ bad**: the number is on that side of a threshold known from research. A number
  without a mark is in between, or has no agreed threshold. The thresholds are listed in [the
  scores](scores.md#thresholds-at-a-glance).
- **Red without a mark** is a loss, a negative margin or return, or a change in the wrong direction. A change
  in the right direction is green, with a `+` when it goes up.
- **Decimals**: `0.150` is 15 %. Amounts end in **M** (millions) or **B** (billions), in the currency the
  company reports in.
- **Grey columns** are old years for which the sources gave no accounts.

## Title

The name, the country and the sector. On the hosted screener, a line with a recent quote may follow when the
last published price is not from today. It comes from Yahoo Finance, straight or through a public relay, and
it is only shown: no score uses it. A crible you host yourself does not ask for it, so that nobody else learns
which company you looked at. ([How to turn it on](../run/configuration.md#building-the-web-page).)

Under the title are two buttons: **☆ Add to watchlist**, with room for a note once the company is on it, and
**Compare**. See [Watchlist and comparison](watchlist-and-compare.md).

## Summary

The box at the top answers one question: **is it worth reading further?** It adds nothing new. It counts the
marks of the tables below.

**Invest signal** is the overall mark. Despite its name, **it is not advice**: it is a fixed rule, the same
for every company.

| Signal | When |
|---|---|
| **Not rated** | the company is in Financials or Real Estate, or fewer than 5 of the 13 checks can be made |
| **Unfavorable** | Piotroski F, Altman Z, Zmijewski or Ohlson O is on the bad side; or two checks or more fail |
| **Favorable** | no check fails, one warning at most, at least 8 checks can be made and 60 % of them pass, no known loss, and the composite rank, when there is one, is 55 or more |
| **Mixed** | everything else |

The line next to it gives the reason. [Why the rule is strict, and how to filter on
it](scores.md#the-invest-signal-thirteen-checks-in-one-word).

**The big number** is the composite rank, from 0 to 100. It compares the company with its peers, and the higher
the better: 50 is ordinary, 80 is rare. The line under it names those peers. The bars beside it show the ranks
it is made of, plus the magic formula, which is apart. See [the ranks](scores.md#the-ranks-how-a-company-compares).

**The three families** count the 13 checks:

| Family | Checks |
|---|---|
| Solvency & forensics | Piotroski F, Altman Z, Beneish M, Zmijewski, Ohlson O, Montier C, Dechow F |
| Value | margin of safety (Graham), NCAV / market cap, PEG |
| Cash | FCF conversion, dividend cover, rule of 40 |

« 5 ✓ 0 ✗ 1 ! 1 — · of 7 » reads: five pass, none fails, one warning, one is not known. What is missing from
the count is in the middle, neither good nor bad. The small line is the Piotroski score over the years.

For **banks, insurers and property companies**, Altman Z, Zmijewski and Ohlson O are not counted, and have no mark
in the panel: these models were not made for them. The table of results still shows the mark.

**The list below** says in words what failed or needs care, six points at most. **view** jumps to the table.

When fewer than 5 checks can be made, a note says why the data is thin.

## Trading

_Only on your own crible._ Can the shares be bought and sold, and is the price recent?

| Line | In plain words |
|---|---|
| Avg daily turnover (EUR, 30d) | What changes hands in a day, in euros. Little of it, and even a modest order moves the price. Not in the light dataset, and [to be fetched](../run/keeping-data-fresh.md#the-turnover-when-you-crawl) if you crawl |
| Price age (days) | How old the price is. Old, and every ratio that uses it is off |
| Insider net buying, insiders buying, reported short positions | Swedish companies only, once you have turned them on: [Insiders and short sellers](swedish-stocks.md#insiders-and-short-sellers) |

## Among its peers

_Only on your own crible._ A margin of 8 % says nothing alone. Here it stands next to the companies of the same
region and sector.

- **median** is the middle one: half of the group has less, half has more.
- **percentile** is the share of the group with a lower figure. 90 means that about 90 % have less.
- **n** is how many companies of the group have the figure. With fewer than 5, there is no median.

**A high percentile is not always good.** For margins and returns, more is better as a rule. For a P/E or a debt,
90 means more expensive, or more in debt, than most. That is why this table has no ✓ and no ✗.

There are eleven figures: three prices (P/E, P/B, EV/EBITDA), three margins, two returns, two for debt and the
growth of sales. There are no amounts, since they are in different currencies. Each company counts once, with its
latest year, which can be an old one.

The section is absent when the group has fewer than 5 companies. For other figures or another group, use
[`crible stats`](../run/cli.md#compare-a-company-with-its-peers).

## Statements

The company's own figures: revenue, gross profit, operating income, net income, total assets, equity, debt,
cash from operations and free cash flow. Everything else in the panel is worked out from figures like these.

Start here. Does revenue grow? Does the profit follow? Does the cash follow the profit?

## Cash quality

Is the profit real money? A profit is an accountant's result, cash is what reached the bank.

| Line | In plain words |
|---|---|
| EBITDA margin, FCF margin | What is left of 1 of sales: before interest, tax and wear, or as free cash |
| FCF conversion | Free cash for 1 of profit. Under 1 gets a **!** |
| Income quality (OCF/NI) | The same with the cash from operations, before investments |
| Sloan accruals | The part of the profit that is not cash yet. Lower is better |
| Rule of 40 | Growth plus free cash margin. 0.4 and more passes |
| Capex coverage | How many times operations pay for the investments |
| Dividend cover, payout ratio | Profit over dividend, and the reverse |
| Positive-FCF years (of 5) | How regular the cash is |
| Net share issuance (YoY) | Above 0, there are more shares: your part gets smaller |
| CROIC | Free cash earned on the money invested in the business |
| Cash runway (years) | For a company that burns cash: how long it lasts. Under 1 gets a **!** |
| Net operating assets / assets | How much has piled up in the balance sheet. Lower is leaner |

## Key ratios

Four groups, as an analyst would read them:

- **Valuation** — is it expensive? The market cap, then the price set against profit, book value, sales and
  cash.
- **Profitability** — is it a good business? Margins (of 1 of sales) and returns (of 1 invested).
- **Balance** — can it pay? Short-term bills, debt, interest.
- **Efficiency** — does money sleep in it? Days of stock, days until customers pay, days until suppliers are
  paid.

Each one is in the [glossary](glossary.md). **Compare a ratio within a sector**: a supermarket has thin
margins and a software maker thick ones, and both can be fine companies.

## Growth (YoY)

The change from one year to the next: `+0.120` is 12 % more. For debt the colours are turned around, since
more debt is not good news. The two « CAGR (3y) » lines are the average growth a year over three years, which
hides one lucky year.

A growth from a loss, or from zero, is empty: it would mean nothing.

## Growth implied by the market value

A share price holds a bet on the future. This section turns the question around. Not « what is the company
worth? » but **« how fast must its free cash grow for today's price to be right? »** Then you judge whether that is
likely.

An example with round numbers. A company is worth 10 billion and makes 400 million of free cash a year. With the
usual settings, the answer is about **+11 % a year for ten years**, then 2 % a year for ever. If its sales grew by 3
% a year until now, the price expects a lot. If they grew by 15 %, it expects less than the company has done.

The table under it shows the growth of the past, to compare. You choose two numbers:

| Setting | Usual | Meaning |
|---|---|---|
| **Discount rate** | 10 % | What you want to earn a year for the risk you take. Higher, and the price asks for more growth |
| **Terminal growth** | 2 % | The growth after the ten years, for ever. Close to that of prices in general |

They are guesses, and the answer moves a lot with them: in the example, it is +7 % with a rate of 8 %, and +15 % with
12 %. Try a few. Your browser remembers them.

**It is arithmetic, not a forecast**, and there is no good or bad mark. It leaves changes in debt aside, and one
unusual year of cash makes the answer useless: look at several years of free cash flow first.

There is **no answer** for banks, insurers and property companies, for a company whose free cash is zero or
negative, when the price is more than 30 days old, when a currency or the sector is not known, or when the growth
would be outside -50 % to +50 % a year. The panel says which. You cannot filter on it: it is worked out in the
page. [The formula](../INDICATORS.md#implied-growth-company-drawer--croissance-implicite-tiroir-société).

![The growth the market value asks for, next to the growth of the last years](../img/ui-growth-light.png)

## Momentum

What the share price did: over 6 months, over 12 months without the last one, how close it is to its highest
point of the year (1 is the top), and how much it moves (volatility). Only for today, hence the single column.

## TTM — trailing 12 months

The last four quarters added up, fresher than the last full year. The section is there only when separate
quarters are known, which is not so for every company.

## Scores — full breakdown

Each score with its parts beneath it, so that you see **why** it is high or low. For Piotroski, ✓ is a point
won. For Montier it is the reverse: 1 is a warning flag raised, 0 is fine.

What each one looks for: [Understanding the scores](scores.md).

## Rank — how it is built

The composite rank and its three parts, with the figures behind each one, and the group the company is
compared with. If a part could not be ranked, the last line says so.

## Value — Greenblatt & Graham

Two classic ways to ask « is it cheap? »: the magic formula, and Graham's number with its margin of safety.
Then what the company would be worth if it stopped (NCAV), and its cash net of debt. See [the value
measures](scores.md#is-it-cheap).

## Price

The closing price of each day, over about a year. Move the pointer over the line to read a day. The currency
is the one of the exchange, which may differ from the one of the accounts. No chart means that no price series
is known, or that you have the [light dataset](../run/keeping-data-fresh.md#light-or-complete), which leaves
them out.

## Trends

Three small charts over the fiscal years: revenue, net income with free cash flow, and the margins. The shape
matters more than the values, which are in the tables.

## Provenance

Where the figures come from, when they were computed, and a link to the source where there is one: the filings
with the SEC, the European filings, or Yahoo Finance. Official filings win over Yahoo when both are known.
[How it works](../how-it-works.md) tells the whole way.

## When a company has no figures

The search box knows every listing, even those without accounts yet.

- **On your own crible**, press **Fetch this company now**. The crawler takes it at its next round, and the
  panel fills in a minute or two.
- **On the hosted screener**, or with a light dataset, there is nothing to press: the panel says that it has
  no figures.

## Next

- [Understanding the scores](scores.md) — the ideas behind the names
- [Watchlist and comparison](watchlist-and-compare.md) — keep it, or set it against others
- [Glossary](glossary.md) — every ratio in one sentence
- [Indicators and scores](../INDICATORS.md) — the formulas
