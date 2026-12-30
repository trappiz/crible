// T-020 — appearance preferences, rendered as a section of the Status view.
// The provider inventory that used to live here is intentionally GONE from
// the UI: sources are an operator concern (docs/DATA-SOURCES.md is the
// ledger), not something a screener user should have to see.

import { type Appearance, COLORS, DEFAULT_APPEARANCE, TEXT_SIZES } from "../appearance";
import type { ThemePref } from "../theme";

interface Props {
  pref: ThemePref;
  onPref: (pref: ThemePref) => void;
  appearance: Appearance;
  onAppearance: (appearance: Appearance) => void;
}

const THEMES: { pref: ThemePref; label: string }[] = [
  { pref: "auto", label: "Auto (follow the system)" },
  { pref: "dark", label: "Dark (phosphore)" },
  { pref: "light", label: "Light (paper terminal)" },
];

export function AppearanceSection({ pref, onPref, appearance, onAppearance }: Props) {
  const { hue, textSize } = appearance;
  const isDefault = hue === DEFAULT_APPEARANCE.hue && textSize === DEFAULT_APPEARANCE.textSize;
  return (
    <>
      <h2>Appearance</h2>
      <div className="view-body appearance">
        <fieldset className="theme-pref">
          <legend className="meta">theme</legend>
          {THEMES.map((theme) => (
            <label key={theme.pref}>
              <input
                type="radio"
                name="theme"
                checked={pref === theme.pref}
                onChange={() => onPref(theme.pref)}
              />{" "}
              {theme.label}
            </label>
          ))}
        </fieldset>
        <fieldset className="theme-pref">
          <legend className="meta">text size</legend>
          {TEXT_SIZES.map((size) => (
            <label key={size.value}>
              <input
                type="radio"
                name="text-size"
                checked={textSize === size.value}
                onChange={() => onAppearance({ ...appearance, textSize: size.value })}
              />{" "}
              {size.name} ({size.value}%)
            </label>
          ))}
        </fieldset>
        <fieldset className="theme-pref">
          <legend className="meta">color</legend>
          {COLORS.map((color) => (
            <label key={color.name}>
              <input
                type="radio"
                name="color"
                checked={hue === color.hue}
                onChange={() => onAppearance({ ...appearance, hue: color.hue })}
              />{" "}
              <span
                className="color-swatch"
                aria-hidden="true"
                style={{ background: `oklch(0.7 0.12 ${color.hue ?? 55})` }}
              />{" "}
              {color.name}
            </label>
          ))}
          <label>
            Any other hue{" "}
            <input
              className="hue-slider"
              type="range"
              min={0}
              max={359}
              value={hue ?? 55}
              onChange={(event) => onAppearance({ ...appearance, hue: Number(event.target.value) })}
            />
          </label>
        </fieldset>
        <button disabled={isDefault} onClick={() => onAppearance(DEFAULT_APPEARANCE)}>
          Reset size and color
        </button>
      </div>
    </>
  );
}
