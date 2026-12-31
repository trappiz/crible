[Docs home](../README.md) › Using crible

# Your first screen

Go from a list of thousands of companies to a handful worth reading about, in five minutes.

The quickest way is the [hosted screener](https://crible.maxgfr.fr/): the same crible, running in your
browser, with nothing to install and no account. To have your own, see [Run with Docker](../run/docker.md).
Everything on this page is the same on both.

> crible is a tool to read companies' accounts. It does not give investment advice. A screen gives you a list
> to start reading from; what you do next is your own judgement.

## 1. Look at the page

![The screener: a filter at the top, the companies that pass it below](../img/ui-screener-dark.png)

_(The pictures in this guide come from an earlier version with sample data. The buttons have moved a little,
the parts are the same.)_

From top to bottom:

- **Find a company…** searches by name or symbol, over the whole list of about 150,000 listings.
- **The filter bar** is where a filter is typed. Empty means « every company that has data ».
- **The filter builder** makes the same filter with menus.
- **Presets**, **Columns** and **All listings** choose a ready-made screen, the columns shown, and whether a
  company comes once or once per stock exchange.
- **The table** has one row per company. The best composite rank comes first. That rank says how a company
  compares with others like it: see [the ranks](scores.md#the-ranks-how-a-company-compares).

## 2. Take a ready-made filter

Open **Presets** and pick **Quality**. The filter bar now says:

```sql
return_on_equity > 0.15 AND debt_to_equity_ratio < 1
```

In words: companies that earn more than 15 % a year on their owners' money, and whose debt is smaller than
that money. **Numbers like these are decimals: 15 % is written `0.15`.**

A preset hides nothing. What it does is the text you see, and you can change it.

## 3. Make it yours

Say you only want companies from France and Germany, and larger than one billion euros. Add to the end of the
filter:

```sql
return_on_equity > 0.15 AND debt_to_equity_ratio < 1 AND country IN ('FR','DE') AND cap_eur >= 1000000000
```

Press **Enter**. While you type a field, crible suggests names; **Tab** takes the first one.

Rather click than type? In the builder, choose a common filter such as « + P/E <= 15 », or **+ condition**,
then **Apply filters**. It writes the filter in the bar for you, which is a good way to learn the names.

No company left? The page then shows how many pass each part of the filter, so that you see which one is too
strict.

## 4. Read the table

- Click a **column title** to sort. Click again for the other direction, and once more to come back to the
  usual order.
- **✓**, **!** and **✗** next to a number say that it is on the good, doubtful or bad side of a known
  threshold. Most numbers have none, because no threshold is agreed on.
- **—** means that the figure is not known. crible never fills a gap with a guess.
- **B** and **M** after an amount are billions and millions, in the currency the company reports in.

## 5. Open a company

Click a row. A panel opens with a summary, the accounts of the last years, the ratios, the scores and the
price chart. [The company panel](company-panel.md) explains each part.

**Esc** closes it.

## 6. Keep your work

- **Share or bookmark**: the address of the page holds your filter and the order of the rows.
- **Save it**: in **Presets**, type a name in « Save current query as… ». See [saving your
  own](presets.md#save-your-own).
- **Follow a company**: press **☆** in front of it. **Watchlist** shows all of them, and you can write down why:
  see [the watchlist](watchlist-and-compare.md#the-watchlist).
- **Export**: « Export all results (CSV) » makes a file for a spreadsheet, up to 10,000 rows, with the columns
  you see.

## Handy keys

| Key | What it does |
|---|---|
| `/` | Go to the filter bar |
| `Enter` | Run the filter |
| `↑` in the filter bar | Bring back an earlier filter |
| `Esc` | Close the company, or a menu |

The theme (dark, [light](../img/ui-screener-light.png), or the one of your system) is under **Status**, and on the buttons at the top right.
Too small to read? **Status** has [larger text and other colours](appearance.md) too.

## Next

- [Writing filters](screening.md) — learn the language with examples
- [The company panel](company-panel.md) — what you see when you open a company
- [Understanding the scores](scores.md) — what the numbers with people's names mean
- [Smaller Swedish companies](swedish-stocks.md) — a longer example, from the question to the reading
