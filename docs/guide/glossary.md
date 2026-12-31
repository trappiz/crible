[Docs home](../README.md) › Using crible

# Glossary

The words you meet in crible, in a sentence or two each. Exact formulas are in
[INDICATORS.md](../INDICATORS.md).

« Per 1 of sales » means a decimal: a margin of `0.2` is 20 cents for each euro sold.

## In the accounts

| Word | Field | Meaning |
|---|---|---|
| Revenue, sales | `revenue` | Everything customers were billed in the year |
| Gross profit | `gross_profit` | Revenue less the direct cost of what was sold |
| Operating income | `operating_income` | What the business earns before interest and tax |
| EBIT | `earnings_before_interest_and_taxes` | Profit before interest and tax. Close to operating income, with one-off items in it |
| EBITDA | `ebitda` | EBIT before wear and tear (depreciation and amortization): a rough idea of the cash made |
| Net income, profit, earnings | `net_income` | What is left for the owners after everything |
| Total assets | `total_assets` | Everything the company owns |
| Total liabilities | `total_liabilities` | Everything it owes |
| Equity, book value | `total_equity` | Assets less liabilities: the owners' part |
| Debt | `total_debt` | What was borrowed |
| Working capital | `working_capital` | Short-term assets less short-term bills |
| Operating cash flow (OCF) | `operating_cashflow` | The cash that the business itself brought in |
| Capital expenditure, capex | `capital_expenditure` | Cash spent on buildings, machines, software |
| Free cash flow (FCF) | `free_cash_flow` | Operating cash flow less capex: the cash the company can do as it likes with |

## What it is worth

| Word | Field | Meaning |
|---|---|---|
| Market cap | `market_cap`, `cap_eur` | The price of all the shares together, in the company's currency or in euros |
| Enterprise value (EV) | | Market cap plus debt less cash: the price of the whole business |
| P/E | `price_to_earnings_ratio` | Price for 1 of yearly profit. 15 means 15 years of the present profit |
| Earnings yield | `earnings_yield` | P/E upside down: profit for 1 of price |
| P/B | `price_to_book_ratio` | Price for 1 of book value |
| EV/EBITDA | `ev_to_ebitda_ratio` | Price of the business for 1 of EBITDA |
| EV/Sales | `ev_to_sales_ratio` | Price of the business for 1 of sales |
| FCF yield | `free_cash_flow_yield` | Free cash for 1 of market cap |
| Dividend yield | `weighted_dividend_yield` | Dividends of the year for 1 of price |
| Payout ratio | `dividend_payout_ratio` | The part of the profit paid as dividends |

## How well it does

| Word | Field | Meaning |
|---|---|---|
| Gross, operating, net margin | `gross_margin`, `operating_margin`, `net_profit_margin` | What is left of 1 of sales at each stage |
| ROE | `return_on_equity` | Profit for 1 of owners' money. Debt can push it up |
| ROA | `return_on_assets` | Profit for 1 of assets |
| ROCE | `return_on_capital_employed` | Profit before interest and tax for 1 of long-term money |
| ROIC | `roic` | Operating profit after tax for 1 of money from owners and lenders |
| CROIC | `croic` | The same with free cash |

## Can it pay

| Word | Field | Meaning |
|---|---|---|
| Current ratio | `current_ratio` | Short-term assets for 1 of short-term bills |
| Quick ratio | `quick_ratio` | The same without the stock, which may not sell |
| Cash ratio | `cash_ratio` | The same with cash and investments that can be sold at once |
| Debt / equity | `debt_to_equity_ratio` | Debt for 1 of owners' money |
| Net debt / EBITDA | `net_debt_to_ebitda_ratio` | Years of EBITDA needed to pay the debt off, once the cash is used. Below 0, there is more cash than debt |
| Interest coverage | `interest_coverage_ratio` | How many times the operating income, before wear and tear, pays the interest |

## How it runs

