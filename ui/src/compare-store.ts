// The comparison tray: the symbols picked for the side-by-side view, kept in
// localStorage. Same try/catch contract as theme.ts: storage may be missing,
// full, or hold anything.

export const COMPARE_KEY = "crible-compare";
export const MAX_COMPARED = 4;

// half a surrogate pair: encodeURIComponent throws on it, so no link can hold it
const LONE_SURROGATE = /\p{Surrogate}/u;

/** Non-empty strings, once each, in their order. */
export function uniqueSymbols(values: readonly unknown[]): string[] {
  const symbols = values.filter((v): v is string => typeof v === "string").map((v) => v.trim());
  return [...new Set(symbols)].filter((s) => s && !LONE_SURROGATE.test(s));
}

export function loadTray(): string[] {
  try {
    const parsed: unknown = JSON.parse(window.localStorage.getItem(COMPARE_KEY) ?? "[]");
    return Array.isArray(parsed) ? uniqueSymbols(parsed).slice(0, MAX_COMPARED) : [];
  } catch {
    return []; // storage unavailable or garbage
  }
}

export function saveTray(symbols: readonly string[]): void {
  try {
    window.localStorage.setItem(COMPARE_KEY, JSON.stringify(symbols));
  } catch {
    /* non-persistent is fine */
  }
}
