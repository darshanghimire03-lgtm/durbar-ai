import asyncio
import ipaddress
import json
import re
import socket
from dataclasses import dataclass, field
from html import unescape
from urllib.parse import quote, urljoin, urlparse, parse_qs

import httpx

from app.core.http import get_client

USER_AGENT = "Mozilla/5.0 (compatible; DurbarAI/2.0)"
WIKI_AGENT = "DurbarAI/2.0 (Durbar school study app; python-httpx)"
WIKI_HOSTS = ("wikipedia.org", "wikimedia.org", "wikidata.org")
MAX_BYTES = 1_500_000
MAX_TEXT = 6000
MAX_REDIRECTS = 4
BLOCKED_SUFFIXES = (".localhost", ".internal", ".local")
MAX_RAW = 6000
MAX_CANDIDATES = 24
MAX_IMAGES = 8
MAX_IMAGE_URL = 600
MIN_IMAGE_BYTES = 6000
MIN_THUMB_PX = 150
MAX_IMAGE_BYTES = 12_000_000
IMAGE_TIMEOUT = 8
IMAGE_BUDGET = 12.0
IMAGE_CONCURRENCY = 6
CURL_HEADERS = (
    "server",
    "content-type",
    "content-length",
    "content-language",
    "content-encoding",
    "last-modified",
    "cache-control",
    "etag",
    "date",
    "location",
    "x-powered-by",
)
OG_KEYS = ("og:image", "og:image:url", "og:image:secure_url", "twitter:image", "twitter:image:src")
LAZY_KEYS = ("data-src", "data-original", "data-lazy-src", "data-lazy", "data-url", "src")
SKIP_IMAGE = re.compile(
    r"(?:pixel|spacer|1x1|blank\.|tracking|beacon|sprite|favicon|emoji|spinner|loading\.|placeholder|/ads?/"
    r"|commons-logo|wikimedia-logo|wikidata|wiktionary|wikiquote|wikisource|wikibooks|wikiversity|wikinews"
    r"|ambox|padlock|question_book|edit-clear|increase2|decrease2|steady\.|symbol_|oojs|centralautologin"
    r"|/static/|wikimedia-button|poweredby|mediawiki|apple-touch)",
    re.I,
)
THUMB_PX = re.compile(r"/(\d+)px-[^/]+$")
IMAGE_TYPE = re.compile(r"^image/(?:jpe?g|png|webp|gif)\b")
BINARY_TYPE = re.compile(r"^(?:image|video|audio)/|pdf|zip|octet-stream|font")
ATTR_RE = re.compile(r"""([a-zA-Z_:][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""")
TAG_RE = re.compile(r"<(img|source|meta)\b[^>]*>", re.I | re.S)
BASE_RE = re.compile(r"<base\b[^>]*>", re.I | re.S)


class WebError(Exception):
    pass


@dataclass
class Fetched:
    ok: bool
    status: int
    content_type: str
    text: str
    url: str = ""
    size: int = 0
    headers: dict = field(default_factory=dict)
    redirects: list = field(default_factory=list)


def _agent(host: str | None) -> str:
    return WIKI_AGENT if (host or "").lower().endswith(WIKI_HOSTS) else USER_AGENT