| Word | Field | Meaning |
|---|---|---|
| Asset turnover | `asset_turnover_ratio` | Sales for 1 of assets |
| Inventory turnover | `inventory_turnover_ratio` | How many times a year the stock is sold |
| DSO | `days_of_sales_outstanding` | Days until customers pay |
| DIO | `days_of_inventory_outstanding` | Days that goods stay in stock |
| DPO | `days_of_accounts_payable_outstanding` | Days until suppliers are paid |
| Cash conversion cycle | `cash_conversion_cycle` | DIO plus DSO less DPO: days the money is away. Below 0, suppliers finance the business |
| SG&A / revenue | `sga_to_revenue_ratio` | Selling and office costs for 1 of sales |

## Over time

| Word | Field | Meaning |
|---|---|---|
| YoY, year on year | `revenue_growth` | Change since the year before. Fields that end in `_growth` |
| CAGR | `revenue_cagr_3y` | Average growth a year, here over three years |
| TTM, trailing twelve months | `ttm_revenue` | The last four quarters added up |
| Momentum | `return_6m`, `return_12_1` | Shares that went up tend to go on for a while: how much the price has moved |
| 52-week high proximity | `high_52w_proximity` | Price compared with the highest of the year: 1 is the top |
| Volatility | `volatility_1y` | How much the price jumps around, as a yearly figure |

## Trading

These exist [on your own crible](screening.md#fields-of-your-own-crible) only.

| Word | Field | Meaning |
|---|---|---|
| Turnover (of a share) | `avg_turnover_eur` | The value of the shares that change hands in a day. Not the sales of the company, which are also called turnover |
| Price age | `price_age_days` | Days since the date of the price |
| Insider | `insider_net_eur_90d`, `insider_buyers_90d` | A manager, a board member or somebody close to them, who must report trades in the company's shares |
| Short selling | `short_interest` | Selling borrowed shares, to buy them back cheaper later: a bet that the price falls. The field is the part of the capital sold that way |

## Other finance words

| Word | Meaning |
|---|---|
| Accruals | The part of a profit that has not become cash yet |
| Dilution | New shares are made, so each one owns a smaller part |
| Buyback | The company buys its own shares back: the reverse |
| Fundamental | About the accounts, not about the movements of the price |
| Listing | One share on one exchange. Airbus has several |
| Liquid | Easy to buy and sell without moving the price. The reverse is illiquid |
| Discount rate | What an investor wants to earn a year. Money that comes later is worth less today, by that much a year |
| Terminal growth | In a calculation over ten years, the growth supposed for all the years after |
| Implied growth | The growth that would make today's price right: [how to read it](company-panel.md#growth-implied-by-the-market-value) |
| Median | The one in the middle: half of the group is below, half above |
| Depositary receipt | A paper that stands for a foreign share, so that it can be traded at home |
| ISIN | The international number of a share |
| Percentile | The place in a group, from 0 to 100. 80: a higher figure than about 80 % of it. In a [rank](scores.md#the-ranks-how-a-company-compares), higher is always better; in « Among its peers », [not always](company-panel.md#among-its-peers) |

## Words of crible

| Word | Meaning |
|---|---|
| Universe | The list of all known listings, about 150,000, with or without accounts |
| Snapshot | The table that screens run on: one row per listing and per fiscal year, with every figure worked out. A screen reads the latest year of each |
| Dataset | The snapshot, the universe and, when complete, the accounts and prices behind them |
| Crawl | Going round the sources, slowly and politely, to fetch accounts and prices |
| Audited | Taken from the official filing of the company. It wins over other sources |
| ESEF | The European format for the yearly reports of listed companies |
| EDGAR | The filings database of the SEC, the American regulator |
| Coverage | How much of the universe has been crawled |
| Preset | A ready-made filter |
| DSL | The filter language |
| Main listing | The one row that stands for a company: [how it is chosen](../INDICATORS.md#main-listing) |
| Peer group | The listings of the same region and sector, that ranks compare with |
| Invest signal | [Thirteen checks in one word](scores.md#the-invest-signal-thirteen-checks-in-one-word). A fixed rule, not advice |
| Watchlist | The companies you put a star on, with your notes. [In this browser only](watchlist-and-compare.md#it-lives-in-this-browser) |
| Alert | A screen that crible runs again on a timer, to tell you [what changed](../run/alerts.md) |

## Next

- [Understanding the scores](scores.md) — Piotroski, Altman, Beneish and the others
- [Writing filters](screening.md) — put these fields to use
