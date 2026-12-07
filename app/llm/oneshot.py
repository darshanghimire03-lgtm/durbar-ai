"""Plain (non-streaming, tool-free) model calls used for summaries."""
import logging
from typing import Any

import httpx

from app.config import get_settings
from app.core.http import get_client
from app.llm.base import LLMError
from app.llm.registry import ModelEntry, available_models, default_model

logger = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _gemini_text(data: dict) -> str:
    candidates = data.get("candidates") or [{}]
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought")).strip()


async def gemini_generate(
    model: str,
    parts: list[dict[str, Any]],
    system: str = "",
    max_tokens: int = 2000,
    temperature: float = 0.2,
    timeout: float = 60.0,
) -> str:
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    try:
        res = await get_client().post(
            f"{GEMINI_URL}/{model}:generateContent",
            headers={"x-goog-api-key": get_settings().gemini_api_key},
            json=payload,
            timeout=timeout,
        )
    except httpx.TimeoutException as exc:
        raise LLMError(504, "Gemini request timed out") from exc
    except httpx.TransportError as exc:
        raise LLMError(502, f"Gemini connection failed: {type(exc).__name__}") from exc
    if res.status_code != 200:
        raise LLMError(res.status_code, f"Gemini {res.status_code}: {res.text[:300]}")
    return _gemini_text(res.json())


async def _groq_generate(model: str, prompt: str, system: str, max_tokens: int) -> str:
    body: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.2,
    }
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    try:
        res = await get_client().post(
            GROQ_URL, headers={"Authorization": f"Bearer {get_settings().groq_api_key}"}, json=body, timeout=60
        )
    except httpx.TimeoutException as exc:
        raise LLMError(504, "Groq request timed out") from exc
    except httpx.TransportError as exc:
        raise LLMError(502, f"Groq connection failed: {type(exc).__name__}") from exc
    if res.status_code != 200:
        raise LLMError(res.status_code, f"Groq {res.status_code}: {res.text[:300]}")
    choices = res.json().get("choices") or [{}]
    return str((choices[0].get("message") or {}).get("content") or "").strip()


async def _one(entry: ModelEntry, prompt: str, system: str, max_tokens: int) -> str:
    if entry.provider == "gemini":
        return await gemini_generate(entry.model, [{"text": prompt}], system, max_tokens)
    return await _groq_generate(entry.model, prompt, system, max_tokens)


async def complete(prompt: str, system: str = "", max_tokens: int = 1500) -> str:
    """Ask the default model (then the others) for one plain answer."""
    first = default_model()
    if not first:
        raise LLMError(503, "No AI model is configured on the server.")
    order = [first, *[m for m in available_models() if m.id != first.id]]
    last: LLMError | None = None
    for entry in order[:3]:
        try:
            text = await _one(entry, prompt, system, max_tokens)
        except LLMError as exc:
            logger.warning("Summary model %s failed: %s", entry.id, exc)
            last = exc
            continue
        if text:
            return text
    raise last or LLMError(502, "The model returned an empty answer")
