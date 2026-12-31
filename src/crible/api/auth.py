"""Optional single sign-on with OpenID Connect. Off unless CRIBLE_OIDC_ISSUER
and its companions are set (docs/SSO.md): with an empty environment nothing
here runs, except /auth/me which says that it is off.

The flow is the authorization code one, with PKCE, a state and a nonce. crible
keeps no session on the server and stores no token of the provider: a signed
cookie holds who signed in and until when.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import html
import json
import logging
import secrets
import string
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, quote_plus, urlencode, urlsplit

import httpx
import jwt
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("crible.auth")

PREFIX = "CRIBLE_OIDC_"
OIDC_NAMES = {
    PREFIX + name
    for name in (
        "ISSUER",
        "CLIENT_ID",
        "CLIENT_SECRET",
        "CLIENT_SECRET_FILE",
        "SCOPES",
        "ALLOWED_EMAILS",
        "ALLOWED_GROUPS",
    )
}
OTHER_NAMES = {
    "CRIBLE_PUBLIC_URL",
    "CRIBLE_SESSION_SECRET",
    "CRIBLE_SESSION_SECRET_FILE",
    "CRIBLE_SESSION_HOURS",
}
REQUIRED = ("CRIBLE_OIDC_ISSUER", "CRIBLE_OIDC_CLIENT_ID", "CRIBLE_PUBLIC_URL")

# public keys only: with HS* the "key" would be something anybody can read,
# and "none" is no signature at all
ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"]
KEY_TYPES = {"RS": "RSA", "PS": "RSA", "ES": "EC", "Ed": "OKP"}

FLOW_SECONDS = 600  # the time to type a password at the provider
LEEWAY_SECONDS = 60  # clocks that do not agree
PROVIDER_CACHE_SECONDS = 3600
# an unknown key id asks for the keys again, but not more often than this
KEYS_RETRY_SECONDS = 30
# while the provider is down, visitors do not each wait for its timeout
DOWN_SECONDS = 5
TIMEOUT_SECONDS = 10
MAX_NEXT = 2000  # it travels in a cookie, which holds 4 KB

# exact paths, not a prefix: whatever is added later is closed until listed here
PUBLIC_PATHS = frozenset(
    {"/healthz", "/auth/login", "/auth/callback", "/auth/logout", "/auth/signed-out", "/auth/me"}
)
# the interface acts on this header only, never on the 401 of a proxy in front
SIGN_IN_HEADER = {"X-Crible-Sign-In": "required"}
_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)


class AuthConfigError(ValueError):
    """The settings are incomplete or wrong: crible must not start, since the
    operator meant to close it."""


class SignInError(Exception):
    """A sign-in that stops here: a page for the visitor, a reason for the log."""

    def __init__(self, status: int, title: str, text: str, reason: str = ""):
        super().__init__(reason or title)
        self.status, self.title, self.text = status, title, text


# --- settings ---------------------------------------------------------------


@dataclass(frozen=True)
class Settings:
    issuer: str
    client_id: str
    public_url: str
    client_secret: str | None = field(repr=False)
    session_secret: bytes = field(repr=False)
    scopes: str
    allowed_emails: frozenset[str]
    allowed_groups: frozenset[str]
    session_seconds: int

    @property
    def secure(self) -> bool:
        return self.public_url.startswith("https://")

    @property
    def redirect_uri(self) -> str:
        return f"{self.public_url}/auth/callback"


def _web_address(name: str, value: str) -> str:
    try:
        parts = urlsplit(value)
        valid = parts.scheme in ("http", "https") and parts.hostname and parts.port != 0
    except ValueError:
        valid = False
    # urlsplit drops tabs and line breaks without a word
    if not valid or any(c.isspace() or not c.isprintable() for c in value):
        raise AuthConfigError(f"{name} must be a full address such as https://example.com, not {value!r}")
    if parts.username is not None or parts.query or parts.fragment or "?" in value or "#" in value:
        raise AuthConfigError(f"{name} must hold no user name, no ? and no #")
    if parts.scheme == "http" and parts.hostname not in ("localhost", "127.0.0.1", "::1"):
        log.warning("%s is not https: anyone on the network path can take over a sign-in", name)
    return value


def _secret(env: Mapping[str, str], name: str) -> str | None:
    """The value of `name`, or the content of the file `name`_FILE points to."""
    value, path = env.get(name), env.get(f"{name}_FILE")
    if value and path:
        raise AuthConfigError(f"set {name} or {name}_FILE, not both")
    if not path:
        return value
    try:
        value = Path(path).read_text().strip()
    except (OSError, UnicodeDecodeError) as exc:
        raise AuthConfigError(f"{name}_FILE: {path} cannot be read ({type(exc).__name__})") from exc
    if not value:
        raise AuthConfigError(f"{name}_FILE: {path} is empty")
    return value


def _list(env: Mapping[str, str], name: str) -> frozenset[str]:
    raw = env.get(name)
    entries = frozenset(entry.strip() for entry in (raw or "").split(",") if entry.strip())
    if raw and not entries:
        # "," read as "no list" would let everyone in
        raise AuthConfigError(f"{name} is set but names nobody")
    return entries


def _fold(email: str) -> str:
    """Capitals do not count in an address, but only A to Z: casefold() also
    turns letters such as the long s into plain ones, so someone else's address
    would pass for one on the list."""
    return email.translate(_LOWER)


def settings_from_env(environ: Mapping[str, str]) -> Settings | None:
    """None when nothing is set. Anything else is complete and valid, or raises."""
    env = {
        name: value.strip()
        for name, value in environ.items()
        if (name.startswith(PREFIX) or name in OTHER_NAMES) and value.strip()
    }
    if not env:
        return None
    unknown = sorted(name for name in env if name.startswith(PREFIX) and name not in OIDC_NAMES)
    if unknown:
        # a typo in the name of an allow list would let everyone in
        raise AuthConfigError(f"unknown setting: {', '.join(unknown)}")
    missing = [name for name in REQUIRED if name not in env]
    if missing:
        raise AuthConfigError(
            f"single sign-on is partly set up ({', '.join(sorted(env))}): "
            f"also set {', '.join(missing)}, or unset them all to run without sign-in"
        )

    issuer = _web_address("CRIBLE_OIDC_ISSUER", env["CRIBLE_OIDC_ISSUER"])
    if "/.well-known/" in issuer:
        raise AuthConfigError("CRIBLE_OIDC_ISSUER is the address before /.well-known/")
    public_url = _web_address("CRIBLE_PUBLIC_URL", env["CRIBLE_PUBLIC_URL"]).rstrip("/")
    if urlsplit(public_url).path:
        raise AuthConfigError("CRIBLE_PUBLIC_URL must have no path: crible is served at the root of a host")

    emails = frozenset(_fold(e) for e in _list(env, "CRIBLE_OIDC_ALLOWED_EMAILS"))
    if any("@" not in e for e in emails):
        raise AuthConfigError("CRIBLE_OIDC_ALLOWED_EMAILS takes full addresses, separated by commas")
    groups = _list(env, "CRIBLE_OIDC_ALLOWED_GROUPS")

    default_scopes = "openid profile email" + (" groups" if groups else "")
    scopes = env.get("CRIBLE_OIDC_SCOPES", default_scopes).split()
    if "openid" not in scopes:
        raise AuthConfigError("CRIBLE_OIDC_SCOPES must contain openid; separate the scopes with spaces")

    hours = env.get("CRIBLE_SESSION_HOURS", "12")
    if not (hours.isascii() and hours.isdigit() and 1 <= int(hours) <= 8760):
        raise AuthConfigError("CRIBLE_SESSION_HOURS must be a whole number of hours, from 1 to 8760")

    secret = _secret(env, "CRIBLE_SESSION_SECRET")
    if secret is None:
        log.warning("CRIBLE_SESSION_SECRET is not set: a restart of crible signs everyone out")
        session_secret = secrets.token_bytes(32)
    else:
        session_secret = secret.encode()
        if len(session_secret) < 32:
            raise AuthConfigError(
                "CRIBLE_SESSION_SECRET must be at least 32 bytes long; `openssl rand -hex 32` makes one"
            )

    return Settings(
        issuer=issuer,
        client_id=env["CRIBLE_OIDC_CLIENT_ID"],
        public_url=public_url,
        client_secret=_secret(env, "CRIBLE_OIDC_CLIENT_SECRET"),
        session_secret=session_secret,
        scopes=" ".join(scopes),
        allowed_emails=emails,
        allowed_groups=groups,
        session_seconds=int(hours) * 3600,
    )


# --- cookies ----------------------------------------------------------------


class Cookies:
    """The two signed cookies. Each has its own key, so that one can never be
    passed off as the other."""

    def __init__(self, settings: Settings):
        self.settings = settings
        # browsers refuse these prefixes unless the cookie came over https, and
        # __Host- also stops a neighbour domain from planting one
        self.session_name = "__Host-crible_session" if settings.secure else "crible_session"
        self.flow_name = "__Secure-crible_flow" if settings.secure else "crible_flow"
        # who may come in is part of the key: someone taken off the list is out
        # at the next start, not when their session ends
        rules = [
            settings.issuer,
            settings.client_id,
            sorted(settings.allowed_emails),
            sorted(settings.allowed_groups),
        ]
        self._session_key = self._key("session", json.dumps(rules))
        self._flow_key = self._key("flow", "")

    def _key(self, purpose: str, context: str) -> bytes:
        message = f"crible {purpose} v1\n{context}".encode()
        return hmac.new(self.settings.session_secret, message, hashlib.sha256).digest()

    def _set(self, response: Response, name: str, value: str, seconds: int, path: str) -> None:
        response.set_cookie(
            name,
            value,
            max_age=seconds,
            path=path,
            secure=self.settings.secure,
            httponly=True,
            samesite="lax",
        )

    def set_session(self, response: Response, claims: dict) -> None:
        seconds = self.settings.session_seconds
        self._set(response, self.session_name, _seal(claims, self._session_key, seconds), seconds, "/")

    def set_flow(self, response: Response, claims: dict) -> None:
        self._set(
            response, self.flow_name, _seal(claims, self._flow_key, FLOW_SECONDS), FLOW_SECONDS, "/auth"
        )

    def clear_session(self, response: Response) -> None:
        self._set(response, self.session_name, "", 0, "/")

    def clear_flow(self, response: Response) -> None:
        self._set(response, self.flow_name, "", 0, "/auth")

    def session(self, request: HTTPConnection) -> dict | None:
        return _unseal(request.cookies.get(self.session_name), self._session_key)

    def flow(self, request: HTTPConnection) -> dict | None:
        return _unseal(request.cookies.get(self.flow_name), self._flow_key)


def _seal(claims: dict, key: bytes, seconds: int) -> str:
    return jwt.encode({**claims, "exp": int(time.time()) + seconds}, key, algorithm="HS256")


def _unseal(token: str | None, key: bytes) -> dict | None:
    if not token:
        return None
    try:
        return jwt.decode(token, key, algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.PyJWTError:
        return None


# --- pages ------------------------------------------------------------------

# the server never sees what follows the #, and the interface keeps the whole
# screen there: the page adds it to the link. Without JavaScript the link still
# works, and lands on the path alone.
_SCRIPT = (
    'var a=document.getElementById("go");'
    'a.href=a.href.split("?")[0]+"?next="'
    "+encodeURIComponent(location.pathname+location.search+location.hash)"
)
_STYLE = (
    ":root{color-scheme:light dark}"
    "body{margin:0;min-height:100vh;display:grid;place-items:center;font:15px/1.5 system-ui,sans-serif;"
    "background:light-dark(#fff,#080808);color:light-dark(#2a2520,#ece7e0)}"
    "main{max-width:26rem;padding:2rem}h1{font-size:20px;margin:0 0 .5rem}"
    "a{display:inline-block;margin-top:.5rem;padding:.5rem 1rem;border-radius:2px;font-weight:600;"
    "text-decoration:none;background:light-dark(#a4591a,#ec9455);color:light-dark(#fff,#241203)}"
)


def _csp_hash(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


_PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        f"default-src 'none'; style-src {_csp_hash(_STYLE)}; script-src {_csp_hash(_SCRIPT)}; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def _page(
    status: int, title: str, text: str, href: str, label: str, *, keep_hash: bool = False
) -> HTMLResponse:
    script = f"<script>{_SCRIPT}</script>" if keep_hash else ""
    return HTMLResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(title)} - crible</title><style>{_STYLE}</style></head>"
        f"<body><main><h1>{html.escape(title)}</h1><p>{html.escape(text)}</p>"
        f'<a id="go" href="{html.escape(href)}">{html.escape(label)}</a></main>{script}</body></html>',
        status_code=status,
        headers=_PAGE_HEADERS,
    )


def safe_next(value: str | None) -> str:
    """Where to go after the sign-in: a path of this site, else the home page."""
    if (
        not value
        or not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or any(ord(c) < 32 or ord(c) == 127 for c in value)
        or value.startswith("/auth/")
    ):
        return "/"
    # the characters a Location header keeps as they are
    encoded = quote(value, safe=":/%#?=@[]!$&'()*+,;")
    return encoded if len(encoded) <= MAX_NEXT else "/"


def _login_url(settings: Settings, target: str = "/") -> str:
    # on the public address, wherever the visitor is: the cookie set there must
    # come back with the callback, which the provider sends to that address
    return f"{settings.public_url}/auth/login?{urlencode({'next': safe_next(target)})}"


# --- the provider -----------------------------------------------------------


def _untrusted(reason: str) -> SignInError:
    return SignInError(
        403,
        "Sign-in refused",
        "The answer of the identity provider did not pass crible's checks. The log of crible says why.",
        reason,
    )


def _bad_provider(reason: str) -> SignInError:
    return SignInError(
        502,
        "The identity provider gave an unexpected answer",
        "crible could not finish the sign-in. The log of crible says why.",
        reason,
    )


class Provider:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport
        self._lock = asyncio.Lock()
        self._metadata: dict | None = None
        self._metadata_at = 0.0
        self._down_until = 0.0
        self._keys: list[dict] | None = None
        self._keys_at = 0.0

    async def _json(self, method: str, url: str, what: str, **request) -> dict:
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=TIMEOUT_SECONDS) as client:
                response = await client.request(
                    method,
                    url,
                    **{**request, "headers": {"Accept": "application/json", **request.get("headers", {})}},
                )
        # OSError: SSL_CERT_FILE cannot be used. UnicodeError: not a host name
        except (httpx.HTTPError, httpx.InvalidURL, OSError, UnicodeError) as exc:
            raise SignInError(
                503,
                "The identity provider does not answer",
                "crible cannot reach it, so nobody can sign in right now. Try again in a moment.",
                f"{what}: {type(exc).__name__}: {exc}",
            ) from exc
        try:
            body = response.json()
        except ValueError:
            body = None
        if response.status_code != 200:
            # OAuth's error code tells a wrong secret from a wrong redirect URI
            code = body.get("error") if isinstance(body, dict) else None
            raise _bad_provider(f"{what}: HTTP {response.status_code} {str(code or '')[:100]!r}")
        if not isinstance(body, dict):
            raise _bad_provider(f"{what}: not a JSON object")
        return body

    async def metadata(self) -> dict:
        """The discovery document, read at the first sign-in and not at the
        start: crible runs, and serves whoever is signed in, without it."""
        async with self._lock:
            now = time.monotonic()
            if self._metadata is not None and now - self._metadata_at < PROVIDER_CACHE_SECONDS:
                return self._metadata
            if now < self._down_until:
                raise SignInError(
                    503,
                    "The identity provider does not answer",
                    "crible could not reach it a few seconds ago. Try again in a moment.",
                    "discovery: failed a few seconds ago",
                )
            try:
                metadata = await self._discover()
            except SignInError:
                self._down_until = time.monotonic() + DOWN_SECONDS
                raise
            self._metadata, self._metadata_at = metadata, time.monotonic()
            return metadata

    async def _discover(self) -> dict:
        issuer = self.settings.issuer
        url = issuer.rstrip("/") + "/.well-known/openid-configuration"
        document = await self._json("GET", url, "discovery")
        if document.get("issuer") != issuer:
            raise _bad_provider(
                f"discovery: the provider calls itself {document.get('issuer')!r}, "
                f"CRIBLE_OIDC_ISSUER says {issuer!r}: they must be the same, to the last slash"
            )
        for name in ("authorization_endpoint", "token_endpoint", "jwks_uri", "userinfo_endpoint"):
            endpoint = document.get(name)
            if endpoint is None and name == "userinfo_endpoint":
                continue
            if not _is_endpoint(endpoint, https_only=issuer.startswith("https://")):
                raise _bad_provider(f"discovery: {name} is {endpoint!r}")
        return document

    async def _key(self, header: dict) -> jwt.PyJWK:
        """The provider's public key that this token says it was signed with."""
        alg, kid = header.get("alg"), header.get("kid")
        if alg not in ALGORITHMS:
            raise _untrusted(f"ID token: algorithm {alg!r} is not accepted")
        jwks_uri = (await self.metadata())["jwks_uri"]

        def candidates() -> list[dict]:
            return [
                key
                for key in self._keys or []
                if isinstance(key, dict)
                and key.get("kty") == KEY_TYPES[alg[:2]]
                and key.get("alg", alg) == alg
                and key.get("use", "sig") == "sig"
                and (kid is None or key.get("kid") == kid)
            ]

        async with self._lock:
            age = time.monotonic() - self._keys_at
            if (
                self._keys is None
                or age >= PROVIDER_CACHE_SECONDS
                or (not candidates() and age >= KEYS_RETRY_SECONDS)
            ):
                keys = (await self._json("GET", jwks_uri, "keys")).get("keys")
                if not isinstance(keys, list):
                    raise _bad_provider("keys: no list of keys")
                self._keys, self._keys_at = keys, time.monotonic()
        found = candidates()
        if len(found) != 1:
            raise _untrusted(f"ID token: {len(found)} keys of the provider match kid {kid!r}")
        try:
            return jwt.PyJWK(found[0], algorithm=alg)
        except jwt.PyJWTError as exc:
            raise _untrusted(f"ID token: the provider's key is unusable: {type(exc).__name__}") from exc

    async def verify(self, id_token: str, nonce: str) -> dict:
        try:
            key = await self._key(jwt.get_unverified_header(id_token))
            claims = jwt.decode(
                id_token,
                key,
                algorithms=ALGORITHMS,
                issuer=self.settings.issuer,
                audience=self.settings.client_id,
                leeway=LEEWAY_SECONDS,
                options={"require": ["iss", "sub", "aud", "exp", "iat"]},
            )
        except jwt.PyJWTError as exc:
            raise _untrusted(f"ID token: {type(exc).__name__}: {exc}") from exc
        # a token for several audiences names the one it was issued to
        several = isinstance(claims["aud"], list) and len(claims["aud"]) > 1
        if (several or "azp" in claims) and claims.get("azp") != self.settings.client_id:
            raise _untrusted(f"ID token: issued to {claims.get('azp')!r}")
        if not _same(claims.get("nonce"), nonce):
            raise _untrusted("ID token: the nonce is not the one of this sign-in")
        if not claims["sub"] or len(claims["sub"]) > 255:
            raise _untrusted("ID token: no usable sub")
        return claims

    async def exchange(self, code: str, verifier: str) -> dict:
        metadata, settings = await self.metadata(), self.settings
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.redirect_uri,
            "code_verifier": verifier,
        }
        headers = {}
        # basic is what a provider that lists nothing takes
        methods = metadata.get("token_endpoint_auth_methods_supported")
        if not isinstance(methods, list):
            methods = ["client_secret_basic"]
        if settings.client_secret is None:
            form["client_id"] = settings.client_id
        elif "client_secret_basic" in methods or "client_secret_post" not in methods:
            pair = f"{quote_plus(settings.client_id)}:{quote_plus(settings.client_secret)}"
            headers["Authorization"] = "Basic " + base64.b64encode(pair.encode()).decode()
        else:
            form |= {"client_id": settings.client_id, "client_secret": settings.client_secret}
        tokens = await self._json("POST", metadata["token_endpoint"], "token", data=form, headers=headers)
        if not isinstance(tokens.get("id_token"), str):
            raise _bad_provider("token: no ID token in the answer")
        return tokens

    async def person(self, tokens: dict, nonce: str) -> dict:
        """The verified claims, completed from userinfo: many providers leave
        the email and the groups out of the ID token."""
        claims = await self.verify(tokens["id_token"], nonce)
        settings = self.settings
        complete = {"email", "email_verified"} <= claims.keys()
        needed = not is_allowed(settings, claims) and (
            (settings.allowed_emails and not complete) or (settings.allowed_groups and "groups" not in claims)
        )
        nameless = not _display_name(claims) and not claims.get("email")
        if not needed and not nameless:
            return claims
        try:
            extra = await self._userinfo(tokens.get("access_token"), claims["sub"])
        except SignInError as exc:
            # a missing name is no reason to refuse someone
            if needed:
                raise
            log.warning("signed in without a name: %s", exc)
            return claims
        if "email" in extra and not complete:
            # together: "verified" says nothing about another address
            claims["email"] = extra["email"]
            claims["email_verified"] = extra.get("email_verified")
        for name in ("groups", "name", "preferred_username"):
            if name in extra:
                claims.setdefault(name, extra[name])
        return claims

    async def _userinfo(self, access_token: object, sub: str) -> dict:
        endpoint = (await self.metadata()).get("userinfo_endpoint")
        if endpoint is None or not isinstance(access_token, str):
            raise _bad_provider("userinfo: the provider offers none, and the ID token lacks a claim")
        try:
            headers = {"Authorization": f"Bearer {access_token.encode('ascii').decode()}"}
        except UnicodeEncodeError as exc:
            raise _bad_provider("userinfo: unusable access token") from exc
        extra = await self._json("GET", endpoint, "userinfo", headers=headers)
        if extra.get("sub") != sub:
            raise _untrusted("userinfo: it describes someone else than the ID token")
        return extra


