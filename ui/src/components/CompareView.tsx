// Companies side by side at #/compare/A,B: one column each, the latest fiscal
// period, the drawer's fields and verdicts. The link says what is compared.
// Amounts are in euros or carry their currency, and nothing ranks the columns.

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { MAX_COMPARED } from "../compare-store";
import { company, type CompanyDetail } from "../data";
import { fieldLabel } from "../data/field-catalog";
import { figuresCurrency, GROWTH_FIELDS, hasNoVerdict, KEY_RATIOS, SCORES, Val } from "./CompanyDrawer";
import { STATEMENT_FIELDS } from "./PeriodTable";
import { SearchBox } from "./SearchBox";

interface Props {
  /** every symbol of the link, once each: only the first four are shown */
  symbols: string[];
  onChange: (symbols: string[]) => void;
  /** opened from within the app: the link that led here can be gone */
  takeFocus?: boolean;
  hrefFor: (symbol: string) => string;
}

type Answer =
  | { state: "loading" }
  | { state: "failed"; error: string }
  | { state: "unknown" }
  | { state: "loaded"; detail: CompanyDetail };

const LOADING: Answer = { state: "loading" };

const ratios = (group: string) => KEY_RATIOS.find(([name]) => name === group)?.[1] ?? [];
const latestOf = (detail: CompanyDetail): Record<string, unknown> => detail.periods[0] ?? {};
const text = (value: unknown): string => (value === null || value === undefined || value === "" ? "—" : String(value));

// the universe holds the market cap with its date; the snapshot's copy has none
const cap = ({ profile }: CompanyDetail) => (typeof profile.cap_eur === "number" ? profile : null);

// amounts are in the listing's currency when the statements do not say theirs
const isAssumed = (detail: CompanyDetail) => !latestOf(detail).reporting_currency;

function reportingCurrency(detail: CompanyDetail): string {
  const currency = detail.periods.length ? figuresCurrency(detail) : undefined;
  return currency && isAssumed(detail) ? `${currency}, assumed from the listing` : text(currency);
}

function Amount({ field, detail }: { field: string; detail: CompanyDetail }) {
  const value = latestOf(detail)[field];
  const currency = figuresCurrency(detail) ?? "currency unknown";
  return (
    <>
      <Val column={field} value={value} />
      {Number.isFinite(value) && (
        <span className="meta">{` ${currency}${isAssumed(detail) && figuresCurrency(detail) ? " (assumed)" : ""}`}</span>
      )}
    </>
  );
}

// the dataset converts from the listing's currency when it knows no other
function EuroAmount({ field, detail }: { field: string; detail: CompanyDetail }) {
  const value = latestOf(detail)[field];
  return (
    <>
      <Val column={field} value={value} />
      {Number.isFinite(value) && isAssumed(detail) && (
        <span className="meta">{` (from ${figuresCurrency(detail) ?? "currency unknown"}, assumed)`}</span>
      )}
    </>
  );
}

type Row = [label: string, cell: (detail: CompanyDetail) => ReactNode];

const figure = (field: string): Row => [
  fieldLabel(field),
  (detail) => (
    <Val column={field} value={latestOf(detail)[field]} plain={hasNoVerdict(latestOf(detail), field)} />
  ),
];

const GROUPS: [string, Row[]][] = [
  ["Dates and currency", [
    ["Fiscal period", (d) => text(latestOf(d).period)],
    ["Price date", (d) => text(latestOf(d).price_asof)],
    ["Market cap date", (d) => text(cap(d)?.cap_asof)],
    ["Reporting currency", reportingCurrency],
  ]],
  ["Size (EUR)", [
    [fieldLabel("cap_eur"), (d) => <Val column="cap_eur" value={(cap(d) ?? latestOf(d)).cap_eur} />],
    ...["revenue_eur", "net_income_eur", "total_assets_eur", "total_equity_eur"].map((field): Row => [
      fieldLabel(field),
      (d) => <EuroAmount field={field} detail={d} />,
    ]),
  ]],
  ["Statements, each in its reporting currency", STATEMENT_FIELDS.map((field): Row => [
    fieldLabel(field),
    (d) => <Amount field={field} detail={d} />,
  ])],
  // the market cap is above, in euros
  ["Valuation", ratios("Valuation").filter((field) => field !== "market_cap").map(figure)],
  ["Profitability", ratios("Profitability").map(figure)],
  ["Health", ratios("Balance").map(figure)],
  ["Growth (YoY)", GROWTH_FIELDS.map(figure)],
  ["Scores", SCORES.map(([, column]) => figure(column))],
  ["Ranks", [
    ...["composite_rank", "quality_rank", "value_rank", "momentum_rank", "magic_formula_rank"].map(figure),
    [fieldLabel("rank_peer_group"), (d) => text(latestOf(d).rank_peer_group)],
  ]],
];

