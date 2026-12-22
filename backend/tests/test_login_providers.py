import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from tori.auth import login_provider
from tori.login_providers import (
    FacebookLogin,
    GoogleLogin,
    ProviderError,
    VerifiedIdentity,
    google_jwks,
)
from tori.main import app

origin = "https://tori.test"
google_callback = f"{origin}/api/auth/google/callback"


@pytest.fixture(scope="module")
def keys() -> tuple[rsa.RSAPrivateKey, rsa.RSAPrivateKey]:
    return (
        rsa.generate_private_key(public_exponent=65537, key_size=2048),
        rsa.generate_private_key(public_exponent=65537, key_size=2048),
    )


@pytest.mark.parametrize(
    "case",
    [
        "valid",
        "workspace",
        "third_party",
        "empty_hd",
        "gmail_suffix",
        "bad_signature",
        "bad_audience",
        "bad_issuer",
        "expired",
        "unverified",
    ],
)
def test_google_validates_identity_and_uses_pkce(
    monkeypatch: pytest.MonkeyPatch,
    keys: tuple[rsa.RSAPrivateKey, rsa.RSAPrivateKey],
    case: str,
) -> None:
    signer, other_signer = keys
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(signer.public_key()))
    jwk["kid"] = "test-key"
    claims = {
        "sub": "google-subject",
        "iss": "https://accounts.google.com"
        if case != "bad_issuer"
        else "https://other.test",
        "aud": "client-id" if case != "bad_audience" else "different-app",
        "exp": datetime.now(UTC) + timedelta(minutes=-5 if case == "expired" else 5),
        "email": "buyer@gmail.com",
        "email_verified": case != "unverified",
    }
    if case in ("workspace", "third_party", "empty_hd"):
        claims["email"] = "buyer@example.test"
    if case == "workspace":
        claims["hd"] = "example.test"
    elif case == "empty_hd":
        claims["hd"] = " "
    elif case == "gmail_suffix":
        claims["email"] = "buyer@gmail.com.example.test"
    token = jwt.encode(
        claims,
        other_signer if case == "bad_signature" else signer,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    verifier = "a" * 64

    def fake_provider(
        url: str, *, form: dict[str, str] | None = None
    ) -> dict[str, Any]:
        if url == google_jwks:
            return {"keys": [jwk]}
        assert url == "https://oauth2.googleapis.com/token"
        assert form == {
            "grant_type": "authorization_code",
            "code": "authorization-code",
            "code_verifier": verifier,
            "client_id": "client-id",
            "client_secret": "client-secret-placeholder",
            "redirect_uri": google_callback,
        }
        return {"id_token": token}

    monkeypatch.setattr("tori.login_providers.provider_json", fake_provider)
    provider = GoogleLogin("client-id", "client-secret-placeholder", google_callback)
    authorization = urlsplit(provider.authorization_url("browser-state", verifier))
    query = parse_qs(authorization.query)
    assert authorization.netloc == "accounts.google.com"
    assert query == {
        "client_id": ["client-id"],
        "redirect_uri": [google_callback],
        "response_type": ["code"],
        "scope": ["openid email"],
        "state": ["browser-state"],
        "code_challenge": [
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        ],
        "code_challenge_method": ["S256"],
    }
    if case not in ("bad_signature", "bad_audience", "bad_issuer", "expired"):
        assert provider.exchange("authorization-code", verifier) == VerifiedIdentity(
            "google-subject", str(claims["email"]), case in ("valid", "workspace")
        )
    else:
        with pytest.raises(ProviderError, match="^invalid_token$"):
            provider.exchange("authorization-code", verifier)


def test_facebook_email_remains_unverified(monkeypatch: pytest.MonkeyPatch) -> None:
    redirect_uri = f"{origin}/api/auth/facebook/callback"

    def fake_provider(
        url: str, *, headers: dict[str, str] | None = None
    ) -> dict[str, object]:
        target = urlsplit(url)
        assert target.netloc == "graph.facebook.com"
        query = parse_qs(target.query)
        if target.path == "/v26.0/oauth/access_token":
            assert query == {
                "client_id": ["app-id"],
                "client_secret": ["app-secret-placeholder"],
                "redirect_uri": [redirect_uri],
                "code": ["authorization-code"],
            }
            return {"access_token": "access-token-placeholder"}
        assert target.path == "/v26.0/me"
        assert headers == {"Authorization": "Bearer access-token-placeholder"}
        assert query["fields"] == ["id,email"]
        assert len(query["appsecret_proof"][0]) == 64
        return {
            "id": "facebook-subject",
            "email": "buyer@example.test",
            "verified": True,
        }

    monkeypatch.setattr("tori.login_providers.provider_json", fake_provider)
    provider = FacebookLogin("app-id", "app-secret-placeholder", redirect_uri)
    authorization = urlsplit(provider.authorization_url("browser-state", "unused"))
    query = parse_qs(authorization.query)
    assert authorization.netloc == "www.facebook.com"
    assert query["state"] == ["browser-state"]
    assert query["redirect_uri"] == [redirect_uri]
    assert "client_secret" not in query
    assert provider.exchange("authorization-code", "unused") == VerifiedIdentity(
        "facebook-subject", "buyer@example.test", False
    )


def test_google_settings_and_missing_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ORIGIN", f"{origin}/")
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    with TestClient(app, base_url=origin) as client:
        response = client.get("/api/auth/google/start", follow_redirects=False)
    assert response.status_code == 303
    assert (
        response.headers["location"]
        == "/account/login?oauth_error=provider_unavailable"
    )
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret-placeholder")
    assert login_provider("google") == GoogleLogin(
        "client-id", "client-secret-placeholder", google_callback
    )
