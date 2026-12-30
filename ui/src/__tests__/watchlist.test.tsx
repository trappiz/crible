// The watchlist: starred companies kept in the browser, opened as an ordinary
// symbol IN (…) screen. What is stored or imported may be anything; a note never
// reaches a URL or a request.

import { act, fireEvent, render, screen as rtl, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { CompanyDrawer } from "../components/CompanyDrawer";
import { createStaticClient, type QueryRunner } from "../data/static-client";
import { MAX_QUERY_LENGTH, parse, type InList } from "../dsl/parser";
import {
  exportWatchlist,
  getWatchlist,
  IMPORT_MAX_BYTES,
  importWatchlist,
  parseWatchlistFile,
  setNote,
  unwatch,
  watch,
  WATCHLIST_KEY,
  watchlistQueries,
  type WatchEntry,
} from "../watchlist-store";

const entry = (symbol: string, note = "", added = "2026-01-02"): WatchEntry => ({ symbol, added, note });
const store = (...entries: unknown[]) => localStorage.setItem(WATCHLIST_KEY, JSON.stringify(entries));
const stored = () => JSON.parse(localStorage.getItem(WATCHLIST_KEY) ?? "[]") as WatchEntry[];
const listed = () => [...getWatchlist().entries.keys()];
const file = (companies: unknown, rest: object = {}) =>
  JSON.stringify({ kind: "crible-watchlist", version: 1, companies, ...rest });

beforeEach(() => localStorage.clear());
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.location.hash = "#/";
});

describe("the stored list", () => {
  it("adds with the local day, notes and removes", () => {
    vi.useFakeTimers({ now: new Date(2026, 2, 5, 23, 30) });
    watch("AAPL");
    setNote("AAPL", "cash");
    expect(stored()).toEqual([entry("AAPL", "cash", "2026-03-05")]);
    unwatch("AAPL");
    expect(stored()).toEqual([]);
  });

  it("gives the day and the note back when a company is starred again", () => {
    store(entry("OLD", "kept"));
    unwatch("OLD");
    watch("OLD");
    expect(stored()).toEqual([entry("OLD", "kept")]);
  });

  it.each(["{", "null", "42", '{"a":1}', '"x"'])("reads %s as an empty list", (text) => {
    localStorage.setItem(WATCHLIST_KEY, text);
    expect(listed()).toEqual([]);
  });

  it("shows only valid entries, and leaves the others where they are", () => {
    const bad = [null, 3, { symbol: 7 }, { ...entry("B"), added: "2026-02-30" }, entry("C", "x".repeat(501)), entry("\n")];
    store(...bad, entry("A"));
    expect(listed()).toEqual(["A"]);
    setNote("A", "n");
    expect(stored()).toEqual([...bad, entry("A", "n")]);
  });

  it("keeps what another tab stored while this one could not write", () => {
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    watch("A");
    setNote("A", "mine");
    expect(importWatchlist([entry("A", "theirs"), entry("C")])).toEqual({ added: 1, noted: 0, kept: 1 });
    expect(getWatchlist().persisted).toBe(false);
    full.mockRestore();
    store(entry("B", "other tab"));
    watch("D");
    expect(getWatchlist().persisted).toBe(true);
    expect(stored().map((e) => [e.symbol, e.note])).toEqual([["B", "other tab"], ["A", "mine"], ["C", ""], ["D", ""]]);
  });

  it("changes what another tab stored, not what this one last read", () => {
    watch("A");
    store(entry("B", "theirs"));
    watch("C");
    expect(stored().map((e) => e.symbol)).toEqual(["B", "C"]);
  });
});

