[Docs home](README.md) › Running crible

# Single sign-on

crible can ask people to sign in before they see anything. It uses OpenID Connect (OIDC), so
it works with a provider such as Pocket-ID, Authelia, Authentik or Keycloak. crible has no
user names or passwords of its own.

**It is off by default.** If you set none of the variables below, crible has no sign-in, and
anyone who can reach its port can use it.

This page uses Docker Compose. On Kubernetes, the Helm chart has a value for each of these settings: [Ask for a
sign-in](run/kubernetes.md#ask-for-a-sign-in).

## Turn it on

You need three values: the address of your provider, a client ID, and the address where people
open crible. With Docker Compose, put them in a `.env` file next to `docker-compose.yml`:

```bash
CRIBLE_OIDC_ISSUER=https://id.example.com
CRIBLE_OIDC_CLIENT_ID=your-client-id
CRIBLE_OIDC_CLIENT_SECRET=your-client-secret
CRIBLE_PUBLIC_URL=https://crible.example.com
CRIBLE_SESSION_SECRET=the-output-of-openssl-rand-hex-32
CRIBLE_OIDC_ALLOWED_EMAILS=you@example.com
```

Then run `docker compose up -d`. In your provider, allow this callback address (also called
redirect URI):

```
https://crible.example.com/auth/callback
```

If a value is missing or wrong, crible does not start, and the last line of its log says what to
fix.

**Then check that it asks.** Open crible in a private window: it must show « Sign in to crible ». An image older than the
sign-in (`v0.22.3` and before) does not know these variables and stays open to everyone, without an error.

## Variables

An empty value counts as not set.

| Variable | Needed | What it does |
| --- | --- | --- |
| `CRIBLE_OIDC_ISSUER` | yes | The address of your provider, exactly as it writes it itself, last slash included. |
| `CRIBLE_OIDC_CLIENT_ID` | yes | The client ID your provider gave you. |
| `CRIBLE_PUBLIC_URL` | yes | The address people type to open crible. No path: crible must be at the root of its host. |
| `CRIBLE_OIDC_CLIENT_SECRET` | no | The client secret. Leave it out for a public client. |
| `CRIBLE_SESSION_SECRET` | advised | Signs the cookies. At least 32 bytes: `openssl rand -hex 32` makes one. Without it, a restart of crible signs everyone out. |
| `CRIBLE_OIDC_ALLOWED_EMAILS` | no | Who may come in, by email. Separate with commas. |
| `CRIBLE_OIDC_ALLOWED_GROUPS` | no | Who may come in, by group. Separate with commas. Capital letters count. |
| `CRIBLE_OIDC_SCOPES` | no | What to ask the provider for, separated by spaces. The default is `openid profile email`, plus `groups` when you set a list of groups. |
| `CRIBLE_SESSION_HOURS` | no | How long people stay signed in, in whole hours. The default is 12. |

The two secrets can also come from a file. Set `CRIBLE_OIDC_CLIENT_SECRET_FILE` or
`CRIBLE_SESSION_SECRET_FILE` to its path inside the container, and mount the file there.

### Who may come in

- **No list**: everyone your provider lets through.
- **One list or both**: a person needs to be on at least one of them.
- **An email counts only if the provider says it is verified** (`email_verified`). Otherwise
  someone could type your address into their own account.

If you change a list, everyone has to sign in again after the restart. So a person you removed is
out at once.

## Pocket-ID, step by step

The names of the buttons can differ a little between versions.

1. In Pocket-ID, open the administration, then **OIDC Clients**, and add a client. Call it `crible`.
2. As callback URL, enter `https://crible.example.com/auth/callback`, with your own address.
3. Leave **Public client** off. If there is a **PKCE** switch, you can turn it on: crible always
   uses PKCE.
4. Save. Copy the client ID and the client secret. The secret is shown only once.
5. Put both in your `.env` file, as shown above. `CRIBLE_OIDC_ISSUER` is the address of Pocket-ID,
   for example `https://id.example.com`, without a slash at the end.
6. Choose who may come in. You can pick the groups allowed to use the client in Pocket-ID itself,
   or set one of the lists in crible. For a group, use its **name**, not its friendly name.
7. Run `docker compose up -d`, open crible, and click **Sign in**.

If you are refused although your email is on the list, check that Pocket-ID marks your email as
verified.

## Other providers

- **Authentik**: the issuer is the address of the application, such as
  `https://auth.example.com/application/o/crible/`. Keep the last slash.
- **Keycloak**: the issuer is the address of the realm, such as
  `https://auth.example.com/realms/home`. Keycloak has no `groups` scope at first: create one with
  a group mapper, or set `CRIBLE_OIDC_SCOPES=openid profile email` and add the mapper to the
  client. With full group paths on, a group is written `/family`.
- **Authelia**: the issuer is the address of Authelia, such as `https://auth.example.com`.

## Put https in front

crible itself speaks plain http. Put a reverse proxy with https in front of it (Caddy, Traefik,
nginx, or the one of your NAS), and give the https address as `CRIBLE_PUBLIC_URL`. The proxy needs
no special headers.

An `http://` address works too, for a test on your own machine. Anywhere else, someone on the
same network could take over a session. crible writes a warning in its log.

The crible container must be able to reach the provider at the address in `CRIBLE_OIDC_ISSUER`. If
your provider has a certificate from your own authority, set `SSL_CERT_FILE` to a file that holds
that authority. It takes the place of the usual list, so add the public authorities to the file if
you need them too. `docker-compose.yml` does not pass this one: add it to the `api` service.

## How it works

- Everything is closed until you sign in: the pages, the files, the API and its documentation. Only
  `/healthz` (for health checks) and the few `/auth/` addresses of the sign-in itself stay open.
- crible sends you to the provider and gets a signed answer back. It checks who signed it, for whom,
  when, and that it belongs to the sign-in you started.
- It then sets a signed cookie with your ID at the provider, your name, your email and an end time.
  It keeps nothing about you on the server, and does not store the provider's tokens.
- The link you opened is kept. You land on the same screen or company after you sign in.
- Your name and a **Sign out** button are at the bottom of the **Status** view.
- If the provider is down, people who are signed in carry on. New sign-ins get a page that says so.

## What it does not do

- **No roles.** Everyone who is signed in sees the same data and can do the same things.
- **No API keys.** A script cannot sign in. Run it with the CLI on the machine that has the data.
- **The CLI and the MCP server are not covered.** They read the data files directly. Whoever can
  read those files needs no sign-in.
- **Signing out ends crible's session only.** You may still be signed in at the provider, and then
  the next sign-in asks for nothing.
- **A block at the provider is not seen at once.** The session lasts until its end time. To end all
  sessions now, change `CRIBLE_SESSION_SECRET` and restart.

## When it does not work

The log says why a sign-in was stopped: `docker compose logs api`, or on Kubernetes
`kubectl -n crible logs deploy/crible -c api`.

| What you see | What to check |
| --- | --- |
| crible does not start | The last line of the log names the variable. |
| crible opens without asking | The image is older than the sign-in, or the variables do not reach the `api` container. |
| "The identity provider does not answer" | Can the container reach the provider? Is its certificate known? |
| "unexpected answer", and the log says `calls itself` | Copy the address from the log into `CRIBLE_OIDC_ISSUER`. |
| "unexpected answer", and the log says `invalid_client` | The client ID or the secret. |
| The provider complains about the redirect or callback address | It must be `CRIBLE_PUBLIC_URL` followed by `/auth/callback`. |
| "The identity provider did not sign you in" | The provider refused. Is this person, or their group, allowed to use the client there? |
| "This sign-in is no longer valid" | It took more than 10 minutes, or a second one was started. Try again. |
| "This account may not open crible" | The lists, and whether the email is verified. |
| "Sign-in refused", and the log says `ExpiredSignatureError` or `ImmatureSignatureError` | The clocks of the two machines. |
| Everyone has to sign in again and again | Set `CRIBLE_SESSION_SECRET`. All copies of crible need the same one. |

## Next

- [Security](SECURITY.md) — what crible protects, and what it does not
- [Run with Docker](run/docker.md) · [Run on Kubernetes](run/kubernetes.md)
