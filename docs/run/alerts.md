[Docs home](../README.md) › Running crible

# Alerts

Get a message when a company enters or leaves one of your screens.

`crible alert` runs a filter, compares the result with that of its last run, and says what changed. You put it on
a timer, and it sends the message to your phone, with [ntfy](https://ntfy.sh) for example. There is no button for it
in the web page.

## Try it

```bash
crible alert swedish-value "piotroski_f >= 7 AND country = 'SE'" --dry-run
```

`swedish-value` is the name of the alert. You choose it, and each alert needs its own. The message looks like
this, with made-up companies:

```
swedish-value: 14 companies match
New:
+ Example Industri AB (EXI-B.ST)
No longer matching:
- Exempel Teknik AB (EXT.ST)
```

`--dry-run` only shows it: nothing is sent and nothing is remembered. **Every run without it is remembered**, even
one that sends nothing. So use `--dry-run` to look at an alert that runs on a timer, or that timer will have no
news to tell.

## Send it to your phone

1. Install the ntfy app and subscribe to a topic. **Pick a long name that nobody can guess**: on the public
   server, whoever knows the name can read the messages.
2. Give the address to crible:

   ```bash
   crible alert swedish-value "piotroski_f >= 7 AND country = 'SE'" --url https://ntfy.sh/your-long-topic
   ```

The first run sends the companies that match now, 20 names at most. Later runs send a message only when something
changed.

`CRIBLE_ALERT_URL` does the same as `--url` and keeps the address out of the command. For an ntfy server that asks
for a login, write it into the address: `https://user:password@ntfy.example.com/topic`.

The message is plain text. ntfy takes it. A chat webhook that wants JSON, such as those of Slack and Discord,
refuses it.

## Put it on a timer

After the data is refreshed, or there is nothing new to tell.

```bash
# in your crontab: every weekday at 7:30
30 7 * * 1-5 crible --data-dir ~/.crible-data alert swedish-value "piotroski_f >= 7 AND country = 'SE'" --url https://ntfy.sh/your-long-topic
```

With Docker, the timer of your machine runs it in the container:

```bash
# in your crontab, from the folder of docker-compose.yml
30 7 * * 1-5 cd ~/crible && docker compose exec -T api crible alert swedish-value "piotroski_f >= 7 AND country = 'SE'" --url https://ntfy.sh/your-long-topic
```

On Kubernetes, the chart does it: [An alert every morning](kubernetes.md#an-alert-every-morning).

## What to watch

- **Any [filter](../guide/screening.md)**, or a [ready-made screen](../guide/presets.md):

  ```bash
  crible alert quality --preset quality
  ```

- **A limit that you set for one company**:

  ```bash
  crible alert volvo-cheap "symbol = 'VOLV-B.ST' AND price_to_earnings_ratio < 12" --listings all
  ```

- **Your watchlist.** It lives in your browser, and an alert cannot see it. Press **Watchlist** on the page, copy
  the filter `symbol IN (…)`, and add what you wait for. When you add a company to the list, change the alert too.

  ```bash
  crible alert my-list "symbol IN ('VOLV-B.ST','SAP.DE') AND altman_z < 1.81" --listings all
  ```

`--listings all` matters when you name symbols: without it, a listing that is not the company's [main
one](../guide/screening.md#one-row-per-company) is never found.

Do not choose limits that a company crosses back and forth every day. `price_to_earnings_ratio < 15` is noisier than
`piotroski_f >= 7`, which only moves with new accounts.

## What it does not do

- **It does not follow a price live.** It sees what is in the dataset, so once a day at best.
- **It does not fetch data.** With old data it finds nothing new, and says nothing about it. If you hear nothing
  for weeks, look at `crible status`.
- **It does not say why** a company came or left. A figure that became unknown makes it leave too.
- **It does not tell you when it fails.** The command ends with an error, which your timer has to show you. A
  message that could not be sent is not lost: the next run tries again.
- **It follows 10,000 companies at most.** With more, it asks you for a stricter filter.

## Good to know

- Another filter under the same name starts over: the next message is that of a first run.
- When the main listing of a company moves to another exchange, crible knows it by its name and stays quiet. If the
  name changed as well, you see one new and one gone.
- What an alert remembers is in the folder `alerts` of the data directory. `crible bootstrap --force` keeps it.
  `crible clean` deletes it.
- To stop an alert, take it off your timer. To make it forget, delete its file there.

## Next

- [Keep the data fresh](keeping-data-fresh.md) — so that there is something to tell
- [Watchlist and comparison](../guide/watchlist-and-compare.md)
- [Smaller Swedish companies](../guide/swedish-stocks.md) — a filter worth an alert
