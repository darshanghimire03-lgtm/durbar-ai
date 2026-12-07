from typing import Any

from pydantic import BaseModel, ConfigDict


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message: Any = ""
    model: Any = None
    history: Any = None
    user: Any = None
    id_token: Any = None
    today_bs: Any = None
    session_id: Any = None
    image: Any = None


class NoteSummaryRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    note_id: Any = None
    subject: Any = None
    unit_name: Any = None
    keyword: Any = None
    include_videos: Any = False
    language: Any = None


class VideoSummaryRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    url: Any = ""
    focus: Any = None
    language: Any = None
