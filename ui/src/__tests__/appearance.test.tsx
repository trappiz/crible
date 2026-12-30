// Text size and colour: stored, applied to <html>, and the same before the
// first paint as after it.

import { readFileSync } from "node:fs";
import { fireEvent, render, screen as rtl } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import indexHtml from "../../index.html?raw";
import {
  accentHue,
  applyAppearance,
  COLORS,
  DEFAULT_APPEARANCE,
  loadAppearance,
  parseAppearance,
  saveAppearance,
} from "../appearance";
import { AppearanceSection } from "../components/AppearanceSection";

const root = document.documentElement;

beforeEach(() => {
  localStorage.clear();
  root.removeAttribute("style");
  delete root.dataset.hue;
});

describe("parseAppearance", () => {
  it("reads back what was saved", () => {
    saveAppearance({ hue: 195, textSize: 130 });
    expect(loadAppearance()).toEqual({ hue: 195, textSize: 130 });
  });

  it.each([null, "", "garbage", "null", "[]", '{"hue":"red","textSize":9000}', '{"hue":-1}'])(
    "falls back to the design for %s",
    (stored) => expect(parseAppearance(stored)).toEqual(DEFAULT_APPEARANCE),
  );
});

describe("applyAppearance", () => {
  it("stores nothing for the default", () => {
    saveAppearance({ hue: null, textSize: 115 });
    saveAppearance({ hue: null, textSize: 100 });
    expect(localStorage.length).toBe(0);
    expect(loadAppearance()).toEqual({ hue: null, textSize: 100 });
  });

  it("sets the hue and the size, and takes the hue back", () => {
    applyAppearance({ hue: 195, textSize: 115 });
    expect(root.style.getPropertyValue("--hue")).toBe("195");
    expect(root.style.getPropertyValue("--text-size")).toBe("1.15");
    expect(root.dataset.hue).toBe("");
    applyAppearance(DEFAULT_APPEARANCE);
    expect(root.dataset.hue).toBeUndefined();
    expect(root.style.getPropertyValue("--hue")).toBe("");
  });

  it("keeps the accent apart from every colour on offer", () => {
    for (const { hue } of COLORS) {
      if (hue !== null) expect(Math.abs(accentHue(hue) - hue)).toBeGreaterThanOrEqual(45);
    }
  });
});

describe("the stylesheets", () => {
  const tokens = readFileSync("src/tokens.css", "utf8");
  const styles = readFileSync("src/styles.css", "utf8");

  /** WCAG luminance of an oklch() colour, clipped to sRGB as browsers paint it. */
  const luminance = ([l, c, h]: number[]) => {
    const a = c * Math.cos((h * Math.PI) / 180);
    const b = c * Math.sin((h * Math.PI) / 180);
    const L = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3;
    const M = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3;
    const S = (l - 0.0894841775 * a - 1.291485548 * b) ** 3;
    const clip = (x: number) => Math.min(1, Math.max(0, x));
    return (
      0.2126 * clip(4.0767416621 * L - 3.3077115913 * M + 0.2309699292 * S) +
      0.7152 * clip(-1.2684380046 * L + 2.6097574011 * M - 0.3413193965 * S) +
      0.0722 * clip(-0.0041960863 * L - 0.7034186147 * M + 1.707614701 * S)
    );
  };
  const token = (theme: string, name: string, hue: number) => {
    // the values of the chosen hue first, then those of the theme
    for (const selector of [`[data-theme="${theme}"][data-hue]`, `[data-theme="${theme}"]`]) {
      const block = tokens.split(`:root${selector} {`)[1].split("}")[0];
      const value = new RegExp(`--color-${name}: oklch\\((.+)\\);`).exec(block);
      if (value) return value[1].replace("var(--hue)", String(hue)).split(" ").map(Number);
    }
    throw new Error(`no --color-${name} in ${theme}`);
  };
  const lowestContrast = (theme: string, name: string, against: string) =>
    Math.min(
      ...Array.from({ length: 360 }, (_, hue) => {
        const [low, high] = [name, against]
          .map((color) => luminance(token(theme, color, hue)))
          .sort((x, y) => x - y);
        return (high + 0.05) / (low + 0.05);
      }),
    );

  it.each([
    ["dark", 8.7],
    ["light", 4.6],
  ])("keeps the contrast of every hue in %s", (theme, minimum) => {
    expect(lowestContrast(theme, "primary", "bg-raised")).toBeGreaterThanOrEqual(minimum);
    expect(lowestContrast(theme, "primary", "on-primary")).toBeGreaterThanOrEqual(minimum);
  });

  it.each(["dark", "light"])("draws the chart series at 3:1 at least in %s", (theme) => {
    for (const series of ["series-1", "series-2", "series-3"]) {
      expect(lowestContrast(theme, series, "bg-raised")).toBeGreaterThanOrEqual(3);
    }
  });

  it("wraps the top bar at any width: larger text does not fit a tablet", () => {
    const rule = /^\.topbar \{([^}]*)\}/m.exec(styles)![1];
    expect(rule).toMatch(/flex-wrap: wrap;/);
  });
});

describe("index.html pre-paint script", () => {
  const script = /<script>([\s\S]*?)<\/script>/.exec(indexHtml)![1];
  const read = () => [
    root.dataset.hue,
    root.style.getPropertyValue("--hue"),
    root.style.getPropertyValue("--accent-hue"),
    root.style.getPropertyValue("--text-size") || "1",
  ];

  it.each([
    null, "garbage", "null", '{"hue":0,"textSize":100}', '{"hue":195,"textSize":130}',
    '{"hue":300,"textSize":80}', '{"hue":256,"textSize":160}', '{"hue":360,"textSize":161}', '{"hue":null,"textSize":90}',
  ])("matches applyAppearance for %s", (stored) => {
    if (stored !== null) localStorage.setItem("crible-appearance", stored);
    new Function(script)();
    const before = read();
    applyAppearance(loadAppearance());
    expect(before).toEqual(read());
  });
});

describe("AppearanceSection", () => {
  it("names the slider, and offers no colour that reads as a gain", () => {
    render(
      <AppearanceSection pref="dark" onPref={vi.fn()} appearance={DEFAULT_APPEARANCE} onAppearance={vi.fn()} />,
    );
    expect(rtl.getByRole("slider", { name: /hue/i })).toBeInTheDocument();
    expect(rtl.getByRole("group", { name: "color" })).toBeInTheDocument();
    expect(rtl.queryByRole("radio", { name: /green/i })).toBeNull(); // --color-gain is hue 150
  });

  it("changes one preference and keeps the other", () => {
    const onAppearance = vi.fn();
    render(
      <AppearanceSection pref="dark" onPref={vi.fn()} appearance={{ hue: 195, textSize: 115 }} onAppearance={onAppearance} />,
    );
    fireEvent.click(rtl.getByRole("radio", { name: /largest/i }));
    expect(onAppearance).toHaveBeenLastCalledWith({ hue: 195, textSize: 150 });
    fireEvent.click(rtl.getByRole("radio", { name: /blue/i }));
    expect(onAppearance).toHaveBeenLastCalledWith({ hue: 250, textSize: 115 });
    fireEvent.change(rtl.getByRole("slider"), { target: { value: "20" } });
    expect(onAppearance).toHaveBeenLastCalledWith({ hue: 20, textSize: 115 });
    fireEvent.click(rtl.getByRole("button", { name: /reset/i }));
    expect(onAppearance).toHaveBeenLastCalledWith(DEFAULT_APPEARANCE);
  });
});
