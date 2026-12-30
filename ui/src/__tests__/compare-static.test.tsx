// The comparison on the hosted site: the same view over the real static
// client, with a scripted engine in the place of DuckDB-WASM.

import { render, screen as rtl, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { createStaticClient } from "../data/static-client";
import type { CompanyDetail } from "../data/types";

const mocks = vi.hoisted(() => ({ company: vi.fn() }));
vi.mock("../data", async (original) => ({
  ...(await original<typeof import("../data")>()),
  STATIC_MODE: true,
  company: mocks.company,
}));

import { CompareView } from "../components/CompareView";

const PERIODS: Record<string, Record<string, unknown>[]> = {
  "VOLV-B.ST": [
    { period: "2025-12-31", price_asof: "2026-07-10", reporting_currency: "SEK", revenue: 480_000_000_000n, piotroski_f: 8n },
  ],
};
const PROFILES: Record<string, Record<string, unknown>> = {
  "VOLV-B.ST": { symbol: "VOLV-B.ST", name: "Volvo", currency: "SEK", cap_eur: 50e9, cap_asof: "2026-07-01" },
  "NEW.PA": { symbol: "NEW.PA", name: "New", currency: "EUR", cap_eur: null, cap_asof: null },
};

beforeEach(() => {
  const client = createStaticClient({
    baseUrl: "/",
    fetchImpl: (async (url: string) => ({
      ok: String(url).endsWith("manifest.json"),
      status: String(url).endsWith("manifest.json") ? 200 : 404,
      json: async () => ({ schema: 2, generated_at: 1e9, snapshot_symbols: 1 }),
    })) as unknown as typeof fetch,
    runner: async () => ({
      async query(sql, params = []) {
        const symbol = String(params[0]);
        if (symbol === "BAD.PA") throw new Error("shard unreadable");
        if (sql.includes("FROM universe")) return PROFILES[symbol] ? [PROFILES[symbol]] : [];
        return PERIODS[symbol] ?? [];
      },
    }),
  });
  mocks.company.mockImplementation((symbol: string): Promise<CompanyDetail | null> => client.company(symbol));
});

it("compares over the static client: figures, no figures, unknown and failed", async () => {
  render(
    <CompareView symbols={["VOLV-B.ST", "NEW.PA", "NOPE", "BAD.PA"]} onChange={() => {}} hrefFor={(s) => `#/company/${s}`} />,
  );
  await waitFor(() => expect(rtl.getByRole("alert")).toHaveTextContent(/BAD\.PA.*shard unreadable/));
  const table = rtl.getByRole("table");
  await waitFor(() => expect(table).toHaveTextContent("not in the universe"));
  const row = (name: string) =>
    within(within(table).getByRole("rowheader", { name }).closest("tr")!)
      .getAllByRole("cell")
      .map((cell) => cell.textContent);
  expect(row("Revenue")).toEqual(["480.00B SEK", "—", "", ""]);
  expect(row("Piotroski F")).toEqual(["8 ✓", "—", "", ""]);
  expect(row("Market cap (EUR)")).toEqual(["50.00B", "—", "", ""]);
  expect(row("Market cap date")).toEqual(["2026-07-01", "—", "", ""]);
  expect(table).toHaveTextContent("New · no figures in the dataset");
});
