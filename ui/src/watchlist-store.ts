// The watchlist: the companies starred in this browser, each with the day it was
// added and a private note. It lives in localStorage under the same try/catch
// contract as presets-store.ts. A note only leaves the browser in a file the
// user exports: a query is built from the symbols alone.

import { useSyncExternalStore } from "react";
import { MAX_QUERY_LENGTH, quote } from "./dsl/parser";

export const WATCHLIST_KEY = "crible.watchlist";
export const NOTE_MAX = 500;
const SYMBOL_MAX = 64;
/** more than the export of the longest list a browser stores (about 5 million
 *  characters, up to 3 bytes each): no list is exported that cannot come back */
export const IMPORT_MAX_BYTES = 20_000_000;
const FILE_KIND = "crible-watchlist";
const FILE_VERSION = 1;

export interface WatchEntry {
  symbol: string;
  /** the day it was starred, YYYY-MM-DD where the user was */
  added: string;
  note: string;
}

export interface Watchlist {
  /** by symbol, in the order they were added */
  entries: ReadonlyMap<string, WatchEntry>;
  /** false: quota or SecurityError, the list is only on this page */
  persisted: boolean;
}

// half a surrogate pair cannot be written in an address: encodeURIComponent throws
function isSymbol(value: unknown): value is string {
  return (
    typeof value === "string" && value !== "" && value.length <= SYMBOL_MAX &&
    value === value.trim() && !/[\p{Cc}\p{Cs}]/u.test(value)
  );
}

function isDay(value: unknown): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const time = Date.parse(`${value}T00:00:00Z`);
  // 2026-02-30 is read as March 2 by some engines
  return !Number.isNaN(time) && new Date(time).toISOString().startsWith(value);
}

const isNote = (value: unknown): value is string => typeof value === "string" && value.length <= NOTE_MAX;

function isEntry(value: unknown): value is WatchEntry {
  const e = value as Partial<WatchEntry> | null;
  return !!e && isSymbol(e.symbol) && isDay(e.added) && isNote(e.note);
}

