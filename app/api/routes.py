"""API routes for document ingestion and chat."""
import logging
import hashlib
from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status

from app.models.schemas import (
    IngestRequest,
    IngestResponse,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    ReadyResponse,
)
from app.core.config import settings
from app.core.security import verify_api_key
from app.db.sqlite import Database
from app.services.public_drive_downloader import PublicDriveDownloader, DriveDownloadError
from app.services.document_ai import DocumentAIOCR, normalize_text
from app.services.chunking import TextChunker
from app.services.embeddings import EmbeddingsService
from app.services.vector_store import VectorStore
from app.services.rag import RAGService

logger = logging.getLogger(__name__)

# Initialize router
router = APIRouter()

# Initialize services (will be set in main.py on startup)
db: Database = None
vector_store: VectorStore = None
drive_downloader: PublicDriveDownloader = None
document_ai: DocumentAIOCR = None
chunker: TextChunker = None
embeddings_service: EmbeddingsService = None
rag_service: RAGService = None


def init_services():
    """Initialize all services (called from main.py on startup)."""
    global db, vector_store, drive_downloader, document_ai, chunker, embeddings_service, rag_service

    # Initialize database
    db = Database(settings.APP_DB_PATH)

    # Initialize vector store
    vector_store = VectorStore(settings.APP_CHROMA_PATH)

    # Initialize drive downloader
    drive_downloader = PublicDriveDownloader(timeout=settings.DOWNLOAD_TIMEOUT)

    # Initialize Document AI
    document_ai = DocumentAIOCR(
        project_id=settings.GCP_PROJECT_ID,
        location=settings.DOCUMENT_AI_LOCATION,
        processor_id=settings.DOCUMENT_AI_PROCESSOR_ID,
    )

    # Initialize chunker
    chunker = TextChunker(
        min_chunk_size=settings.CHUNK_MIN_SIZE,
        max_chunk_size=settings.CHUNK_MAX_SIZE,
        overlap=settings.CHUNK_OVERLAP,
    )

    # Initialize embeddings service
    embeddings_service = EmbeddingsService(
        api_key=settings.OPENAI_API_KEY,
        model=settings.OPENAI_EMBED_MODEL,
        timeout=settings.OPENAI_TIMEOUT,
    )

    # Initialize RAG service
    rag_service = RAGService(
        api_key=settings.OPENAI_API_KEY,
        model=settings.OPENAI_MODEL,
        timeout=settings.OPENAI_TIMEOUT,
    )

    logger.info("All services initialized successfully")


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Basic health check endpoint."""
    return {"ok": True}


@router.get("/ready", response_model=ReadyResponse)
async def readiness_check():
    """Readiness check - verify database and vector store are accessible."""
    db_ok = db.check_health()
    vector_ok = vector_store.check_health()

    if db_ok and vector_ok:
        return {
            "ok": True,
            "database": "connected",
            "vector_store": "connected",
        }
    else:
        return {
            "ok": False,
            "database": "connected" if db_ok else "error",
            "vector_store": "connected" if vector_ok else "error",
            "message": "One or more services are unhealthy",
        }


@router.post("/v1/ingest", response_model=IngestResponse, dependencies=[Depends(verify_api_key)])
async def ingest_document(request: IngestRequest):
    """
    Ingest a document from Google Drive/Docs URL.

    Steps:
    1. Download file from public Drive/Docs URL
    2. Extract text (OCR if PDF/image, direct if text)
    3. Chunk text
    4. Generate embeddings
    5. Store in vector DB and SQLite
    """
    logger.info(f"Starting ingestion for kb_id={request.kb_id}, url={request.drive_url}")

    try:
        # Step 1: Download file
        try:
            content, mime_type, file_id, source_type = drive_downloader.download(request.drive_url)
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
        except DriveDownloadError as e:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))

        # Determine title
        title = request.title or f"Document {file_id}"

        # Create document record
        content_hash = hashlib.sha256(content).hexdigest()
        doc_id = db.insert_document(
            kb_id=request.kb_id,
            drive_url=request.drive_url,
            title=title,
            content_hash=content_hash,
            source_type=source_type,
            file_id=file_id,
            mime_type=mime_type,
            size_bytes=len(content),
        )

        logger.info(f"Created document record: doc_id={doc_id}")

        # Step 2: Extract text
        text = None
        page_mapping = None

        # If it's plain text, use directly
        if mime_type and "text/plain" in mime_type:
            text = content.decode("utf-8", errors="ignore")
            text = normalize_text(text)
            logger.info(f"Extracted text directly ({len(text)} chars)")

        # Otherwise, use Document AI OCR
        else:
            try:
                text, page_mapping = document_ai.process_document(content, mime_type or "application/pdf")
                text = normalize_text(text)
                logger.info(f"OCR extracted text ({len(text)} chars)")
            except Exception as e:
                db.update_document_status(doc_id, "FAILED")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"OCR processing failed: {str(e)}",
                )

        # Step 3: Chunk text
        chunks = chunker.chunk_text(text, page_mapping)

        if not chunks:
            db.update_document_status(doc_id, "FAILED")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No text content extracted from document",
            )

        logger.info(f"Created {len(chunks)} chunks")

        # Step 4: Generate embeddings
        try:
            chunk_texts = [chunk["text"] for chunk in chunks]
            embeddings = embeddings_service.embed_texts(chunk_texts)
        except Exception as e:
            db.update_document_status(doc_id, "FAILED")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Embedding generation failed: {str(e)}",
            )

        # Step 5: Store in vector DB
        try:
            metadata = {"title": title, "drive_url": request.drive_url}
            vector_store.add_chunks(request.kb_id, doc_id, chunks, embeddings, metadata)
        except Exception as e:
            db.update_document_status(doc_id, "FAILED")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Vector storage failed: {str(e)}",
            )

        # Store chunks in SQLite
        chunk_records = [
            {
                "doc_id": doc_id,
                "chunk_index": chunk["chunk_index"],
                "page": chunk.get("page"),
                "text": chunk["text"],
            }
            for chunk in chunks
        ]
        db.insert_chunks(chunk_records)

        # Update document status
        db.update_document_status(doc_id, "INDEXED")

        logger.info(f"Successfully ingested document: doc_id={doc_id}, chunks={len(chunks)}")

        return IngestResponse(
            kb_id=request.kb_id,
            doc_id=doc_id,
            title=title,
            status="INDEXED",
            chunks_indexed=len(chunks),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error during ingestion: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}",
        )


@router.post("/v1/chat", response_model=ChatResponse, dependencies=[Depends(verify_api_key)])
async def chat(request: ChatRequest):
    """
    Chat with RAG using knowledge base.

    Steps:
    1. Create or get session
    2. Store user message
    3. Generate query embedding
    4. Retrieve relevant chunks
    5. Generate answer with OpenAI
    6. Store assistant message
    7. Return response
    """
    logger.info(f"Chat request: kb_id={request.kb_id}, session_id={request.session_id}")

    try:
        # Step 1: Create or get session
        session_id = db.create_or_get_session(request.session_id, request.kb_id)

        # Step 2: Store user message
        db.insert_message(session_id, "user", request.message)

        # Step 3: Generate query embedding
        try:
            query_embedding = embeddings_service.embed_text(request.message)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Embedding generation failed: {str(e)}",
            )

        # Step 4: Retrieve relevant chunks
        try:
            retrieved_sources = vector_store.search(
                kb_id=request.kb_id,
                query_embedding=query_embedding,
                top_k=request.top_k,
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Vector search failed: {str(e)}",
            )

        if not retrieved_sources:
            # No sources found
            answer = "I don't have any relevant information in the knowledge base to answer this question."
            sources = []
        else:
            # Step 5: Get conversation history
            conversation_history = db.get_session_messages(session_id, limit=6)

            # Generate answer with RAG
            try:
                answer, sources = rag_service.process_chat(
                    query=request.message,
                    retrieved_sources=retrieved_sources,
                    conversation_history=conversation_history,
                )
            except Exception as e:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Answer generation failed: {str(e)}",
                )

        # Step 6: Store assistant message
        db.insert_message(session_id, "assistant", answer)

        logger.info(f"Chat response generated: session_id={session_id}, sources={len(sources)}")

        return ChatResponse(
            session_id=session_id,
            answer=answer,
            sources=sources,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error during chat: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}",
        )
