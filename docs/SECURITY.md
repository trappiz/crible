# Security Policy

## Deployment model — read this first

crible ships **without authentication by default** (ADR-0002): it is a
single-operator tool for a **private network**. The README says it plainly and
it bears repeating here:

> Do **not** expose port 8000 directly to the public internet. Put crible
> behind your reverse proxy / VPN, or bind it to loopback.

You can turn on [single sign-on](SSO.md) with your own OpenID Connect provider.
Every page and the whole API then need a signed-in person, except `/healthz` and
the sign-in itself. Until you do, there is no sign-in at all. It does not replace
https: keep a reverse proxy in front. It does not cover the CLI and the MCP
server, which read the data files directly.

Without single sign-on, an exposed instance gives anyone query access to the API and its dataset —
that is a deployment mistake, not a vulnerability. The GitHub Pages demo is
static and holds no server-side state.

What *is* in scope as a vulnerability, for example:

- DSL/SQL injection past the whitelist + parametrization (NFR-011),
- path traversal or file disclosure through the API,
- the ingest pipeline executing untrusted remote content,
- with single sign-on turned on: reading anything without a session, or getting
  one without the provider's agreement,
- secrets leaking into images, logs or published demo data.

## Supported versions

The latest release (and `main`) receive fixes. There are no backports.

## Reporting a vulnerability

Please use **GitHub private vulnerability reporting** (Security → Report a
vulnerability on the repository) rather than a public issue. Include a
reproduction if you can.

This is a solo-maintained project: acknowledgement is best-effort, typically
within a week. Fixes are released as soon as they are ready and credited to
the reporter unless you prefer otherwise.
