import asyncio
import io
import logging
import math
import re
from collections import Counter
from typing import Any

from pypdf import PdfReader

from app.core.http import get_client

logger = logging.getLogger(__name__)

MAX_BYTES = 12 * 1024 * 1024
MAX_PAGES = 300
BOOK_MAX_BYTES = 40 * 1024 * 1024
BOOK_MAX_PAGES = 700
BOOK_PER_PDF_LIMIT = 12
CACHE_LIMIT = 80
CONCURRENCY = 5
CHUNK_CHARS = 900
CHUNK_STEP = 700
PER_PDF_LIMIT = 6
TIME_BUDGET = 38.0

_cache: dict[str, list[str]] = {}
_inflight: dict[str, "asyncio.Future[list[str]]"] = {}

STOP_WORDS = {
    "the", "and", "for", "with", "what", "which", "who", "how", "why", "when", "where",
    "from", "this", "that", "are", "was", "were", "does", "did", "can", "you", "tell",
    "about", "give", "explain", "please", "pdf", "note", "notes", "unit", "part",
}


async def _download(url: str, max_bytes: int = MAX_BYTES) -> bytes:
    chunks: list[bytes] = []
    size = 0
    async with get_client().stream("GET", url, timeout=20, follow_redirects=True) as res:
        if res.status_code != 200:
            raise RuntimeError(f"PDF {res.status_code}")
        if int(res.headers.get("content-length") or 0) > max_bytes:
            raise RuntimeError("PDF too large")
        async for chunk in res.aiter_bytes():
            size += len(chunk)
            if size > max_bytes:
                raise RuntimeError("PDF too large")
            chunks.append(chunk)
    return b"".join(chunks)


def _extract(data: bytes, max_pages: int = MAX_PAGES) -> list[str]:
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        reader.decrypt("")
    pages: list[str] = []
    for index, page in enumerate(reader.pages):
        if index >= max_pages:
            break
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n", text)
        pages.append(text.strip())
    return pages


async def _load_pages(url: str, big: bool) -> list[str]:
    data = await _download(url, BOOK_MAX_BYTES if big else MAX_BYTES)
    pages = await asyncio.to_thread(_extract, data, BOOK_MAX_PAGES if big else MAX_PAGES)
    _cache[url] = pages
    if len(_cache) > CACHE_LIMIT:
        _cache.pop(next(iter(_cache)))
    return pages


async def read_pdf_pages(url: str, big: bool = False) -> list[str]:
    hit = _cache.get(url)
    if hit is not None:
        return hit
    task = _inflight.get(url)
    if task is None or task.done():
        task = asyncio.ensure_future(_load_pages(url, big))
        _inflight[url] = task
        task.add_done_callback(lambda t, u=url: (_inflight.pop(u, None), t.exception() if not t.cancelled() else None))
    # shield: if the caller times out, the download keeps going and fills the cache for the next question
    return await asyncio.shield(task)


