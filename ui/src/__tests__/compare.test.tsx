// Companies side by side: one column each, the drawer's own fields and
// verdicts. An amount is in euros or carries its currency, a figure that is not
// there stays missing, and one failed request leaves the others on screen.

import { act, fireEvent, render, screen as rtl, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { COMPARE_KEY } from "../compare-store";
import type { CompanyDetail } from "../data/types";

const VOLVO: CompanyDetail = {
  profile: { symbol: "VOLV-B.ST", name: "Volvo", currency: "SEK", cap_eur: 50e9, cap_asof: "2026-07-01" },
  periods: [
    {
      period: "2025-12-31", price_asof: "2026-07-10", reporting_currency: "SEK", currency: "SEK",
      revenue: 480e9, revenue_eur: 43e9, market_cap: 550e9, free_cash_flow: -2e9, piotroski_f: 8,
      price_to_earnings_ratio: 14.5, revenue_growth: -0.08, composite_rank: 71, rank_peer_group: "europe×Industrials",
    },
    { period: "2024-12-31", revenue: 527e9, piotroski_f: 2 },
  ],
};
const SAP: CompanyDetail = {
  profile: { symbol: "SAP.DE", name: "SAP", currency: "EUR", cap_eur: 200e9, cap_asof: "2026-07-09" },
  periods: [
    {
      period: "2025-09-30", price_asof: "2026-07-08", reporting_currency: "EUR", currency: "EUR",
      revenue: 36e9, revenue_eur: 36e9, free_cash_flow: 7e9, piotroski_f: 3, price_to_earnings_ratio: null,
      composite_rank: 55, rank_peer_group: "global",
    },
  ],
};

let companies: Record<string, CompanyDetail | number>;
const asked: string[] = [];

beforeEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
  window.location.hash = "";
  asked.length = 0;
  companies = { "VOLV-B.ST": VOLVO, "SAP.DE": SAP };
  const answer = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const path = String(url).split("?")[0];
      if (path.startsWith("/api/company/")) {
        const symbol = decodeURIComponent(path.slice("/api/company/".length));
        asked.push(symbol);
        const found = Object.hasOwn(companies, symbol) ? companies[symbol] : 404;
        return typeof found === "number" ? answer({ detail: "boom" }, found) : answer(found);
      }
      if (path === "/api/screen") {
        return answer({ rows: [{ symbol: "AIR.PA", name: "Airbus" }], total: 1, page: 1, tookMs: 1 });
      }
      if (path === "/api/search") return answer([{ symbol: "SAP.DE", name: "SAP", country: "DE", sector: null }]);
      if (path === "/api/status") return answer({ universe: 8, snapshot: true, ingest: {} });
      return answer([]);
    }),
  );
});

const go = (hash: string) => act(async () => {
  window.location.hash = hash;
  window.dispatchEvent(new HashChangeEvent("hashchange"));
});
const open = async (hash: string) => {
  window.location.hash = hash;
  render(<App />);
  await act(async () => {});
};
const table = () => rtl.getByRole("table", { name: /companies side by side/i });
/** The texts of a row's cells, one per company. */
const row = (name: string) =>
  within(within(table()).getByRole("rowheader", { name }).closest("tr")!)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);

