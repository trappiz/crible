// The drawer's way into the comparison: adds the company to the tray or takes
// it out, and leads to the view.

import { MAX_COMPARED } from "../compare-store";
import { compareHash } from "../router";

interface Props {
  symbol: string;
  tray: string[];
  onTray: (symbols: string[]) => void;
}

export function CompareToggle({ symbol, tray, onTray }: Props) {
  const added = tray.includes(symbol);
  const full = !added && tray.length >= MAX_COMPARED;
  return (
    <p className="compare-toggle">
      <button
        disabled={full}
        onClick={() => onTray(added ? tray.filter((s) => s !== symbol) : [...tray, symbol])}
      >
        {added ? "Remove from comparison" : "Compare"}
      </button>
      {tray.length > 0 && <a href={compareHash(tray)}>Open the comparison ({tray.length})</a>}
      {full && <span className="meta">It holds {MAX_COMPARED} companies at most: remove one there first.</span>}
    </p>
  );
}