def sample_text(pages: list[str], budget: int) -> str:
    """Take text spread evenly over the whole document, so a summary covers the start, middle and end."""
    filled = [(i, t) for i, t in enumerate(pages, 1) if t]
    if not filled:
        return ""
    want = max(min(len(filled), budget // 700), 1)
    if want < len(filled):
        step = (len(filled) - 1) / max(want - 1, 1)
        filled = [filled[round(k * step)] for k in range(want)] if want > 1 else [filled[0]]
    per = max(budget // len(filled), 200)
    return "\n".join(f"(page {i}) {t[:per]}" for i, t in filled)[:budget]


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def tokens(text: Any) -> list[str]:
    parts = re.split(r"[^a-z0-9\u0900-\u097f]+", str(text or "").lower())
    return [_stem(w) for w in parts if (len(w) > 2 or w.isdigit()) and w not in STOP_WORDS]


def _chunk_pages(pages: list[str]) -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    for number, text in enumerate(pages, 1):
        if not text:
            continue
        start = 0
        while start < len(text):
            out.append((number, start, text[start : start + CHUNK_CHARS]))
            if start + CHUNK_CHARS >= len(text):
                break
            start += CHUNK_STEP
    return out


def _rank(
    docs: list[tuple[dict, list[str]]], query: str, budget: int, per_doc_limit: int = PER_PDF_LIMIT
) -> tuple[list[dict], bool, int]:
    words = set(tokens(query))
    rows: list[dict[str, Any]] = []
    for doc_index, (f, pages) in enumerate(docs):
        head = set(tokens(" ".join((f["name"], f["note"], f["unit"]))))
        for ordinal, (page, start, text) in enumerate(_chunk_pages(pages)):
            rows.append(
                {
                    "doc": doc_index,
                    "page": page,
                    "start": start,
                    "text": text,
                    "ordinal": ordinal,
                    "tf": Counter(tokens(text)),
                    "head": head,
                }
            )

    total = max(len(rows), 1)
    df = {w: sum(1 for r in rows if r["tf"][w]) for w in words}
    for r in rows:
        score = sum(
            (1 + math.log(r["tf"][w])) * math.log(1 + total / (1 + df[w])) for w in words if r["tf"][w]
        )
        r["score"] = score + 2.0 * len(words & r["head"])
        r["hits"] = sum(1 for w in words if r["tf"][w])

    matched = any(r["hits"] > 0 for r in rows)
    best_hits = max((r["hits"] for r in rows), default=0)
    if matched:
        ordered = sorted(rows, key=lambda r: (-r["score"], r["doc"], r["page"], r["start"]))
    else:
        ordered = sorted(rows, key=lambda r: (r["ordinal"], r["doc"]))

    picked: list[dict[str, Any]] = []
    per_doc: Counter = Counter()
    used = 0
    for r in ordered:
        if used >= budget:
            break
        if per_doc[r["doc"]] >= per_doc_limit:
            continue
        if any(
            p["doc"] == r["doc"] and p["page"] == r["page"] and abs(p["start"] - r["start"]) < CHUNK_STEP
            for p in picked
        ):
            continue
        text = r["text"][: budget - used]
        picked.append({**r, "text": text})
        per_doc[r["doc"]] += 1
        used += len(text)

    picked.sort(key=lambda r: (r["doc"], r["page"], r["start"]))
    passages = [
        {
            "subject": docs[r["doc"]][0]["subject"],
            "unit": docs[r["doc"]][0]["unit"],
            "note": docs[r["doc"]][0]["note"],
            "pdf": docs[r["doc"]][0]["name"],
            "page": r["page"],
            "text": r["text"],
        }
        for r in picked
    ]
    return passages, matched, best_hits


async def crawl_pdfs(
    files: list[dict], query: str, budget: int, time_budget: float = TIME_BUDGET
) -> dict[str, Any]:
    """Read the PDFs and return the best passages. A file dict with "big": True is a textbook (larger limits)."""
    gate = asyncio.Semaphore(CONCURRENCY)

    async def load(f: dict) -> list[str] | None:
        async with gate:
            try:
                return await read_pdf_pages(f["url"], bool(f.get("big")))
            except Exception as exc:
                logger.warning("PDF read failed: %s (%s)", f["name"], type(exc).__name__)
                return None

    tasks = [asyncio.create_task(load(f)) for f in files]
    done, pending = await asyncio.wait(tasks, timeout=time_budget)
    for task in pending:
        task.cancel()

    stats = {
        "pdfs_found": len(files),
        "pdfs_read": 0,
        "pdfs_without_text": 0,
        "pdfs_failed": 0,
        "pdfs_skipped_for_time": len(pending),
    }
    docs: list[tuple[dict, list[str]]] = []
    for f, task in zip(files, tasks):
        if task not in done:
            continue
        pages = task.result()
        if pages is None:
            stats["pdfs_failed"] += 1
        elif not any(pages):
            stats["pdfs_without_text"] += 1
        else:
            stats["pdfs_read"] += 1
            docs.append((f, pages))

    limit = BOOK_PER_PDF_LIMIT if any(f.get("big") for f, _ in docs) else PER_PDF_LIMIT
    passages, matched, best_hits = await asyncio.to_thread(_rank, docs, query, budget, limit)
    return {**stats, "matched": matched, "best_hits": best_hits, "passages": passages}
