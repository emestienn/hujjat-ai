"""Pydantic models used by the REST API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DocumentOut(BaseModel):
    id: str
    filename: str
    pages: int
    chunks: int
    size_bytes: int
    created_at: datetime


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    document_ids: list[str] | None = Field(
        default=None, description="Limit the search to these documents. Empty = all documents."
    )
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    conversation_id: str | None = Field(
        default=None, description="Existing conversation to append to. Omit to start a new one."
    )


class Source(BaseModel):
    index: int = Field(description="Citation number used in the answer, e.g. [1]")
    document_id: str
    filename: str
    page: int
    text: str
    score: float


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]
    provider: str
    conversation_id: str


class ConversationOut(BaseModel):
    id: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class MessageOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    sources: list[Source] = Field(default_factory=list)
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class EditRequest(BaseModel):
    document_id: str
    instruction: str = Field(min_length=1, max_length=2000)


class EditTarget(BaseModel):
    document_id: str
    filename: str
    page: int
    original_text: str


class EditApplyRequest(BaseModel):
    document_id: str
    page: int = Field(ge=1)
    text: str = Field(min_length=1)


class PageOut(BaseModel):
    page: int
    text: str


class HealthOut(BaseModel):
    status: str
    provider: str
    semantic_search: bool
    documents: int
