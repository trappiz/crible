// The invest signal — ONE deterministic tier derived from the same verdict
// table as the family counters: a distress-model red flag vetoes alone, two
// soft fails veto together, favorable needs a clean sheet + 8 decidable checks +
// pass share + composite gate and no known loss. Thin data, Financials and Real
// Estate are not rated.

import { render, screen as rtl } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { investVerdict, SynthesisBlock } from "../components/SynthesisBlock";
import { ENUM_VALUES } from "../data/field-catalog";
import golden from "../signal-golden.json";

// clean sheet: 11 goods, 1 mid-band (fcf_conversion), 1 missing (ncav)
const STRONG = {
  piotroski_f: 8, altman_z: 4.1, beneish_m: -2.6, zmijewski_score: -1.5,
  ohlson_o: -2.0, montier_c: 1, dechow_f: 0.4,
  graham_margin_of_safety: 0.25, ncav_to_market_cap: null, peg_ratio: 0.8,
  fcf_conversion: 1.2, dividend_coverage: 2.5, rule_of_40: 0.5,
  composite_rank: 82, net_income: 1000, sector: "Industrials",
};

describe("investVerdict", () => {
  it("a clean sheet with a strong composite is favorable", () => {
    const verdict = investVerdict(STRONG);
    expect(verdict.signal).toBe("favorable");
    expect(verdict.reason).toBe("11/12 checks pass, no red flag, composite 82");
  });

  it("stays favorable when the composite rank is missing — never imputed", () => {
    expect(investVerdict({ ...STRONG, composite_rank: null }).signal).toBe("favorable");
  });

  it("one distress-model red flag vetoes alone", () => {
    const verdict = investVerdict({ ...STRONG, altman_z: 1.2 });
    expect(verdict.signal).toBe("unfavorable");
    expect(verdict.reason).toContain("altman_z");
  });

  it("two soft fails veto together", () => {
    const verdict = investVerdict({
      ...STRONG,
      dividend_coverage: 0.5,
      graham_margin_of_safety: -0.2,
    });
    expect(verdict.signal).toBe("unfavorable");
    expect(verdict.reason).toBe("2 failed checks of 12");
  });

  it("one soft fail is mixed, not unfavorable", () => {
    expect(investVerdict({ ...STRONG, dividend_coverage: 0.5 }).signal).toBe("mixed");
  });

  it("two warnings break the clean sheet — mixed", () => {
    expect(investVerdict({ ...STRONG, beneish_m: -1.0, dechow_f: 2.0 }).signal).toBe("mixed");
  });

  it("a weak composite blocks favorable even with a clean sheet", () => {
    expect(investVerdict({ ...STRONG, composite_rank: 30 }).signal).toBe("mixed");
  });

  it("thin data is never called — not rated below five decidable checks", () => {
    const verdict = investVerdict({ piotroski_f: 8 });
    expect(verdict.signal).toBe("not_rated");
    expect(verdict.reason).toContain("only 1 checks decidable");
  });
});

const EIGHT_CHECKS = { ohlson_o: null, montier_c: null, dechow_f: null, peg_ratio: null };

describe("what favorable asks for", () => {
  it.each([
    { name: "a loss last year", change: { net_income: -5 }, signal: "mixed", says: "loss-making" },
    { name: "a loss over the last twelve months", change: { ttm_net_income: -900 }, signal: "mixed", says: "loss-making" },
    { name: "a loss last year, a profit since", change: { net_income: -5, ttm_net_income: 900 }, signal: "mixed", says: "loss-making" },
    { name: "zero income is not a loss", change: { net_income: 0, ttm_net_income: 0 }, signal: "favorable", says: "no red flag" },
    { name: "an unknown income does not block", change: { net_income: null }, signal: "favorable", says: "no red flag" },
    { name: "eight checks", change: EIGHT_CHECKS, signal: "favorable", says: "checks pass" },
    { name: "seven checks", change: { ...EIGHT_CHECKS, beneish_m: null }, signal: "mixed", says: "favorable needs 8 checks" },
  ])("$name → $signal", ({ change, signal, says }) => {
    const verdict = investVerdict({ ...STRONG, ...change });
    expect(verdict.signal).toBe(signal);
    expect(verdict.reason).toContain(says);
  });
});

