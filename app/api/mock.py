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
from app.utils.text import to_int

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mock")


class MockRequest(BaseModel):
    subject: str = ""
    unit_name: str = ""
    count: Any = 10
    exclude: list[str] = []


async def _events(subject: str, unit: str, count: int, exclude: list[str]) -> AsyncIterator[str]:
    try:
        async for event in generate_mock(subject, unit, count, exclude):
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
    if not subject:
        raise AppError(400, "subject is required")
    count = max(1, min(to_int(body.count, 10), 20))
    exclude = [q.strip()[:500] for q in body.exclude[-500:] if q.strip()]
    return StreamingResponse(
        _events(subject, body.unit_name.strip()[:100], count, exclude),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )