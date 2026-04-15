from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str
    message: str


class SourceDoc(BaseModel):
    title: str
    snippet: str


class ChatResponse(BaseModel):
    response: str
    session_id: str
    message_id: str
    sources: list[SourceDoc] = []
    was_answered: bool


class FeedbackRequest(BaseModel):
    message_id: str
    feedback: Literal["positive", "negative"]
    notes: str | None = None


class GapRecord(BaseModel):
    id: str
    question: str
    timestamp: datetime
    was_answered: bool
    bot_response: str
    sources: list[str] = []
    user_feedback: Literal["positive", "negative"] | None = None
    flagged: bool = False
    volunteer_notes: str | None = None
    reviewed: bool = False
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None


class GapUpdateRequest(BaseModel):
    reviewed: bool | None = None
    reviewed_by: str | None = None
    volunteer_notes: str | None = None
