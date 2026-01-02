"""Pydantic models for API request/response validation."""
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field, HttpUrl


# Request/Response models for /v1/ingest
class IngestRequest(BaseModel):
    """Request model for document ingestion."""

    kb_id: str = Field(..., description="Knowledge base identifier")
    drive_url: str = Field(..., description="Public Google Drive/Docs URL")
    title: Optional[str] = Field(None, description="Optional document title")
    language: Optional[str] = Field(None, description="Document language (e.g., 'ar', 'en')")


class IngestResponse(BaseModel):
    """Response model for document ingestion."""

    kb_id: str
    doc_id: int
    title: str
    status: str
    chunks_indexed: int


# Request/Response models for /v1/chat
class ChatRequest(BaseModel):
    """Request model for chat interaction."""

    kb_id: str = Field(..., description="Knowledge base identifier")
    session_id: Optional[str] = Field(None, description="Chat session ID (auto-created if not provided)")
    message: str = Field(..., description="User message/question")
    top_k: int = Field(5, ge=1, le=20, description="Number of chunks to retrieve")


class ChatSource(BaseModel):
    """Source citation in chat response."""

    doc_id: int
    title: str
    page: Optional[int] = None
    chunk_index: int
    snippet: str
    drive_url: str


class ChatResponse(BaseModel):
    """Response model for chat interaction."""

    session_id: str
    answer: str
    sources: List[ChatSource]


# Health check responses
class HealthResponse(BaseModel):
    """Health check response."""

    ok: bool = True


class ReadyResponse(BaseModel):
    """Readiness check response."""

    ok: bool
    database: str
    vector_store: str
    message: Optional[str] = None
