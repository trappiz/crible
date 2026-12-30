// "Among its peers": where one company sits in its region × sector. The
// section never guesses — a missing value, a thin field or a thin group shows
// as such or not at all — and never says which side is good.

import { act, render, screen as rtl, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { PeerField, PeerStats } from "../data/types";

const mocks = vi.hoisted(() => ({
  peerStats: vi.fn(),
  company: vi.fn(),
}));
vi.mock("../data", () => ({
  peerStats: mocks.peerStats,
  company: mocks.company,
  STATIC_MODE: false,
}));
vi.mock("../components/PriceChart", () => ({ PriceChart: () => null }));
vi.mock("../components/LiveQuote", () => ({ LiveQuote: () => null }));

import { CompanyDrawer } from "../components/CompanyDrawer";
import { PEER_FIELDS, PeerContext } from "../components/PeerContext";

const field = (over: Partial<PeerField> = {}): PeerField => ({
  n: 40, median: 0.2, value: 0.3, percentile: 62.4, ...over,
});

function stats(symbol: string, fields: Record<string, PeerField>, group: Partial<PeerStats["group"]> = {}): PeerStats {
  return {
    symbol,
    group: { basis: "region×sector", region: "europe", sector: "Industrials", rows: 143, listings: "main", ...group },
    fields,
  };
}

const heading = () => rtl.queryByRole("heading", { name: "Among its peers" });
const row = (name: RegExp) => rtl.getByRole("row", { name });

beforeEach(() => {
  mocks.peerStats.mockReset();
  mocks.company.mockReset();
});

describe("peer context — what it shows", () => {
  it("gives the value, the peer median, the percentile and the group", async () => {
    mocks.peerStats.mockResolvedValue(
      stats("AIR.PA", { roic: field({ value: 0.31, median: 0.12 }), revenue_growth: field({ value: 0.05, median: -0.01 }) }),
    );
    render(<PeerContext symbol="AIR.PA" priceAsof="2026-12-01" />);
    await waitFor(() => expect(heading()).toBeInTheDocument());
    expect(mocks.peerStats).toHaveBeenCalledWith("AIR.PA", PEER_FIELDS);
    expect(rtl.getByText(/europe × Industrials · 143 companies/)).toBeInTheDocument();
    const roic = within(row(/ROIC/)).getAllByRole("cell");
    expect(roic.map((c) => c.textContent)).toEqual(["0.310", "0.120", "62"]);
    // growth keeps its sign, as in the rest of the drawer
    expect(within(row(/Revenue growth/)).getAllByRole("cell")[0]).toHaveTextContent("+0.050");
  });

  it("puts the marker at the percentile, and hides the drawing from screen readers", async () => {
    mocks.peerStats.mockResolvedValue(stats("A", { roic: field({ percentile: 62.4 }) }));
    const { container } = render(<PeerContext symbol="A" priceAsof={null} />);
    await waitFor(() => expect(heading()).toBeInTheDocument());
    expect(container.querySelector(".peer-mark")).toHaveAttribute("x1", "62.4%");
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it("never paints a position as good or bad", async () => {
    mocks.peerStats.mockResolvedValue(
      stats("A", {
        net_profit_margin: field({ value: -0.4, percentile: 2 }),
        revenue_growth: field({ value: 0.5, percentile: 99 }),
      }),
    );
    const { container } = render(<PeerContext symbol="A" priceAsof={null} />);
    await waitFor(() => expect(heading()).toBeInTheDocument());
    expect(container.querySelector(".num-good, .num-bad, .num-warn")).toBeNull();
    expect(container.textContent).not.toMatch(/[✓✗]/);
  });

  it("dates the price behind the multiples only when one is shown", async () => {
    mocks.peerStats.mockResolvedValue(stats("A", { price_to_book_ratio: field() }));
    const { unmount } = render(<PeerContext symbol="A" priceAsof="2026-12-01" />);
    expect(await rtl.findByText(/2026-12-01/)).toBeInTheDocument();
    unmount();
    mocks.peerStats.mockResolvedValue(stats("A", { price_to_book_ratio: field({ value: null, percentile: null }), roic: field() }));
    render(<PeerContext symbol="A" priceAsof="2026-12-01" />);
    await waitFor(() => expect(heading()).toBeInTheDocument());
    expect(rtl.queryByText(/2026-12-01/)).not.toBeInTheDocument();
  });

  it("says the multiples follow the close even when only the peers have one", async () => {
    const none = { value: null, percentile: null };
    mocks.peerStats.mockResolvedValue(stats("A", { price_to_book_ratio: field({ ...none, median: 1.4 }), roic: field() }));
    const { unmount } = render(<PeerContext symbol="A" priceAsof="2026-12-01" />);
    expect(await rtl.findByText(/last published close\./)).toBeInTheDocument();
    unmount();
    // no multiple at all: too few peers for a median, no value of its own
    mocks.peerStats.mockResolvedValue(stats("A", { price_to_book_ratio: field({ ...none, n: 3 }), roic: field() }));
    render(<PeerContext symbol="A" priceAsof="2026-12-01" />);
    await waitFor(() => expect(heading()).toBeInTheDocument());
    expect(rtl.queryByText(/last published close/)).not.toBeInTheDocument();
  });

  it("says the percentile is over the companies that have the figure, whatever their last year", async () => {
    mocks.peerStats.mockResolvedValue(stats("A", { price_to_earnings_ratio: field({ n: 6 }) }));
    render(<PeerContext symbol="A" priceAsof={null} />);
    const note = await rtl.findByText(/Percentile:/);
    expect(note).toHaveTextContent(/n: how many of the group have the figure\. Percentile: the share of those n/);
    expect(note).not.toHaveTextContent(/share of the group/);
    expect(note).toHaveTextContent(/latest fiscal year on file, which can be an old one/);
  });

  // 100 would say that all are lower, the company included
  it.each([
    [99.8, ">99"], [0.2, "<1"], [99.4, "99"], [0.6, "1"], [100, "100"], [0, "0"],
  ])("never rounds percentile %s to an end it did not reach", async (percentile, shown) => {
    mocks.peerStats.mockResolvedValue(stats("A", { roic: field({ percentile }) }));
    render(<PeerContext symbol="A" priceAsof={null} />);
    await waitFor(() => expect(heading()).toBeInTheDocument());
    expect(within(row(/ROIC/)).getAllByRole("cell")[2].textContent).toBe(shown);
  });

  it("calls the rows listings on a dataset that does not know the main ones", async () => {
    mocks.peerStats.mockResolvedValue(stats("A", { roic: field() }, { listings: undefined }));
    render(<PeerContext symbol="A" priceAsof={null} />);
    expect(await rtl.findByText(/143 listings/)).toBeInTheDocument();
  });
});

describe("peer context — what is missing", () => {
  it("shows a missing value as missing, without a position", async () => {
    mocks.peerStats.mockResolvedValue(
      stats("A", { price_to_earnings_ratio: field({ value: null, median: 14, percentile: null }), roic: field() }),
    );
    render(<PeerContext symbol="A" priceAsof={null} />);
    await waitFor(() => expect(heading()).toBeInTheDocument());
    const cells = within(row(/P\/E/)).getAllByRole("cell");
    expect(cells.map((c) => c.textContent)).toEqual(["—", "14", "—"]);
    expect(row(/P\/E/).querySelector(".peer-mark")).toBeNull();
  });

  it("compares nothing on a figure fewer than five companies publish", async () => {
    mocks.peerStats.mockResolvedValue(stats("A", { roic: field({ n: 4, value: 0.3 }), gross_margin: field({ n: 5 }) }));
    render(<PeerContext symbol="A" priceAsof={null} />);
    await waitFor(() => expect(heading()).toBeInTheDocument());
    expect(within(row(/ROIC/)).getAllByRole("cell").map((c) => c.textContent)).toEqual(["0.300", "—", "—"]);
    expect(within(row(/Gross margin/)).getAllByRole("cell")[2]).toHaveTextContent("62");
  });

  it.each([
    ["the group fell back to the universe", stats("A", { roic: field() }, { basis: "universe", rows: 40_000 })],
    ["no figure can be placed", stats("A", { roic: field({ value: null, percentile: null }) })],
    ["the client has no peer statistics", null],
  ])("hides when %s", async (_why, answer) => {
    mocks.peerStats.mockResolvedValue(answer);
    const { container } = render(<PeerContext symbol="A" priceAsof={null} />);
    await act(async () => {});
    expect(mocks.peerStats).toHaveBeenCalled();
    expect(container).toBeEmptyDOMElement();
  });

  it("hides on an error", async () => {
    mocks.peerStats.mockRejectedValue(new Error("API error 500"));
    const { container } = render(<PeerContext symbol="A" priceAsof={null} />);
    await act(async () => {});
    expect(container).toBeEmptyDOMElement();
  });
});

describe("peer context — races", () => {
  it("drops the late answer of the previous company", async () => {
    const pending = new Map<string, (s: PeerStats) => void>();
    mocks.peerStats.mockImplementation((symbol: string) => new Promise((resolve) => pending.set(symbol, resolve)));
    const { rerender, container } = render(<PeerContext symbol="AAA" priceAsof={null} />);
    rerender(<PeerContext symbol="BBB" priceAsof={null} />);
    await act(async () => pending.get("AAA")!(stats("AAA", { roic: field({ value: 0.111 }) })));
    expect(container).toBeEmptyDOMElement();
    await act(async () => pending.get("BBB")!(stats("BBB", { roic: field({ value: 0.222 }) })));
    expect(rtl.getByText("0.222")).toBeInTheDocument();
  });

  it("keeps the current company when the previous one answers last, or fails", async () => {
    const pending = new Map<string, { resolve: (s: PeerStats) => void; reject: (e: Error) => void }>();
    mocks.peerStats.mockImplementation(
      (symbol: string) => new Promise((resolve, reject) => pending.set(symbol, { resolve, reject })),
    );
    const { rerender } = render(<PeerContext symbol="AAA" priceAsof={null} />);
    rerender(<PeerContext symbol="BBB" priceAsof={null} />);
    rerender(<PeerContext symbol="CCC" priceAsof={null} />);
    await act(async () => pending.get("CCC")!.resolve(stats("CCC", { roic: field({ value: 0.333 }) })));
    await act(async () => pending.get("AAA")!.resolve(stats("AAA", { roic: field({ value: 0.111 }) })));
    expect(rtl.getByText("0.333")).toBeInTheDocument();
    await act(async () => pending.get("BBB")!.reject(new Error("API error 500")));
    expect(rtl.getByText("0.333")).toBeInTheDocument();
  });

  it("takes the previous company's figures down at once", async () => {
    mocks.peerStats.mockResolvedValueOnce(stats("AAA", { roic: field() }));
    const { rerender, container } = render(<PeerContext symbol="AAA" priceAsof={null} />);
    await waitFor(() => expect(heading()).toBeInTheDocument());
    mocks.peerStats.mockReturnValue(new Promise(() => {}));
    rerender(<PeerContext symbol="BBB" priceAsof={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("the drawer is complete while the statistics are still loading", async () => {
    mocks.company.mockResolvedValue({ profile: { name: "Acme" }, periods: [{ period: "2025", revenue: 1 }] });
    let answer: (s: PeerStats) => void = () => {};
    mocks.peerStats.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    render(<CompanyDrawer symbol="ACME" onClose={() => {}} />);
    expect(await rtl.findByRole("heading", { name: "Statements" })).toBeInTheDocument();
    expect(heading()).not.toBeInTheDocument();
    await act(async () => answer(stats("ACME", { roic: field() })));
    expect(heading()).toBeInTheDocument();
  });
});
