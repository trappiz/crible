[Docs home](../README.md) › Using crible

# Writing filters

How to ask crible for the companies you want, from one simple condition to a full screen.

A filter is a sentence made of conditions. The same sentence works in the web page, on [the command
line](../run/cli.md), in [the API](../api.md) and through [an AI agent](../agents.md).

## One condition

A condition has three parts: **a field, a comparison, a value**.

```sql
piotroski_f >= 7
```

Keep the companies whose [Piotroski score](scores.md#piotroski-f-is-the-company-getting-better) is 7 or more.

| Comparison | Meaning | Example |
|---|---|---|
| `>` `>=` | more than, at least | `current_ratio >= 1.5` |
| `<` `<=` | less than, at most | `price_to_earnings_ratio <= 15` |
| `=` `!=` | is, is not | `sector = 'Health Care'` |
| `IN` | is one of a list | `country IN ('FR','DE','IT')` |

And three kinds of value:

- **Numbers** are written bare, without spaces or thousands separators: `cap_eur >= 1000000000` is one
  billion. `1e9` works too.
- **Text** goes between quotes: `'FR'`. Capitals count: `'fr'` finds nothing.
- **Yes or no** is `true` or `false`: `top10k = true` keeps the 10,000 or so largest companies of the world.

> **Percentages are decimals.** 15 % is `0.15`, and 3 % is `0.03`. This is the most common mistake:
> `return_on_equity > 15` asks for a return of 1,500 %.

## Several conditions

- `AND`: both must be true. This is the one you need most.
- `OR`: one of the two is enough.
- `NOT`: turns a condition around.

```sql
return_on_equity > 0.15 AND debt_to_equity_ratio < 1
sector = 'Energy' OR sector = 'Utilities'
NOT sector IN ('Financials','Real Estate')
```

(Three separate filters, one on each line.)

`AND` binds tighter than `OR`, as × comes before + in arithmetic. When you mix them, use parentheses and there
is nothing to remember:

```sql
piotroski_f >= 7 AND (country = 'FR' OR region = 'us')
```

To leave things out, write `NOT sector IN ('Energy')`. The form « sector NOT IN » does not exist.

## Worked examples

Each one starts with a question, then turns it into a filter. They are starting points for you to change, not
advice.

### Which large European companies pay a dividend they can afford?

1. European: `region = 'europe'`. The other regions are `'us'` and `'world'`, which is everything else.
2. Large: `cap_eur >= 5000000000`, five billion euros of market value. `cap_eur` is in euros for every
   company; `market_cap` is in each company's own currency, so it cannot compare a Swedish company with a
   French one.
3. Pays at least 3 %: `weighted_dividend_yield >= 0.03`.
4. Can afford it: `dividend_coverage >= 2`. The profit is at least twice the dividend.

```sql
region = 'europe' AND cap_eur >= 5000000000 AND weighted_dividend_yield >= 0.03 AND dividend_coverage >= 2
```

### Which companies are cheap, without being in trouble?

A low price is often low for a reason. So ask for both.

1. Cheap: `price_to_earnings_ratio < 12`. You pay less than 12 years of the present profit.
2. Not close to failing: `altman_z_double_prime > 2.6`.
3. The accounts raise few questions: `montier_c <= 1`.

```sql
price_to_earnings_ratio < 12 AND altman_z_double_prime > 2.6 AND montier_c <= 1
```

A company that loses money has no P/E at all, so it is already left out: see [missing
values](#a-missing-value-never-matches).

### Which companies grow and turn that growth into cash?

1. Sales grew by 10 % a year for three years: `revenue_cagr_3y >= 0.1`.
2. Cash came in in at least four of the last five years: `positive_fcf_years_5y >= 4`.
3. The profit is backed by cash: `fcf_conversion >= 1`.

```sql
revenue_cagr_3y >= 0.1 AND positive_fcf_years_5y >= 4 AND fcf_conversion >= 1
```

### Which good businesses do not water down their owners' share?

1. A high return on all the money put to work: `roic >= 0.15`.
2. The number of shares does not grow: `net_share_issuance <= 0`.
3. Banks and insurers out, since these ratios say little about them.

```sql
roic >= 0.15 AND net_share_issuance <= 0 AND NOT sector IN ('Financials')
```

### Which companies should I look at twice?

Filters can also look for warning signs.

```sql
beneish_m > -1.78 AND sloan_accruals > 0.1
cash_runway_years < 1 AND operating_cashflow < 0
```

The first finds accounts that look like those of companies that had dressed up their profits. The second finds
companies with less than a year of cash left at the rate they spend it. Neither proves anything.

### Where does one company stand?

```sql
symbol = 'AIR.PA'
```

Or use the search box, which needs no filter. On the command line, `crible stats` gives the place of a company
among its peers: see [compare with peers](../run/cli.md#compare-a-company-with-its-peers).

### Which smaller Swedish companies are worth reading about?

That one has [a page of its own](swedish-stocks.md): it builds a filter in six steps, and says what to check
afterwards.

## A missing value never matches

If crible does not know a figure for a company, no condition on that figure is true for it. **Not even the
opposite one.** A company without a known P/E passes neither `price_to_earnings_ratio < 12` nor
`NOT price_to_earnings_ratio < 12`.

So each condition you add also removes the companies for which the figure is unknown. A figure can be missing
because the source did not give it, because it needs an earlier year, or because it would make no sense: a P/E
of a company that loses money, or a dividend coverage when there is no dividend.

## No result?

The page says « No matching rows ». When the filter has several parts joined by `AND`, it shows two numbers
for each: how many companies pass it **alone**, and how many are left once the parts before it are applied
too. The first line that falls to 0 is the one to loosen. If a field is empty for a whole country, its « alone
» number shows it.

## One row per company

Many companies trade on several exchanges. The web page keeps one row for each, its **main listing**. Tick
**All listings** to see the others. A filter that names `symbol`, `isin`, `exchange`, `main_listing` or
`primary_listing` always looks at all of them.

The command line, the API and agents do the opposite: they give every listing unless you ask for
`--listings main`. How the main one is chosen: [Main listing](../INDICATORS.md#main-listing).

## The fields

There are more than 300. The ones you will use most:

| You want | Fields |
|---|---|
| Where and what | `country` (two capital letters), `region`, `sector`, `industry`, `exchange` |
| Size, to compare countries | `cap_eur`, `revenue_eur`, `net_income_eur`, `total_assets_eur`, `total_equity_eur` |
| Price against results | `price_to_earnings_ratio`, `price_to_book_ratio`, `ev_to_ebitda_ratio`, `ev_to_fcf`, `peg_ratio`, `free_cash_flow_yield` |
| Dividends and buybacks | `weighted_dividend_yield`, `dividend_coverage`, `dividend_payout_ratio`, `shareholder_yield` |
| Profitability | `gross_margin`, `operating_margin`, `net_profit_margin`, `return_on_equity`, `roic` |
| Debt and safety | `debt_to_equity_ratio`, `net_debt_to_ebitda_ratio`, `interest_coverage_ratio`, `current_ratio` |
| Growth | `revenue_growth`, `net_income_growth`, `revenue_cagr_3y`, `net_income_cagr_3y` |
| Cash | `free_cash_flow`, `fcf_margin`, `fcf_conversion`, `positive_fcf_years_5y` |
| Price moves | `return_6m`, `return_12_1`, `high_52w_proximity`, `volatility_1y` |
| Scores and ranks | `piotroski_f`, `altman_z`, `beneish_m`, `composite_rank`, `magic_formula_rank` |
| Trading, [on your own crible](#fields-of-your-own-crible) | `avg_turnover_eur`, `price_age_days` |

There are no short names: P/E is `price_to_earnings_ratio`, not `pe`. Mistype one, and crible proposes the
closest.

The eleven sectors are `'Communication Services'`, `'Consumer Discretionary'`, `'Consumer Staples'`,
`'Energy'`, `'Financials'`, `'Health Care'`, `'Industrials'`, `'Information Technology'`, `'Materials'`,
`'Real Estate'` and `'Utilities'`.

The complete list is in the builder's field menu, in **Columns**, and printed by `crible fields`. What each
one means: the [glossary](glossary.md) for the common ones, [INDICATORS.md](../INDICATORS.md) for the
formulas.

## Fields of your own crible

Six fields are not in the published dataset. Your own crible works them out when it reads the data, so they work on
the web page you host, the command line, the API and with agents, but **not on the hosted screener**.

| Field | What it is | What it needs |
|---|---|---|
| `avg_turnover_eur` | What changes hands in a day, in euros, on average over 30 days | The [complete dataset](../run/keeping-data-fresh.md#light-or-complete). If you crawl, see [below](../run/keeping-data-fresh.md#the-turnover-when-you-crawl) |
| `price_age_days` | The age of the price in days | Nothing |
| `invest_signal` | [Thirteen checks in one word](scores.md#the-invest-signal-thirteen-checks-in-one-word) | Nothing |
| `insider_net_eur_90d`, `insider_buyers_90d`, `short_interest` | [Insiders and short sellers](swedish-stocks.md#insiders-and-short-sellers) in Sweden | `crible fetch-fi`, run in the last 7 days |

This leaves out shares that hardly trade and prices that are too old:

```sql
piotroski_f >= 7 AND avg_turnover_eur >= 100000 AND price_age_days <= 7
```

- A field without its source gives `unknown field`, not an empty result.
- `avg_turnover_eur` is as old as the list of market values it is read from. It is empty where that list does not
  have the listing, and for a few currencies
  without a rate from the ECB, such as the pesos of Chile and Argentina. A filter on it removes those.
- They exist for the latest year only.

## Limits

A filter has at most 2,000 characters, and 32 levels of parentheses and `NOT`. Capitals do not matter in
`AND`, `OR`, `NOT`, `IN`, `true` and `false`.

## Next

- [Ready-made screens](presets.md) — filters to start from
- [Understanding the scores](scores.md) — so that you know what a threshold means
- [Glossary](glossary.md) — the words used here
