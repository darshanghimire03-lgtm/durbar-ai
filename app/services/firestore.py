import asyncio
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
SIMPLE_FIELD = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PAGE_SIZE = 300
MAX_PAGES = 20
FRACTION = re.compile(r"(\.\d{6})\d+")


def project_id() -> str:
    settings = get_settings()
    pid = admin_project_id() or settings.firebase_project_id.strip()
    if pid:
        return pid
    match = re.match(r"https?://([a-z0-9-]+?)-default-rtdb", settings.firebase_database_url.strip(), re.I)
    return match.group(1) if match else ""


def _root() -> str:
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


async def _request(method: str, url: str, params: dict[str, Any] | None = None, body: Any = None) -> Any:
    client = get_client()
    res = await client.request(method, url, params=params, json=body, headers=await _headers(), timeout=15)
    if res.status_code in (401, 403) and admin_enabled():
        res = await client.request(method, url, params=params, json=body, headers=await _headers(True), timeout=15)
    return res


def _error_text(res: Any) -> str:
    try:
        err = res.json().get("error") or {}
        return str(err.get("message") or err.get("status") or "")[:200]
    except Exception:
        return ""


def _timestamp_ms(value: str) -> int:
    try:
        cleaned = FRACTION.sub(r"\1", value.replace("Z", "+00:00"))
        return int(datetime.fromisoformat(cleaned).timestamp() * 1000)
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
    return f"{_root()}/" + "/".join(quote(s, safe="") for s in segments)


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
        res = await _request("GET", url, params)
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
    res = await _request("GET", _url(segments))
    if res.status_code == 404:
        return None
    if res.status_code != 200:
        raise RuntimeError(f"Firestore {res.status_code} on {'/'.join(segments)}: {_error_text(res)}")
    body = res.json()
    return body if isinstance(body, dict) else None


async def _subcollection_ids(segments: list[str]) -> list[str]:
    ids: list[str] = []
    token = ""
    for _ in range(5):
        body: dict[str, Any] = {"pageSize": 100}
        if token:
            body["pageToken"] = token
        res = await _request("POST", f"{_url(segments)}:listCollectionIds", body=body)
        if res.status_code != 200:
            break
        data = res.json()
        ids.extend(str(i) for i in data.get("collectionIds") or [])
        token = data.get("nextPageToken") or ""
        if not token:
            break
    return ids


async def _collection_node(segments: list[str]) -> dict[str, Any] | None:
    docs = await _list_collection(segments)
    out = {_doc_id(d): decode_fields(d.get("fields")) for d in docs if d.get("fields")}
    return out or None


def _split(path: str) -> list[str]:
    return [p for p in path.strip("/").split("/") if p]


def _step(node: Any, part: str) -> Any:
    if isinstance(node, dict) and part in node:
        return node[part]
    if isinstance(node, list) and part.isdigit() and int(part) < len(node):
        return node[int(part)]
    return None


async def _resolve(parts: list[str]) -> Any:
    if len(parts) % 2 == 1:
        return await _collection_node(parts)

    raw = await _get_document(parts[:2])
    node: Any = decode_fields(raw.get("fields")) if raw else {}
    base: list[str] | None = parts[:2]
    rest = parts[2:]

    if not rest:
        if node:
            return node
        names = await _subcollection_ids(parts[:2])
        if not names:
            return None
        loaded = await asyncio.gather(*(_collection_node(parts[:2] + [n]) for n in names))
        merged = {n: v for n, v in zip(names, loaded) if v}
        return merged or None

    while rest:
        part = rest[0]
        rest = rest[1:]
        if isinstance(node, dict) and part in node:
            node = node[part]
            base = base + [part] if base is not None and len(base) % 2 == 1 else None
            continue
        if base is not None and len(base) % 2 == 0:
            base = base + [part]
            node = await _collection_node(base)
            if node is None:
                return None
            continue
        node = _step(node, part)
        base = None
        if node is None:
            return None
    return node


def _remember(key: str, value: Any) -> None:
    _cache[key] = (time.monotonic(), value)
    if len(_cache) > _CACHE_LIMIT:
        _cache.pop(next(iter(_cache)))


def _recall(key: str) -> Any:
    ttl = get_settings().cache_ms / 1000
    hit = _cache.get(key)
    if ttl > 0 and hit and time.monotonic() - hit[0] < ttl:
        return hit
    return None


