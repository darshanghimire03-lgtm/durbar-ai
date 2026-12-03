import re
import time
from datetime import datetime
from typing import Any
from urllib.parse import quote

from app.config import get_settings
from app.core.http import get_client
from app.services.admin import admin_enabled, admin_project_id, auth_headers

_cache: dict[str, tuple[float, Any]] = {}
_CACHE_LIMIT = 200
PAGE_SIZE = 300
MAX_PAGES = 20


def project_id() -> str:
    settings = get_settings()
    pid = admin_project_id() or settings.firebase_project_id.strip()
    if pid:
        return pid
    match = re.match(r"https?://([a-z0-9-]+?)-default-rtdb", settings.firebase_database_url.strip(), re.I)
    return match.group(1) if match else ""


def _base() -> str:
    pid = project_id()
    if not pid:
        raise RuntimeError("Firebase project id is not configured")
    db = get_settings().firestore_database.strip() or "(default)"
    return f"https://firestore.googleapis.com/v1/projects/{pid}/databases/{db}/documents"


async def _headers(force: bool = False) -> dict[str, str]:
    headers = await auth_headers(force)
    key = get_settings().firebase_api_key
    if key and not headers:
        headers["X-Goog-Api-Key"] = key
    return headers


async def _http_get(url: str, params: dict[str, Any] | None = None) -> Any:
    res = await get_client().get(url, params=params, headers=await _headers(), timeout=12)
    if res.status_code in (401, 403) and admin_enabled():
        res = await get_client().get(url, params=params, headers=await _headers(True), timeout=12)
    return res


def _error_text(res: Any) -> str:
    try:
        err = res.json().get("error") or {}
        return str(err.get("message") or err.get("status") or "")[:200]
    except Exception:
        return ""


def _timestamp_ms(value: str) -> int:
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return 0


def decode_value(value: Any) -> Any:
    if not isinstance(value, dict):
        return None
    if "stringValue" in value:
        return value["stringValue"]
    if "integerValue" in value:
        try:
            return int(value["integerValue"])
        except (TypeError, ValueError):
            return 0
    if "doubleValue" in value:
        return value["doubleValue"]
    if "booleanValue" in value:
        return value["booleanValue"]
    if "timestampValue" in value:
        return _timestamp_ms(str(value["timestampValue"]))
    if "mapValue" in value:
        return decode_fields((value["mapValue"] or {}).get("fields"))
    if "arrayValue" in value:
        return [decode_value(v) for v in (value["arrayValue"] or {}).get("values") or []]
    if "referenceValue" in value:
        return str(value["referenceValue"]).rsplit("/", 1)[-1]
    if "geoPointValue" in value:
        return value["geoPointValue"]
    return None


def decode_fields(fields: Any) -> dict[str, Any]:
    if not isinstance(fields, dict):
        return {}
    return {k: decode_value(v) for k, v in fields.items()}


def _doc_id(doc: dict) -> str:
    return str(doc.get("name") or "").rsplit("/", 1)[-1]


def _url(segments: list[str]) -> str:
    return f"{_base()}/" + "/".join(quote(s, safe="") for s in segments)


async def _list_collection(segments: list[str], names_only: bool = False) -> list[dict]:
    url = _url(segments)
    docs: list[dict] = []
    token = ""
    for _ in range(MAX_PAGES):
        params: dict[str, Any] = {"pageSize": PAGE_SIZE, "showMissing": "true"}
        if token:
            params["pageToken"] = token
        if names_only:
            params["mask.fieldPaths"] = "_"
        res = await _http_get(url, params)
        if res.status_code == 404:
            return docs
        if res.status_code != 200:
            raise RuntimeError(f"Firestore {res.status_code} on {'/'.join(segments)}: {_error_text(res)}")
        body = res.json()
        docs.extend(d for d in body.get("documents") or [] if isinstance(d, dict))
        token = body.get("nextPageToken") or ""
        if not token:
            break
    return docs


async def _get_document(segments: list[str]) -> dict | None:
    res = await _http_get(_url(segments))
    if res.status_code == 404:
        return None
    if res.status_code != 200:
        raise RuntimeError(f"Firestore {res.status_code} on {'/'.join(segments)}: {_error_text(res)}")
    body = res.json()
    return body if isinstance(body, dict) else None


def _split(path: str) -> list[str]:
    return [p for p in path.strip("/").split("/") if p]


def _step(node: Any, part: str) -> Any:
    if isinstance(node, dict) and part in node:
        return node[part]
    if isinstance(node, list) and part.isdigit() and int(part) < len(node):
        return node[int(part)]
    return None


async def _resolve(parts: list[str]) -> Any:
    if len(parts) == 1:
        docs = await _list_collection(parts)
        return {_doc_id(d): decode_fields(d.get("fields")) for d in docs} or None

    raw = await _get_document(parts[:2])
    node: Any = decode_fields(raw.get("fields")) if raw else {}
    rest = parts[2:]
    if not rest:
        return node if raw else None

    if rest[0] not in node:
        sub = await _list_collection([parts[0], parts[1], rest[0]])
        node = {_doc_id(d): decode_fields(d.get("fields")) for d in sub}
        rest = rest[1:]
        if not node:
            return None

    for part in rest:
        node = _step(node, part)
        if node is None:
            return None
    return node


async def fs_get(path: str, *, use_cache: bool = True) -> Any:
    parts = _split(path)
    if not parts:
        return None

    ttl = get_settings().cache_ms / 1000
    key = f"get:{project_id()}:{'/'.join(parts)}"
    if use_cache and ttl > 0:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]

    value = await _resolve(parts)

    if use_cache and ttl > 0:
        _cache[key] = (time.monotonic(), value)
        if len(_cache) > _CACHE_LIMIT:
            _cache.pop(next(iter(_cache)))
    return value


async def fs_keys(path: str) -> list[str]:
    parts = _split(path)
    if len(parts) == 1:
        ttl = get_settings().cache_ms / 1000
        key = f"keys:{project_id()}:{parts[0]}"
        hit = _cache.get(key)
        if hit and ttl > 0 and time.monotonic() - hit[0] < ttl:
            return hit[1]
        names = [_doc_id(d) for d in await _list_collection(parts, names_only=True)]
        if ttl > 0:
            _cache[key] = (time.monotonic(), names)
        return names
    node = await fs_get(path)
    return list(node.keys()) if isinstance(node, dict) else []