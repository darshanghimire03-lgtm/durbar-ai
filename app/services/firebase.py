import asyncio
import re
import time
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.core.http import get_client
from app.services.admin import admin_enabled, auth_headers
from app.services.firestore import fs_get, fs_keys, fs_query, project_id
from app.utils.text import (
    BS_MONTHS, EVENT_TYPES, clean_url, first, has, match_key, norm, to_int,
)

_rtdb_cache: dict[str, tuple[float, Any]] = {}


def _rtdb_base() -> str:
    base = get_settings().firebase_database_url.strip().rstrip("/")
    if base:
        return base
    pid = project_id()
    if pid:
        return f"https://{pid}-default-rtdb.firebaseio.com"
    return ""


async def rtdb_get(path: str) -> Any:
    settings = get_settings()
    base = _rtdb_base()
    if not base:
        raise RuntimeError("FIREBASE_DATABASE_URL is not configured")

    url = f"{base}/{path}.json"
    ttl = settings.cache_ms / 1000
    if ttl > 0:
        hit = _rtdb_cache.get(url)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]

    res = await get_client().get(url, headers=await auth_headers(), timeout=10)
    if res.status_code in (401, 403) and admin_enabled():
        res = await get_client().get(url, headers=await auth_headers(True), timeout=10)
    if res.status_code != 200:
        raise RuntimeError(f"RTDB {res.status_code} on {path}")
    value = res.json()

    if ttl > 0:
        _rtdb_cache[url] = (time.monotonic(), value)
        if len(_rtdb_cache) > 20:
            _rtdb_cache.pop(next(iter(_rtdb_cache)))
    return value


def entries(node: Any) -> list[tuple[str, Any]]:
    if isinstance(node, dict):
        return list(node.items())
    if isinstance(node, list):
        return [(str(i), v) for i, v in enumerate(node) if v is not None]
    return []


def arr(node: Any) -> list[Any]:
    return [v for _, v in entries(node)]


def size_of(node: Any) -> int:
    if isinstance(node, (dict, list)):
        return len(node)
    if isinstance(node, (int, float)) and not isinstance(node, bool):
        return int(node)
    return 0


async def list_keys(path: str) -> list[str]:
    return await fs_keys(path)