def _is_endpoint(value: object, https_only: bool) -> bool:
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return False
    try:
        parts = urlsplit(value)
        return bool(parts.hostname) and parts.scheme in (("https",) if https_only else ("http", "https"))
    except ValueError:
        return False


def _same(given: object, expected: str) -> bool:
    return isinstance(given, str) and hmac.compare_digest(given.encode(errors="replace"), expected.encode())


def _text(value: object, limit: int) -> str | None:
    """What the provider says of someone, fit for a cookie and for JSON."""
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:limit].encode(errors="replace").decode()


def _display_name(claims: dict) -> str | None:
    return _text(claims.get("name"), 200) or _text(claims.get("preferred_username"), 200)


def is_allowed(settings: Settings, claims: dict) -> bool:
    if not settings.allowed_emails and not settings.allowed_groups:
        return True
    email, groups = claims.get("email"), claims.get("groups")
    # an address nobody checked could be typed in by anyone. Some providers
    # write the boolean as text
    if isinstance(email, str) and claims.get("email_verified") in (True, "true"):
        if _fold(email) in settings.allowed_emails:
            return True
    if isinstance(groups, str):
        groups = [groups]
    if not isinstance(groups, list):
        return False
    return any(isinstance(g, str) and g in settings.allowed_groups for g in groups)