describe("the query", () => {
  const values = (dsl: string) => (parse(dsl) as InList).values;

  it("is nothing for an empty list, and quotes what needs it", () => {
    expect(watchlistQueries([])).toEqual([]);
    expect(watchlistQueries(["A", "B"])[0].dsl).toBe("symbol IN ('A','B')");
    const odd = ["O'N", 'D"Q', "B\\S", "E\\"];
    expect(values(watchlistQueries(odd)[0].dsl)).toEqual(odd);
  });

  it("is split where one would be too long, without losing a company", () => {
    const symbols = Array.from({ length: 700 }, (_, i) => `SYM${i}.PA`);
    const parts = watchlistQueries(symbols);
    expect(parts.length).toBeGreaterThan(1);
    expect(parts.every(({ dsl }) => dsl.length <= MAX_QUERY_LENGTH)).toBe(true);
    expect(parts.flatMap(({ dsl }) => values(dsl))).toEqual(symbols);
  });

  it("fills a query to the last character the parser accepts", () => {
    // 12 around the values, then 4 each with the comma, less the last comma
    const symbols = ["LONG", ...Array.from({ length: 495 }, (_, i) => String.fromCodePoint(0x20000 + i))];
    const [part, ...rest] = watchlistQueries(symbols);
    expect(rest).toEqual([]);
    expect([...part.dsl].length).toBe(12 + 7 + 495 * 4 - 1);
    const full = watchlistQueries(["LONGER", ...symbols.slice(1)]);
    expect([...full[0].dsl].length).toBe(MAX_QUERY_LENGTH);
    expect(values(full[0].dsl)).toHaveLength(496);
    expect(watchlistQueries(["LONGERS", ...symbols.slice(1)])).toHaveLength(2);
  });

  it("runs in the browser's engine, over every listing", async () => {
    const seen: { sql: string; params: unknown }[] = [];
    const runner: QueryRunner = {
      async query(sql, params) {
        seen.push({ sql, params });
        if (!sql.startsWith("DESCRIBE")) return [];
        return [["symbol", "VARCHAR"], ["main_listing", "BOOLEAN"]].map(([column_name, column_type]) => ({ column_name, column_type }));
      },
    };
    const fetchImpl = (async () => ({ ok: true, status: 200, json: async () => ({ schema: 1 }) })) as unknown as typeof fetch;
    const client = createStaticClient({ runner: async () => runner, fetchImpl, baseUrl: "/" });
    const answer = await client.screen(watchlistQueries(["O'N", "B"])[0].dsl, null, 1, 10, undefined, false);
    expect(answer.listings).toBe("all");
    const page = seen.find(({ sql }) => sql.includes("FROM snapshot_latest"));
    expect(page?.sql).not.toMatch(/AND main_listing/);
    expect(page?.params).toEqual(expect.arrayContaining(["O'N", "B"]));
  });
});

describe("export and import", () => {
  it("reads back what it wrote", () => {
    const entries = [entry("A", "line\n“two”"), entry("O'N")];
    store(...entries);
    expect(parseWatchlistFile(exportWatchlist())).toEqual(entries);
  });

  it("exports no file that is too large to import", async () => {
    // about what a browser stores for one site: 5 million characters
    store(...Array.from({ length: 9000 }, (_, i) => entry(`SYM${i}`, "株".repeat(500))));
    expect(new Blob([exportWatchlist()]).size).toBeLessThanOrEqual(IMPORT_MAX_BYTES);
  });

  it.each([
    ["not JSON", "{"],
    ["a symbol no address can hold", file([entry("A\ud800")])],
    ["null", "null"],
    ["a bare list", "[]"],
    ["another kind", JSON.stringify({ kind: "x", version: 1, companies: [] })],
    ["another version", file([], { version: 2 })],
    ["an unknown key", file([], { extra: 1 })],
    ["companies that are no list", file({})],
    ["an entry that is no object", file([entry("A"), null])],
    ["a numeric symbol", file([{ ...entry("A"), symbol: 1 }])],
    ["an empty symbol", file([entry("")])],
    ["a day that does not exist", file([entry("A", "", "2026-02-30")])],
    ["a note that is too long", file([entry("A", "x".repeat(501))])],
    ["an unknown key in an entry", file([{ ...entry("A"), html: "<b>" }])],
    ["a missing note", file([{ symbol: "A", added: "2026-01-02" }])],
    ["a company that is there twice", file([entry("A"), entry("A")])],
  ])("refuses %s", (_, text) => {
    expect(() => parseWatchlistFile(text)).toThrow();
  });

  it("adds what is new and never overwrites a note", () => {
    store(entry("A", "mine"), entry("B"));
    expect(importWatchlist([entry("A", "theirs"), entry("B", "theirs"), entry("C", "new")])).toEqual({
      added: 1, noted: 1, kept: 1,
    });
    expect(stored()).toEqual([entry("A", "mine"), entry("B", "theirs"), entry("C", "new")]);
  });
});

const requests: string[] = [];
const queries: { query: string; listings?: string }[] = [];

