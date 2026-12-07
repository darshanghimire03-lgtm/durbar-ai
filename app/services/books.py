"""Syllabus textbooks. One PDF link per subject comes from environment variables."""
import re
from urllib.parse import parse_qs, urlparse

from app.config import get_settings
from app.utils.text import clean_url, norm

# env var -> (subject key, label, words that mean this subject)
SUBJECTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "account": ("Account", ("account", "accounts", "accountancy", "accounting")),
    "computer": ("Computer Science", ("computer", "computers", "computing", "cs", "ict")),
    "economics": ("Economics", ("economic", "economics", "eco")),
    "social": ("Social", ("social", "socials", "social studies", "sociology")),
    "nepali": ("Nepali", ("nepali", "nepal bhasa", "नेपाली")),
    "english": ("English", ("english", "eng")),
}


def normalize_pdf_url(raw: str) -> str:
    """Turn common share links (Google Drive, Dropbox, GitHub) into direct download links."""
    url = clean_url(raw)
    if not url:
        return ""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host.endswith("drive.google.com"):
        match = re.search(r"/file/d/([\w-]+)", parsed.path) or re.search(r"[?&]id=([\w-]+)", url)
        if match:
            return f"https://drive.google.com/uc?export=download&id={match.group(1)}"
    if host.endswith("dropbox.com"):
        query = {k: v for k, v in parse_qs(parsed.query).items() if k != "dl"}
        base = f"https://{host}{parsed.path}"
        extra = "".join(f"&{k}={v[0]}" for k, v in query.items())
        return f"{base}?dl=1{extra}"
    if host == "github.com" and "/blob/" in parsed.path:
        return "https://raw.githubusercontent.com" + parsed.path.replace("/blob/", "/", 1)
    return url


def _env_value(key: str) -> str:
    return str(getattr(get_settings(), f"{key}_book_pdf", "") or "")


def book_urls(key: str) -> list[str]:
    """Links for one subject. Several links can be separated by commas, spaces or new lines."""
    parts = re.split(r"[,\s]+", _env_value(key).strip())
    return [u for u in (normalize_pdf_url(p) for p in parts) if u]


def configured_books() -> dict[str, list[str]]:
    return {key: urls for key in SUBJECTS if (urls := book_urls(key))}


def resolve_subject(text: object) -> str | None:
    """Map a subject name or a sentence to a book key such as 'economics'. None when unclear."""
    q = f" {norm(text)} "
    if not q.strip():
        return None
    best: tuple[int, str] | None = None
    for key, (_, words) in SUBJECTS.items():
        for w in words:
            if re.search(rf"(?<![a-z\u0900-\u097f]){re.escape(w)}(?![a-z\u0900-\u097f])", q):
                if best is None or len(w) > best[0]:
                    best = (len(w), key)
    return best[1] if best else None


def subject_label(key: str) -> str:
    return SUBJECTS[key][0]
