// Reverse discounted cash flow: the yearly growth of free cash flow over ten
// years at which the discounted flows are worth today's market value. Pure
// arithmetic on the latest period of one company; nothing here is a forecast.
//
// Free cash flow is operating cash flow less capital expenditure
// (compute/canonical.py), after the interest paid and before what is borrowed
// or repaid: it belongs to the shareholders, so it is set against the market
// value and not the enterprise value, which would count the debt twice.

export const GROWTH_YEARS = 10;
export const MIN_GROWTH = -0.5;
export const MAX_GROWTH = 0.5;
/** The age from which the status counts a market value as stale too
 *  (`cap_stale_30d`, ingest/service.py). */
export const MAX_PRICE_AGE_DAYS = 30;

/** Both in percent, as typed. */
export interface Assumptions {
  discount: number;
  terminal: number;
}

export const DEFAULT_ASSUMPTIONS: Assumptions = { discount: 10, terminal: 2 };
export const LIMITS: Record<keyof Assumptions, { min: number; max: number }> = {
  discount: { min: 1, max: 30 },
  terminal: { min: -5, max: 10 },
};

export function isWithinLimits(key: keyof Assumptions, value: unknown): value is number {
  return typeof value === "number" && value >= LIMITS[key].min && value <= LIMITS[key].max;
}

/** What the flows are worth today: `years` of `growth` from `cashFlow`, then
 *  `terminal` forever. Rates are fractions; `discount` is above `terminal`. */
export function presentValue(
  cashFlow: number,
  growth: number,
  discount: number,
  terminal: number,
  years = GROWTH_YEARS,
): number {
  const ratio = (1 + growth) / (1 + discount);
  let factor = 1;
  let sum = 0;
  for (let year = 1; year <= years; year += 1) {
    factor *= ratio;
    sum += factor;
  }
  return cashFlow * (sum + (factor * (1 + terminal)) / (discount - terminal));
}

/** The growth that gives `marketCap`, or the side of the range it is on. The
 *  value rises with the growth, so there is one at most. */
export function solveGrowth(
  marketCap: number,
  cashFlow: number,
  discount: number,
  terminal: number,
): number | "below" | "above" {
  const value = (growth: number) => presentValue(cashFlow, growth, discount, terminal);
  if (marketCap < value(MIN_GROWTH)) return "below";
  if (marketCap > value(MAX_GROWTH)) return "above";
  let low = MIN_GROWTH;
  let high = MAX_GROWTH;
  for (let step = 0; step < 60; step += 1) {
    const middle = (low + high) / 2;
    if (value(middle) < marketCap) low = middle;
    else high = middle;
  }
  return (low + high) / 2;
}

export type CashFlowField = "ttm_free_cash_flow" | "free_cash_flow";

export interface Inputs {
  marketCap: number;
  cashFlow: number;
  field: CashFlowField;
  /** of the market value and of the cash flow */
  currency: string;
  priceAsof: string;
}

const text = (value: unknown): string => (typeof value === "string" ? value.trim() : "");
const finite = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value);

function ageInDays(date: string, today: Date): number {
  return (Date.parse(today.toISOString().slice(0, 10)) - Date.parse(date.slice(0, 10))) / 86_400_000;
}

/** The figures of the latest period, or why there is no calculation. */
export function readInputs(
  latest: Record<string, unknown>,
  profile: Record<string, unknown>,
  today = new Date(),
): Inputs | { refusal: string } {
  const sector = text(profile.sector) || text(latest.sector);
  if (/^(financial|real estate)/i.test(sector)) {
    return { refusal: `Not calculated for ${sector}: free cash flow does not describe such a company.` };
  }
  if (!sector) {
    return { refusal: "Not calculated: the sector is unknown, and the method does not suit banks, insurers or real estate." };
  }
  const marketCap = latest.market_cap;
  if (!finite(marketCap) || marketCap <= 0) return { refusal: "Not calculated: no market value." };
  // the engine converts the price into the statements' currency, but takes it as
  // it is when it does not know one of the two (price_factor, providers/fx.py).
  // The row says what it knew: the profile can be more recent
  const currency = text(latest.reporting_currency);
  if (!currency || !text(latest.currency)) {
    return {
      refusal:
        "Not calculated: the currency of the statements or of the price is unknown, so the two may not be comparable.",
    };
  }
  const priceAsof = text(latest.price_asof).slice(0, 10);
  const age = ageInDays(priceAsof, today);
  if (Number.isNaN(age)) return { refusal: "Not calculated: the date of the price is unknown." };
  // a day of margin: the clock of the reader can be behind
  if (age < -1) return { refusal: `Not calculated: the price is dated ${priceAsof}, in the future.` };
  if (age > MAX_PRICE_AGE_DAYS) {
    return {
      refusal: `Not calculated: the price is from ${priceAsof}, more than ${MAX_PRICE_AGE_DAYS} days ago.`,
    };
  }
  // a negative last twelve months is the answer, not a reason to take the year before
  const field: CashFlowField = finite(latest.ttm_free_cash_flow) ? "ttm_free_cash_flow" : "free_cash_flow";
  const cashFlow = latest[field];
  if (!finite(cashFlow)) return { refusal: "Not calculated: no free cash flow." };
  if (cashFlow <= 0) {
    return {
      refusal: `Not calculated: free cash flow is ${cashFlow < 0 ? "negative" : "zero"}, and growth from there has no meaning.`,
    };
  }
  // like ev_to_fcf at or below 1 (compute/extras.py): a unit or currency mismatch
  if (marketCap <= cashFlow) {
    return {
      refusal: "Not calculated: the market value is under one year of free cash flow, which points to an error in the data.",
    };
  }
  return { marketCap, cashFlow, field, currency, priceAsof };
}

const KEY = "crible-implied-growth";

export function loadAssumptions(): Assumptions {
  try {
    const stored = JSON.parse(window.localStorage.getItem(KEY) ?? "{}") as Partial<Assumptions> | null;
    const read = (key: keyof Assumptions) => {
      const value = stored?.[key];
      return isWithinLimits(key, value) ? value : DEFAULT_ASSUMPTIONS[key];
    };
    return { discount: read("discount"), terminal: read("terminal") };
  } catch {
    /* storage unavailable or garbage — defaults */
    return { ...DEFAULT_ASSUMPTIONS };
  }
}

export function saveAssumptions(assumptions: Assumptions): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(assumptions));
  } catch {
    /* non-persistent is fine */
  }
}