function columnNote(answer: Answer): string {
  if (answer.state === "loading") return "loading…";
  if (answer.state === "failed") return "not loaded";
  if (answer.state === "unknown") return "not in the universe";
  const name = text(answer.detail.profile.name);
  return answer.detail.periods.length ? name : `${name} · no figures in the dataset`;
}

export function CompareView({ symbols, onChange, hrefFor, takeFocus = false }: Props) {
  const shown = symbols.slice(0, MAX_COMPARED);
  // a Map: a symbol comes from the link and can be "constructor"
  const [answers, setAnswers] = useState<ReadonlyMap<string, Answer>>(new Map());
  const asked = useRef(new Set<string>());
  const headingRef = useRef<HTMLHeadingElement>(null);
  const edited = useRef(takeFocus);

  const load = useCallback((symbol: string) => {
    const set = (answer: Answer) => setAnswers((prev) => new Map(prev).set(symbol, answer));
    asked.current.add(symbol);
    set(LOADING);
    company(symbol).then(
      (detail) => set(detail ? { state: "loaded", detail } : { state: "unknown" }),
      (err: unknown) => set({ state: "failed", error: err instanceof Error ? err.message : String(err) }),
    );
  }, []);

  // each company is asked for once: adding one does not read the others again
  const key = shown.map(encodeURIComponent).join(",");
  useEffect(() => {
    for (const symbol of shown) if (!asked.current.has(symbol)) load(symbol);
    // the control that was used can be gone (its company removed, the fourth
    // added, the drawer closed)
    if (edited.current && (!document.activeElement || document.activeElement === document.body)) {
      headingRef.current?.focus();
    }
    edited.current = false;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, load]);

  const change = (next: string[]) => {
    edited.current = true;
    onChange(next);
  };

  const columns = shown.map((symbol) => ({ symbol, answer: answers.get(symbol) ?? LOADING }));

  return (
    <section className="view compare-view">
      <h2 ref={headingRef} tabIndex={-1}>Compare</h2>
      {shown.length === 0 ? (
        <p className="teach">
          Nothing to compare yet. Open a company and press Compare, or find one here. The address of this page
          holds the companies: it can be bookmarked and shared.
        </p>
      ) : (
        <ul className="compare-tray" aria-label="Compared companies">
          {columns.map(({ symbol, answer }) => (
            <li key={symbol}>
              <span>{symbol}</span>
              {answer.state === "failed" && (
                <>
                  <span role="alert">
                    Could not load {symbol}: {answer.error}
                  </span>
                  <button
                    aria-label={`Retry ${symbol}`}
                    onClick={() => {
                      headingRef.current?.focus(); // this button goes away
                      load(symbol);
                    }}
                  >
                    Retry
                  </button>
                </>
              )}
              <button
                aria-label={`Remove ${symbol}`}
                onClick={() => change(symbols.filter((other) => other !== symbol))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="compare-add">
        {shown.length < MAX_COMPARED && (
          <SearchBox
            id="compare-search"
            label="Add a company to the comparison"
            placeholder="Add a company…"
            onPick={(symbol) => {
              if (!shown.includes(symbol)) change([...shown, symbol]);
            }}
          />
        )}
        <span className="meta" role="status">
          {symbols.length > shown.length
            ? `The first ${MAX_COMPARED} of the ${symbols.length} companies in the link are shown.`
            : `${shown.length} of ${MAX_COMPARED} companies`}
        </span>
      </div>
      {shown.length > 0 && (
        <>
          <div className="compare-scroll" role="region" aria-label="Comparison table" tabIndex={0}>
            <table className="compare">
              <caption>Companies side by side, latest fiscal period of each</caption>
              <thead>
                <tr>
                  <th scope="col">Field</th>
                  {columns.map(({ symbol, answer }) => (
                    <th scope="col" key={symbol}>
                      <a href={hrefFor(symbol)}>{symbol}</a>
                      <span className="compare-name">{columnNote(answer)}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              {GROUPS.map(([group, rows]) => (
                <tbody key={group}>
                  <tr>
                    <th scope="rowgroup" colSpan={columns.length + 1}>
                      <span className="compare-group">{group}</span>
                    </th>
                  </tr>
                  {rows.map(([label, cell]) => (
                    <tr key={label}>
                      <th scope="row">{label}</th>
                      {columns.map(({ symbol, answer }) => (
                        // blank without an answer: "—" says that a figure is missing
                        <td key={symbol}>{answer.state === "loaded" ? cell(answer.detail) : null}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              ))}
            </table>
          </div>
          <p className="meta compare-notes">
            — is a missing figure. Statements in EUR are converted at the latest ECB rate, not at that of their
            fiscal period. Fiscal periods and price dates can differ between columns. Ranks go from 0 to
            100 and average percentiles within the company's own peer group: across two groups they do not
            compare. ✓ ✗ ! are published thresholds, as in the company panel: not investment advice.
          </p>
        </>
      )}
    </section>
  );
}
