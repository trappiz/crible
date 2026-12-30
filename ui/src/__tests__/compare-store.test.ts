// The comparison tray: up to four symbols in localStorage, which can hold
// anything (hand edits, another app on the origin) or be blocked.

import { beforeEach, describe, expect, it, vi } from "vitest";
import { COMPARE_KEY, loadTray, MAX_COMPARED, saveTray, uniqueSymbols } from "../compare-store";
import { compareHash, hashFor, parseHash } from "../router";

beforeEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("the comparison tray", () => {
  it("is empty by default and survives a reload", () => {
    expect(loadTray()).toEqual([]);
    saveTray(["VOLV-B.ST", "SAP.DE"]);
    expect(loadTray()).toEqual(["VOLV-B.ST", "SAP.DE"]);
  });

  it("tolerates garbage, duplicates and too many symbols", () => {
    for (const garbage of ["{", "null", "12", '"SAP.DE"', '{"0":"SAP.DE"}']) {
      window.localStorage.setItem(COMPARE_KEY, garbage);
      expect(loadTray()).toEqual([]);
    }
    window.localStorage.setItem(COMPARE_KEY, JSON.stringify([1, null, " A ", "A", "", "B", "C", "D", "E"]));
    expect(loadTray()).toEqual(["A", "B", "C", "D"]);
    expect(MAX_COMPARED).toBe(4);
  });

  it("drops half a surrogate pair, which no link can hold", () => {
    window.localStorage.setItem(COMPARE_KEY, '["\\ud800", "SAP.DE", "\\ud83d\\ude00"]');
    expect(loadTray()).toEqual(["SAP.DE", "\u{1F600}"]);
    expect(() => compareHash(loadTray())).not.toThrow();
  });

  it("does without storage", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("QuotaExceededError");
    });
    expect(loadTray()).toEqual([]);
    expect(() => saveTray(["A"])).not.toThrow();
  });

  it("keeps the first of two equal symbols", () => {
    expect(uniqueSymbols(["B", "A", "B"])).toEqual(["B", "A"]);
  });
});

describe("the comparison permalink", () => {
  it("reads the symbols in their order, once each", () => {
    expect(parseHash("#/compare/VOLV-B.ST,SAP.DE,VOLV-B.ST")).toMatchObject({
      view: "compare", company: null, compare: ["VOLV-B.ST", "SAP.DE"],
    });
    // some apps escape the comma of a pasted link
    expect(parseHash("#/compare/VOLV-B.ST%2CSAP.DE").compare).toEqual(["VOLV-B.ST", "SAP.DE"]);
  });

  it("is a view even without a symbol, and never throws", () => {
    expect(parseHash("#/compare")).toMatchObject({ view: "compare", compare: [] });
    expect(parseHash("#/compare/")).toMatchObject({ view: "compare", compare: [] });
    expect(parseHash("#/compare/,,")).toMatchObject({ view: "compare", compare: [] });
    expect(parseHash("#/compare/%E0,BRK%2FB").compare).toEqual(["%E0", "BRK/B"]);
  });

  it("round-trips through hashFor", () => {
    const hash = compareHash(["BRK/B", "SAP.DE"]);
    expect(hash).toBe("#/compare/BRK%2FB,SAP.DE");
    expect(hashFor(parseHash(hash))).toBe(hash);
    expect(compareHash([])).toBe("#/compare");
    // a company picked over the comparison opens the drawer
    expect(hashFor({ ...parseHash(hash), company: "AIR.PA" })).toBe("#/company/AIR.PA");
  });
});