async def fs_get(path: str, *, use_cache: bool = True) -> Any:
    parts = _split(path)
    if not parts:
        return None

    key = f"get:{project_id()}:{'/'.join(parts)}"
    if use_cache:
        hit = _recall(key)
        if hit:
            return hit[1]

    value = await _resolve(parts)

    if use_cache and get_settings().cache_ms > 0:
        _remember(key, value)
    return value


async def fs_keys(path: str) -> list[str]:
    parts = _split(path)
    if len(parts) == 1:
        key = f"keys:{project_id()}:{parts[0]}"
        hit = _recall(key)
        if hit:
            return hit[1]
        names = [_doc_id(d) for d in await _list_collection(parts, names_only=True)]
        if get_settings().cache_ms > 0:
            _remember(key, names)
        return names
    node = await fs_get(path)
    return list(node.keys()) if isinstance(node, dict) else []


async def fs_query(
    collection: str,
    order_by: str | None = None,
    descending: bool = True,
    limit: int = 50,
    *,
    use_cache: bool = True,
) -> list[dict[str, Any]]:
    name = _split(collection)[-1]
    key = f"query:{project_id()}:{name}:{order_by}:{descending}:{limit}"
    if use_cache:
        hit = _recall(key)
        if hit:
            return hit[1]

    query: dict[str, Any] = {"from": [{"collectionId": name}], "limit": max(1, min(int(limit), 500))}
    if order_by:
        query["orderBy"] = [
            {"field": {"fieldPath": order_by}, "direction": "DESCENDING" if descending else "ASCENDING"}
        ]
    res = await _request("POST", f"{_root()}:runQuery", body={"structuredQuery": query})
    if res.status_code != 200:
        raise RuntimeError(f"Firestore {res.status_code} on query {name}: {_error_text(res)}")

    rows: list[dict[str, Any]] = []
    body = res.json()
    for item in body if isinstance(body, list) else []:
        doc = item.get("document") if isinstance(item, dict) else None
        if not isinstance(doc, dict):
            continue
        row = decode_fields(doc.get("fields"))
        row["_id"] = _doc_id(doc)
        rows.append(row)

    if use_cache and get_settings().cache_ms > 0:
        _remember(key, rows)
    return rows



def fs_invalidate() -> None:
    _cache.clear()


def encode_value(value: Any) -> dict[str, Any]:
    if value is None:
        return {"nullValue": None}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if isinstance(value, str):
        return {"stringValue": value}
    if isinstance(value, (list, tuple)):
        return {"arrayValue": {"values": [encode_value(v) for v in value]}}
    if isinstance(value, dict):
        return {"mapValue": {"fields": {str(k): encode_value(v) for k, v in value.items()}}}
    return {"stringValue": str(value)}


def field_path(parts: tuple[str, ...]) -> str:
    return ".".join(
        p if SIMPLE_FIELD.match(p) else "`" + p.replace("\\", "\\\\").replace("`", "\\`") + "`" for p in parts
    )


def _nest(values: dict[tuple[str, ...], Any]) -> dict[str, Any]:
    root: dict[str, Any] = {}
    for path, value in values.items():
        node = root
        for part in path[:-1]:
            node = node.setdefault(part, {})
        node[path[-1]] = value
    return root


def _document_segments(path: str) -> list[str]:
    segments = _split(path)
    if len(segments) < 2 or len(segments) % 2:
        raise ValueError("Not a document path")
    return segments


async def fs_update(
    path: str,
    values: dict[tuple[str, ...], Any] | None = None,
    delete: list[tuple[str, ...]] | None = None,
) -> None:
    segments = _document_segments(path)
    values = values or {}
    masks = [field_path(p) for p in [*values.keys(), *(delete or [])]]
    if not masks:
        raise ValueError("Nothing to update")
    body = {"fields": {k: encode_value(v) for k, v in _nest(values).items()}}
    params = {"updateMask.fieldPaths": masks, "currentDocument.exists": "true"}
    res = await _request("PATCH", _url(segments), params=params, body=body)
    if res.status_code != 200:
        raise RuntimeError(f"Firestore {res.status_code} on update {'/'.join(segments)}: {_error_text(res)}")
    fs_invalidate()


async def fs_delete_doc(path: str) -> None:
    segments = _document_segments(path)
    res = await _request("DELETE", _url(segments), params={"currentDocument.exists": "true"})
    if res.status_code != 200:
        raise RuntimeError(f"Firestore {res.status_code} on delete {'/'.join(segments)}: {_error_text(res)}")
    fs_invalidate()
