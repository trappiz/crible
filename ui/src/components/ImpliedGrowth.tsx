// The growth of free cash flow that today's market value already assumes
// (implied-growth.ts), next to the growth the company had. A calculation on
// the reader's own assumptions: no verdict colour, no threshold.

import { useRef, useState } from "react";
import { formatNumber, formatPercent } from "../format";
import {
  DEFAULT_ASSUMPTIONS,
  GROWTH_YEARS,
  isWithinLimits,
  LIMITS,
  loadAssumptions,
  MAX_GROWTH,
  MIN_GROWTH,
  readInputs,
  saveAssumptions,
  solveGrowth,
  type Assumptions,
  type Inputs,
} from "../implied-growth";

const FIELDS: [keyof Assumptions, string][] = [
  ["discount", "Discount rate"],
  ["terminal", "Terminal growth"],
];

const PAST: [string, string][] = [
  ["Revenue, last 3 fiscal years", "revenue_cagr_3y"],
  ["Net income, last 3 fiscal years", "net_income_cagr_3y"],
  ["Free cash flow, last fiscal year", "free_cash_flow_growth"],
];

function signed(value: unknown): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  const text = formatPercent(value);
  if (Number.parseFloat(text) === 0) return "0.0%";
  return value > 0 ? `+${text}` : text;
}

// an empty field is no number, not zero
const typed = (text: string): number => (text.trim() === "" ? Number.NaN : Number(text));

function solve({ marketCap, cashFlow }: Inputs, { discount, terminal }: Assumptions): number | string {
  for (const [key, label] of FIELDS) {
    if (!isWithinLimits(key, { discount, terminal }[key])) {
      return `${label}: enter a number from ${LIMITS[key].min} to ${LIMITS[key].max}.`;
    }
  }
  if (discount <= terminal) {
    return "Not calculated: the discount rate has to be above the terminal growth.";
  }
  const growth = solveGrowth(marketCap, cashFlow, discount / 100, terminal / 100);
  if (typeof growth === "number") return growth;
  return growth === "above"
    ? `Not calculated: it would take more than ${signed(MAX_GROWTH)} a year for ${GROWTH_YEARS} years.`
    : `Not calculated: the market value is below that of a decline of ${formatPercent(-MIN_GROWTH)} a year.`;
}

export function ImpliedGrowth({
  latest,
  profile,
}: {
  latest: Record<string, unknown>;
  profile: Record<string, unknown>;
}) {
  const inputs = readInputs(latest, profile);
  return (
    <>
      <h3 id="drawer-implied-growth" tabIndex={-1}>Growth implied by the market value</h3>
      {"refusal" in inputs ? (
        <p className="meta">{inputs.refusal}</p>
      ) : (
        <Calculation inputs={inputs} latest={latest} />
      )}
    </>
  );
}

function Calculation({ inputs, latest }: { inputs: Inputs; latest: Record<string, unknown> }) {
  // the text as typed: a half-written number stays in its field
  const [texts, setTexts] = useState(() => {
    const { discount, terminal } = loadAssumptions();
    return { discount: String(discount), terminal: String(terminal) };
  });
  const assumptions = { discount: typed(texts.discount), terminal: typed(texts.terminal) };
  const result = solve(inputs, assumptions);

  // what was kept when the field was entered: « 31 » is refused, and the « 3 » on
  // the way to it is not what the reader chose
  const kept = useRef<Assumptions | null>(null);

  const change = (key: keyof Assumptions, text: string) => {
    setTexts({ ...texts, [key]: text });
    const value = typed(text);
    if (isWithinLimits(key, value)) saveAssumptions({ ...loadAssumptions(), [key]: value });
    else if (kept.current) saveAssumptions(kept.current);
  };

  return (
    <>
      <div className="implied-growth-inputs">
        {FIELDS.map(([key, label]) => (
          <label key={key}>
            {label} (%)
            <input
              type="number"
              min={LIMITS[key].min}
              max={LIMITS[key].max}
              step="any"
              value={texts[key]}
              aria-invalid={!isWithinLimits(key, assumptions[key])}
              onFocus={() => {
                kept.current = loadAssumptions();
              }}
              onChange={(event) => change(key, event.target.value)}
            />
          </label>
        ))}
      </div>
      <p className="implied-growth-result" aria-live="polite">
        {typeof result === "string" ? (
          result
        ) : (
          <>
            At these rates, the discounted free cash flow equals the market value if it changes by{" "}
            <strong>{signed(result)}</strong> a year for {GROWTH_YEARS} years, then by{" "}
            {assumptions.terminal > 0 ? "+" : ""}
            {assumptions.terminal}% a year.
          </>
        )}
      </p>
      <table>
        <thead>
          <tr>
            <th scope="col">growth</th>
            <th scope="col">a year</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Free cash flow, next {GROWTH_YEARS} years (implied)</td>
            <td>{typeof result === "string" ? "—" : signed(result)}</td>
          </tr>
          {PAST.map(([label, field]) => (
            <tr key={field}>
              <td>{label}</td>
              <td>{signed(latest[field])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="meta">
        Market value {formatNumber(inputs.marketCap)} {inputs.currency}, price of {inputs.priceAsof}.
        Free cash flow {formatNumber(inputs.cashFlow)} {inputs.currency},{" "}
        {inputs.field === "ttm_free_cash_flow"
          ? "last twelve months (ttm_free_cash_flow)"
          : `period ${String(latest.period)} (free_cash_flow)`}
        . Past growth: fiscal years up to {String(latest.period)}.
      </p>
      <p className="meta">
        Simplification: free cash flow is taken as what is left to shareholders after interest, so
        it is compared with the market value and not the enterprise value, and changes in debt are
        ignored.
      </p>
      <p className="meta">
        The two rates are assumptions, not data (defaults {DEFAULT_ASSUMPTIONS.discount}% and{" "}
        {DEFAULT_ASSUMPTIONS.terminal}%), and the result moves a lot with them. Arithmetic, not a
        forecast or investment advice.
      </p>
    </>
  );
}