function today(): string {
  const now = new Date();
  const two = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

// ------------------------------------------------------------------- store

interface State extends Watchlist {
  /** every stored entry: one that cannot be read is kept, not shown */
  all: readonly unknown[];
}

function toState(all: readonly unknown[], persisted: boolean): State {
  const entries = new Map<string, WatchEntry>();
  for (const entry of all) if (isEntry(entry) && !entries.has(entry.symbol)) entries.set(entry.symbol, entry);
  return { all, entries, persisted };
}

let state = toState([], true);
/** the stored text `state` was read from */
let raw: string | null = null;
type Change = (all: readonly unknown[]) => readonly unknown[];
/** the changes that are only on this page, made again on what is stored by then */
let pending: Change[] = [];
/** removed on this page: starring it again gives its day and note back */
const removed = new Map<string, WatchEntry>();
const listeners = new Set<() => void>();

function parseStored(text: string | null): unknown[] {
  try {
    const parsed: unknown = JSON.parse(text ?? "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function refresh(): State {
  // a change that is only on this page stays there: the alert says so
  if (!state.persisted) return state;
  try {
    const text = localStorage.getItem(WATCHLIST_KEY);
    if (text !== raw) {
      raw = text;
      state = toState(parseStored(text), true);
    }
  } catch {
    /* blocked: what this page has */
  }
  return state;
}

// from what is stored now: another tab may have changed it since
function update(change: Change): void {
  const before = refresh().all;
  let next = change(before);
  if (next === before) return;
  pending.push(change);
  let persisted = true;
  try {
    if (pending.length > 1) {
      const stored = parseStored(localStorage.getItem(WATCHLIST_KEY));
      next = pending.reduce<readonly unknown[]>((all, again) => again(all), stored);
    }
    const text = JSON.stringify(next);
    localStorage.setItem(WATCHLIST_KEY, text);
    raw = text;
    pending = [];
  } catch {
    persisted = false;
  }
  state = toState(next, persisted);
  for (const listener of listeners) listener();
}

// another tab (no key: the storage was cleared)
function onStorage({ key }: StorageEvent): void {
  if (key !== WATCHLIST_KEY && key !== null) return;
  const before = state;
  if (refresh() !== before) for (const listener of listeners) listener();
}

function subscribe(listener: () => void): () => void {
  if (listeners.size === 0) {
    window.addEventListener("storage", onStorage);
    refresh();
  }
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) window.removeEventListener("storage", onStorage);
  };
}

// a grid asks once per row: the storage is only read when nothing listens to it
export const getWatchlist = (): Watchlist => (listeners.size ? state : refresh());

export const useWatchlist = (): Watchlist => useSyncExternalStore(subscribe, getWatchlist);
export const useIsWatched = (symbol: string): boolean =>
  useSyncExternalStore(subscribe, () => getWatchlist().entries.has(symbol));

const symbolOf = (entry: unknown): unknown => (entry as Partial<WatchEntry> | null)?.symbol;

export function watch(symbol: string): void {
  if (!isSymbol(symbol)) return;
  const added = removed.get(symbol) ?? { symbol, added: today(), note: "" };
  update((all) => (all.some((entry) => isEntry(entry) && entry.symbol === symbol) ? all : [...all, added]));
  removed.delete(symbol);
}

export function unwatch(symbol: string): void {
  const entry = refresh().entries.get(symbol);
  if (!entry) return;
  removed.set(symbol, entry);
  update((all) => all.filter((other) => symbolOf(other) !== symbol));
}

export function setNote(symbol: string, note: string): void {
  update((all) => {
    const at = all.findIndex((entry) => isEntry(entry) && entry.symbol === symbol);
    if (at < 0) return all;
    return all.map((entry, i) => (i === at ? { ...(entry as WatchEntry), note: note.slice(0, NOTE_MAX) } : entry));
  });
}

// ------------------------------------------------------------------- query

/** The screens that show these symbols: one, or as many as the longest query
 *  both engines accept makes necessary. Never one that leaves some out. */
export function watchlistQueries(symbols: Iterable<string>): { dsl: string; symbols: string[] }[] {
  const [head, tail] = ["symbol IN (", ")"];
  const parts: { values: string[]; symbols: string[] }[] = [];
  let length = 0;
  for (const symbol of symbols) {
    const value = quote(symbol);
    // counted in code points, like the parsers; one more for the comma
    const size = [...value].length + 1;
    if (!parts.length || length + size > MAX_QUERY_LENGTH) {
      parts.push({ values: [], symbols: [] });
      length = head.length + tail.length - 1;
    }
    length += size;
    parts[parts.length - 1].values.push(value);
    parts[parts.length - 1].symbols.push(symbol);
  }
  return parts.map(({ values, symbols: named }) => ({ dsl: `${head}${values.join(",")}${tail}`, symbols: named }));
}

// -------------------------------------------------------------------- file

export function exportWatchlist(): string {
  const companies = [...getWatchlist().entries.values()].map(({ symbol, added, note }) => ({ symbol, added, note }));
  return `${JSON.stringify({ kind: FILE_KIND, version: FILE_VERSION, companies }, null, 2)}\n`;
}

const hasOnly = (value: object, keys: string[]): boolean =>
  Object.keys(value).length === keys.length && keys.every((key) => Object.hasOwn(value, key));

/** The entries of an exported file. Throws, with a message to show, at the
 *  first thing that is not as exported: a file is taken whole or not at all. */
export function parseWatchlistFile(text: string): WatchEntry[] {
  let file: unknown;
  try {
    file = JSON.parse(text);
  } catch {
    throw new Error("This file is not JSON.");
  }
  const { kind, version, companies } = (file ?? {}) as Record<string, unknown>;
  if (kind !== FILE_KIND) throw new Error("This file is not a crible watchlist.");
  if (version !== FILE_VERSION) throw new Error("This watchlist was exported by another version of crible.");
  if (!Array.isArray(companies) || !hasOnly(file as object, ["kind", "version", "companies"])) {
    throw new Error("This watchlist file is damaged.");
  }
  const seen = new Set<string>();
  companies.forEach((entry: unknown, i) => {
    if (!isEntry(entry) || !hasOnly(entry, ["symbol", "added", "note"])) {
      throw new Error(`Company ${i + 1} in this file is not valid.`);
    }
    if (seen.has(entry.symbol)) throw new Error(`Company ${i + 1} in this file is there twice.`);
    seen.add(entry.symbol);
  });
  return companies as WatchEntry[];
}

/** Adds what is not listed yet. A company already listed keeps its day and its
 *  note; an empty note takes the one of the file. */
export function importWatchlist(incoming: readonly WatchEntry[]): { added: number; noted: number; kept: number } {
  let count = { added: 0, noted: 0, kept: 0 };
  update((all) => {
    // counted anew when the change is made again
    count = { added: 0, noted: 0, kept: 0 };
    const bySymbol = new Map(incoming.map((entry) => [entry.symbol, entry]));
    const next = all.map((entry) => {
      if (!isEntry(entry)) return entry;
      const theirs = bySymbol.get(entry.symbol);
      if (!theirs) return entry;
      bySymbol.delete(entry.symbol);
      if (entry.note === "" && theirs.note !== "") {
        count.noted += 1;
        return { ...entry, note: theirs.note };
      }
      count.kept += 1;
      return entry;
    });
    count.added = bySymbol.size;
    return count.added || count.noted ? [...next, ...bySymbol.values()] : all;
  });
  return count;
}
