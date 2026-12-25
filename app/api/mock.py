import json
import logging
from typing import Any, AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.core.errors import AppError
from app.core.rate_limit import rate_limit
from app.services.firebase import list_keys
from app.services.mock import generate_mock
from app.services.rephrase import rephrase_questions
from app.utils.text import to_int

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mock")


class MockRequest(BaseModel):
    subject: str = ""
    unit_id: str = ""
    unit_name: str = ""
    count: Any = 10
    exclude: list[Any] = []
    start: Any = 0
    empty: Any = 0


class RephraseRequest(BaseModel):
    questions: list[Any] = []


def _known(items: list[Any]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for item in items[-500:]:
        if isinstance(item, dict):
            question, answer = str(item.get("question") or ""), str(item.get("answer") or "")
        else:
            question, answer = str(item), ""
        if question.strip():
            out.append((question.strip()[:500], answer.strip()[:200]))
    return out


def _question(item: Any) -> dict:
    try:
        question = str(item["question"])[:2000]
        options = [str(o)[:500] for o in item["options"]]
        answer = int(item["answer"])
    except (KeyError, TypeError, ValueError):
        raise AppError(400, "Invalid question")
    if len(options) != 4 or not 0 <= answer < 4:
        raise AppError(400, "Invalid question")
    return {"question": question, "options": options, "answer": answer}


async def _events(*args: Any) -> AsyncIterator[str]:
    try:
        async for event in generate_mock(*args):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
    except Exception:
        logger.exception("Mock generation failed")
        yield 'data: {"type": "error", "error": "Something went wrong. Please try again."}\n\n'


@router.get("/subjects", dependencies=[Depends(rate_limit)])
async def subjects() -> dict:
    return {"subjects": await list_keys("units")}


@router.post("/stream", dependencies=[Depends(rate_limit)])
async def stream(body: MockRequest) -> StreamingResponse:
    subject = body.subject.strip()[:100]
    unit_id = body.unit_id.strip()[:128]
    unit_name = body.unit_name.strip()[:100]
    if not subject or not (unit_id or unit_name):
        raise AppError(400, "subject and unit are required")
    events = _events(
        subject,
        unit_id,
        unit_name,
        max(1, min(to_int(body.count, 10), 20)),
        _known(body.exclude),
        max(0, to_int(body.start, 0)),
        max(0, to_int(body.empty, 0)),
    )
    return StreamingResponse(
        events,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/rephrase", dependencies=[Depends(rate_limit)])
async def rephrase(body: RephraseRequest) -> dict:
    items = [_question(q) for q in body.questions[:100]]
    return {"questions": await rephrase_questions(items)}