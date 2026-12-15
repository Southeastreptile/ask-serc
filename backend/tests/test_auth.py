"""Auth tests. Run: cd backend && pip install -r requirements.txt -r requirements-dev.txt && pytest"""

import importlib
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

TEAM = "https://example-team.cloudflareaccess.com"
AUD = "test-aud-tag"


@pytest.fixture()
def auth(monkeypatch):
    monkeypatch.setenv("CF_ACCESS_TEAM_DOMAIN", TEAM)
    monkeypatch.setenv("CF_ACCESS_AUD", AUD)
    monkeypatch.setenv("ADMIN_EMAILS", "admin@example.org")
    monkeypatch.delenv("ASK_SERC_DEV_AUTH_EMAIL", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    import auth as mod
    mod = importlib.reload(mod)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    class _Key:
        def __init__(self, k):
            self.key = k

    class _Jwks:
        def get_signing_key_from_jwt(self, _):
            return _Key(key.public_key())

    monkeypatch.setattr(mod, "_jwks_client", lambda: _Jwks())
    mod._test_key = key
    return mod


def _token(key, **over):
    now = int(time.time())
    claims = {"aud": AUD, "iss": TEAM, "iat": now, "exp": now + 300, "email": "vol@example.org"}
    claims.update(over)
    return jwt.encode(claims, key, algorithm="RS256")


def _client(mod):
    app = FastAPI()

    @app.get("/u")
    def u(user=Depends(mod.require_user)):
        return {"email": user.email}

    @app.get("/a")
    def a(user=Depends(mod.require_admin)):
        return {"email": user.email}

    return TestClient(app)


def _h(tok):
    return {"Cf-Access-Jwt-Assertion": tok}


def test_missing_token_401(auth):
    assert _client(auth).get("/u").status_code == 401


def test_valid_token(auth):
    r = _client(auth).get("/u", headers=_h(_token(auth._test_key)))
    assert r.status_code == 200 and r.json()["email"] == "vol@example.org"


@pytest.mark.parametrize("over", [{"aud": "other"}, {"iss": "https://evil.cloudflareaccess.com"},
                                  {"exp": int(time.time()) - 10}])
def test_bad_claims_401(auth, over):
    assert _client(auth).get("/u", headers=_h(_token(auth._test_key, **over))).status_code == 401


def test_wrong_signing_key_401(auth):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert _client(auth).get("/u", headers=_h(_token(other))).status_code == 401


def test_service_token_without_email_403(auth):
    assert _client(auth).get("/u", headers=_h(_token(auth._test_key, email=None))).status_code == 403


def test_admin_requires_allowlist(auth):
    c = _client(auth)
    assert c.get("/a", headers=_h(_token(auth._test_key))).status_code == 403
    assert c.get("/a", headers=_h(_token(auth._test_key, email="Admin@Example.org"))).status_code == 200


def test_unconfigured_fails_closed(monkeypatch):
    monkeypatch.delenv("CF_ACCESS_TEAM_DOMAIN", raising=False)
    monkeypatch.delenv("CF_ACCESS_AUD", raising=False)
    monkeypatch.delenv("ASK_SERC_DEV_AUTH_EMAIL", raising=False)
    import auth as mod
    mod = importlib.reload(mod)
    assert _client(mod).get("/u", headers=_h("x")).status_code == 503


def test_dev_bypass_refused_on_cloud_run(monkeypatch):
    monkeypatch.setenv("ASK_SERC_DEV_AUTH_EMAIL", "dev@example.org")
    monkeypatch.setenv("K_SERVICE", "ask-serc-api")
    import auth as mod
    with pytest.raises(RuntimeError):
        importlib.reload(mod)
    monkeypatch.delenv("K_SERVICE")
    monkeypatch.delenv("ASK_SERC_DEV_AUTH_EMAIL")
    importlib.reload(mod)


def test_every_main_route_is_authenticated():
    """Static check: every route in main.py depends on require_user or require_admin."""
    import ast, pathlib
    tree = ast.parse(pathlib.Path(__file__).parent.parent.joinpath("main.py").read_text())
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)]:
        if any(isinstance(d, ast.Call) and getattr(d.func, "attr", "") in {"get", "post", "patch", "put", "delete"}
               for d in fn.decorator_list):
            src = ast.unparse(fn.args)
            assert "require_user" in src or "require_admin" in src, f"{fn.name} has no auth dependency"


def test_public_docs_routes_are_disabled():
    """Static check: FastAPI's built-in docs routes bypass auth, so main.py must turn them off."""
    import ast, pathlib
    tree = ast.parse(pathlib.Path(__file__).parent.parent.joinpath("main.py").read_text())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "FastAPI"]
    assert len(calls) == 1
    kwargs = {k.arg: ast.unparse(k.value) for k in calls[0].keywords}
    for name in ("docs_url", "redoc_url", "openapi_url"):
        assert kwargs.get(name) == "None", f"{name} must be None"