def _is_private(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return (not ip.is_global) or ip.is_multicast


async def _assert_public(raw: str) -> httpx.URL:
    try:
        url = httpx.URL(raw)
    except Exception as exc:
        raise WebError("Invalid URL") from exc
    if url.scheme not in ("http", "https"):
        raise WebError("Only http and https links are allowed")

    host = (url.host or "").strip("[]").lower()
    if not host or host == "localhost" or host.endswith(BLOCKED_SUFFIXES):
        raise WebError("Blocked address")

    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        is_ip = False

    if is_ip:
        if _is_private(host):
            raise WebError("Blocked address")
        return url

    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise WebError("Could not resolve host") from exc
    if not infos or any(_is_private(i[4][0]) for i in infos):
        raise WebError("Blocked address")
    return url


async def _safe_fetch(raw: str, method: str = "GET") -> Fetched:
    target = raw
    client = get_client()
    redirects: list[str] = []
    for _ in range(MAX_REDIRECTS + 1):
        url = await _assert_public(target)
        headers = {
            "User-Agent": _agent(url.host),
            "Accept": "text/html,text/plain,application/json;q=0.8,*/*;q=0.5",
        }
        async with client.stream(method, url, headers=headers, timeout=12) as res:
            location = res.headers.get("location")
            if 300 <= res.status_code < 400 and location:
                target = str(url.join(location))
                redirects.append(target)
                continue
            content_type = res.headers.get("content-type", "").lower()
            declared = res.headers.get("content-length", "")
            shown = {k: res.headers[k][:200] for k in CURL_HEADERS if k in res.headers}
            chunks: list[bytes] = []
            size = 0
            if method != "HEAD" and not BINARY_TYPE.search(content_type):
                async for chunk in res.aiter_bytes():
                    size += len(chunk)
                    chunks.append(chunk)
                    if size > MAX_BYTES:
                        break
            elif declared.isdigit():
                size = int(declared)
            return Fetched(
                ok=res.is_success,
                status=res.status_code,
                content_type=content_type,
                text=b"".join(chunks).decode("utf-8", errors="replace"),
                url=str(url),
                size=size,
                headers=shown,
                redirects=redirects,
            )
    raise WebError("Too many redirects")


def _strip(fragment: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", str(fragment)))).strip()


def html_to_text(html: str) -> str:
    text = re.sub(
        r"<(script|style|noscript|svg|iframe|nav|footer|header|form)\b.*?</\1>", " ", html, flags=re.I | re.S
    )
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"</(p|div|li|h[1-6]|tr|section|article)>|<br\s*/?>", "\n", text, flags=re.I)
    text = unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


_DUCK_RE = re.compile(
    r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?'
    r'<a[^>]+class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>',
    re.S,
)


def parse_duck(html: str, limit: int) -> list[dict]:
    results: list[dict] = []
    for m in _DUCK_RE.finditer(html):
        if len(results) >= limit:
            break
        href = unescape(m.group(1))
        if href.startswith("//"):
            href = "https:" + href
        parsed = urlparse(urljoin("https://duckduckgo.com", href))
        real = parse_qs(parsed.query).get("uddg", [""])[0]
        if real:
            href = real
        elif (parsed.hostname or "").endswith("duckduckgo.com"):
            continue
        else:
            href = parsed.geturl()
        if not re.match(r"^https?://", href, re.I):
            continue
        results.append(
            {"title": _strip(m.group(2))[:160], "url": href, "snippet": _strip(m.group(3))[:400]}
        )
    return results


async def _duckduckgo(query: str, limit: int) -> list[dict]:
    res = await _safe_fetch(f"https://html.duckduckgo.com/html/?q={quote(query)}")
    if not res.ok:
        raise WebError(f"DuckDuckGo {res.status}")
    return parse_duck(res.text, limit)


async def _wikipedia(query: str, limit: int) -> list[dict]:
    url = (
        "https://en.wikipedia.org/w/api.php?action=query&list=search&format=json"
        f"&srlimit={limit}&srsearch={quote(query)}"
    )
    res = await _safe_fetch(url)
    if not res.ok:
        raise WebError(f"Wikipedia {res.status}")
    items = json.loads(res.text).get("query", {}).get("search", [])
    return [
        {
            "title": str(x.get("title") or ""),
            "url": "https://en.wikipedia.org/wiki/" + quote(str(x.get("title") or "").replace(" ", "_")),
            "snippet": _strip(x.get("snippet") or "")[:400],
        }
        for x in items
    ]


async def search_web(query: str, limit: object = None) -> dict:
    try:
        n = min(max(int(float(limit)), 1), 8)
    except (TypeError, ValueError):
        n = 5
    for source, engine in (("duckduckgo", _duckduckgo), ("wikipedia", _wikipedia)):
        try:
            results = await engine(query, n)
            if results:
                return {"source": source, "results": results}
        except Exception:
            continue
    return {"source": "none", "results": []}


def _attrs(tag: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in ATTR_RE.finditer(tag):
        value = m.group(2) if m.group(2) is not None else m.group(3) if m.group(3) is not None else m.group(4)
        out[m.group(1).lower()] = unescape(value or "")
    return out


def _pick_srcset(value: str) -> str:
    best, best_weight = "", -1.0
    for part in re.split(r",\s+", value.strip()):
        bits = part.strip().split()
        if not bits:
            continue
        weight = 0.0
        if len(bits) > 1:
            m = re.match(r"([\d.]+)[wx]$", bits[1])
            if m:
                try:
                    weight = float(m.group(1))
                except ValueError:
                    weight = 0.0
        if weight > best_weight:
            best, best_weight = bits[0], weight
    return best


def _tiny(attrs: dict[str, str]) -> bool:
    for key in ("width", "height"):
        value = attrs.get(key, "").strip()
        if value.isdigit() and int(value) <= 64:
            return True
    return False


def _clean_image_url(raw: str, base: str) -> str:
    raw = (raw or "").strip()
    if not raw or raw.lower().startswith(("data:", "blob:", "javascript:")):
        return ""
    try:
        full = urljoin(base, raw)
        parsed = urlparse(full)
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    full = full.split("#")[0]
    if len(full) > MAX_IMAGE_URL or parsed.path.lower().endswith((".svg", ".ico", ".cur")):
        return ""
    if SKIP_IMAGE.search(full):
        return ""
    thumb = THUMB_PX.search(parsed.path)
    if thumb and int(thumb.group(1)) < MIN_THUMB_PX:
        return ""
    return (
        full.replace(" ", "%20")
        .replace("(", "%28")
        .replace(")", "%29")
        .replace("<", "%3C")
        .replace(">", "%3E")
        .replace('"', "%22")
    )


def _alt_text(value: str) -> str:
    text = _strip(value).replace("[", "").replace("]", "")
    return text[:80] or "image"


def extract_images(html: str, base_url: str) -> list[dict]:
    cleaned = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.I | re.S)
    cleaned = re.sub(r"<!--.*?-->", " ", cleaned, flags=re.S)
    base = base_url
    base_tag = BASE_RE.search(cleaned)
    if base_tag:
        href = _attrs(base_tag.group(0)).get("href")
        if href:
            base = urljoin(base_url, href)

    lead: list[tuple[str, str]] = []
    body: list[tuple[str, str]] = []
    for m in TAG_RE.finditer(cleaned):
        name = m.group(1).lower()
        attrs = _attrs(m.group(0))
        if name == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            if key in OG_KEYS:
                lead.append((attrs.get("content", ""), ""))
            continue
        if name == "img" and _tiny(attrs):
            continue
        source = _pick_srcset(attrs.get("srcset") or attrs.get("data-srcset") or "")
        if not source and name == "img":
            for key in LAZY_KEYS:
                if attrs.get(key, "").strip():
                    source = attrs[key]
                    break
        if source:
            body.append((source, attrs.get("alt", "")))

    found: dict[str, dict] = {}
    for raw, alt in lead + body:
        url = _clean_image_url(raw, base)
        if not url:
            continue
        title = _alt_text(alt)
        if url in found:
            if found[url]["title"] == "image" and title != "image":
                found[url]["title"] = title
            continue
        if len(found) < MAX_CANDIDATES:
            found[url] = {"url": url, "title": title}
    return list(found.values())


async def _probe_image(raw: str) -> bool:
    client = get_client()
    target = raw
    for _ in range(MAX_REDIRECTS + 1):
        url = await _assert_public(target)
        headers = {"User-Agent": _agent(url.host), "Accept": "image/webp,image/png,image/jpeg,image/gif,*/*;q=0.5"}
        async with client.stream("GET", url, headers=headers, timeout=IMAGE_TIMEOUT) as res:
            location = res.headers.get("location")
            if 300 <= res.status_code < 400 and location:
                target = str(url.join(location))
                continue
            kind = res.headers.get("content-type", "").lower()
            if not res.is_success or not IMAGE_TYPE.match(kind):
                return False
            length = res.headers.get("content-length", "")
            if length.isdigit() and not (MIN_IMAGE_BYTES <= int(length) <= MAX_IMAGE_BYTES):
                return False
            return True
    return False


async def verify_images(items: list[dict], limit: int = MAX_IMAGES) -> list[dict]:
    if not items:
        return []
    gate = asyncio.Semaphore(IMAGE_CONCURRENCY)

    async def check(item: dict) -> bool:
        async with gate:
            try:
                return await _probe_image(item["url"])
            except Exception:
                return False

    tasks = [asyncio.create_task(check(i)) for i in items]
    done, pending = await asyncio.wait(tasks, timeout=IMAGE_BUDGET)
    for task in pending:
        task.cancel()
    good = [i for i, t in zip(items, tasks) if t in done and not t.cancelled() and t.result()]
    return good[:limit]


def _is_html(res: Fetched) -> bool:
    return "html" in res.content_type or "<html" in res.text[:500].lower()


def _page_title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    return _strip(m.group(1))[:160] if m else ""


async def _direct_image(raw: str) -> dict:
    url = _clean_image_url(raw, raw)
    good = await verify_images([{"url": url, "title": "image"}]) if url else []
    if not good:
        raise WebError("The image could not be loaded")
    return {"url": raw, "title": "Image", "text": "", "images": good, "note": "This link is a picture."}


async def read_page(raw: str, with_images: bool = True) -> dict:
    res = await _safe_fetch(raw)
    if not res.ok:
        raise WebError(f"Page returned {res.status}")
    if IMAGE_TYPE.match(res.content_type):
        return await _direct_image(raw)
    if res.content_type and not re.search(r"text/|json|xml", res.content_type):
        raise WebError("Not a readable text page")
    is_html = _is_html(res)
    title = _page_title(res.text) if is_html else ""
    text = html_to_text(res.text) if is_html else res.text.strip()
    page: dict = {"url": raw, "title": title, "text": text[:MAX_TEXT]}
    if is_html and with_images:
        page["images"] = await verify_images(extract_images(res.text, res.url or raw))
    return page


async def curl_page(raw: str, method: str = "GET", raw_body: bool = False, with_images: bool = True) -> dict:
    verb = "HEAD" if str(method or "").strip().upper() == "HEAD" else "GET"
    res = await _safe_fetch(raw, verb)
    out: dict = {
        "method": verb,
        "url": raw,
        "final_url": res.url,
        "status": res.status,
        "ok": res.ok,
        "content_type": res.content_type,
        "size_bytes": res.size,
        "redirects": res.redirects,
        "headers": res.headers,
    }
    if verb == "HEAD" or not res.ok:
        return out
    if IMAGE_TYPE.match(res.content_type):
        try:
            out["images"] = (await _direct_image(raw))["images"]
        except WebError:
            out["images"] = []
        return out
    if BINARY_TYPE.search(res.content_type):
        out["body"] = ""
        return out
    if raw_body:
        out["body"] = res.text[:MAX_RAW]
        out["truncated"] = len(res.text) > MAX_RAW
    elif _is_html(res):
        out["title"] = _page_title(res.text)
        out["text"] = html_to_text(res.text)[:MAX_TEXT]
    else:
        out["body"] = res.text.strip()[:MAX_TEXT]
    if with_images and _is_html(res):
        out["images"] = await verify_images(extract_images(res.text, res.url or raw))
    return out