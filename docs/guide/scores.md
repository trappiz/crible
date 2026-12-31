[Docs home](../README.md) › Using crible

# Understanding the scores

What each score looks for, in simple words, with a link to its formula.

A score sums up a company's accounts in one number. Researchers and investors made them by looking at what
companies that did well, or badly, had in common. crible applies their formulas and shows every part.

**Three things to keep in mind:**

1. **A score is a start for your own reading.** It says where to look. It is not advice, and it can be wrong.
2. **It looks back.** It is made from past accounts, and knows nothing about a new product or a lost customer.
3. **It is not made for every company.** Most were made on industrial companies. For banks and insurers, whose
   accounts are built differently, take them with great care.

## Thresholds at a glance

These are the marks shown in the table and in the panel. Between the two, no mark.

| Score | Field | ✓ | ✗ or ! |
|---|---|---|---|
| Piotroski F | `piotroski_f` | 7 to 9 | ✗ 0 to 3 |
| Altman Z | `altman_z` | above 2.99 | ✗ below 1.81 |
| Altman Z″ | `altman_z_double_prime` | above 2.6 | ✗ below 1.1 |
| Zmijewski | `zmijewski_score` | below 0 | ✗ above 0 |
| Ohlson O | `ohlson_o` | below 0 | ✗ above 0 |
| Beneish M | `beneish_m` | -1.78 or less | ! above -1.78 |
| Montier C | `montier_c` | 0 or 1 | ! 5 or 6 |
| Dechow F | `dechow_f` | below 1 | ! above 1.85 |
| Margin of safety | `graham_margin_of_safety` | above 0 | ✗ below 0 |
| NCAV / market cap | `ncav_to_market_cap` | 1.5 or more | |
| PEG | `peg_ratio` | above 0, up to 1 | |
| FCF conversion | `fcf_conversion` | | ! below 1 |
| Dividend cover | `dividend_coverage` | 2 or more | ✗ below 1 |
| Rule of 40 | `rule_of_40` | 0.4 or more | |
| Cash runway | `cash_runway_years` | | ! below 1 |

## The invest signal: thirteen checks in one word

