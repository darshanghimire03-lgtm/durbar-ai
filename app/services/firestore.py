"""Read-only Firestore REST client.

Data layout (the same tree that used to live in the Realtime Database):
    collection / document / field / field ...

    users/{uid}
    posts/{postId}
    calendar/{bsYear}            (fields: month -> type -> id -> event)
    calendar/national_day
    units/{subject}              (fields: unitKey -> unit)
    ai_instructions/{id}

A path with one segment lists the whole collection and returns {docId: data}.
A path with two or more segments reads that document and walks into its fields.
So callers get the same shapes they used to get from the Realtime Database.
"""

import re
import time
from datetime import datetime
from typing import Any
from urllib.parse import quote

from app.config import get_settings
from app.core.http import get_client

_cache: dict[str, tuple[float, Any]] = {}
_CACHE_LIMIT = 200
PAGE_SIZE = 300
MAX_PAGES = 20
_MISSING = object()


def project_id() -> str:
    settings = get_settings()
    if settings.firebase_project_id:
        return settings.firebase_project_id.strip()
    # Fall back to the Realtime Database URL: https://<project>-default-rtdb....
    match = re.match(r"https?://([a-z0-9-]+?)-default-rtdb", settings.firebase_database_url.strip(), re.I)
    return match.group(1) if match else ""


def _base() -> str:
    pid = project_id()
    if not pid:
        raise RuntimeError("FIREBASE_PROJECT_ID is not configured")
    db = get_settings().firestore_database.strip() or "(default)"
    return f"https://firestore.googleapis.com/v1/projects/{pid}/databases/{db}/documents"


def _headers() -> dict[str, str]:
    key = get_settings().firebase_api_key
    return {"X-Goog-Api-Key": key} if key else {}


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
    return None


def decode_fields(fields: Any) -> dict[str, Any]:
    if not isinstance(fields, dict):
        return {}
    return {k: decode_value(v) for k, v in fields.items()}


def _doc_id(doc: dict) -> str:
    return str(doc.get("name") or "").rsplit("/", 1)[-1]


def _walk(node: Any, parts: list[str]) -> Any:
    for part in parts:
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return None
    return node


async def _list_collection(collection: str, names_only: bool = False) -> list[dict]:
    url = f"{_base()}/{quote(collection, safe='')}"
    docs: list[dict] = []
    token = ""
    for _ in range(MAX_PAGES):
        params: dict[str, Any] = {"pageSize": PAGE_SIZE}
        if token:
            params["pageToken"] = token
        if names_only:
            params["mask.fieldPaths"] = "_"
        res = await get_client().get(url, params=params, headers=_headers(), timeout=12)
        if res.status_code == 404:
            return docs
        if res.status_code != 200:
            raise RuntimeError(f"Firestore {res.status_code} on {collection}")
        body = res.json()
        docs.extend(d for d in body.get("documents") or [] if isinstance(d, dict))
        token = body.get("nextPageToken") or ""
        if not token:
            break
    return docs


async def _get_document(collection: str, doc: str) -> dict | None:
    url = f"{_base()}/{quote(collection, safe='')}/{quote(doc, safe='')}"
    res = await get_client().get(url, headers=_headers(), timeout=12)
    if res.status_code == 404:
        return None
    if res.status_code != 200:
        raise RuntimeError(f"Firestore {res.status_code} on {collection}/{doc}")
    body = res.json()
    return body if isinstance(body, dict) else None


def _split(path: str) -> list[str]:
    return [p for p in path.strip("/").split("/") if p]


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

    if len(parts) == 1:
        docs = await _list_collection(parts[0])
        value: Any = {_doc_id(d): decode_fields(d.get("fields")) for d in docs} or None
    else:
        doc = await _get_document(parts[0], parts[1])
        value = _walk(decode_fields(doc.get("fields")), parts[2:]) if doc else None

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
        names = [_doc_id(d) for d in await _list_collection(parts[0], names_only=True)]
        if ttl > 0:
            _cache[key] = (time.monotonic(), names)
        return names
    node = await fs_get(path)
    return list(node.keys()) if isinstance(node, dict) else []