function mockApi(rows = [{ symbol: "AIR.PA" }, { symbol: "SAP.DE" }]) {
  requests.length = 0;
  queries.length = 0;
  const json = (body: unknown) => ({ ok: true, status: 200, json: async () => body });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      requests.push(`${url} ${String(init?.body ?? "")}`);
      if (url === "/api/screen") {
        const body = JSON.parse(String(init?.body)) as { query: string; listings?: string };
        queries.push(body);
        return json({ rows, total: rows.length, page: 1, tookMs: 1, listings: body.listings ?? "all" });
      }
      if (url === "/api/presets") return json([]);
      if (url === "/api/status") return json({ universe: 2, snapshot: true });
      if (url === "/api/fields") return json([{ name: "main_listing", type: "number" }]);
      if (url === "/api/company/GONE") return { ok: false, status: 404, json: async () => ({}) };
      if (url.startsWith("/api/company/")) return json({ profile: { name: "Airbus" }, periods: [] });
      return { ok: false, status: 404, json: async () => ({}) };
    }),
  );
}

const control = (n: number) => rtl.findByRole("button", { name: `Watchlist (${n})` });
const openMenu = () => fireEvent.click(rtl.getByRole("button", { name: "Watchlist options" }));
const star = (symbol: string) => rtl.findByRole("button", { name: `Watchlist: ${symbol}` });