The first line of [the company panel](company-panel.md#summary) sums up thirteen of the thresholds above: all of
them but Altman Z″ and the cash runway. On your own crible it is a field too, `invest_signal`:

| Value | In the panel | When, the first that is true |
|---|---|---|
| `'not_rated'` | Not rated | Financials or Real Estate, or fewer than 5 checks can be made |
| `'unfavorable'` | Unfavorable | Piotroski F, Altman Z, Zmijewski or Ohlson O gets a ✗, or two checks do |
| `'favorable'` | Favorable | No ✗, one ! at most, 8 checks or more can be made and 60 % of them pass, no known loss, and a composite rank of 55 or more when there is one |
| `'mixed'` | Mixed | Everything else |

```sql
invest_signal = 'favorable' AND region = 'europe'
NOT invest_signal IN ('unfavorable','not_rated')
```

(Two separate filters.)

**The name promises more than it does.** It is a fixed rule, not advice, and it knows neither the business nor the
future. Read it as « the usual checks find nothing wrong ».

- **Few figures are not good figures.** A company must have at least 8 of the 13 checks to be favorable. Before, one
  that said little about itself could get there more easily.
- **Banks, insurers and property companies are not rated.** The models of failure were made for other companies.
  Compare them with [their peers](company-panel.md#among-its-peers) instead.
- **An unknown sector is rated**, and the panel says « sector unknown ». Take that one with care.
- **On the hosted screener**, the panel shows the signal, but you cannot filter on it.

[The exact rule](../INDICATORS.md#35-invest-signal--invest_signal)

## Is the company healthy?

### Piotroski F: is the company getting better?

Nine yes-or-no questions, one point each. Does it make a profit? Does cash come in, and more of it than the
profit? Is it more profitable than last year, with less debt, more to pay its bills with, a better margin,
more sales for its assets? Did it do so without selling new shares?

7 to 9 is a company whose accounts improve on most sides, 0 to 3 one that goes the wrong way. It was made for
cheap shares, to tell the ones that recover from the ones that do not.

It needs last year's figures, and all nine answers: if one cannot be given, there is no score.

```sql
piotroski_f >= 7
```

More: [engine conventions](../INDICATORS.md#21-engine-conventions-schema-10--conventions-du-moteur-schéma-10).

### Altman Z, Zmijewski, Ohlson O: could it go under?

Three models of the same question, each made by comparing companies that failed with companies that did not.
They weigh the profit, the debt and the money at hand.

- **Altman Z** (`altman_z`) is the best known. Its five parts are the working capital, the profits kept over
  the years, the operating profit and the sales, each set against the assets, and the market value set against
  what the company owes. Above 2.99 is the « safe » zone, below 1.81 the « distress » zone.
- **Altman Z″** (`altman_z_double_prime`) is Altman's later version for companies that are not manufacturers.
  It leaves sales out and needs no price. Prefer it for services, shops and software.
  [Formula](../INDICATORS.md#26-altman-z--altman_z_double_prime)
- **Zmijewski** (`zmijewski_score`) is the simplest: profit, debt, and bills to pay. Above 0, the model says
  that failure is more likely than not. [Formula](../INDICATORS.md#1-zmijewski-score--zmijewski_score)
- **Ohlson O** (`ohlson_o`) uses nine measures, among them size and two years of losses. It reads the same
  way: above 0 is bad. [Formula](../INDICATORS.md#2-ohlson-o-score--ohlson_o)

When they disagree, open the parts: one of them often reacts to something particular, such as a large
purchase.

```sql
altman_z_double_prime > 2.6 AND zmijewski_score < 0 AND ohlson_o < 0
```

### Cash runway: how long can it last?

Only for companies that spend more cash than they make. `cash_runway_years` is the cash they have, divided by
what they spent last year. It does not count credit lines.
[Formula](../INDICATORS.md#29-cash-runway--cash_runway_years)

## Can I trust the accounts?

Accounts leave room for choice, and some companies use all of it. These scores look for the traces.

- **Beneish M** (`beneish_m`) compares two years on eight points: do unpaid invoices grow faster than sales,
  does the margin shrink, is the profit ahead of the cash? Above -1.78, the accounts look like those of
  companies that manipulated them. **It flags a likeness, not a fraud**: a company that simply grows fast can
  set it off.
- **Montier C** (`montier_c`) counts six warning flags, from 0 to 6. Fewer is better. [The six
  flags](../INDICATORS.md#3-montier-c-score--montier_c--6-flags)
- **Dechow F** (`dechow_f`) was fitted on cases the American regulator went after. 1 is the usual risk, 2 is
  twice that. [Formula](../INDICATORS.md#18-dechow-f-score--dechow_f--7-components--model-1-accounting-core)
- **Sloan accruals** (`sloan_accruals`) is the part of the profit that has not turned into cash, compared with
  the assets. Profits made of cash last longer. [Formula](../INDICATORS.md#13-sloan-accruals--sloan_accruals)
- **Net operating assets** (`net_operating_assets`) is the same idea added up over the company's whole life.
  Lower is leaner. [Formula](../INDICATORS.md#28-net-operating-assets--net_operating_assets)

```sql
beneish_m < -1.78 AND montier_c <= 1 AND dechow_f < 1
```

## Is it a good business?

- **ROIC** (`roic`) — for 1 of money put in by owners and lenders, how much comes back in a year, after tax.
  High for many years means that competitors have trouble catching up.
  [Formula](../INDICATORS.md#22-roic--roic)
- **CROIC** (`croic`) — the same with free cash in place of profit. If ROIC is high and CROIC never follows,
  ask why. [Formula](../INDICATORS.md#27-croic--croic)
- **Gross profitability** (`gross_profitability`) — gross profit for 1 of assets. It is measured high up in
  the accounts, where there is less room for choice.
  [Formula](../INDICATORS.md#23-gross-profitability--gross_profitability)
- **Gross margin stability** (`gross_margin_stability`) — a margin that hardly moves suggests a company that
  sets its own prices. [Formula](../INDICATORS.md#31-gross-margin-stability--gross_margin_stability)
- **Mohanram G** (`mohanram_g`) — a Piotroski for growing companies, compared with peers. crible has 6 of its
  8 questions, so the threshold published for 8 does not apply.
  [Formula](../INDICATORS.md#17-mohanram-g-score--mohanram_g--6-signals--partial-6-of-8)
- **Rule of 40** (`rule_of_40`) — growth plus free cash margin should reach 40 %. Made for software companies.
  [Formula](../INDICATORS.md#12-rule-of-40--rule_of_40)

## Is it cheap?

- **Magic formula** (`magic_formula_rank`) — Joel Greenblatt's idea: buy good businesses at a low price. It
  ranks companies on both at once, the profit for the price paid and the profit for the capital used. 80 or
  more is high: [few companies reach it](#the-ranks-how-a-company-compares).
  [Formula](../INDICATORS.md#4-greenblatt-magic-formula--magic_formula_rank-greenblatt_earnings_yield-greenblatt_roc)
- **Graham number** (`graham_number`) — the highest price that Benjamin Graham's rules of thumb allow for a
  careful investor, from profit and book value. `graham_margin_of_safety` compares it with the price: `0.3`
  means that the number is 30 % above it. Companies whose value is in brands or software rarely pass, since
  these hardly show in book value.
  [Formula](../INDICATORS.md#5-graham-number--graham_number-graham_margin_of_safety)
- **NCAV, or « net-net »** (`ncav_to_market_cap`) — if the company stopped today, turned its short-term assets
  into cash and paid everything it owes, what would be left, compared with its price? Above 1.5 is very rare,
  and there is often a reason. [Formula](../INDICATORS.md#6-ncav--net-net--ncav-ncav_to_market_cap)
- **PEG** (`peg_ratio`) — the P/E set against the growth of profits. 1 or less means that growth pays for the
  price, if it goes on. [Formula](../INDICATORS.md#14-peg-ratio--peg_ratio)
- **EV / FCF** (`ev_to_fcf`) — years of free cash needed to pay for the whole company, debt included.
  [Formula](../INDICATORS.md#33-ev--fcf--ev_to_fcf)

## Does it look after its owners?

- **Dividend cover** (`dividend_coverage`) — how many times the profit pays the dividend. Below 1, the company
  pays out more than it earns. [Formula](../INDICATORS.md#9-dividend-coverage--dividend_coverage)
- **Shareholder yield** (`shareholder_yield`) — dividends and share buybacks together, for 1 of market value.
  [Formula](../INDICATORS.md#15-shareholder-yield--shareholder_yield)
- **Net share issuance** (`net_share_issuance`) — above 0, new shares were made and each one owns a little
  less. [Formula](../INDICATORS.md#24-net-share-issuance--net_share_issuance)

## The ranks: how a company compares

A score says « 7 out of 9 ». A **rank** compares a company with others. It goes from 0 to 100, and higher is
better.

The others are the **peers**: listings of the same region and the same sector, when there are at least 5;
everything in the snapshot otherwise. `rank_peer_group` names the group.

`composite_rank` is the average of three ranks:

| Rank | Made of | Question |
|---|---|---|
| `quality_rank` | `piotroski_f` and `altman_z`, higher is better | Is it sound? |
| `value_rank` | `earnings_yield` (higher is better) and `price_to_book_ratio` (lower is better) | Is it cheap? |
| `momentum_rank` | `return_6m`, higher is better | Has the price gone up these last six months? |

- For one figure, 80 means « better than about 80 % of the others ». A rank made of several figures is the
  **average** of such places. Few companies are good at everything, so far fewer than one in five reach 80.
- When a figure is missing, the rank that needs it stays empty and `rank_missing_pillars` names it. Nothing is
  made up.
- The composite uses the ranks that are there, and needs two of them at least.
- `magic_formula_rank` is worked out the same way and kept apart, so that it does not change the composite.
- Ranks are only given for the latest year of each company.

Unlike the ranks of paid services, each one can be opened down to its figures, in [the
panel](company-panel.md#rank--how-it-is-built).

A good rank is not a good company: the best of a weak group is still in a weak group.

## Next

- [Ready-made screens](presets.md) — each score has one
- [Indicators and scores](../INDICATORS.md) — every formula, with its limits, in English and French
- [Glossary](glossary.md) — the words used here
