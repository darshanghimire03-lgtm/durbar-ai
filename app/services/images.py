import json
import re
from urllib.parse import quote

from app.services.web import MAX_IMAGES, WebError, _clean_image_url, _safe_fetch, verify_images

WIKI_API = "https://en.wikipedia.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
GOOD_MIME = {"image/jpeg", "image/png", "image/webp"}
MIN_WIDTH = 300
THUMB_WIDTH = 800
DEFAULT_LIMIT = 4
MAX_LIMIT = 6
SKIP_NAME = re.compile(r"(?:logo|icon|signature|symbol|pictogram)", re.I)
FILE_EXT = re.compile(r"\.(?:jpe?g|png|webp|gif|tiff?)$", re.I)
THUMB_PREFIX = re.compile(r"^\d+px-", re.I)


async def _api(base: str, params: dict) -> dict:
    query = "&".join(f"{k}={quote(str(v), safe='|:')}" for k, v in params.items())
    res = await _safe_fetch(f"{base}?{query}")
    if not res.ok:
        raise WebError(f"API {res.status}")
    return json.loads(res.text)


def _pages(data: dict) -> list[dict]:
    pages = (data.get("query") or {}).get("pages") or []
    return sorted(pages, key=lambda p: p.get("index", 999))


def _key(url: str) -> str:
    return THUMB_PREFIX.sub("", url.rsplit("/", 1)[-1]).lower()


def _file_title(title: str) -> str:
    name = FILE_EXT.sub("", title.split(":", 1)[-1]).replace("_", " ").strip()
    return name[:80] or "photo"


async def _wiki_lead(query: str) -> list[dict]:
    data = await _api(
        WIKI_API,
        {
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": 0,
            "gsrlimit": 2,
            "prop": "pageimages",
            "piprop": "thumbnail",
            "pithumbsize": THUMB_WIDTH,
            "pilimit": 2,
        },
    )
    for page in _pages(data):
        thumb = page.get("thumbnail") or {}
        if thumb.get("source") and int(thumb.get("width") or 0) >= MIN_WIDTH:
            return [{"url": thumb["source"], "title": str(page.get("title") or "photo")[:80]}]
    return []


async def _commons(query: str, limit: int) -> list[dict]:
    data = await _api(
        COMMONS_API,
        {
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "generator": "search",
            "gsrsearch": f"{query} filetype:bitmap",
            "gsrnamespace": 6,
            "gsrlimit": limit * 3,
            "prop": "imageinfo",
            "iiprop": "url|mime|size",
            "iiurlwidth": THUMB_WIDTH,
        },
    )
    out: list[dict] = []
    for page in _pages(data):
        info = (page.get("imageinfo") or [{}])[0]
        title = str(page.get("title") or "")
        if info.get("mime") not in GOOD_MIME or int(info.get("width") or 0) < MIN_WIDTH:
            continue
        if SKIP_NAME.search(title):
            continue
        url = info.get("thumburl") or info.get("url")
        if url:
            out.append({"url": url, "title": _file_title(title)})
    return out


async def search_photos(query: str, limit: object = None) -> dict:
    try:
        n = min(max(int(float(limit)), 1), MAX_LIMIT)
    except (TypeError, ValueError):
        n = DEFAULT_LIMIT

    raw: list[dict] = []
    for fetch in (lambda: _wiki_lead(query), lambda: _commons(query, n)):
        try:
            raw += await fetch()
        except Exception:
            continue

    seen: set[str] = set()
    items: list[dict] = []
    for item in raw:
        url = _clean_image_url(item["url"], item["url"])
        key = _key(url) if url else ""
        if not url or key in seen:
            continue
        seen.add(key)
        items.append({"url": url, "title": item["title"].replace("[", "").replace("]", "")})

    images = await verify_images(items, min(n, MAX_IMAGES))
    return {"query": query, "count": len(images), "images": images, "credit": "Wikipedia and Wikimedia Commons"}