// The growth implied by the market value: the arithmetic against a valuation
// written another way, the refusals, and the section of the drawer.

import { fireEvent, render, screen as rtl, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ImpliedGrowth } from "../components/ImpliedGrowth";
import {
  DEFAULT_ASSUMPTIONS,
  loadAssumptions,
  presentValue,
  readInputs,
  saveAssumptions,
  solveGrowth,
} from "../implied-growth";

const KEY = "crible-implied-growth";
const TODAY = new Date("2026-03-10T12:00:00Z");

const LATEST = {
  period: "2025-12-31", market_cap: 2275, ttm_free_cash_flow: 100, free_cash_flow: 80,
  reporting_currency: "USD", currency: "EUR", price_asof: "2026-03-09",
  revenue_cagr_3y: 0.05, net_income_cagr_3y: null, free_cash_flow_growth: -0.12,
};
const PROFILE = { sector: "Industrials", currency: "EUR" };

/** Year after year for 5,000 years: no closed form for the terminal value. */
function forwardValue(cashFlow: number, growth: number, discount: number, terminal: number): number {
  let flow = cashFlow;
  let total = 0;
  for (let year = 1; year <= 5000; year += 1) {
    flow *= 1 + (year <= 10 ? growth : terminal);
    total += flow / (1 + discount) ** year;
  }
  return total;
}

describe("solveGrowth — worked by hand", () => {
  it.each([
    // a flat 100 forever at 10 %: 100 / 0.10
    [1000, 100, 0.1, 0, 0],
    // 2 % forever: 102 / (0.10 - 0.02)
    [1275, 100, 0.1, 0.02, 0.02],
    // growth at the discount rate: ten times 100, then 100 × 1.02 / 0.08
    [2275, 100, 0.1, 0.02, 0.1],
  ])("market value %d, cash flow %d, rates %d and %d", (cap, flow, r, t, expected) => {
    expect(solveGrowth(cap, flow, r, t)).toBeCloseTo(expected, 9);
  });
});

describe("solveGrowth — against the forward valuation", () => {
  const cases = [0.05, 0.08, 0.1, 0.15].flatMap((r) =>
    [-0.02, 0, 0.02, 0.04].flatMap((t) => [-0.3, -0.05, 0, 0.07, 0.2, 0.45].map((g) => [r, t, g] as const)),
  );

  it("values the flows the same way, and finds the growth they were made with", () => {
    for (const [r, t, g] of cases) {
      const value = forwardValue(37, g, r, t);
      expect(presentValue(37, g, r, t) / value).toBeCloseTo(1, 9);
      expect(solveGrowth(value, 37, r, t)).toBeCloseTo(g, 8);
    }
  });

  it("rises with the price and with the discount rate, falls with the cash flow and the terminal growth", () => {
    const growth = (cap: number, flow = 100, r = 0.1, t = 0.02) => solveGrowth(cap, flow, r, t) as number;
    for (let cap = 300; cap < 20_000; cap *= 1.3) {
      expect(growth(cap * 1.3)).toBeGreaterThan(growth(cap));
      expect(growth(cap, 100, 0.11)).toBeGreaterThan(growth(cap));
      expect(growth(cap, 110)).toBeLessThan(growth(cap));
      expect(growth(cap, 100, 0.1, 0.03)).toBeLessThan(growth(cap));
    }
  });

  it("depends on the ratio alone, whatever the unit", () => {
    expect(solveGrowth(2275e9, 100e9, 0.1, 0.02)).toBeCloseTo(0.1, 9);
  });

  it("says which side of the range it is on", () => {
    expect(solveGrowth(1e6, 100, 0.1, 0.02)).toBe("above");
    expect(solveGrowth(50, 100, 0.1, 0.02)).toBe("below");
  });
});

describe("readInputs", () => {
  const read = (latest: object = {}, profile: object = {}) =>
    readInputs({ ...LATEST, ...latest }, { ...PROFILE, ...profile }, TODAY);

  it("takes the last twelve months, or the year without them", () => {
    expect(read()).toMatchObject({ cashFlow: 100, field: "ttm_free_cash_flow", currency: "USD" });
    for (const missing of [null, undefined, Number.NaN]) {
      expect(read({ ttm_free_cash_flow: missing })).toMatchObject({ cashFlow: 80, field: "free_cash_flow" });
    }
  });

  it("does not go back to the year when the last twelve months burn cash", () => {
    expect(read({ ttm_free_cash_flow: -5 })).toMatchObject({ refusal: expect.stringContaining("negative") });
  });

  it.each([
    [{ ttm_free_cash_flow: 0 }, {}, /is zero/],
    [{ ttm_free_cash_flow: null, free_cash_flow: null }, {}, /no free cash flow/],
    [{ market_cap: null }, {}, /no market value/],
    [{ market_cap: 0 }, {}, /no market value/],
    [{ market_cap: 90 }, {}, /under one year/],
    [{ reporting_currency: null }, {}, /currency/],
    [{ currency: null }, { currency: null }, /currency/],
    // the engine did not know it when it priced this row, whatever the universe says since
    [{ currency: null }, { currency: "EUR" }, /currency/],
    [{ price_asof: null }, {}, /date of the price/],
    [{ price_asof: "garbage" }, {}, /date of the price/],
    [{ price_asof: "2062-03-09" }, {}, /2062-03-09, in the future/],
    [{ price_asof: "2026-02-07" }, {}, /2026-02-07, more than 30 days/],
    [{}, { sector: "Financials" }, /Financials/],
    [{}, { sector: "Real Estate" }, /Real Estate/],
    [{ sector: "Financials" }, { sector: null }, /Financials/],
    [{}, { sector: null }, /sector is unknown/],
  ])("refuses %o %o", (latest, profile, reason) => {
    expect(read(latest, profile)).toEqual({ refusal: expect.stringMatching(reason) });
  });

  it("accepts a price of tomorrow, for a clock that is behind", () => {
    expect(read({ price_asof: "2026-03-11" })).toHaveProperty("cashFlow", 100);
  });

  it("accepts a price of 30 days", () => {
    expect(read({ price_asof: "2026-02-08" })).toHaveProperty("cashFlow", 100);
  });
});

