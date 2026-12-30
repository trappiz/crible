// Text size and colour: stored, applied to <html>, and the same before the
// first paint as after it.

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