describe("in the screener", () => {
  it("stars a row without opening it, and opens the list over every listing", async () => {
    mockApi();
    render(<App />);
    const button = await star("AIR.PA");
    expect(button).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-pressed", "true");
    expect(button).toHaveTextContent("★");
    expect(rtl.queryByRole("dialog")).not.toBeInTheDocument();
    expect(queries[0].listings).toBe("main");

    fireEvent.click(await control(1));
    await waitFor(() => expect(queries.at(-1)?.query).toBe("symbol IN ('AIR.PA')"));
    expect(queries.at(-1)?.listings).toBeUndefined();
    expect(rtl.getByLabelText("DSL query")).toHaveValue("symbol IN ('AIR.PA')");
    await waitFor(() => expect(new URLSearchParams(window.location.hash.slice(3)).get("q")).toBe("symbol IN ('AIR.PA')"));
  });

  it("runs nothing for an empty list", async () => {
    mockApi();
    render(<App />);
    await star("AIR.PA");
    expect(await control(0)).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(await control(0));
    expect(await control(0)).toHaveAttribute("aria-expanded", "true");
    expect(rtl.getByText(/No company yet/)).toBeInTheDocument();
    expect(rtl.getByRole("button", { name: "Export (JSON)" })).toBeDisabled();
    expect(queries.length).toBe(1);
    fireEvent.keyDown(rtl.getByText(/No company yet/), { key: "Escape" });
    expect(rtl.queryByText(/No company yet/)).not.toBeInTheDocument();
    expect(rtl.getByRole("button", { name: "Watchlist options" })).toHaveFocus();
  });

  it("offers a long list in parts", async () => {
    store(...Array.from({ length: 400 }, (_, i) => entry(`SYM${i}.PA`)));
    mockApi();
    render(<App />);
    await star("AIR.PA");
    fireEvent.click(await control(400));
    expect(queries.length).toBe(1);
    const parts = within(rtl.getByRole("group", { name: "Parts of the watchlist" })).getAllByRole("button");
    expect(parts.at(-1)).toHaveTextContent(/–400$/);
    fireEvent.click(parts[1]);
    await waitFor(() => expect(queries.length).toBe(2));
    expect(queries[1].query).toBe(watchlistQueries(listed())[1].dsl);
  });

  it("says which starred companies have no row", async () => {
    store(entry("AIR.PA"), entry("GONE"));
    mockApi([{ symbol: "AIR.PA" }]);
    render(<App />);
    await star("AIR.PA");
    expect(rtl.queryByText(/no row in this data/)).not.toBeInTheDocument();
    fireEvent.click(await control(2));
    expect(await rtl.findByText(/1 company of the watchlist has no row in this data/)).toBeInTheDocument();
    expect(rtl.getByRole("link", { name: "GONE" })).toHaveAttribute("href", expect.stringContaining("#/company/GONE"));
  });

  it("opens a list whose stored text holds half a character", async () => {
    store(entry("AIR.PA"), entry("A\ud800"));
    mockApi([{ symbol: "AIR.PA" }]);
    render(<App />);
    await star("AIR.PA");
    fireEvent.click(await rtl.findByRole("button", { name: /^Watchlist \(/ }));
    await waitFor(() => expect(queries.length).toBe(2));
    await waitFor(() => expect(window.location.hash).toContain("symbol"));
    expect(await control(1)).toBeInTheDocument();
  });

  it("follows another tab", async () => {
    mockApi();
    render(<App />);
    const button = await star("SAP.DE");
    act(() => {
      store(entry("SAP.DE"));
      window.dispatchEvent(new StorageEvent("storage", { key: WATCHLIST_KEY }));
    });
    expect(button).toHaveAttribute("aria-pressed", "true");
    act(() => {
      localStorage.clear();
      window.dispatchEvent(new StorageEvent("storage", { key: null }));
    });
    expect(await control(0)).toBeInTheDocument();
  });

  it("imports a file, or says why not and changes nothing", async () => {
    mockApi();
    render(<App />);
    await star("AIR.PA");
    openMenu();
    const choose = (text: string) =>
      fireEvent.change(rtl.getByLabelText("Watchlist file"), { target: { files: [new File([text], "w.json")] } });
    choose(file([entry("A"), entry("")]));
    expect(await rtl.findByRole("alert")).toHaveTextContent("Company 2 in this file is not valid. Nothing was imported.");
    expect(listed()).toEqual([]);
    choose(file([entry("A"), entry("B")]));
    expect(await rtl.findByText("2 companies added.")).toBeInTheDocument();
    expect(await control(2)).toBeInTheDocument();
    choose(" ".repeat(IMPORT_MAX_BYTES + 1));
    expect(await rtl.findByRole("alert")).toHaveTextContent("too large");
  });
});

describe("in the drawer", () => {
  it("adds a company with its day and a note, and gives the note back", async () => {
    mockApi();
    render(<CompanyDrawer symbol="AIR.PA" onClose={() => {}} />);
    fireEvent.click(await rtl.findByRole("button", { name: /Add to watchlist/ }));
    expect(rtl.getByText(`Added ${stored()[0].added}`)).toBeInTheDocument();
    fireEvent.change(rtl.getByLabelText("Why I follow it"), { target: { value: "order book" } });
    expect(stored()[0].note).toBe("order book");

    fireEvent.click(rtl.getByRole("button", { name: /Remove from watchlist/ }));
    expect(stored()).toEqual([]);
    expect(rtl.getByText(/Removed with its note/)).toBeInTheDocument();
    fireEvent.click(rtl.getByRole("button", { name: /Add to watchlist/ }));
    expect(rtl.getByLabelText("Why I follow it")).toHaveValue("order book");
  });

  it("only offers a company that is not in the data when it is on the list", async () => {
    mockApi();
    const { unmount } = render(<CompanyDrawer symbol="GONE" onClose={() => {}} />);
    await rtl.findByText(/not in the universe/);
    expect(rtl.queryByRole("button", { name: /watchlist/ })).not.toBeInTheDocument();
    unmount();
    store(entry("GONE"));
    render(<CompanyDrawer symbol="GONE" onClose={() => {}} />);
    fireEvent.click(await rtl.findByRole("button", { name: /Remove from watchlist/ }));
    expect(stored()).toEqual([]);
  });

  it("keeps a note out of every request, the address and the recent queries", async () => {
    store(entry("AIR.PA", "SECRET-1"));
    mockApi();
    render(<App />);
    fireEvent.click(await rtl.findByRole("link", { name: "AIR.PA" }));
    fireEvent.click(await control(1));
    act(() => {
      window.location.hash = "#/company/AIR.PA";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    fireEvent.change(await rtl.findByLabelText("Why I follow it"), { target: { value: "SECRET-2" } });
    await waitFor(() => expect(queries.at(-1)?.query).toBe("symbol IN ('AIR.PA')"));
    expect(requests.join("\n")).not.toContain("SECRET");
    expect(decodeURIComponent(window.location.href)).not.toContain("SECRET");
    expect(localStorage.getItem("crible.query-history")).not.toContain("SECRET");
  });

  // last: a list that could not be stored stays on the page
  it("says when the list cannot be stored", async () => {
    mockApi();
    render(<CompanyDrawer symbol="AIR.PA" onClose={() => {}} />);
    const button = await rtl.findByRole("button", { name: /Add to watchlist/ });
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    fireEvent.click(button);
    expect(rtl.getByRole("alert")).toHaveTextContent(/lost on reload/);
    expect(rtl.getByRole("button", { name: /Remove from watchlist/ })).toBeInTheDocument();
    full.mockRestore();
    fireEvent.change(rtl.getByLabelText("Why I follow it"), { target: { value: "n" } });
    expect(rtl.queryByRole("alert")).not.toBeInTheDocument();
    expect(stored()[0].note).toBe("n");
  });
});