describe("the comparison view", () => {
  it("shows one column per company, in the order of the link", async () => {
    await open("#/compare/VOLV-B.ST,SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    const heads = within(table()).getAllByRole("columnheader").map((th) => th.textContent);
    expect(heads[1]).toMatch(/VOLV-B\.ST.*Volvo/);
    expect(heads[2]).toMatch(/SAP\.DE.*SAP/);
    expect(row("Fiscal period")).toEqual(["2025-12-31", "2025-09-30"]);
    expect(row("Price date")).toEqual(["2026-07-10", "2026-07-08"]);
    // the census has a date of its own
    expect(row("Market cap date")).toEqual(["2026-07-01", "2026-07-09"]);
  });

  it("groups the rows and scrolls in a region of its own", async () => {
    await open("#/compare/VOLV-B.ST,SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    const groups = Array.from(table().querySelectorAll('th[scope="rowgroup"]')).map((th) => th.textContent);
    expect(groups).toEqual([
      "Dates and currency", "Size (EUR)", "Statements, each in its reporting currency", "Valuation",
      "Profitability", "Health", "Growth (YoY)", "Scores", "Ranks",
    ]);
    const region = rtl.getByRole("region", { name: /comparison table/i });
    expect(region).toContainElement(table());
    expect(region).toHaveAttribute("tabindex", "0");
  });

  it("never puts two currencies side by side without their codes", async () => {
    await open("#/compare/VOLV-B.ST,SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    expect(row("Market cap (EUR)")).toEqual(["50.00B", "200.00B"]);
    expect(row("Revenue (EUR)")).toEqual(["43.00B", "36.00B"]);
    expect(row("Revenue")).toEqual(["480.00B SEK", "36.00B EUR"]);
    expect(row("Free cash flow")).toEqual(["-2.00B SEK", "7.00B EUR"]);
    // the market cap in the reporting currency is left out: the EUR one compares
    expect(within(table()).queryByRole("rowheader", { name: "Market cap" })).not.toBeInTheDocument();
  });

  it("says when the reporting currency is only assumed", async () => {
    companies["SAP.DE"] = {
      profile: { symbol: "SAP.DE", currency: "GBp" },
      periods: [{ period: "2025-12-31", revenue: 1e9, reporting_currency: null }],
    };
    await open("#/compare/SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    expect(row("Reporting currency")).toEqual(["GBP, assumed from the listing"]);
    expect(row("Revenue")).toEqual(["1.00B GBP (assumed)"]);
  });

  it("shows the latest period with the shared verdicts, and missing as missing", async () => {
    await open("#/compare/VOLV-B.ST,SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    expect(row("Piotroski F")).toEqual(["8 ✓", "3 ✗"]);
    expect(row("P/E")).toEqual(["14.500", "—"]);
    expect(row("Revenue growth (YoY)")).toEqual(["-0.080", "—"]);
    expect(row("Rank peer group")).toEqual(["europe×Industrials", "global"]);
    expect(rtl.getByText(/across two groups they do not compare/)).toBeInTheDocument();
  });

  it("gives a bank the figures of the distress models without a verdict", async () => {
    const withSector = (from: CompanyDetail, sector: string) => ({
      ...from, periods: [{ ...from.periods[0], sector, altman_z: 0.5 }],
    });
    companies = { "VOLV-B.ST": withSector(VOLVO, "Industrials"), "SAP.DE": withSector(SAP, "Financials") };
    await open("#/compare/VOLV-B.ST,SAP.DE");
    const cells = within(within(table()).getByRole("rowheader", { name: "Altman Z" }).closest("tr")!).getAllByRole("cell");
    expect(cells.map((cell) => cell.querySelector(".num-bad") !== null)).toEqual([true, false]);
    expect(cells[1]).toHaveTextContent("0.500");
  });

  it("keeps the other columns when one request fails, and tries that one again", async () => {
    companies["SAP.DE"] = 500;
    await open("#/compare/VOLV-B.ST,SAP.DE");
    await waitFor(() => expect(rtl.getByRole("alert")).toHaveTextContent(/SAP\.DE.*API error 500/));
    // blank, not "—": nothing is known about this company
    expect(row("Piotroski F")).toEqual(["8 ✓", ""]);
    companies["SAP.DE"] = SAP;
    fireEvent.click(rtl.getByRole("button", { name: "Retry SAP.DE" }));
    await waitFor(() => expect(row("Piotroski F")).toEqual(["8 ✓", "3 ✗"]));
    expect(asked.filter((symbol) => symbol === "VOLV-B.ST")).toHaveLength(1);
  });

  it("tells an unknown symbol from a company without figures", async () => {
    companies["NEW.PA"] = { profile: { symbol: "NEW.PA", name: "New", cap_eur: 3e9 }, periods: [] };
    await open("#/compare/constructor,NEW.PA");
    await waitFor(() => expect(table()).toBeInTheDocument());
    const [, unknown, bare] = within(table()).getAllByRole("columnheader");
    expect(unknown).toHaveTextContent(/not in the universe/);
    expect(bare).toHaveTextContent(/no figures/);
    expect(row("Market cap (EUR)")).toEqual(["", "3.00B"]);
    expect(row("Piotroski F")).toEqual(["", "—"]);
  });

  it("loads the first four only, and says so", async () => {
    await open("#/compare/A,B,C,D,E,A");
    await waitFor(() => expect(asked).toHaveLength(4));
    expect(asked).toEqual(["A", "B", "C", "D"]);
    expect(rtl.getByText(/first 4 of the 5 companies/i)).toBeInTheDocument();
    expect(rtl.queryByRole("combobox", { name: /add a company/i })).not.toBeInTheDocument();
  });

  it("removes and adds within the view; the back button undoes it", async () => {
    await open("#/compare/VOLV-B.ST,SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    fireEvent.click(rtl.getByRole("button", { name: "Remove SAP.DE" }));
    await waitFor(() => expect(window.location.hash).toBe("#/compare/VOLV-B.ST"));
    await waitFor(() => expect(within(table()).getAllByRole("columnheader")).toHaveLength(2));
    // the button that had the focus is gone
    expect(rtl.getByRole("heading", { name: "Compare" })).toHaveFocus();
    expect(JSON.parse(window.localStorage.getItem(COMPARE_KEY)!)).toEqual(["VOLV-B.ST"]);

    const box = rtl.getByRole("combobox", { name: /add a company/i });
    fireEvent.change(box, { target: { value: "sap" } });
    await waitFor(() => expect(rtl.getByRole("listbox")).toBeInTheDocument());
    fireEvent.keyDown(box, { key: "Enter" });
    await waitFor(() => expect(window.location.hash).toBe("#/compare/VOLV-B.ST,SAP.DE"));
    await waitFor(() => expect(within(table()).getAllByRole("columnheader")).toHaveLength(3));

    await act(async () => window.history.back());
    await waitFor(() => expect(within(table()).getAllByRole("columnheader")).toHaveLength(2));
  });

  it("marks euro amounts converted from an assumed currency", async () => {
    companies["SAP.DE"] = {
      profile: { symbol: "SAP.DE", currency: "USD", cap_eur: 3e9 },
      periods: [{ period: "2025-12-31", revenue: 1e9, revenue_eur: 0.9e9, net_income_eur: null, reporting_currency: null }],
    };
    await open("#/compare/VOLV-B.ST,SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    expect(row("Revenue (EUR)")).toEqual(["43.00B", "900.0M (from USD, assumed)"]);
    expect(row("Net income (EUR)")).toEqual(["—", "—"]);
    // the census converts the market cap from a currency of its own
    expect(row("Market cap (EUR)")).toEqual(["50.00B", "3.00B"]);
  });

  it("a figure that is not a number has no currency either", async () => {
    companies["SAP.DE"] = { ...SAP, periods: [{ ...SAP.periods[0], revenue: NaN }] };
    await open("#/compare/SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    expect(row("Revenue")).toEqual(["—"]);
  });

  it("removing one of a longer link brings the next one in", async () => {
    await open("#/compare/A,B,C,D,E,F");
    await waitFor(() => expect(asked).toHaveLength(4));
    fireEvent.click(rtl.getByRole("button", { name: "Remove A" }));
    await waitFor(() => expect(window.location.hash).toBe("#/compare/B,C,D,E,F"));
    await waitFor(() => expect(asked).toEqual(["A", "B", "C", "D", "E"]));
    // the tray never holds more than it can show
    expect(JSON.parse(window.localStorage.getItem(COMPARE_KEY)!)).toEqual(["B", "C", "D", "E"]);
    expect(rtl.getByRole("link", { name: "Compare (4)" })).toBeInTheDocument();
  });

  it("keeps the focus in the view when Retry goes away", async () => {
    companies["SAP.DE"] = 500;
    await open("#/compare/SAP.DE");
    const retry = await rtl.findByRole("button", { name: "Retry SAP.DE" });
    retry.focus();
    companies["SAP.DE"] = SAP;
    fireEvent.click(retry);
    await waitFor(() => expect(row("Piotroski F")).toEqual(["3 ✗"]));
    expect(rtl.getByRole("heading", { name: "Compare" })).toHaveFocus();
  });

  it("explains itself when there is nothing to compare", async () => {
    await open("#/compare");
    expect(rtl.getByText(/nothing to compare yet/i)).toBeInTheDocument();
    expect(rtl.queryByRole("table")).not.toBeInTheDocument();
    expect(rtl.getByRole("combobox", { name: /add a company/i })).toBeInTheDocument();
  });

  it("somebody else's link does not replace the tray", async () => {
    window.localStorage.setItem(COMPARE_KEY, '["AIR.PA"]');
    await open("#/compare/VOLV-B.ST,SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    expect(window.localStorage.getItem(COMPARE_KEY)).toBe('["AIR.PA"]');
    expect(rtl.getByRole("link", { name: "Compare (1)" })).toHaveAttribute("href", "#/compare/AIR.PA");
  });
});

describe("Compare in the drawer", () => {
  it("adds the company, leads to the comparison, and takes it out again", async () => {
    await open("#/company/SAP.DE");
    await waitFor(() => expect(rtl.getByRole("dialog")).toHaveTextContent("SAP"));
    const drawer = within(rtl.getByRole("dialog"));
    fireEvent.click(await drawer.findByRole("button", { name: "Compare" }));
    expect(JSON.parse(window.localStorage.getItem(COMPARE_KEY)!)).toEqual(["SAP.DE"]);
    expect(drawer.getByRole("link", { name: "Open the comparison (1)" })).toHaveAttribute("href", "#/compare/SAP.DE");
    fireEvent.click(drawer.getByRole("button", { name: "Remove from comparison" }));
    expect(JSON.parse(window.localStorage.getItem(COMPARE_KEY)!)).toEqual([]);
    expect(drawer.queryByRole("link", { name: /open the comparison/i })).not.toBeInTheDocument();
  });

  it("moves the focus into the comparison it leads to", async () => {
    window.localStorage.setItem(COMPARE_KEY, '["SAP.DE"]');
    await open("#/company/SAP.DE");
    const link = await rtl.findByRole("link", { name: "Open the comparison (1)" });
    link.focus();
    await go("#/compare/SAP.DE");
    expect(rtl.getByRole("heading", { name: "Compare" })).toHaveFocus();
  });

  it("a first load on the comparison leaves the focus alone", async () => {
    await open("#/compare/SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    expect(document.body).toHaveFocus();
  });

  it("does not take a fifth, and says why", async () => {
    window.localStorage.setItem(COMPARE_KEY, '["A","B","C","D"]');
    await open("#/company/SAP.DE");
    const drawer = within(rtl.getByRole("dialog"));
    expect(await drawer.findByRole("button", { name: "Compare" })).toBeDisabled();
    expect(drawer.getByText(/holds 4 companies at most/i)).toBeInTheDocument();
  });

  it("offers nothing for a symbol that is not in the universe", async () => {
    await open("#/company/NOPE");
    await waitFor(() => expect(rtl.getByText(/NOPE: not in the universe/)).toBeInTheDocument());
    expect(within(rtl.getByRole("dialog")).queryByRole("button", { name: "Compare" })).not.toBeInTheDocument();
  });

  it("follows a tray changed in another tab", async () => {
    await open("#/");
    window.localStorage.setItem(COMPARE_KEY, '["SAP.DE"]');
    act(() => {
      window.dispatchEvent(new StorageEvent("storage", { key: COMPARE_KEY }));
    });
    expect(rtl.getByRole("link", { name: "Compare (1)" })).toBeInTheDocument();
  });

  it("the comparison leads back to the company", async () => {
    await open("#/compare/SAP.DE");
    await waitFor(() => expect(table()).toBeInTheDocument());
    expect(within(table()).getByRole("link", { name: "SAP.DE" }).getAttribute("href")).toMatch(/^#\/company\/SAP\.DE/);
    await go("#/company/SAP.DE");
    expect(rtl.getByRole("dialog", { name: /SAP\.DE details/ })).toBeInTheDocument();
  });
});
