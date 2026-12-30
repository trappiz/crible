// The star of a company: a small toggle in the grid, a labelled button with a
// note field in the drawer. Filled or hollow, never told by its colour alone.

import { useId, useState } from "react";
import { NOTE_MAX, setNote, unwatch, useIsWatched, useWatchlist, watch } from "../watchlist-store";

export function WatchStar({ symbol }: { symbol: string }) {
  const watched = useIsWatched(symbol);
  return (
    <button
      type="button"
      className="watch-star"
      aria-label={`Watchlist: ${symbol}`}
      aria-pressed={watched}
      title={watched ? "Remove from the watchlist" : "Add to the watchlist"}
      onClick={(event) => {
        // the row opens the drawer
        event.stopPropagation();
        (watched ? unwatch : watch)(symbol);
      }}
    >
      {watched ? "★" : "☆"}
    </button>
  );
}

interface NoteProps {
  symbol: string;
  /** false: no such company in the data, only offered if it is on the list */
  known: boolean;
}

export function WatchNote({ symbol, known }: NoteProps) {
  const { entries, persisted } = useWatchlist();
  const entry = entries.get(symbol);
  // a note was there when the star was removed here
  const [hadNote, setHadNote] = useState(false);
  // the button stays under the finger that took the company off the list
  const [offered] = useState(known || entry !== undefined);
  const noteId = useId();
  if (!entry && !offered) return null;

  return (
    <div className="watch-note">
      <button
        type="button"
        onClick={() => {
          setHadNote(!!entry?.note);
          (entry ? unwatch : watch)(symbol);
        }}
      >
        {entry ? "★ Remove from watchlist" : "☆ Add to watchlist"}
      </button>
      {entry && <span className="meta">Added {entry.added}</span>}
      {!entry && hadNote && (
        <span className="meta" role="status">
          Removed with its note. Add it again before you reload to get the note back.
        </span>
      )}
      {entry && (
        <>
          <label htmlFor={noteId}>Why I follow it</label>
          <textarea
            id={noteId}
            rows={2}
            maxLength={NOTE_MAX}
            placeholder="A private note, kept in this browser"
            value={entry.note}
            onChange={(event) => setNote(symbol, event.target.value)}
          />
        </>
      )}
      {!persisted && (
        <p className="preset-unsaved" role="alert">
          Storage for this site is full or blocked — this change will be lost on reload.
        </p>
      )}
    </div>
  );
}