// the same cases run against src/crible/signal.py (tests/test_signal.py)
describe("signal-golden.json", () => {
  it.each(golden.cases)("$name → $signal", ({ change, signal }) => {
    expect(investVerdict({ ...golden.base, ...change }).signal).toBe(signal);
  });

  it("has every value the query builder offers, and no other", () => {
    expect([...new Set(golden.cases.map((c) => c.signal))].sort()).toEqual([...ENUM_VALUES.invest_signal].sort());
  });

  it.each([Infinity, -Infinity])("%s is a missing value", (altman_z) => {
    expect(investVerdict({ ...golden.base, altman_z }).signal).toBe("mixed");
  });

  it.each([
    { change: { composite_rank: null }, reason: "8/13 checks pass, no red flag" },
    { change: { dividend_coverage: 0.5 }, reason: "7 pass · 1 fail · 0 warn of 13 checks" },
    { change: { ...EIGHT_CHECKS, ncav_to_market_cap: null, dividend_coverage: 0.5 }, reason: "5 pass · 1 fail · 0 warn of 8 checks" },
  ])("says no more than it knows: $reason", ({ change, reason }) => {
    expect(investVerdict({ ...golden.base, ...change }).reason).toBe(reason);
  });
});

describe("the sector", () => {
  it.each(["Financials", "Real Estate"])("%s is not rated: the distress models are not made for it", (sector) => {
    const verdict = investVerdict({ ...STRONG, sector, altman_z: 0.5 });
    expect(verdict.signal).toBe("not_rated");
    expect(verdict.reason).toContain(`the distress models are not made for ${sector.toLowerCase()}`);
  });

  it.each([
    { change: {}, signal: "favorable" },
    { change: { composite_rank: 30 }, signal: "mixed" },
    { change: { altman_z: 1.2 }, signal: "unfavorable" },
    { change: { dividend_coverage: 0.5, graham_margin_of_safety: -0.2 }, signal: "unfavorable" },
  ])("unknown: still rated $signal, and says so", ({ change, signal }) => {
    const verdict = investVerdict({ ...STRONG, ...change, sector: null });
    expect(verdict.signal).toBe(signal);
    expect(verdict.reason).toContain("sector unknown");
  });
});

describe("SynthesisBlock invest badge", () => {
  it("renders the tier badge with its reason and the advice disclaimer", () => {
    const { container } = render(<SynthesisBlock latest={STRONG} periods={[STRONG]} />);
    expect(rtl.getByText(/Invest signal: Favorable/)).toBeInTheDocument();
    expect(container.querySelector(".invest-signal")?.className).toContain("invest-favorable");
    expect(rtl.getByText(/not investment advice/)).toBeInTheDocument();
  });

  it("flips to unfavorable when a distress model fires", () => {
    render(<SynthesisBlock latest={{ ...STRONG, altman_z: 1.2 }} periods={[STRONG]} />);
    expect(rtl.getByText(/Invest signal: Unfavorable/)).toBeInTheDocument();
  });

  it("a bank is not rated, and the distress models are neither counted nor flagged", () => {
    const bank = {
      ...STRONG, sector: "Financials",
      altman_z: 0.5, zmijewski_score: 1, ohlson_o: null, dividend_coverage: 0.5,
    };
    const { container } = render(<SynthesisBlock latest={bank} periods={[bank]} />);
    expect(rtl.getByText(/Invest signal: Not rated/)).toBeInTheDocument();
    expect(container.querySelector(".invest-signal")?.className).toContain("invest-not_rated");
    const solvency = rtl.getByText("Solvency & forensics").parentElement;
    expect(solvency).toHaveTextContent("4 ✓0 ✗0 !0 — · of 4");
    // the other checks still speak
    const attention = [...container.querySelectorAll(".attention-list li")].map((li) => li.textContent);
    expect(attention).toHaveLength(1);
    expect(attention[0]).toContain("dividend not covered by earnings");
  });
});
