import base64
import json
import time
from functools import lru_cache
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from app.config import get_settings
from app.core.http import get_client

TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPES = " ".join(
    [
        "https://www.googleapis.com/auth/cloud-platform",
        "https://www.googleapis.com/auth/datastore",
        "https://www.googleapis.com/auth/firebase.database",
        "https://www.googleapis.com/auth/userinfo.email",
    ]
)

_token: dict[str, Any] = {"value": "", "exp": 0.0}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@lru_cache
def service_account() -> dict[str, Any]:
    raw = get_settings().firebase_service_account_json.strip()
    if not raw:
        return {}
    if not raw.startswith("{"):
        try:
            raw = base64.b64decode(raw).decode()
        except Exception:
            return {}
    try:
        data = json.loads(raw, strict=False)
    except ValueError:
        return {}
    if not isinstance(data, dict) or not data.get("client_email") or not data.get("private_key"):
        return {}
    data["private_key"] = str(data["private_key"]).replace("\\n", "\n")
    return data


def admin_enabled() -> bool:
    return bool(service_account())


def admin_project_id() -> str:
    return str(service_account().get("project_id") or "").strip()


def _assertion() -> str:
    account = service_account()
    now = int(time.time())
    header: dict[str, Any] = {"alg": "RS256", "typ": "JWT"}
    if account.get("private_key_id"):
        header["kid"] = account["private_key_id"]
    claims = {
        "iss": account["client_email"],
        "scope": SCOPES,
        "aud": TOKEN_URL,
        "iat": now,
        "exp": now + 3600,
    }
    signing_input = (
        f"{_b64(json.dumps(header, separators=(',', ':')).encode())}."
        f"{_b64(json.dumps(claims, separators=(',', ':')).encode())}"
    )
    key = serialization.load_pem_private_key(account["private_key"].encode(), password=None)
    signature = key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{signing_input}.{_b64(signature)}"


async def access_token(force: bool = False) -> str:
    if not admin_enabled():
        return ""
    now = time.monotonic()
    if not force and _token["value"] and now < _token["exp"]:
        return _token["value"]
    res = await get_client().post(
        TOKEN_URL,
        data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": _assertion()},
        timeout=10,
    )
    if res.status_code != 200:
        raise RuntimeError(f"Service account token request failed with {res.status_code}")
    body = res.json()
    token = str(body.get("access_token") or "")
    if not token:
        raise RuntimeError("Service account token response had no access_token")
    try:
        lifetime = int(body.get("expires_in") or 3600)
    except (TypeError, ValueError):
        lifetime = 3600
    _token["value"] = token
    _token["exp"] = now + max(lifetime - 300, 60)
    return token


async def auth_headers(force: bool = False) -> dict[str, str]:
    token = await access_token(force)
    return {"Authorization": f"Bearer {token}"} if token else {}