# --- the gate ---------------------------------------------------------------


class RequireSession:
    """In front of the whole application, so that a route added later is closed
    without anyone having to think of it. Plain ASGI: it sees static files and
    streamed answers too, and holds none of them back."""

    def __init__(self, app: ASGIApp, settings: Settings, cookies: Cookies):
        self.app, self.settings, self.cookies = app, settings, cookies

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        if scope["type"] == "http" and path in PUBLIC_PATHS:
            await self.app(scope, receive, send)
        elif self.cookies.session(HTTPConnection(scope)) is not None:
            await self.app(scope, receive, _private(send, path) if scope["type"] == "http" else send)
        elif scope["type"] == "http":
            await self._refusal(scope)(scope, receive, send)
        else:
            await send({"type": "websocket.close", "code": 1008})

    def _refusal(self, scope: Scope) -> Response:
        path = scope["path"]
        accepts_html = "text/html" in HTTPConnection(scope).headers.get("accept", "")
        if path.startswith("/api/") or scope["method"] not in ("GET", "HEAD") or not accepts_html:
            return JSONResponse(
                {"detail": "not signed in: open crible in a browser and sign in"},
                status_code=401,
                headers={"Cache-Control": "no-store", **SIGN_IN_HEADER},
            )
        query = scope.get("query_string", b"").decode("latin-1")
        target = quote(path) + (f"?{query}" if query else "")
        return _page(
            401,
            "Sign in to crible",
            "This crible is private. Sign in with your identity provider to open it.",
            _login_url(self.settings, target),
            "Sign in",
            keep_hash=True,
        )


