from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    chat_id: str
    message: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    model: Literal["qwen", "gemini"] = "qwen"
    reasoning_mode: Literal["concise", "detailed"] = "concise"


class RegenerateRequest(BaseModel):
    top_k: int = Field(default=5, ge=1, le=20)
    model: Literal["qwen", "gemini"] = "qwen"
    reasoning_mode: Literal["concise", "detailed"] = "concise"


class EditMessageRequest(BaseModel):
    content: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    model: Literal["qwen", "gemini"] = "qwen"
    reasoning_mode: Literal["concise", "detailed"] = "concise"


class ChatCreate(BaseModel):
    title: str | None = None


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_id: int
    section: str
    page: int | None
    block_type: str
    snippet: str


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    content: str
    status: str
    sources: list[SourceOut] | None = None
    created_at: datetime


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    # Required for "down" (enforced in the route, not here -- Pydantic has no clean
    # conditional-required-based-on-sibling-field without a custom validator, and the route
    # already has the clearest place to say exactly why), always optional for "up".
    reason: str | None = None
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    message_id: str
    rating: Literal["up", "down"]
    reason: str | None
    comment: str | None
    created_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    created_at: datetime
    status: str
    sources: list[SourceOut] | None = None
    feedback: FeedbackOut | None = None
    # Superseded versions only, oldest first -- NOT including this message's own current
    # content/sources/status above. Total version count for display is len(versions or []) + 1.
    versions: list[VersionOut] | None = None


class ChatSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str | None = None
    title: str | None
    created_at: datetime


class ChatDetail(ChatSummary):
    messages: list[MessageOut] = []