describe("assumptions in the browser", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => vi.restoreAllMocks());

  it("come back as saved", () => {
    saveAssumptions({ discount: 8.5, terminal: 0 });
    expect(loadAssumptions()).toEqual({ discount: 8.5, terminal: 0 });
  });

  it.each(["{", "null", "[]", "3", '{"discount":"9"}', '{"discount":1e9,"terminal":null}'])(
    "are the defaults for %s",
    (stored) => {
      localStorage.setItem(KEY, stored);
      expect(loadAssumptions()).toEqual(DEFAULT_ASSUMPTIONS);
    },
  );

  it("do without storage", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(loadAssumptions()).toEqual(DEFAULT_ASSUMPTIONS);
    expect(() => saveAssumptions(DEFAULT_ASSUMPTIONS)).not.toThrow();
  });
});

describe("ImpliedGrowth", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.useFakeTimers({ now: TODAY, toFake: ["Date"] });
  });
  afterEach(() => vi.useRealTimers());

  const show = (latest: object = {}, profile: object = {}) =>
    render(<ImpliedGrowth latest={{ ...LATEST, ...latest }} profile={{ ...PROFILE, ...profile }} />);
  const implied = () => within(rtl.getByRole("row", { name: /implied/ })).getAllByRole("cell")[1].textContent;
  const type = (label: RegExp, value: string) =>
    fireEvent.change(rtl.getByRole("spinbutton", { name: label }), { target: { value } });

  it("shows the implied growth next to the past one, the missing as missing", () => {
    show();
    expect(implied()).toBe("+10.0%");
    expect(rtl.getByRole("row", { name: "Revenue, last 3 fiscal years +5.0%" })).toBeInTheDocument();
    expect(rtl.getByRole("row", { name: "Net income, last 3 fiscal years —" })).toBeInTheDocument();
    expect(rtl.getByRole("row", { name: "Free cash flow, last fiscal year -12.0%" })).toBeInTheDocument();
  });

  it("names the cash flow it used, the currency and the simplification", () => {
    const { container } = show();
    expect(container).toHaveTextContent("Free cash flow 100 USD, last twelve months (ttm_free_cash_flow)");
    expect(container).toHaveTextContent("Market value 2275 USD, price of 2026-03-09");
    expect(container).toHaveTextContent("not the enterprise value");
  });

  it("dates the past growth, which is not that of the last twelve months", () => {
    const { container } = show();
    expect(container).toHaveTextContent("Past growth: fiscal years up to 2025-12-31.");
  });

  it("repeats the terminal growth as typed, not rounded", () => {
    const { container } = show();
    type(/Terminal growth/, "2.25");
    expect(container).toHaveTextContent("then by +2.25% a year");
    type(/Terminal growth/, "-0.04");
    expect(container).toHaveTextContent("then by -0.04% a year");
  });

  it("names the year when there are no last twelve months", () => {
    const { container } = show({ ttm_free_cash_flow: null });
    expect(container).toHaveTextContent("Free cash flow 80 USD, period 2025-12-31 (free_cash_flow)");
  });

  it("follows the assumptions, and keeps them", () => {
    const { unmount } = show({ market_cap: 1000 });
    type(/Terminal growth/, "0");
    expect(implied()).toBe("0.0%");
    unmount();
    show({ market_cap: 1000 });
    expect(implied()).toBe("0.0%");
  });

  it("refuses a terminal growth at the discount rate, and a number out of its limits", () => {
    const { container } = show();
    type(/Discount rate/, "2");
    expect(container).toHaveTextContent("has to be above the terminal growth");
    expect(implied()).toBe("—");
    for (const value of ["", "0", "31"]) {
      type(/Discount rate/, value);
      expect(container).toHaveTextContent("Discount rate: enter a number from 1 to 30.");
      expect(implied()).toBe("—");
    }
    // none of those is what comes back
    expect(loadAssumptions().discount).toBe(2);
  });

  it("does not keep the first digit of a number that is out of its limits", () => {
    saveAssumptions({ discount: 9, terminal: 2 });
    show();
    fireEvent.focus(rtl.getByRole("spinbutton", { name: /Discount rate/ }));
    type(/Discount rate/, "3");
    type(/Discount rate/, "31");
    expect(loadAssumptions().discount).toBe(9);
  });

  it("says so when no growth in the range gives the market value", () => {
    const { container } = show({ market_cap: 1e6 });
    expect(container).toHaveTextContent("more than +50.0% a year for 10 years");
    expect(implied()).toBe("—");
  });

  it("gives the reason alone when the figures do not allow it", () => {
    show({}, { sector: "Financials" });
    expect(rtl.getByText(/Not calculated for Financials/)).toBeInTheDocument();
    expect(rtl.queryByRole("spinbutton")).toBeNull();
    expect(rtl.queryByRole("table")).toBeNull();
  });
});
