[Docs home](../README.md) › Using crible

# Watchlist and comparison

Follow the companies you care about, note why, and put up to four of them side by side.

Both work on the hosted screener and on your own crible.

## The watchlist

**☆** stands in front of each row of the table, and **☆ Add to watchlist** at the top of a company's panel.
Press it, and it turns to **★**. Press again to take the company off.

In the panel, a company on the list has a field named **Why I follow it**. Write a line for later: what you
liked, what you want to check, what would change your mind. A note has at most 500 characters.

**Watchlist (3)**, next to the presets, shows your companies in the table. It runs an ordinary filter:

```sql
symbol IN ('VOLV-B.ST','SAP.DE','AIR.PA')
```

So you can sort them, choose the columns, export them, or add a condition to the filter. More than about 150
companies do not fit in one filter: the button then offers the list in parts.

Good to know:

- **A star is for one listing.** Airbus in Paris and Airbus in Frankfurt are two rows, and two stars.
- **A company without figures** has no row in the table. A line under the buttons names it.
- **Taken off by mistake?** Add it again before you reload the page, and its note comes back.

### It lives in this browser

The list and the notes are kept **in this browser only**. No server has them, not even your own crible. So:

- Another browser, or your phone, has its own list.
- Clear the browser's data, and the list is gone.
- [Your own storage](presets.md#keep-them-on-your-own-storage) keeps saved presets, **not** the watchlist.
- [Alerts](../run/alerts.md) do not know the list either: [give them its filter](../run/alerts.md#what-to-watch).

To keep a copy or to move the list, open **⋯** next to the button: **Export (JSON)** makes a file, **Import…**
reads it in the other browser. An import adds companies. It never removes one, and never replaces a note you
already wrote. **The file holds your notes**, so think before you share it. The filter and the address of the
page hold only the symbols.

## Compare companies

Open a company and press **Compare**. Do the same with the next one, up to four, then press **Open the
comparison**. **Compare** in the top bar leads there too, and its search box adds companies.

You get one column per company, with the latest fiscal year of each: dates and currency, size, accounts,
valuation, profitability, health, growth, scores and ranks. The marks ✓ ! ✗ are the same as [in the
panel](company-panel.md#how-to-read-the-tables).

The address holds the companies, for example `#/compare/VOLV-B.ST,SAP.DE`. Bookmark it or send it. Your browser
also remembers the last ones you picked.

![Four invented companies side by side](../img/ui-compare-dark.png)

### Read it with care

- **Look at the first rows first.** One company may have closed its year in December and another in June. Prices
  can be of different days.
- **Amounts under « Statements » are in each company's own currency**, written after the number. To compare
  sizes, use « Size (EUR) ». Those are converted at the latest exchange rate, not at the one of that year.
- **« assumed »** means that the source did not say the currency of the accounts. crible took the one of the
  stock exchange, which can be wrong.
- **Ranks compare a company with its own peers.** A rank of 70 among European banks and a rank of 60 among
  American software makers cannot be set against each other.
- **Compare companies of the same trade.** The margin of a shop and that of a software maker say little side by
  side.

There is no total and no winner: crible does not say which one is better.

## Next

- [The company panel](company-panel.md) — read one company in full
- [Alerts](../run/alerts.md) — hear about changes without opening the page
- [Smaller Swedish companies](swedish-stocks.md) — a worked example that ends with a watchlist
