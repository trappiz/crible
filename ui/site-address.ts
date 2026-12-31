// index.html names the address of the source repository's site. A site built for
// another address must not: search engines would drop it as a copy.

/** The page with `address` in place of the one it was written for. It loses its
 * preview image, which only the original site serves; the credits stay. */
export function withSiteAddress(html: string, address: string | undefined): string {
  if (!address) return html;
  const { protocol, origin, pathname } = new URL(address); // not an address: the build stops
  if (!/^https?:$/.test(protocol)) throw new Error(`VITE_SITE_URL must start with https://, not ${protocol}`);
  const site = `${origin}${pathname.replace(/\/*$/, "/")}`;
  const written = /<link rel="canonical" href="([^"]+)"/.exec(html)?.[1];
  if (!written) throw new Error("index.html has no canonical link");
  if (site === written) return html;
  return html
    .replace(/^.*(<meta property="og:image|"image": ).*\n/gm, "")
    .replace('content="summary_large_image"', 'content="summary"')
    .replaceAll(`"${written}"`, () => `"${site}"`);
}
