import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from app.services.firebase import arr
from app.services.firestore import fs_delete_doc, fs_get, fs_update
from app.services.pdf import read_pdf_pages, tokens
from app.utils.text import clean_url, has

logger = logging.getLogger(__name__)

MAX_PDFS_READ = 3
PDF_TOTAL_CHARS = 6000
HEAD_CHARS = 2200
MIDDLE_CHARS = 700
PDF_TIMEOUT = 25.0


@dataclass(frozen=True)
class NoteRef:
    subject_key: str
    unit_key: str
    unit_name: str
    note_key: str
    note: dict[str, Any]
    embedded: bool

    @property
    def id(self) -> str:
        return str(self.note.get("id") or self.note_key)

    @property
    def title(self) -> str:
        return str(self.note.get("title") or "")

    @property
    def description(self) -> str:
        return str(self.note.get("description") or "")

    @property
    def pdfs(self) -> list[dict[str, str]]:
        return [
            {"name": str(p.get("name") or "document"), "url": clean_url(p.get("url"))}
            for p in arr(self.note.get("pdfs"))
            if isinstance(p, dict) and clean_url(p.get("url"))
        ]

    @property
    def photo_count(self) -> int:
        return len(arr(self.note.get("photos")))

    @property
    def unit_path(self) -> str:
        return f"units/{self.subject_key}/unitItems/{self.unit_key}"


async def load_note_refs(subject_key: str) -> list[NoteRef]:
    units = await fs_get(f"units/{subject_key}/unitItems", use_cache=False)
    if not isinstance(units, dict):
        return []

    refs: list[NoteRef] = []
    pending: list[tuple[str, str]] = []
    for unit_key, unit in units.items():
        if not isinstance(unit, dict):
            continue
        unit_name = str(unit.get("name") or "")
        embedded = unit.get("notes")
        if isinstance(embedded, dict) and embedded:
            refs.extend(
                NoteRef(subject_key, unit_key, unit_name, note_key, note, True)
                for note_key, note in embedded.items()
                if isinstance(note, dict)
            )
        else:
            pending.append((unit_key, unit_name))

    loaded = await asyncio.gather(
        *(fs_get(f"units/{subject_key}/unitItems/{uk}/notes", use_cache=False) for uk, _ in pending),
        return_exceptions=True,
    )
    for (unit_key, unit_name), node in zip(pending, loaded):
        if isinstance(node, dict):
            refs.extend(
                NoteRef(subject_key, unit_key, unit_name, note_key, note, False)
                for note_key, note in node.items()
                if isinstance(note, dict)
            )
    return refs


def _by_keyword(refs: list[NoteRef], keyword: str) -> list[NoteRef]:
    direct = [
        r
        for r in refs
        if has(r.title, keyword) or has(r.description, keyword) or any(has(p["name"], keyword) for p in r.pdfs)
    ]
    if direct:
        return direct
    words = set(tokens(keyword))
    if not words:
        return []
    scored = [
        (len(words & set(tokens(" ".join([r.title, r.description, r.unit_name, *(p["name"] for p in r.pdfs)])))), r)
        for r in refs
    ]
    best = max((s for s, _ in scored), default=0)
    return [r for s, r in scored if best and s == best]


def select_notes(refs: list[NoteRef], note_id: Any, unit_name: Any, keyword: Any) -> list[NoteRef]:
    chosen = refs
    if note_id:
        wanted = str(note_id).strip()
        exact = [r for r in chosen if r.id == wanted or r.note_key == wanted]
        if exact:
            return exact[:1]
        keyword = keyword or wanted
    if unit_name:
        chosen = [r for r in chosen if has(r.unit_name, unit_name)]
    if keyword:
        chosen = _by_keyword(chosen, str(keyword))
    return chosen


def describe(ref: NoteRef) -> dict[str, Any]:
    return {
        "note_id": ref.id,
        "unit": ref.unit_name,
        "title": ref.title,
        "pdf_count": len(ref.pdfs),
    }


async def _excerpt(file: dict[str, str], budget: int) -> dict[str, Any]:
    try:
        pages = await asyncio.wait_for(read_pdf_pages(file["url"]), PDF_TIMEOUT)
    except Exception:
        logger.warning("PDF excerpt failed: %s", file["name"])
        return {"pdf": file["name"], "error": "This PDF could not be read."}

    filled = [(i, t) for i, t in enumerate(pages, 1) if t]
    if not filled:
        return {"pdf": file["name"], "pages": len(pages), "error": "This PDF has no readable text, it may be scanned."}

    head_budget = min(HEAD_CHARS, budget)
    head_parts: list[str] = []
    used = 0
    for number, text in filled:
        if used >= head_budget:
            break
        part = text[: head_budget - used]
        head_parts.append(f"[page {number}] {part}")
        used += len(part)

    out: dict[str, Any] = {"pdf": file["name"], "pages": len(pages), "text": "\n".join(head_parts)}
    if len(filled) > 4 and budget - used > 200:
        number, text = filled[len(filled) // 2]
        out["middle_sample"] = f"[page {number}] {text[: min(MIDDLE_CHARS, budget - used)]}"
    return out


async def read_note_pdfs(ref: NoteRef) -> list[dict[str, Any]]:
    files = ref.pdfs[:MAX_PDFS_READ]
    if not files:
        return []
    budget = PDF_TOTAL_CHARS // len(files)
    return list(await asyncio.gather(*(_excerpt(f, budget) for f in files)))


async def save_note_text(ref: NoteRef, title: str | None, description: str | None) -> None:
    prefix: tuple[str, ...] = ("notes", ref.note_key) if ref.embedded else ()
    path = ref.unit_path if ref.embedded else f"{ref.unit_path}/notes/{ref.note_key}"
    values: dict[tuple[str, ...], Any] = {}
    if title is not None:
        values[(*prefix, "title")] = title
    if description is not None:
        values[(*prefix, "description")] = description
    await fs_update(path, values)


async def remove_note(ref: NoteRef) -> None:
    if ref.embedded:
        await fs_update(ref.unit_path, delete=[("notes", ref.note_key)])
    else:
        await fs_delete_doc(f"{ref.unit_path}/notes/{ref.note_key}")
