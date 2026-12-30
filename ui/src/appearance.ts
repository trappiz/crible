// The size of the text and the colour of what can be clicked. Both are a value
// on <html>: tokens.css has the lightness of the colour for each theme, chosen
// so that every hue keeps its contrast. The boot script in index.html does the
// same before the first paint.

export interface Appearance {
  /** hue of the interactive colour, 0–359; null = the design's own amber */
  hue: number | null;
  /** size of the text, in percent of the design's */
  textSize: number;
}

export const DEFAULT_APPEARANCE: Appearance = { hue: null, textSize: 100 };

// no green: it is the colour of a gain (--color-gain)
export const COLORS: { name: string; hue: number | null }[] = [
  { name: "Amber", hue: null },
  { name: "Teal", hue: 195 },
  { name: "Blue", hue: 250 },
  { name: "Violet", hue: 300 },
  { name: "Pink", hue: 350 },
];

export const TEXT_SIZES: { name: string; value: number }[] = [
  { name: "Small", value: 90 },
  { name: "Default", value: 100 },
  { name: "Large", value: 115 },
  { name: "Larger", value: 130 },
  { name: "Largest", value: 150 },
];

const STORAGE_KEY = "crible-appearance";

const within = (value: unknown, low: number, high: number): value is number =>
  typeof value === "number" && value >= low && value <= high;

export function parseAppearance(stored: string | null): Appearance {
  try {
    const { hue, textSize } = JSON.parse(stored ?? "{}");
    return {
      hue: within(hue, 0, 359) ? hue : DEFAULT_APPEARANCE.hue,
      textSize: within(textSize, 80, 160) ? textSize : DEFAULT_APPEARANCE.textSize,
    };
  } catch {
    return DEFAULT_APPEARANCE;
  }
}

/** The accent marks what the interactive colour does not: it moves away from it. */
export function accentHue(hue: number): number {
  return Math.abs(hue - 300) < 45 ? 195 : 300;
}

export function applyAppearance({ hue, textSize }: Appearance): void {
  const root = document.documentElement;
  root.style.setProperty("--text-size", String(textSize / 100));
  if (hue === null) {
    delete root.dataset.hue;
    root.style.removeProperty("--hue");
    root.style.removeProperty("--accent-hue");
  } else {
    root.dataset.hue = "";
    root.style.setProperty("--hue", String(hue));
    root.style.setProperty("--accent-hue", String(accentHue(hue)));
  }
}

export function loadAppearance(): Appearance {
  try {
    return parseAppearance(window.localStorage.getItem(STORAGE_KEY));
  } catch {
    return DEFAULT_APPEARANCE; // storage unavailable (private mode)
  }
}

export function saveAppearance(appearance: Appearance): void {
  try {
    // the default is not a choice: nothing is stored for who never made one
    if (appearance.hue === DEFAULT_APPEARANCE.hue && appearance.textSize === DEFAULT_APPEARANCE.textSize) {
      window.localStorage.removeItem(STORAGE_KEY);
    } else {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(appearance));
    }
  } catch {
    /* non-persistent is fine */
  }
}
