import { describe, expect, it } from "vitest";
import html from "../../index.html?raw";
import { withSiteAddress } from "../../site-address";

const OURS = "https://crible.maxgfr.fr/";
const jsonLd = (page: string) =>
  JSON.parse(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/.exec(page)![1]) as Record<string, unknown>;

describe("the address in index.html", () => {
  it("stays as it is when nothing is set, or for the site it was written for", () => {
    for (const address of [undefined, "", OURS, "https://crible.maxgfr.fr"])
      expect(withSiteAddress(html, address)).toBe(html);
  });

  it.each([
    ["https://someone.github.io/crible", "https://someone.github.io/crible/"],
    ["https://stocks.example.com/", "https://stocks.example.com/"],
    ["https://example.com/$&/", "https://example.com/$&/"],
  ])("becomes %s everywhere a page says where it is", (address, site) => {
    const page = withSiteAddress(html, address);
    expect(page).toContain(`<link rel="canonical" href="${site}" />`);
    expect(page).toContain(`<meta property="og:url" content="${site}" />`);
    expect(jsonLd(page).url).toBe(site);
    expect(page).not.toContain(`"${OURS}"`);
  });

  it("drops the preview image, which only the original site has", () => {
    const page = withSiteAddress(html, "https://someone.github.io/crible");
    expect(page).not.toMatch(/og:image|og\.png|summary_large_image/);
    expect(jsonLd(page)).not.toHaveProperty("image");
    expect(jsonLd(page).author).toEqual(jsonLd(html).author);
  });

  it("refuses what is not an address", () => {
    expect(() => withSiteAddress(html, "someone.github.io")).toThrow();
    expect(() => withSiteAddress(html, "javascript:alert(1)")).toThrow(/https/);
  });
});
