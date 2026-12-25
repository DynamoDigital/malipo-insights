"""Client for the Malipo auth API (malipo_auth/Malipo_Authentication.pdf).

Flow:
  0. client-credentials token  (Basic clientId:secret)  -> cached ~1h
  1. register request          -> sends OTP
  2. register validate         -> verifies OTP
  2.1 resend OTP
  3. user login (password)     -> user access/refresh tokens
  4. refresh

All user-facing calls carry the client token as a Bearer. The gateway does NOT
persist Malipo user tokens; it mints its own session JWT after a successful login.
"""
import base64
import time

import httpx
from fastapi import HTTPException, status

from .config import settings


class MalipoError(HTTPException):
    """Surfaced to the caller with the upstream status + message."""


_client_token: dict = {"value": None, "exp": 0.0}


def _basic_auth_header() -> str:
    if not settings.malipo_client_id or not settings.malipo_client_secret:
        raise MalipoError(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Malipo client credentials not configured (MALIPO_CLIENT_ID / MALIPO_CLIENT_SECRET).",
        )
    raw = f"{settings.malipo_client_id}:{settings.malipo_client_secret}".encode()
    return "Basic " + base64.b64encode(raw).decode()


async def _request(method: str, path: str, *, headers=None, **kw) -> httpx.Response:
    url = f"{settings.malipo_base_url.rstrip('/')}{path}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            return await client.request(method, url, headers=headers, **kw)
    except httpx.HTTPError as exc:
        raise MalipoError(status.HTTP_502_BAD_GATEWAY, f"Malipo auth unreachable: {exc}")


async def client_token() -> str:
    """Return a cached client-credentials token, refreshing ~60s before expiry."""
    now = time.time()
    if _client_token["value"] and now < _client_token["exp"] - 60:
        return _client_token["value"]
    resp = await _request(
        "POST",
        "/auth/oauth/token?grant_type=client_credentials",
        headers={
            "Authorization": _basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    if resp.status_code != 200:
        raise MalipoError(status.HTTP_502_BAD_GATEWAY, f"Client token failed: {resp.text[:200]}")
    data = resp.json()
    _client_token["value"] = data["access_token"]
    _client_token["exp"] = now + float(data.get("expires_in", 3600))
    return _client_token["value"]


async def _bearer_headers() -> dict:
    return {"Authorization": f"Bearer {await client_token()}", "Content-Type": "application/json"}


def _ok(resp: httpx.Response) -> dict:
    if resp.status_code // 100 != 2:
        # bubble up Malipo's own message/status so the UI can show it
        raise MalipoError(resp.status_code, f"Malipo: {resp.text[:300]}")
    try:
        return resp.json()
    except Exception:
        return {}


async def register_request(payload: dict) -> dict:
    return _ok(await _request("POST", "/auth/v1/users/register/request", headers=await _bearer_headers(), json=payload))


async def register_validate(email: str, otp: str) -> dict:
    return _ok(await _request("POST", "/auth/v1/users/register/validate", headers=await _bearer_headers(), json={"email": email, "otp": otp}))


async def resend_otp(email: str, channel: str) -> dict:
    return _ok(await _request("POST", "/auth/v1/users/register/resendCredentials", headers=await _bearer_headers(), json={"email": email, "otpChannel": channel}))


async def login(username: str, password: str) -> dict:
    """OAuth2 password grant on the TOKEN endpoint with Basic client auth.

    NOTE: the PDF documents POST /auth/oauth/authorize with a Bearer client token,
    but the live API rejects that ("OAuth 2.0 Parameter: client_id"). The working
    contract — verified against api.dev.malipo.org — is the token endpoint with the
    client as Basic auth and grant_type=password (a bogus user returns 401 "Bad
    credentials", i.e. client auth accepted, user auth failed).
    """
    resp = await _request(
        "POST",
        "/auth/oauth/token",
        headers={"Authorization": _basic_auth_header(), "Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "password", "username": username, "password": password},
    )
    return _ok(resp)


async def refresh(refresh_token: str) -> dict:
    resp = await _request(
        "POST",
        "/auth/oauth/token",
        headers={"Authorization": _basic_auth_header(), "Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
    )
    return _ok(resp)
