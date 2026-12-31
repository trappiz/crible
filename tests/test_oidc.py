"""Single sign-on (docs/SSO.md): off by default, and closed once it is on.

The identity provider is a fake one inside the process, with real RSA keys: it
answers what each test tells it to, honest or not."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from crible.api import auth
from crible.api.main import create_app

ROOT = Path(__file__).resolve().parents[1]
ISSUER = "https://id.example.com"
PUBLIC = "https://crible.example.com"
SECRET = "s" * 32
SETTINGS = {
    "CRIBLE_OIDC_ISSUER": ISSUER,
    "CRIBLE_OIDC_CLIENT_ID": "crible",
    "CRIBLE_OIDC_CLIENT_SECRET": "top secret",
    "CRIBLE_PUBLIC_URL": PUBLIC,
    "CRIBLE_SESSION_SECRET": SECRET,
}
HTML = {"Accept": "text/html,application/xhtml+xml"}
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwk(key, kid: str, **more) -> dict:
    algorithm = jwt.algorithms.RSAAlgorithm
    return {**algorithm.to_jwk(key.public_key(), as_dict=True), "kid": kid, "use": "sig", **more}


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class FakeProvider:
    def __init__(self) -> None:
        self.document = {
            "issuer": ISSUER,
            "authorization_endpoint": f"{ISSUER}/authorize",
            "token_endpoint": f"{ISSUER}/token",
            "jwks_uri": f"{ISSUER}/jwks",
            "userinfo_endpoint": f"{ISSUER}/userinfo",
        }
        self.keys = [jwk(KEY, "one")]
        self.claims: dict = {"email": "ada@example.com", "email_verified": True, "name": "Ada"}
        self.userinfo: dict = {"sub": "u1"}
        self.make_token = lambda claims: jwt.encode(claims, KEY, "RS256", headers={"kid": "one"})
        self.down = False
        self.calls: list[str] = []
        self.token_request: httpx.Request | None = None
        self.nonce = self.challenge = ""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        if self.down:
            raise httpx.ConnectError("refused", request=request)
        if path == "/.well-known/openid-configuration":
            return httpx.Response(200, json=self.document)
        if path == "/jwks":
            return httpx.Response(200, json={"keys": self.keys})
        if path == "/userinfo":
            assert request.headers["authorization"] == "Bearer at"
            return httpx.Response(200, json=self.userinfo)
        assert path == "/token"
        self.token_request = request
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        # PKCE, as a real provider checks it
        if b64(hashlib.sha256(form["code_verifier"].encode()).digest()) != self.challenge:
            return httpx.Response(400, json={"error": "invalid_grant"})
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": "crible", "sub": "u1", "iat": now, "exp": now + 300}
        claims = {**claims, "nonce": self.nonce, **self.claims}
        claims = {k: v for k, v in claims.items() if v is not None}
        return httpx.Response(200, json={"access_token": "at", "id_token": self.make_token(claims)})


@pytest.fixture()
def provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture()
def make(tmp_path, monkeypatch, provider):
    monkeypatch.setenv("CRIBLE_DATA_DIR", str(tmp_path))
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<title>the app</title>")
    (ui / "app.js").write_text("secret()")
    monkeypatch.setenv("CRIBLE_UI_DIST", str(ui))

    def make(base_url: str = PUBLIC, **settings: str) -> TestClient:
        for name, value in {**SETTINGS, **settings}.items():
            monkeypatch.setenv(name, value)
        app = create_app(httpx.MockTransport(provider))
        return TestClient(app, base_url=base_url, follow_redirects=False)

    return make


def start(client: TestClient, provider: FakeProvider, target: str = "/") -> str:
    """Up to the provider; gives the state it must send back."""
    response = client.get("/auth/login", params={"next": target})
    assert response.status_code == 303, response.text
    query = parse_qs(urlsplit(response.headers["location"]).query)
    provider.nonce, provider.challenge = query["nonce"][0], query["code_challenge"][0]
    return query["state"][0]


def sign_in(client: TestClient, provider: FakeProvider, target: str = "/") -> httpx.Response:
    state = start(client, provider, target)
    return client.get("/auth/callback", params={"code": "c", "state": state})


def is_in(client: TestClient) -> bool:
    return client.get("/api/presets").status_code == 200


# --- off --------------------------------------------------------------------


def test_off_with_an_empty_environment_and_with_empty_strings(make) -> None:
    client = make(**{name: "" for name in auth.OIDC_NAMES | auth.OTHER_NAMES})
    response = client.get("/api/presets")
    assert response.status_code == 200
    assert "cache-control" not in response.headers
    assert client.get("/", headers=HTML).text == "<title>the app</title>"
    assert client.get("/auth/me").json() == {"enabled": False, "name": None, "email": None}
    assert client.get("/auth/login").status_code == 404
    assert client.get("/auth/callback").status_code == 404


# --- the good path ----------------------------------------------------------


def test_a_sign_in_from_end_to_end(make, provider) -> None:
    client = make()
    response = client.get("/auth/login", params={"next": "/#/company/AIR.PA?q=roe+%3E+0.1"})
    location = urlsplit(response.headers["location"])
    query = {k: v[0] for k, v in parse_qs(location.query).items()}
    assert f"{location.scheme}://{location.netloc}{location.path}" == f"{ISSUER}/authorize"
    assert query["response_type"] == "code" and query["client_id"] == "crible"
    assert query["code_challenge_method"] == "S256" and query["scope"] == "openid profile email"
    assert query["redirect_uri"] == f"{PUBLIC}/auth/callback"
    flow = response.headers["set-cookie"]
    assert flow.startswith("__Secure-crible_flow=")
    for flag in ("Path=/auth", "HttpOnly", "SameSite=lax", "Secure", "Max-Age=600"):
        assert flag in flow

    provider.nonce, provider.challenge = query["nonce"], query["code_challenge"]
    response = client.get("/auth/callback", params={"code": "c", "state": query["state"]})
    assert response.status_code == 303
    assert response.headers["location"] == f"{PUBLIC}/#/company/AIR.PA?q=roe+%3E+0.1"
    cleared, session = sorted(response.headers.get_list("set-cookie"), key=lambda c: "session" in c)
    assert cleared.startswith("__Secure-crible_flow=") and "Max-Age=0" in cleared
    assert session.startswith("__Host-crible_session=")
    for flag in ("Path=/;", "HttpOnly", "SameSite=lax", "Secure", "Max-Age=43200"):
        assert flag in session + ";"
    assert "Domain" not in session

    assert is_in(client)
    assert client.get("/auth/me").json() == {"enabled": True, "name": "Ada", "email": "ada@example.com"}
    # what the cookie holds: nothing of the provider's
    payload = session.split("=", 1)[1].split(".")[1]
    held = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    assert set(held) == {"sub", "name", "email", "exp"}

    sent = provider.token_request
    assert sent.headers["authorization"] == "Basic " + base64.b64encode(b"crible:top+secret").decode()
    assert b"client_secret" not in sent.content


def test_a_public_client_sends_no_secret(make, provider) -> None:
    client = make(CRIBLE_OIDC_CLIENT_SECRET="")
    assert sign_in(client, provider).status_code == 303
    assert "authorization" not in provider.token_request.headers
    assert parse_qs(provider.token_request.content.decode())["client_id"] == ["crible"]


def test_a_provider_that_wants_the_secret_in_the_form(make, provider) -> None:
    provider.document["token_endpoint_auth_methods_supported"] = ["client_secret_post"]
    assert sign_in(make(), provider).status_code == 303
    assert parse_qs(provider.token_request.content.decode())["client_secret"] == ["top secret"]


def test_plain_http_for_a_lan_has_cookies_that_work_there(make, provider) -> None:
    client = make(base_url="http://localhost:8000", CRIBLE_PUBLIC_URL="http://localhost:8000/")
    response = sign_in(client, provider)
    assert "Secure" not in response.headers["set-cookie"]
    assert is_in(client)


def test_the_redirect_address_never_comes_from_the_request(make) -> None:
    response = make().get("/auth/login", headers={"Host": "evil.test", "X-Forwarded-Host": "evil.test"})
    assert "evil" not in response.headers["location"]


def test_an_elliptic_key_works_too(make, provider) -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    provider.keys.append({**jwt.algorithms.ECAlgorithm.to_jwk(key.public_key(), as_dict=True), "kid": "ec"})
    provider.make_token = lambda claims: jwt.encode(claims, key, "ES256", headers={"kid": "ec"})
    assert sign_in(make(), provider).status_code == 303


# --- the gate ---------------------------------------------------------------


def ask(app, method: str, raw_path: str) -> tuple[int, dict[str, str], str]:
    """A request as uvicorn hands it over. A test client tidies the path up first."""
    sent: list[dict] = []

    async def receive() -> dict:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": unquote(raw_path),
        "raw_path": raw_path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"crible.example.com"), (b"accept", b"*/*")],
        "client": ("127.0.0.1", 1),
        "server": ("127.0.0.1", 8000),
    }
    asyncio.run(app(scope, receive, send))
    headers = {name.decode(): value.decode() for name, value in sent[0]["headers"]}
    return sent[0]["status"], headers, b"".join(m.get("body", b"") for m in sent[1:]).decode()


@pytest.mark.parametrize(
    "path",
    [
        "/api/presets",
        "/api/status",
        "/api/docs",
        "/api/openapi.json",
        "/api/none",
        "/api",
        "//api/presets",
        "/./api/presets",
        "/%61pi/presets",
        "/api%2Fpresets",
        "/healthz/",
        "/healthz/../api/presets",
        "/healthz/%2e%2e/api/presets",
        "/healthz%2f..%2fapi/presets",
        "/HEALTHZ",
        "/auth/",
        "/auth/none",
        "/auth/me/",
        "/auth/me/../../api/presets",
        "/auth/%2e%2e/app.js",
        "/auth/../app.js",
        "/app.js",
        "/index.html",
        "/",
        "/redoc",
        "/docs/oauth2-redirect",
    ],
)
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS", "PROPFIND"])
def test_closed_to_whoever_is_not_signed_in(make, path, method) -> None:
    status, headers, body = ask(make().app, method, path)
    assert status == 401
    assert headers["cache-control"] == "no-store"
    assert headers["x-crible-sign-in"] == "required"
    assert "secret()" not in body and "the app" not in body


def test_the_public_paths(make) -> None:
    client = make()
    assert client.get("/healthz").json() == {"ok": True}
    assert client.get("/auth/me").json() == {"enabled": True, "name": None, "email": None}
    assert client.get("/auth/login").status_code == 303
    assert client.get("/auth/callback").status_code == 400
    assert client.get("/auth/signed-out").status_code == 200
    assert client.post("/auth/logout").status_code == 303
    assert client.get("/auth/logout").status_code == 404  # a link or an image signs nobody out


def test_a_websocket_is_closed(make) -> None:
    with pytest.raises(WebSocketDisconnect), make().websocket_connect("/api/live"):
        pass


def test_a_new_route_is_closed_without_being_listed(make) -> None:
    client = make()
    client.app.add_api_route("/later", lambda: "data")
    routes = client.app.router.routes
    routes.insert(0, routes.pop())  # before the interface, which takes every path
    assert client.get("/later").status_code == 401


def test_a_browser_gets_a_sign_in_page_that_keeps_the_address(make) -> None:
    response = make().get("/some%20where?a=1&b=2", headers=HTML)
    assert response.status_code == 401
    href = re.search(r'id="go" href="([^"]+)"', response.text)[1]
    assert href.startswith(f"{PUBLIC}/auth/login?next=")
    # without JavaScript: the path, not the hash
    assert unquote(href.split("next=")[1]) == "/some%20where?a=1&b=2"
    script = re.search(r"<script>(.*)</script>", response.text)[1]
    assert "location.hash" in script
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"'sha256-{digest}'" in response.headers["content-security-policy"]
    # the documentation of the API answers as the API does
    assert make().get("/api/docs", headers=HTML).headers["content-type"] == "application/json"


def test_the_sign_in_page_repeats_nothing_raw(make) -> None:
    response = make().get('/"><script>alert(1)</script>?"><img src=x>', headers=HTML)
    assert "alert(1)</script>" not in response.text and "<img" not in response.text


def test_nothing_protected_is_left_in_a_shared_cache(make, provider) -> None:
    client = make()
    sign_in(client, provider)
    assert client.get("/api/presets").headers["cache-control"] == "no-store"
    assert client.get("/app.js").headers["cache-control"] == "private, no-cache"
    assert client.get("/", headers=HTML).text == "<title>the app</title>"


# --- where it leads afterwards ----------------------------------------------


@pytest.mark.parametrize(
    "target",
    [
        "https://evil.test/",
        "//evil.test/",
        "///evil.test",
        "/\\evil.test",
        "\\\\evil.test",
        "/\t/evil.test",
        "/\r\nSet-Cookie: a=b",
        "/a\x00b",
        "javascript:alert(1)",
        "evil.test",
        "@evil.test",
        " //evil.test",
        "/auth/login",
        "/" + "a" * 3000,
        "",
    ],
)
def test_no_open_redirect(make, provider, target) -> None:
    assert sign_in(make(), provider, target).headers["location"] == f"{PUBLIC}/"


# --- attacks ----------------------------------------------------------------


def hs256_with_the_public_key(claims: dict) -> str:
    pem = KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    header = b64(json.dumps({"alg": "HS256", "kid": "one"}).encode())
    signed = f"{header}.{b64(json.dumps(claims).encode())}"
    return f"{signed}.{b64(hmac.new(pem, signed.encode(), hashlib.sha256).digest())}"


def tampered(claims: dict) -> str:
    header, _, signature = jwt.encode(claims, KEY, "RS256", headers={"kid": "one"}).split(".")
    return f"{header}.{b64(json.dumps({**claims, 'sub': 'admin'}).encode())}.{signature}"


FORGED = {
    "alg none": lambda c: jwt.encode(c, None, "none", headers={"kid": "one"}),
    "HS256 with the public key": hs256_with_the_public_key,
    "another key under the same id": lambda c: jwt.encode(c, OTHER_KEY, "RS256", headers={"kid": "one"}),
    "an unknown key": lambda c: jwt.encode(c, OTHER_KEY, "RS256", headers={"kid": "two"}),
    "changed after signing": tampered,
    "an unknown critical header": lambda c: jwt.encode(
        c, KEY, "RS256", headers={"kid": "one", "crit": ["x"], "x": 1}
    ),
    "not a token": lambda c: "nonsense",
}


@pytest.mark.parametrize("forge", FORGED.values(), ids=FORGED)
def test_a_forged_id_token_is_refused(make, provider, forge) -> None:
    provider.make_token = forge
    client = make()
    response = sign_in(client, provider)
    assert response.status_code == 403
    assert "session" not in str(response.headers.get_list("set-cookie"))
    assert not is_in(client)


@pytest.mark.parametrize(
    "claims",
    [
        {"nonce": "another"},
        {"nonce": None},
        {"nonce": "\ud800"},
        {"nonce": 5},
        {"iss": "https://evil.test"},
        {"iss": None},
        {"aud": "another-app"},
        {"aud": None},
        {"aud": ["crible", "another-app"]},
        {"aud": ["crible", "another-app"], "azp": "another-app"},
        {"azp": "another-app"},
        {"exp": 1_000_000_000},
        {"exp": None},
        {"iat": None},
        {"iat": 9_000_000_000, "exp": 9_000_000_300},
        {"sub": None},
        {"sub": ""},
        {"sub": "u" * 256},
    ],
    ids=str,
)
def test_an_id_token_meant_for_something_else_is_refused(make, provider, claims) -> None:
    provider.claims.update(claims)
    client = make()
    assert sign_in(client, provider).status_code == 403
    assert not is_in(client)


def test_several_audiences_are_fine_when_the_token_names_crible(make, provider) -> None:
    provider.claims.update({"aud": ["crible", "another-app"], "azp": "crible"})
    assert sign_in(make(), provider).status_code == 303


def test_the_state_must_be_the_one_of_this_browser(make, provider) -> None:
    client = make()
    state = start(client, provider)
    for params in ({"code": "c", "state": "x"}, {"code": "c"}, {"code": "c", "state": "é"}):
        assert client.get("/auth/callback", params=params).status_code == 400
    # the right state, in a browser that did not start the sign-in
    assert make().get("/auth/callback", params={"code": "c", "state": state}).status_code == 400
    assert "/token" not in provider.calls


def test_a_callback_works_once(make, provider) -> None:
    client = make()
    state = start(client, provider)
    params = {"code": "c", "state": state}
    assert client.get("/auth/callback", params=params).status_code == 303
    assert client.get("/auth/callback", params=params).status_code == 400


def test_an_answer_from_another_provider_is_refused(make, provider) -> None:
    client = make()
    state = start(client, provider)
    params = {"code": "c", "state": state, "iss": "https://evil.test"}
    assert client.get("/auth/callback", params=params).status_code == 403
    provider.document["authorization_response_iss_parameter_supported"] = True
    client = make()
    assert sign_in(client, provider).status_code == 403  # it promised an iss, none came
    params = {"code": "c", "state": start(client, provider), "iss": ISSUER}
    assert client.get("/auth/callback", params=params).status_code == 303


def test_a_refusal_of_the_provider_is_a_page(make, provider) -> None:
    client = make()
    params = {"state": start(client, provider), "error": "<script>access_denied"}
    response = client.get("/auth/callback", params=params)
    assert response.status_code == 403
    assert "did not sign you in" in response.text and "access_denied" not in response.text


def test_forged_and_misused_cookies_open_nothing(make, provider) -> None:
    client = make()
    start(client, provider)
    flow = client.cookies["__Secure-crible_flow"]
    sign_in(client, provider)
    good = client.cookies["__Host-crible_session"]
    header, payload, signature = good.split(".")
    claims = {"sub": "u1", "exp": int(time.time()) + 999}
    bad = {
        "another payload": f"{header}.{b64(json.dumps(claims).encode())}.{signature}",
        "no signature": f"{header}.{payload}.",
        "alg none": jwt.encode(claims, None, "none"),
        "signed with the secret itself": jwt.encode(claims, SECRET, "HS256"),
        "a flow cookie": flow,
        "an ID token": provider.make_token(claims),
        "empty": "",
        "garbage": "a.b.c",
    }
    fresh = make()

    def status(cookie: str) -> int:
        headers = {"Cookie": f"__Host-crible_session={cookie}"}
        return fresh.get("/api/presets", headers=headers).status_code

    assert status(good) == 200
    assert {name: status(cookie) for name, cookie in bad.items()} == dict.fromkeys(bad, 401)
    # and a session is no flow
    headers = {"Cookie": f"__Secure-crible_flow={good}"}
    assert fresh.get("/auth/callback?state=x&code=c", headers=headers).status_code == 400


def test_a_session_ends(make, provider, monkeypatch) -> None:
    client = make(CRIBLE_SESSION_HOURS="1")
    cookie = sign_in(client, provider).headers.get_list("set-cookie")
    value = next(c for c in cookie if "session" in c).split("=", 1)[1].split(";")[0]
    exp = jwt.decode(value, options={"verify_signature": False})["exp"]
    assert abs(exp - time.time() - 3600) < 5
    # signed with the right key, but past its time
    cookies = auth.Cookies(auth.settings_from_env({**SETTINGS, "CRIBLE_SESSION_HOURS": "1"}))
    old = auth._seal({"sub": "u1"}, cookies._session_key, -1)
    headers = {"Cookie": f"__Host-crible_session={old}"}
    assert make().get("/api/presets", headers=headers).status_code == 401


def test_a_session_does_not_outlive_the_list_that_let_it_in(make, provider) -> None:
    client = make()
    sign_in(client, provider)
    headers = {"Cookie": f"__Host-crible_session={client.cookies['__Host-crible_session']}"}
    assert make().get("/api/presets", headers=headers).status_code == 200  # a plain restart
    stricter = make(CRIBLE_OIDC_ALLOWED_EMAILS="bob@example.com")
    assert stricter.get("/api/presets", headers=headers).status_code == 401


# --- who may come in --------------------------------------------------------


@pytest.mark.parametrize(
    ("claims", "allowed"),
    [
        ({"email": "ada@example.com", "email_verified": True}, True),
        ({"email": "Ada@Example.com", "email_verified": "true"}, True),
        ({"email": "ada@example.com", "email_verified": False}, False),
        ({"email": "ada@example.com", "email_verified": "false"}, False),
        ({"email": "ada@example.com", "email_verified": None}, False),
        ({"email": "eve@example.com", "email_verified": True}, False),
        ({"email": None, "email_verified": True}, False),
        ({"email": ["ada@example.com"], "email_verified": True}, False),
        ({"email_verified": False, "groups": ["staff", "family"]}, True),
        ({"email_verified": False, "groups": "family"}, True),
        ({"email_verified": False, "groups": ["Family", "fam", 3, None]}, False),
        ({"email_verified": False, "groups": {"family": 1}}, False),
    ],
)
def test_the_lists(make, provider, claims, allowed) -> None:
    provider.claims.update(claims)
    client = make(
        CRIBLE_OIDC_ALLOWED_EMAILS="bob@example.com, ADA@example.com", CRIBLE_OIDC_ALLOWED_GROUPS="family"
    )
    response = sign_in(client, provider)
    assert response.status_code == (303 if allowed else 403)
    assert is_in(client) is allowed


@pytest.mark.parametrize(
    ("listed", "lookalike"),
    [
        ("jason@example.com", "ja\u017fon@example.com"),  # long s
        ("mike@example.com", "mi\u212ae@example.com"),  # kelvin sign
        ("strasse@example.com", "stra\u00dfe@example.com"),
    ],
)
def test_a_lookalike_address_is_another_person(make, provider, listed, lookalike) -> None:
    provider.claims = {"email": lookalike, "email_verified": True}
    assert sign_in(make(CRIBLE_OIDC_ALLOWED_EMAILS=listed), provider).status_code == 403


def test_the_groups_scope_is_asked_for_only_when_needed(make) -> None:
    def scope(**settings: str) -> str:
        location = make(**settings).get("/auth/login").headers["location"]
        return parse_qs(urlsplit(location).query)["scope"][0]

    assert scope() == "openid profile email"
    assert scope(CRIBLE_OIDC_ALLOWED_GROUPS="family") == "openid profile email groups"
    assert scope(CRIBLE_OIDC_SCOPES="openid roles") == "openid roles"


def test_userinfo_completes_the_id_token(make, provider) -> None:
    provider.claims = {}
    provider.userinfo.update({"email": "ada@example.com", "email_verified": True, "name": "Ada"})
    client = make(CRIBLE_OIDC_ALLOWED_EMAILS="ada@example.com")
    assert sign_in(client, provider).status_code == 303
    assert client.get("/auth/me").json()["name"] == "Ada"


def test_userinfo_does_not_verify_the_address_of_the_id_token(make, provider) -> None:
    provider.claims = {"email": "ada@example.com"}
    provider.userinfo.update({"email": "eve@example.com", "email_verified": True})
    assert sign_in(make(CRIBLE_OIDC_ALLOWED_EMAILS="ada@example.com"), provider).status_code == 403


def test_userinfo_about_someone_else_is_refused(make, provider) -> None:
    provider.claims = {}
    provider.userinfo = {"sub": "u2", "email": "ada@example.com", "email_verified": True}
    assert sign_in(make(CRIBLE_OIDC_ALLOWED_EMAILS="ada@example.com"), provider).status_code == 403


def test_userinfo_is_left_alone_when_the_id_token_says_enough(make, provider) -> None:
    client = make(CRIBLE_OIDC_ALLOWED_EMAILS="ada@example.com", CRIBLE_OIDC_ALLOWED_GROUPS="family")
    assert sign_in(client, provider).status_code == 303
    assert "/userinfo" not in provider.calls


def test_a_name_that_cannot_be_read_stops_nobody(make, provider) -> None:
    provider.claims = {}
    del provider.document["userinfo_endpoint"]
    client = make()
    assert sign_in(client, provider).status_code == 303
    assert client.get("/auth/me").json() == {"enabled": True, "name": None, "email": None}


def test_an_odd_name_breaks_nothing(make, provider) -> None:
    provider.claims.update({"name": "\ud800é" * 500, "email": 5})
    client = make()
    assert sign_in(client, provider).status_code == 303
    assert client.get("/auth/me").json()["name"].startswith("?é")


# --- a provider in trouble --------------------------------------------------


def test_crible_starts_and_serves_while_the_provider_is_down(make, provider, monkeypatch) -> None:
    client = make()
    assert provider.calls == []  # nothing is read before the first sign-in
    sign_in(client, provider)
    session = {"Cookie": f"__Host-crible_session={client.cookies['__Host-crible_session']}"}
    provider.down = True
    provider.calls.clear()
    client = make()
    assert client.get("/healthz").status_code == 200
    assert client.get("/api/presets", headers=session).status_code == 200
    response = client.get("/auth/login", params={"next": "/#/status"})
    assert response.status_code == 503
    assert "does not answer" in response.text and "next=%2F%23%2Fstatus" in response.text
    # the next visitor does not wait for it again
    assert client.get("/auth/login").status_code == 503
    assert len(provider.calls) == 1
    # back up: nothing to restart
    provider.down = False
    monkeypatch.setattr(auth.time, "monotonic", lambda t=time.monotonic() + 6: t)
    assert client.get("/auth/login").status_code == 303


@pytest.mark.parametrize(
    "change",
    [
        {"issuer": "https://evil.test"},
        {"issuer": ISSUER + "/"},
        {"issuer": None},
        {"token_endpoint": "http://id.example.com/token"},
        {"authorization_endpoint": "javascript:alert(1)"},
        {"jwks_uri": None},
    ],
    ids=str,
)
def test_a_discovery_document_that_does_not_fit_is_refused(make, provider, change) -> None:
    provider.document.update(change)
    assert make().get("/auth/login").status_code == 502


def test_a_wrong_secret_is_a_page_and_a_line_in_the_log(make, provider, caplog) -> None:
    client = make()
    state = start(client, provider)
    provider.challenge = "refuse it"
    response = client.get("/auth/callback", params={"code": "c", "state": state})
    assert response.status_code == 502 and "Traceback" not in response.text
    assert "invalid_grant" in caplog.text and "top secret" not in caplog.text


def test_the_down_provider_at_the_callback(make, provider) -> None:
    client = make()
    state = start(client, provider)
    provider.down = True
    assert client.get("/auth/callback", params={"code": "c", "state": state}).status_code == 503


@pytest.mark.parametrize(
    ("issuer", "ca_file"),
    [
        (ISSUER, "missing.pem"),
        (ISSUER, "garbage.pem"),
        ("https://xn--.example.com", None),  # not a host name: nothing is looked up
    ],
)
def test_a_network_setting_that_is_wrong_is_a_page_too(make, monkeypatch, tmp_path, issuer, ca_file) -> None:
    make(CRIBLE_OIDC_ISSUER=issuer)
    (tmp_path / "garbage.pem").write_text("not a certificate")
    if ca_file:
        monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / ca_file))
    for proxy in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(proxy, raising=False)
    client = TestClient(create_app(), base_url=PUBLIC)  # the real transport
    response = client.get("/auth/login")
    assert response.status_code == 503 and "does not answer" in response.text


def test_new_keys_are_fetched_but_not_at_every_try(make, provider, monkeypatch) -> None:
    now = [time.monotonic()]
    monkeypatch.setattr(auth.time, "monotonic", lambda: now[0])
    client = make()
    sign_in(client, provider)
    provider.keys = [jwk(OTHER_KEY, "two")]
    provider.make_token = lambda claims: jwt.encode(claims, OTHER_KEY, "RS256", headers={"kid": "two"})
    assert sign_in(client, provider).status_code == 403
    assert provider.calls.count("/jwks") == 1
    now[0] += auth.KEYS_RETRY_SECONDS + 1
    assert sign_in(client, provider).status_code == 303
    assert provider.calls.count("/jwks") == 2


def test_a_token_without_key_id(make, provider) -> None:
    provider.make_token = lambda claims: jwt.encode(claims, KEY, "RS256")
    assert sign_in(make(), provider).status_code == 303
    provider.keys.append(jwk(OTHER_KEY, "two"))
    assert sign_in(make(), provider).status_code == 403  # which one? crible does not guess


def test_a_key_is_used_for_what_it_says(make, provider) -> None:
    provider.keys = [jwk(KEY, "one", use="enc")]
    assert sign_in(make(), provider).status_code == 403
    provider.keys = [jwk(KEY, "one", alg="RS512")]
    assert sign_in(make(), provider).status_code == 403


# --- signing out ------------------------------------------------------------


def test_signing_out(make, provider) -> None:
    client = make()
    sign_in(client, provider)
    response = client.post("/auth/logout")
    assert (response.status_code, response.headers["location"]) == (303, "/auth/signed-out")
    assert not is_in(client)
    page = client.get("/auth/signed-out")
    assert "signed out" in page.text
    # it waits for a click: the provider would sign straight in again
    assert "<script" not in page.text and "http-equiv" not in page.text


def test_another_site_cannot_sign_you_out(make) -> None:
    # SameSite: the browser leaves the cookie out of its form
    assert "set-cookie" not in make().post("/auth/logout").headers


# --- settings ---------------------------------------------------------------


def test_the_least_that_works() -> None:
    names = ("CRIBLE_OIDC_ISSUER", "CRIBLE_OIDC_CLIENT_ID", "CRIBLE_PUBLIC_URL")
    settings = auth.settings_from_env({name: SETTINGS[name] for name in names})
    assert settings.client_secret is None and len(settings.session_secret) == 32
    assert settings.session_seconds == 12 * 3600


@pytest.mark.parametrize("name", sorted(auth.OIDC_NAMES | auth.OTHER_NAMES))
def test_any_one_setting_alone_refuses_to_start(monkeypatch, name) -> None:
    monkeypatch.setenv(name, "x")
    with pytest.raises(auth.AuthConfigError, match="partly set up.*also set"):
        create_app()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"CRIBLE_OIDC_ISSUER": ""}, "also set CRIBLE_OIDC_ISSUER"),
        ({"CRIBLE_OIDC_CLIENT_ID": " "}, "also set CRIBLE_OIDC_CLIENT_ID"),
        ({"CRIBLE_PUBLIC_URL": ""}, "also set CRIBLE_PUBLIC_URL"),
        ({"CRIBLE_OIDC_ISSUER": "id.example.com"}, "full address"),
        ({"CRIBLE_OIDC_ISSUER": "https://a b"}, "full address"),
        ({"CRIBLE_OIDC_ISSUER": "https://a:port"}, "full address"),
        ({"CRIBLE_OIDC_ISSUER": f"{ISSUER}/.well-known/openid-configuration"}, "before /.well-known"),
        ({"CRIBLE_PUBLIC_URL": "ftp://crible.example.com"}, "full address"),
        ({"CRIBLE_PUBLIC_URL": f"{PUBLIC}/crible"}, "no path"),
        ({"CRIBLE_PUBLIC_URL": f"{PUBLIC}/?a"}, "no \\?"),
        ({"CRIBLE_PUBLIC_URL": "https://a@crible.example.com"}, "no user name"),
        ({"CRIBLE_SESSION_SECRET": "s" * 31}, "at least 32 bytes"),
        ({"CRIBLE_SESSION_SECRET_FILE": "/x"}, "not both"),
        ({"CRIBLE_OIDC_CLIENT_SECRET_FILE": "/x"}, "not both"),
        ({"CRIBLE_SESSION_HOURS": "0"}, "whole number"),
        ({"CRIBLE_SESSION_HOURS": "-1"}, "whole number"),
        ({"CRIBLE_SESSION_HOURS": "12h"}, "whole number"),
        ({"CRIBLE_OIDC_SCOPES": "profile"}, "openid"),
        ({"CRIBLE_OIDC_ALLOWED_EMAILS": ","}, "names nobody"),
        ({"CRIBLE_OIDC_ALLOWED_GROUPS": " , "}, "names nobody"),
        ({"CRIBLE_OIDC_ALLOWED_EMAILS": "ada"}, "full addresses"),
        # one letter short, and everyone would come in
        ({"CRIBLE_OIDC_ALLOWED_EMAIL": "ada@example.com"}, "unknown setting: CRIBLE_OIDC_ALLOWED_EMAIL"),
    ],
    ids=str,
)
def test_a_wrong_setting_refuses_to_start(change, message) -> None:
    with pytest.raises(auth.AuthConfigError, match=message) as caught:
        auth.settings_from_env({**SETTINGS, **change})
    assert SECRET not in str(caught.value) and "top secret" not in str(caught.value)


def test_secrets_can_come_from_files(tmp_path) -> None:
    (tmp_path / "client").write_text("from a file\n")
    (tmp_path / "session").write_text("f" * 40 + "\n")
    (tmp_path / "empty").write_text("\n")
    base = {**SETTINGS, "CRIBLE_OIDC_CLIENT_SECRET": "", "CRIBLE_SESSION_SECRET": ""}
    files = {
        "CRIBLE_OIDC_CLIENT_SECRET_FILE": str(tmp_path / "client"),
        "CRIBLE_SESSION_SECRET_FILE": str(tmp_path / "session"),
    }
    settings = auth.settings_from_env({**base, **files})
    assert (settings.client_secret, settings.session_secret) == ("from a file", b"f" * 40)
    assert "from a file" not in repr(settings)
    for name in ("empty", "missing"):
        with pytest.raises(auth.AuthConfigError, match="is empty|cannot be read"):
            auth.settings_from_env({**base, **files, "CRIBLE_OIDC_CLIENT_SECRET_FILE": str(tmp_path / name)})


def test_the_operator_is_warned(caplog) -> None:
    auth.settings_from_env(
        {**SETTINGS, "CRIBLE_SESSION_SECRET": "", "CRIBLE_PUBLIC_URL": "http://nas.lan:8000"}
    )
    assert "signs everyone out" in caplog.text and "CRIBLE_PUBLIC_URL is not https" in caplog.text


def test_compose_passes_every_setting_and_defaults_to_none() -> None:
    api = (ROOT / "docker-compose.yml").read_text().split("\n  api:")[1]
    for name in auth.OIDC_NAMES | auth.OTHER_NAMES:
        assert f"{name}: ${{{name}:-}}" in api
