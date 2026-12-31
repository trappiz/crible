[Docs home](../README.md) › Using crible

# Smaller Swedish companies

A worked example, step by step, and the figures that crible has for Sweden only.

It shows **how to build a search**, one condition at a time. The limits below are examples, not
recommendations, and the result is a list to read about, not a list to buy. crible gives no investment advice.
Smaller companies can lose much of their value, and their shares can be hard to sell.

## What you need

| You have | Steps you can follow |
|---|---|
| Your own crible with the [complete dataset](../run/keeping-data-fresh.md#light-or-complete) | All |
| The light dataset | All, without `avg_turnover_eur` |
| The hosted screener | All, without `avg_turnover_eur`, `price_age_days` and the [Swedish registers](#insiders-and-short-sellers) |

`avg_turnover_eur`, `price_age_days`, `invest_signal` and the Swedish fields are worked out by your own crible.
If one has no source, crible answers `unknown field`:
take that condition out of the filters below.

## Build the search

Type the first filter, press **Enter**, look at the number of companies, then add the next part. That way you see
what each condition costs you.

### 1. Sweden, and not the giants

```sql
country = 'SE' AND cap_eur >= 50000000 AND cap_eur <= 1000000000
```

`cap_eur` is the price of the whole company in euros: here from 50 million to one billion. Below that, companies
are often very young and their shares trade little. There is no official limit for « small »: move both numbers as
you like.

### 2. Without banks and property companies

```sql
country = 'SE' AND cap_eur >= 50000000 AND cap_eur <= 1000000000 AND NOT sector IN ('Financials','Real Estate')
```

Their debt is part of the business, so the usual safety scores do not fit them. Look at them apart. Sweden has
many of both, investment companies among them.

### 3. Shares that really trade

```sql
country = 'SE' AND cap_eur >= 50000000 AND cap_eur <= 1000000000 AND NOT sector IN ('Financials','Real Estate') AND avg_turnover_eur >= 100000 AND price_age_days <= 7
```

- `avg_turnover_eur` is what changes hands in a day, on average over 30 days, in euros. If 20,000 euros trade in
  a day, even a modest order can move the price.
- `price_age_days` is the age of the price in days. An old price makes every ratio that uses it wrong. Seven days
  leave room for weekends and holidays.

### 4. Profitable, and backed by cash

```sql
country = 'SE' AND cap_eur >= 50000000 AND cap_eur <= 1000000000 AND NOT sector IN ('Financials','Real Estate') AND avg_turnover_eur >= 100000 AND price_age_days <= 7 AND net_income > 0 AND positive_fcf_years_5y >= 3
```

A profit last year, and free cash in at least three of the last five years. This removes companies that live on
new money from their owners, and with them the young ones that may do well later. That is the choice you make here.

### 5. Not in danger

```sql
country = 'SE' AND cap_eur >= 50000000 AND cap_eur <= 1000000000 AND NOT sector IN ('Financials','Real Estate') AND avg_turnover_eur >= 100000 AND price_age_days <= 7 AND net_income > 0 AND positive_fcf_years_5y >= 3 AND altman_z_double_prime > 2.6
```

[Altman Z″](scores.md#altman-z-zmijewski-ohlson-o-could-it-go-under) is a model of the risk of failure. Above 2.6
is its safe side.

### 6. Sort, do not add more

That makes nine conditions, which is plenty. Each new one also removes companies whose figure is [simply
unknown](screening.md#a-missing-value-never-matches). From here, choose **Columns** and sort:

- `price_to_earnings_ratio` and `ev_to_fcf`: how expensive?
- `revenue_cagr_3y` and `roic`: does it grow, and is it a good business?
- `net_share_issuance`: do the owners get diluted?

Few results, or none? The page shows [which condition is too strict](screening.md#no-result).

## Afterwards: read

A filter only knows numbers. For each company that stays:

1. **Open [the panel](company-panel.md)** and look at several years. Was last year ordinary, or was something
   sold?
2. **Look at « Among its peers »** (on your own crible): are the margins normal for the trade?
3. **Check the date** of the accounts and of the price, and the source under « Provenance ». A company listed on
   First North does not have to file its report in the European format, so its figures often come from Yahoo
   Finance and deserve a second look.
4. **Read the latest report** on the company's own site. Who are the customers? Is there one that pays half of the
   sales? Does the company need money soon?
5. **Read its latest news.** crible knows nothing about a lost contract, a new share issue or a bid for the
   company.
6. **Star it**, and write down [why you follow it](watchlist-and-compare.md#the-watchlist). Put the best ones
   [side by side](watchlist-and-compare.md#compare-companies).

To hear when a new company passes your filter, make it [an alert](../run/alerts.md).

## Insiders and short sellers

Finansinspektionen, the Swedish financial authority, keeps two public registers. crible can read both. It is
**off** until you run this on your own crible, and it needs no key:

```bash
crible fetch-fi
```

You then have three more fields, and see them under « Trading » in the panel:

| Field | What it says | How to read it |
|---|---|---|
| `insider_net_eur_90d` | What leading people of the company bought less what they sold in 90 days, in euros | Above 0, they bought more than they sold |
| `insider_buyers_90d` | How many of them bought | Several buyers say more than one |
| `short_interest` | The part of the company's shares that is sold short, as reported | `0.0336` is 3.36 % |

- **Insiders** are the managers, the board and people close to them. They have to report their trades. They buy
  for few reasons, and sell for many: a house, a tax, a divorce. So buying is the clearer sign, and neither is
  proof.
- **Short sellers** borrow shares, sell them, and hope to buy them back cheaper: they bet on a fall. A high number
  means that somebody has serious doubts. Find out which.

```sql
country = 'SE' AND insider_buyers_90d >= 2 AND insider_net_eur_90d > 0
country = 'SE' AND short_interest >= 0.03
```

(Two separate filters: at least two insiders who bought, and 3 % or more sold short.)

### What to know about them

- **Run it every day.** Figures fetched more than 7 days ago are hidden, and a filter on them then says `unknown
  field`. That is on purpose: old trades must not look like new ones. How to schedule it: [Swedish
  registers](../run/keeping-data-fresh.md#swedish-registers).
- **Empty is not zero.** Positions under 0.1 % of the capital are not in the register, so an empty
  `short_interest` does not mean that nobody bets against the company. And `short_interest < 0.01` leaves out every
  company with an empty value. Show the column instead of filtering on a low one.
- **Only shares bought and sold count.** Gifts, options, share programmes and shares received as pay are left
  out.
- **Some companies are missing.** Without `--gleif`, `short_interest` is only known for companies that had an
  insider notice in the last 90 days. `crible fetch-fi --gleif` finds the others. It downloads about 200 MB, once a
  week at most.
- **Sweden only**, and never on the hosted screener. The published dataset has none of it either.
- **No names.** crible counts the people and does not keep who they are. For names, go to [the
  register](https://www.fi.se/en/our-registers/).

The exact rules: [Swedish
registers](../INDICATORS.md#36-swedish-registers--insider_net_eur_90d-insider_buyers_90d-short_interest).

## Next

- [Alerts](../run/alerts.md) — follow this filter without opening the page
- [Writing filters](screening.md) — the language in full
- [Understanding the scores](scores.md) — what stands behind a threshold
