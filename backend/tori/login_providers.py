import base64
import hashlib
import hmac
import http.client
import json
import re
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from typing import Literal, Protocol
from urllib.parse import urlencode, urlsplit

import jwt

ProviderName = Literal["google", "facebook"]
ProviderErrorCode = Literal["provider_unavailable", "provider_error", "invalid_token"]
google_jwks = "https://www.googleapis.com/oauth2/v3/certs"
facebook_graph = "https://graph.facebook.com/v26.0"


@dataclass(frozen=True)
class VerifiedIdentity:
    subject: str
    email: str | None
    email_verified: bool


class LoginProvider(Protocol):
    def authorization_url(self, state: str, verifier: str) -> str: ...

    def exchange(self, code: str, verifier: str) -> VerifiedIdentity: ...


class ProviderError(Exception):
    def __init__(self, code: ProviderErrorCode) -> None:
        self.code = code
        super().__init__(code)


def provider_response(
    url: str,
    *,
    form: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[dict[str, object], str]:
    """Return the JSON object and its Cache-Control header."""
    target = urlsplit(url)
    assert target.scheme == "https" and target.hostname
    connection = http.client.HTTPSConnection(target.hostname, timeout=5)
    path = f"{target.path}?{target.query}" if target.query else target.path
    request_headers = {"Accept": "application/json", **(headers or {})}
    if form is not None:
        request_headers["Content-Type"] = "application/x-www-form-urlencoded"
    try:
        connection.request(
            "POST" if form is not None else "GET",
            path,
            body=urlencode(form) if form is not None else None,
            headers=request_headers,
        )
        response = connection.getresponse()
        if response.status == 429 or response.status >= 500:
            raise ProviderError("provider_unavailable")
        if response.status != 200:
            raise ProviderError("provider_error")
        limit = 1024 * 1024
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ProviderError("provider_error")
        result: object = json.loads(data)
        cache_control = response.getheader("Cache-Control", "")
    except (OSError, http.client.HTTPException):
        raise ProviderError("provider_unavailable") from None
    except ValueError:
        raise ProviderError("provider_error") from None
    finally:
        connection.close()
    if not isinstance(result, dict):
        raise ProviderError("provider_error")
    return result, cache_control


def provider_json(
    url: str,
    *,
    form: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    return provider_response(url, form=form, headers=headers)[0]


class GoogleKeys:
    """Google's signing keys, kept in this process for the response's max-age."""

    # Also the least time between fetches for an unknown kid, so forged ones are cheap.
    shortest_lifetime = 60
    longest_lifetime = 24 * 60 * 60
    # Short, so sign-in is back soon after Google is.
    failure_cooldown = 5

    def __init__(self) -> None:
        self.keys: list[object] = []
        self.expires_at = 0.0
        self.refetch_at = 0.0
        self.failure: ProviderErrorCode | None = None
        self.lock = Lock()

    def find(self, key_id: str) -> dict[str, object] | None:
        key = self.cached(key_id)
        if key is not None and monotonic() < self.expires_at:
            return key
        with self.lock:
            # Another request may have fetched, or failed to, while this one waited.
            key, now = self.cached(key_id), monotonic()
            if key is not None and now < self.expires_at:
                return key
            if now >= self.refetch_at:
                self.fetch()
            elif self.failure is not None:
                raise ProviderError(self.failure)
            return self.cached(key_id)

    def cached(self, key_id: str) -> dict[str, object] | None:
        return next(
            (
                key
                for key in self.keys
                if isinstance(key, dict)
                and key.get("kid") == key_id
                and key.get("kty") == "RSA"
                and key.get("use", "sig") == "sig"
                and key.get("alg", "RS256") == "RS256"
            ),
            None,
        )

    def fetch(self) -> None:
        try:
            document, cache_control = provider_response(google_jwks)
            keys = document.get("keys")
            if not isinstance(keys, list):
                raise ProviderError("invalid_token")
            max_age = re.search(r"\bmax-age=(\d{1,9})", cache_control)
            lifetime = max(int(max_age[1]) if max_age else 0, self.shortest_lifetime)
            self.keys = keys
        except ProviderError as error:
            self.failure = error.code
            self.refetch_at = monotonic() + self.failure_cooldown
            raise
        self.failure = None
        now = monotonic()
        self.expires_at = now + min(lifetime, self.longest_lifetime)
        self.refetch_at = now + self.shortest_lifetime


google_keys = GoogleKeys()


@dataclass(frozen=True)
class GoogleLogin:
    client_id: str
    client_secret: str = field(repr=False)
    redirect_uri: str

    def authorization_url(self, state: str, verifier: str) -> str:
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        query = urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "response_type": "code",
                "scope": "openid email",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{query}"

    def exchange(self, code: str, verifier: str) -> VerifiedIdentity:
        tokens = provider_json(
            "https://oauth2.googleapis.com/token",
            form={
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "redirect_uri": self.redirect_uri,
            },
        )
        token = tokens.get("id_token")
        if not isinstance(token, str):
            raise ProviderError("invalid_token")
        try:
            header = jwt.get_unverified_header(token)
            key_id = header.get("kid")
            if (
                header.get("alg") != "RS256"
                or not isinstance(key_id, str)
                or not key_id
            ):
                raise ProviderError("invalid_token")
            key = google_keys.find(key_id)
            if key is None:
                raise ProviderError("invalid_token")
            claims = jwt.decode(
                token,
                jwt.PyJWK.from_dict(key, algorithm="RS256"),
                algorithms=["RS256"],
                issuer=("https://accounts.google.com", "accounts.google.com"),
                audience=self.client_id,
                options={"require": ["iss", "aud", "exp", "sub"], "strict_aud": True},
            )
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
            raise ProviderError("invalid_token") from None
        subject, email = claims["sub"], claims.get("email")
        if not isinstance(subject, str) or not subject:
            raise ProviderError("invalid_token")
        address = email if isinstance(email, str) else None
        local, _, domain = (address or "").strip().lower().rpartition("@")
        hosted_domain = claims.get("hd")
        authoritative = bool(local and domain) and (
            domain == "gmail.com"
            or (isinstance(hosted_domain, str) and bool(hosted_domain.strip()))
        )
        return VerifiedIdentity(
            subject,
            address,
            authoritative and claims.get("email_verified") is True,
        )


@dataclass(frozen=True)
class FacebookLogin:
    app_id: str
    app_secret: str = field(repr=False)
    redirect_uri: str

    def authorization_url(self, state: str, verifier: str) -> str:
        query = urlencode(
            {
                "client_id": self.app_id,
                "redirect_uri": self.redirect_uri,
                "response_type": "code",
                "scope": "email",
                "state": state,
            }
        )
        return f"https://www.facebook.com/v26.0/dialog/oauth?{query}"

    def exchange(self, code: str, verifier: str) -> VerifiedIdentity:
        token_query = urlencode(
            {
                "client_id": self.app_id,
                "client_secret": self.app_secret,
                "redirect_uri": self.redirect_uri,
                "code": code,
            }
        )
        tokens = provider_json(f"{facebook_graph}/oauth/access_token?{token_query}")
        token = tokens.get("access_token")
        if not isinstance(token, str) or not token:
            raise ProviderError("provider_error")
        proof = hmac.digest(self.app_secret.encode(), token.encode(), "sha256").hex()
        query = urlencode({"fields": "id,email", "appsecret_proof": proof})
        profile = provider_json(
            f"{facebook_graph}/me?{query}", headers={"Authorization": f"Bearer {token}"}
        )
        subject, email = profile.get("id"), profile.get("email")
        if not isinstance(subject, str) or not subject:
            raise ProviderError("provider_error")
        return VerifiedIdentity(
            subject, email if isinstance(email, str) else None, False
        )
