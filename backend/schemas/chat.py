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


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    created_at: datetime
    status: str


class ChatSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str | None
    created_at: datetime


class ChatDetail(ChatSummary):
    messages: list[MessageOut] = []
