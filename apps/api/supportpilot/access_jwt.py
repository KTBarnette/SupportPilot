"""Optional Cloudflare Access JWT checks at the origin.

When SUPPORTPILOT_ACCESS_TEAM_DOMAIN and SUPPORTPILOT_ACCESS_AUD are both set,
protected HTTP requests and voice WebSocket upgrades require a valid
Cf-Access-Jwt-Assertion. Health probes are exempt. Private staging leaves
the Access variables empty.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from typing import Any

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm

from . import config

TEAM_RE = re.compile(
    r"^https://[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.cloudflareaccess\.com$"
)
AUD_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")
HEADER = "cf-access-jwt-assertion"
EXEMPT = frozenset({"/api/health", "/api/ready"})
_CACHE: dict[str, Any] = {"team": None, "fetched_at": 0.0, "keys": {}}
_CACHE_SECONDS = 300


def access_settings() -> tuple[str, str] | None:
    team = os.getenv("SUPPORTPILOT_ACCESS_TEAM_DOMAIN", "").strip()
    aud = os.getenv("SUPPORTPILOT_ACCESS_AUD", "").strip()
    if not team and not aud:
        return None
    if not TEAM_RE.fullmatch(team) or not AUD_RE.fullmatch(aud):
        raise config.ConfigurationError(
            "Access team domain and audience must both be set to valid values."
        )
    return team, aud


def require_access_config() -> None:
    access_settings()


def _load_keys(team: str) -> dict[str, Any]:
    now = time.monotonic()
    cached = _CACHE.copy()
    if (
        cached["team"] == team
        and cached["keys"]
        and now - cached["fetched_at"] < _CACHE_SECONDS
    ):
        return cached["keys"]
    response = httpx.get(f"{team}/cdn-cgi/access/certs", timeout=3.0)
    response.raise_for_status()
    keys = {}
    for item in response.json().get("keys") or []:
        kid = item.get("kid")
        if kid and item.get("kty") == "RSA":
            keys[kid] = RSAAlgorithm.from_jwk(json.dumps(item))
    if not keys:
        raise jwt.InvalidTokenError("Access signing keys were unavailable.")
    _CACHE.update(team=team, keys=keys, fetched_at=now)
    return keys


def verify_assertion(token: str, team: str, aud: str) -> dict[str, Any]:
    header = jwt.get_unverified_header(token)
    if header.get("alg") != "RS256" or header.get("typ") not in (None, "JWT"):
        raise jwt.InvalidTokenError("Unsupported Access token header.")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise jwt.InvalidTokenError("Access signing key ID is required.")
    keys = _load_keys(team)
    key = keys.get(kid)
    if key is None:
        _CACHE["fetched_at"] = 0.0
        keys = _load_keys(team)
        key = keys.get(kid)
    if key is None:
        raise jwt.InvalidTokenError("Access signing key was not found.")
    return jwt.decode(
        token,
        key=key,
        algorithms=["RS256"],
        audience=aud,
        issuer=team,
        options={"require": ["exp", "iss", "aud", "sub"]},
    )


async def authorized(headers) -> bool:
    if not config.production() or (settings := access_settings()) is None:
        return True
    token = headers.get(HEADER)
    if not token:
        return False
    try:
        await asyncio.to_thread(verify_assertion, token, *settings)
    except (jwt.PyJWTError, httpx.HTTPError, OSError, ValueError):
        return False
    return True


def clear_key_cache() -> None:
    _CACHE.update(team=None, fetched_at=0.0, keys={})