def _private(send: Send, path: str) -> Send:
    # no shared cache may hand to the next visitor what this one was allowed to
    # read; the browser asks again, so a signed-out one gets the sign-in page
    policy = "no-store" if path.startswith("/api/") else "private, no-cache"

    async def wrapped(message: Message) -> None:
        if message["type"] == "http.response.start":
            MutableHeaders(scope=message).setdefault("Cache-Control", policy)
        await send(message)

    return wrapped


def install(
    app: FastAPI, environ: Mapping[str, str], transport: httpx.AsyncBaseTransport | None = None
) -> None:
    """Adds /auth/me, and the sign-in with its gate when it is set up. Call it
    before the interface is mounted on /, which takes every path left."""
    settings = settings_from_env(environ)
    cookies = Cookies(settings) if settings else None

    @app.get("/auth/me", include_in_schema=False)
    def me(request: Request) -> Response:
        """Open to all, so that the interface can ask whether there is a
        sign-in at all. It tells a visitor nothing but that."""
        session = (cookies.session(request) if cookies else None) or {}
        return JSONResponse(
            {
                "enabled": settings is not None,
                "name": session.get("name"),
                "email": session.get("email"),
            },
            headers={"Cache-Control": "no-store"},
        )

    if settings is None or cookies is None:
        return

    provider = Provider(settings, transport)
    app.add_middleware(RequireSession, settings=settings, cookies=cookies)

    def stopped(error: SignInError, target: str = "/") -> Response:
        log.warning("sign-in stopped: %s", error)
        return _page(error.status, error.title, error.text, _login_url(settings, target), "Try again")

    @app.get("/auth/login", include_in_schema=False)
    async def login(request: Request) -> Response:
        target = safe_next(request.query_params.get("next"))
        try:
            endpoint = (await provider.metadata())["authorization_endpoint"]
        except SignInError as exc:
            return stopped(exc, target)
        flow = {name: secrets.token_urlsafe(32) for name in ("state", "nonce", "verifier")}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(flow["verifier"].encode()).digest())
        query = urlencode(
            {
                "response_type": "code",
                "client_id": settings.client_id,
                "redirect_uri": settings.redirect_uri,
                "scope": settings.scopes,
                "state": flow["state"],
                "nonce": flow["nonce"],
                "code_challenge": challenge.rstrip(b"=").decode(),
                "code_challenge_method": "S256",
            }
        )
        response = RedirectResponse(
            f"{endpoint}{'&' if '?' in endpoint else '?'}{query}",
            status_code=303,
            headers={"Cache-Control": "no-store"},
        )
        cookies.set_flow(response, {**flow, "next": target})
        return response

    @app.get("/auth/callback", include_in_schema=False)
    async def callback(request: Request) -> Response:
        params, flow = request.query_params, cookies.flow(request)
        if flow is None or not _same(params.get("state"), flow["state"]):
            return stopped(
                SignInError(
                    400,
                    "This sign-in is no longer valid",
                    "It took too long, or another one was started in the meantime.",
                    "callback: no matching state",
                )
            )
        try:
            person = await finish(params, flow)
        except SignInError as exc:
            response = stopped(exc, flow["next"])
        else:
            response = RedirectResponse(
                settings.public_url + flow["next"], status_code=303, headers={"Cache-Control": "no-store"}
            )
            cookies.set_session(response, person)
        cookies.clear_flow(response)  # one try each
        return response

    async def finish(params: Mapping[str, str], flow: dict) -> dict:
        metadata = await provider.metadata()
        # RFC 9207: the answer names its author, so that one provider cannot
        # pass on the answer of another
        said = params.get("iss")
        if said != settings.issuer and (
            said is not None or metadata.get("authorization_response_iss_parameter_supported") is True
        ):
            raise _untrusted(f"callback: the answer comes from {said!r}")
        if "error" in params:
            raise SignInError(
                403,
                "The identity provider did not sign you in",
                "It refused, or the sign-in was cancelled.",
                f"callback: the provider answered {params['error'][:100]!r}",
            )
        if not params.get("code"):
            raise _bad_provider("callback: no code")
        claims = await provider.person(
            await provider.exchange(params["code"], flow["verifier"]), flow["nonce"]
        )
        if not is_allowed(settings, claims):
            raise SignInError(
                403,
                "This account may not open crible",
                "You are signed in at the identity provider, but your account is not on the list of this "
                "crible. Ask its owner, or sign in there with another account.",
                f"sub {claims['sub']!r} is not on the list",
            )
        return {
            "sub": claims["sub"],
            "name": _display_name(claims),
            "email": _text(claims.get("email"), 254),
        }

    @app.post("/auth/logout", include_in_schema=False)
    def logout(request: Request) -> Response:
        response = RedirectResponse(
            "/auth/signed-out", status_code=303, headers={"Cache-Control": "no-store"}
        )
        # SameSite keeps the cookie out of a form posted from another site:
        # without it there is nothing to end, and that site ends nothing
        if cookies.session(request) is not None:
            cookies.clear_session(response)
        return response

    @app.get("/auth/signed-out", include_in_schema=False)
    def signed_out() -> Response:
        return _page(
            200,
            "You are signed out of crible",
            "You may still be signed in at your identity provider.",
            _login_url(settings),
            "Sign in again",
        )
