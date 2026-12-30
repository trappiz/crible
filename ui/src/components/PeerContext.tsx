// Where the company sits among its region × sector peers, from /api/stats.
// Only ratios: they compare across currencies, an amount does not. The engine
// already leaves out a multiple over a loss or a negative equity, so no
// sign-flipped value takes a place in the ranking.
// Absent when there is nothing to place: no peer group of its own, an error,
// or the static site (no such endpoint).

import { useEffect, useState } from "react";
import { peerStats, type PeerField, type PeerStats } from "../data";
import { fieldLabel } from "../data/field-catalog";
import { formatCell } from "../format";

// need a share price, so they are as old as each company's last close
const PRICED = ["price_to_earnings_ratio", "price_to_book_ratio", "ev_to_ebitda_ratio"];
export const PEER_FIELDS = [
  ...PRICED,
  "gross_margin", "operating_margin", "net_profit_margin",
  "return_on_equity", "roic",
  "debt_to_equity_ratio", "net_debt_to_ebitda_ratio",
  "revenue_growth",
];
// a median of fewer says nothing — MIN_PEERS of compute/ranks.py, per figure
const MIN_PEERS = 5;

const placed = (f: PeerField): boolean => f.n >= MIN_PEERS && f.value !== null && f.percentile !== null;

// rounded, but 0 and 100 only when no one, or everyone, is on that side
function place(percentile: number): string {
  if (percentile > 0 && percentile < 0.5) return "<1";
  if (percentile < 100 && percentile >= 99.5) return ">99";
  return String(Math.round(percentile));
}

export function PeerContext({ symbol, priceAsof }: { symbol: string; priceAsof: string | null }) {
  const [stats, setStats] = useState<PeerStats | null>(null);

  useEffect(() => {
    let live = true;
    setStats(null);
    peerStats(symbol, PEER_FIELDS)
      .then((next) => live && setStats(next))
      .catch(() => live && setStats(null));
    return () => {
      live = false;
    };
  }, [symbol]);

  // the symbol check covers the render before the effect clears the old answer
  if (!stats || stats.symbol !== symbol || stats.group.basis !== "region×sector") return null;
  const rows = PEER_FIELDS.flatMap((name) => (stats.fields[name] ? [{ name, field: stats.fields[name] }] : []));
  if (!rows.some(({ field }) => placed(field))) return null;

  const { region, sector, rows: size, listings } = stats.group;
  const multiples = rows.filter(({ name }) => PRICED.includes(name)).map(({ field }) => field);
  const ownPrice = multiples.some((f) => f.value !== null);
  const priced = ownPrice || multiples.some((f) => f.n >= MIN_PEERS && f.median !== null);

  return (
    <section aria-labelledby="drawer-peers">
      <h3 id="drawer-peers" tabIndex={-1}>Among its peers</h3>
      <p className="meta">
        {region} × {sector} · {size} {listings === "main" ? "companies" : "listings"}
      </p>
      <table className="peers">
        <thead>
          <tr>
            <th scope="col">figure</th>
            <th scope="col">value</th>
            <th scope="col">median</th>
            <th scope="col">percentile</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ name, field }) => (
            <tr key={name}>
              <th scope="row">
                {fieldLabel(name)} <span className="meta">n={field.n}</span>
              </th>
              <td>{formatCell(name, field.value).text}</td>
              <td>{formatCell(name, field.n >= MIN_PEERS ? field.median : null).text}</td>
              <td className="peer-place">
                {placed(field) ? (
                  <>
                    <svg width="48" height="10" aria-hidden="true">
                      <line className="peer-track" x1="0" x2="100%" y1="5" y2="5" />
                      <line className="peer-middle" x1="50%" x2="50%" y1="2" y2="8" />
                      <line className="peer-mark" x1={`${field.percentile}%`} x2={`${field.percentile}%`} y1="0" y2="10" />
                    </svg>
                    <span>{place(field.percentile as number)}</span>
                  </>
                ) : (
                  "—"
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="meta table-note">
        n: how many of the group have the figure. Percentile: the share of those n with a lower
        one, ties counting half. It says where the company sits, not whether that is good. The
        Value rank counts a lower P/B as better, and the indicator guide a higher ROIC. Each
        company&apos;s latest fiscal year on file, which can be an old one; year-ends differ.
        {priced &&
          ` Multiples use each company's last published close${ownPrice && priceAsof ? ` (here ${priceAsof})` : ""}.`}
      </p>
    </section>
  );
}
