// "Watchlist (n)" next to the presets: runs the starred companies as an ordinary
// screen, symbol IN (…). Its menu exports and imports the list, and holds the
// parts of a list that is too long for one query.

import { useEffect, useMemo, useRef, useState } from "react";
import {
  exportWatchlist,
  IMPORT_MAX_BYTES,
  importWatchlist,
  parseWatchlistFile,
  useWatchlist,
  watchlistQueries,
} from "../watchlist-store";

interface Props {
  onOpen: (dsl: string) => void;
  /** the query of the rows on screen, null while there are none to speak of */
  activeDsl: string | null;
  /** those rows, all of them */
  rows: Record<string, unknown>[];
  hrefFor: (symbol: string) => string;
}

const ABSENT_SHOWN = 5;
const companies = (n: number) => `${n.toLocaleString("en-US")} ${n === 1 ? "company" : "companies"}`;

export function WatchlistControl({ onOpen, activeDsl, rows, hrefFor }: Props) {
  const { entries, persisted } = useWatchlist();
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const parts = useMemo(() => watchlistQueries(entries.keys()), [entries]);
  // starred, asked for, and not in the answer: said, or the list looks shorter
  const shown = new Set(rows.map((row) => row.symbol));
  const absent = parts.find((part) => part.dsl === activeDsl)?.symbols.filter((symbol) => !shown.has(symbol)) ?? [];

  const toggleMenu = () => {
    setMessage(null);
    setOpen((v) => !v);
  };
  const run = (dsl: string) => {
    setOpen(false);
    onOpen(dsl);
  };

  const download = () => {
    const url = URL.createObjectURL(new Blob([exportWatchlist()], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "crible-watchlist.json";
    link.click();
    // like the CSV export: some browsers cancel a download revoked at once
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  };

  const importFile = async (file: File) => {
    try {
      if (file.size > IMPORT_MAX_BYTES) throw new Error("This file is too large for a watchlist.");
      const { added, noted, kept } = importWatchlist(parseWatchlistFile(await file.text()));
      const text = [
        `${companies(added)} added`,
        ...(noted ? [`${companies(noted)} given the note of the file`] : []),
        ...(kept ? [`${companies(kept)} already listed, left as before`] : []),
      ].join("; ");
      setMessage({ text: `${text}.`, failed: false });
    } catch (err) {
      setMessage({ text: `${err instanceof Error ? err.message : String(err)} Nothing was imported.`, failed: true });
    }
  };

  let first = 1;
  return (
    <>
      <div
        className="picker watchlist"
        ref={rootRef}
        onKeyDown={(event) => {
          if (event.key !== "Escape" || !open) return;
          setOpen(false);
          menuButtonRef.current?.focus();
        }}
      >
        <button
          title={
            parts.length === 1
              ? "Show the starred companies in the screener"
              : parts.length === 0
                ? "No company is starred yet"
                : "Too many companies for one screen: choose a part"
          }
          aria-expanded={parts.length === 1 ? undefined : open}
          onClick={() => (parts.length === 1 ? run(parts[0].dsl) : toggleMenu())}
        >
          Watchlist ({entries.size.toLocaleString("en-US")})
        </button>
        <button
          ref={menuButtonRef}
          aria-label="Watchlist options"
          title="Watchlist options"
          aria-expanded={open}
          aria-haspopup="true"
          onClick={toggleMenu}
        >
          ⋯
        </button>
        {open && (
          <div className="picker-menu watchlist-menu">
            {parts.length === 0 && (
              <p>No company yet. Star one with ☆ in the grid or in its panel to list it here.</p>
            )}
            {parts.length > 1 && (
              <div role="group" aria-label="Parts of the watchlist">
                <p>A query can only name so many companies, so the list opens in parts:</p>
                {parts.map((part) => {
                  const from = first;
                  first += part.symbols.length;
                  return (
                    <button key={part.dsl} onClick={() => run(part.dsl)}>
                      Companies {from.toLocaleString("en-US")}–{(first - 1).toLocaleString("en-US")}
                    </button>
                  );
                })}
              </div>
            )}
            <div className="watchlist-files">
              <button disabled={entries.size === 0} onClick={download}>
                Export (JSON)
              </button>
              <button onClick={() => fileRef.current?.click()}>Import…</button>
              <input
                ref={fileRef}
                type="file"
                accept=".json,application/json"
                aria-label="Watchlist file"
                hidden
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  // the same file can be chosen again
                  event.target.value = "";
                  if (file) void importFile(file);
                }}
              />
            </div>
            {message && (
              <p className={message.failed ? "preset-unsaved" : undefined} role={message.failed ? "alert" : "status"}>
                {message.text}
              </p>
            )}
            <p className="meta">
              Kept in this browser. The exported file holds your notes; the query and its link only hold the symbols.
            </p>
          </div>
        )}
      </div>
      {!persisted && (
        <span className="preset-unsaved" role="alert">
          Storage for this site is full or blocked — the watchlist will lose its last changes on reload.
        </span>
      )}
      {absent.length > 0 && (
        <span className="meta watchlist-absent" role="status">
          {companies(absent.length)} of the watchlist {absent.length === 1 ? "has" : "have"} no row in this data:{" "}
          {absent.slice(0, ABSENT_SHOWN).map((symbol, i) => (
            <span key={symbol}>
              {i > 0 && ", "}
              <a href={hrefFor(symbol)}>{symbol}</a>
            </span>
          ))}
          {absent.length > ABSENT_SHOWN && ` and ${absent.length - ABSENT_SHOWN} more`}
        </span>
      )}
    </>
  );
}