def _millis_to_date(value: Any) -> str:
    try:
        return datetime.fromtimestamp(float(value) / 1000, tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


_PHOTO_KEYS = ("id", "photoUrl", "photo_url", "imageUrl", "photo", "image")


def _photo_of(ev: dict) -> str:
    """Photo link of a calendar event or national day (the app stores it as photoUrl)."""
    for key in ("photoUrl", "photo_url", "imageUrl", "photo", "image"):
        url = _url_of(ev.get(key))
        if url:
            return url
    return ""


def _on_day(ev: dict, container_month: int, day: int) -> bool:
    if ev.get("startMonth") is not None and ev.get("endMonth") is not None:
        start = to_int(ev["startMonth"]) * 100 + to_int(ev.get("startDay"))
        end = to_int(ev["endMonth"]) * 100 + to_int(ev.get("endDay"))
        target = container_month * 100 + day
        return start <= target <= end
    return to_int(ev.get("day"), -1) == day


async def search_events(
    type: str | None = None,
    bs_year: Any = None,
    month: Any = None,
    day: Any = None,
    subject: str | None = None,
    keyword: str | None = None,
) -> list[dict]:
    types = [type] if type in EVENT_TYPES else EVENT_TYPES
    if bs_year:
        years = [str(to_int(bs_year))]
    else:
        keys = await list_keys("calendar")
        years = sorted(k for k in keys if len(k) == 4 and k.isdigit())[-2:]
    month_num = to_int(month) or None
    day_num = to_int(day) or None

    year_data = await asyncio.gather(*(fs_get(f"calendar/{y}") for y in years))

    found: list[dict] = []
    for year, data in zip(years, year_data):
        for m, month_data in entries(data):
            mn = to_int(m)
            if month_num and mn != month_num:
                continue
            if not isinstance(month_data, dict):
                continue
            for t in types:
                for _, ev in entries(month_data.get(t)):
                    if not isinstance(ev, dict):
                        continue
                    if day_num and not _on_day(ev, month_num or mn, day_num):
                        continue
                    if subject and not (
                        has(ev.get("subject"), subject)
                        or any(has(s, subject) for s in arr(ev.get("subjects")))
                    ):
                        continue
                    if keyword and not (has(ev.get("title"), keyword) or has(ev.get("description"), keyword)):
                        continue
                    rest = {k: v for k, v in ev.items() if k not in _PHOTO_KEYS}
                    found.append(
                        {
                            "event_type": t,
                            "photo_url": _photo_of(ev),
                            "bs_year": to_int(year),
                            "month": mn,
                            "month_name": BS_MONTHS[mn - 1] if 1 <= mn <= 12 else "",
                            **rest,
                        }
                    )

    def sort_key(e: dict) -> int:
        return (
            e["bs_year"] * 10000
            + (to_int(e.get("startMonth")) or e["month"]) * 100
            + to_int(first(e.get("day"), e.get("startDay")))
        )

    return sorted(found, key=sort_key)


def _titled(node: Any, path: tuple[str, ...] = (), depth: int = 0) -> list[tuple[tuple[str, ...], dict]]:
    if depth > 5:
        return []
    if isinstance(node, dict):
        if isinstance(node.get("title"), str):
            return [(path, node)]
        return [hit for k, v in node.items() for hit in _titled(v, path + (str(k),), depth + 1)]
    if isinstance(node, list):
        return [hit for i, v in enumerate(node) for hit in _titled(v, path + (str(i),), depth + 1)]
    return []


async def search_national_days(month: Any = None, day: Any = None, keyword: str | None = None) -> list[dict]:
    data = await fs_get("calendar/national_day")
    items: list[dict] = []
    for path, v in _titled(data):
        rest = {k: x for k, x in v.items() if k not in _PHOTO_KEYS}
        key_match = re.match(r"^(\d{1,2})-(\d{1,2})$", path[-1]) if path else None
        m = to_int(first(rest.get("month"), key_match.group(1) if key_match else None))
        d = to_int(first(rest.get("day"), key_match.group(2) if key_match else None))
        items.append(
            {
                **rest,
                "photo_url": _photo_of(v),
                "month": m,
                "day": d,
                "month_name": BS_MONTHS[m - 1] if 1 <= m <= 12 else "",
            }
        )
    if month:
        items = [n for n in items if to_int(n.get("month")) == to_int(month)]
    if day:
        items = [n for n in items if to_int(n.get("day")) == to_int(day)]
    if keyword:
        items = [n for n in items if has(n.get("title"), keyword) or has(n.get("description"), keyword)]
    return sorted(items, key=lambda n: to_int(n.get("month")) * 100 + to_int(n.get("day")))


def _url_of(value: Any) -> str:
    if isinstance(value, dict):
        return clean_url(first(value.get("url"), value.get("photoUrl"), value.get("imageUrl")))
    return clean_url(value)


def _normalize_note(key: str, n: dict) -> dict:
    return {
        "id": str(n.get("id") or key),
        "title": str(n.get("title") or ""),
        "description": str(n.get("description") or ""),
        "created_at": _millis_to_date(n.get("createdAt")) if n.get("createdAt") else "",
        "pdfs": [
            {
                "name": str(p.get("name") or "document"),
                "url": clean_url(p.get("url")),
                "size_bytes": to_int(p.get("sizeBytes")),
            }
            for p in arr(n.get("pdfs"))
            if isinstance(p, dict) and clean_url(p.get("url"))
        ],
        "photos": [u for u in (_url_of(p) for p in arr(n.get("photos"))) if u],
        "youtube": [
            {
                "url": clean_url(y.get("url")),
                "video_id": str(y.get("videoId") or ""),
                "video_number": to_int(y.get("videoNumber")),
            }
            for y in arr(n.get("youtubeLinks"))
            if isinstance(y, dict) and clean_url(y.get("url"))
        ],
    }


async def _load_unit_items(key: str) -> list[tuple[str, dict]]:
    items = await fs_get(f"units/{key}/unitItems")
    if not isinstance(items, dict) or not items:
        data = await fs_get(f"units/{key}")
        items = data.get("unitItems") if isinstance(data, dict) and isinstance(data.get("unitItems"), dict) else data
    return [(k, u) for k, u in entries(items) if isinstance(u, dict)]


async def _unit_notes(key: str, unit_key: str, unit: dict) -> list[tuple[str, dict]]:
    node = unit.get("notes")
    if not isinstance(node, (dict, list)) or not node:
        try:
            node = await fs_get(f"units/{key}/unitItems/{unit_key}/notes")
        except Exception:
            node = None
    return [(k, n) for k, n in entries(node) if isinstance(n, dict)]


async def search_notes(
    subject: str | None = None,
    unit_name: str | None = None,
    keyword: str | None = None,
    full: bool = False,
) -> dict:
    subjects = await list_keys("units")
    if not subject:
        return {"subjects": subjects}
    key = match_key(subjects, subject)
    if not key:
        return {"error": "Subject not found", "subjects": subjects}

    unit_entries = await _load_unit_items(key)
    unit_names = [str(u.get("name") or "") for _, u in unit_entries]
    if unit_name:
        unit_entries = [(k, u) for k, u in unit_entries if has(u.get("name"), unit_name)]

    unit_cap = None if full else 20
    note_cap = None if full else 10
    chosen = unit_entries[:unit_cap]
    note_lists = await asyncio.gather(*(_unit_notes(key, k, u) for k, u in chosen))

    units: list[dict] = []
    for (u_key, u), note_entries in zip(chosen, note_lists):
        if keyword:
            note_entries = [
                (k, n) for k, n in note_entries if has(n.get("title"), keyword) or has(n.get("description"), keyword)
            ]
        if not note_entries:
            continue
        units.append(
            {
                "unit_id": str(u.get("id") or u_key),
                "unit_name": str(u.get("name") or ""),
                "notes": [_normalize_note(k, n) for k, n in note_entries[:note_cap]],
            }
        )
    return {"subject_key": key, "unit_names": unit_names, "units": units}


async def get_app_update() -> dict | None:
    data = await rtdb_get("app_update")
    if not isinstance(data, dict):
        return None
    return {
        "version_name": str(data.get("versionName") or ""),
        "version_code": to_int(data.get("versionCode")),
        "download_url": clean_url(data.get("downloadUrl")),
        "whats_new": str(data.get("whatsNew") or ""),
        "updated_at": _millis_to_date(data.get("updatedAt")) if data.get("updatedAt") else "",
    }


async def load_people() -> list[dict]:
    data = await fs_get(get_settings().people_path)
    return [
        {**u, "uid": u.get("uid") or key} for key, u in entries(data) if isinstance(u, dict)
    ]


async def get_person(uid: str) -> dict | None:
    if not uid or len(uid) > 128:
        return None
    data = await fs_get(f"{get_settings().people_path.strip('/')}/{uid}")
    return {**data, "uid": uid} if isinstance(data, dict) else None


def _flatten(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node.strip()] if node.strip() else []
    if isinstance(node, dict):
        if node.get("active") is False:
            return []
        if "text" in node:
            return _flatten(node["text"])
        return [line for _, v in entries(node) for line in _flatten(v)]
    if isinstance(node, list):
        return [line for v in node for line in _flatten(v)]
    return []


async def get_ai_instructions() -> str:
    path = get_settings().instructions_path.strip("/")
    if not path:
        return ""
    try:
        data = await fs_get(path)
    except Exception:
        return ""
    lines = _flatten(data)[:20]
    return "\n".join(f"- {line[:400]}" for line in lines)[:3000]


def _section_has(value: Any, wanted: Any) -> bool:
    target = norm(wanted).replace("class", "").replace("section", "").replace(":", "").strip()
    have = {s.strip() for s in norm(value).replace("section:", "").split(",") if s.strip()}
    return bool(target) and target in have


def _class_is(value: Any, wanted: Any) -> bool:
    clean = lambda x: norm(x).replace("class", "").strip()
    return clean(value) == clean(wanted)


async def search_people(
    role: str | None = None,
    name: str | None = None,
    subject: str | None = None,
    class_level: Any = None,
    section: Any = None,
) -> list[dict]:
    people = await load_people()
    if role:
        people = [u for u in people if norm(u.get("role")) == norm(role)]
    if name:
        people = [u for u in people if has(u.get("fullName"), name)]
    if subject:
        people = [u for u in people if has(u.get("assignedSubject"), subject)]
    if class_level:
        people = [u for u in people if _class_is(u.get("classLevel"), class_level)]
    if section:
        people = [u for u in people if _section_has(u.get("section"), section)]
    return sorted(people, key=lambda u: norm(u.get("fullName")))


async def _people_or_empty() -> list[dict]:
    try:
        return await load_people()
    except Exception:
        return []


def _count(node: Any) -> int:
    if isinstance(node, dict):
        return sum(1 for v in node.values() if v is not False and v is not None)
    return size_of(node)


async def _recent_posts(window: int) -> list[dict]:
    try:
        return await fs_query("posts", "createdAt", True, window)
    except Exception:
        data = await fs_get("posts")
        return [{**v, "_id": k} for k, v in entries(data) if isinstance(v, dict)]


async def search_posts(keyword: str | None = None, author: str | None = None, limit: Any = None) -> list[dict]:
    n = min(max(to_int(limit, 5) or 5, 1), 10)
    window = 150 if (keyword or author) else 60
    posts_data, people = await asyncio.gather(_recent_posts(window), _people_or_empty())
    by_uid = {p["uid"]: p for p in people}

    posts: list[dict] = []
    for p in posts_data:
        if not isinstance(p, dict) or norm(p.get("privacy") or "everyone") != "everyone":
            continue
        person = by_uid.get(p.get("authorUid")) or {}
        images = [_url_of(u) for u in [p.get("imageUrl"), *arr(p.get("imageUrls")), *arr(p.get("photos"))]]

        comment_rows = sorted(
            (c for c in arr(p.get("comments")) if isinstance(c, dict) and str(c.get("text") or "").strip()),
            key=lambda c: to_int(c.get("createdAt")),
        )
        comment_items = [
            {
                "author": (by_uid.get(c.get("uid")) or {}).get("fullName") or "Unknown",
                "text": str(c.get("text") or "")[:200],
            }
            for c in comment_rows[:5]
        ]

        posts.append(
            {
                "post_id": str(p.get("postId") or p.get("_id") or ""),
                "author": person.get("fullName") or p.get("authorName") or "Unknown",
                "author_role": norm(person.get("role")) or "student",
                "author_photo_url": clean_url(person.get("profileImageUrl")),
                "text": str(p.get("text") or "")[:400],
                "posted_on": _millis_to_date(p.get("createdAt")) if p.get("createdAt") else "",
                "created": to_int(p.get("createdAt")),
                "likes": _count(p.get("likes")),
                "comments": _count(p.get("comments")),
                "comment_items": comment_items,
                "image_urls": list(dict.fromkeys(u for u in images if u))[:4],
            }
        )

    if keyword:
        posts = [p for p in posts if has(p["text"], keyword)]
    if author:
        posts = [p for p in posts if has(p["author"], author)]
    posts.sort(key=lambda p: p["created"], reverse=True)
    return posts[:n]
