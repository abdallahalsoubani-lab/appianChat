"""SQLite database initialization and management."""
import sqlite3
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class Database:
    """SQLite database manager."""

    def __init__(self, db_path: str):
        """
        Initialize database manager.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self._ensure_db_directory()
        self.init_schema()

    def _ensure_db_directory(self) -> None:
        """Ensure database directory exists."""
        db_dir = Path(self.db_path).parent
        db_dir.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def get_connection(self):
        """
        Get database connection context manager.

        Yields:
            sqlite3.Connection: Database connection
        """
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Initialize database schema with tables and indexes."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Create documents table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kb_id TEXT NOT NULL,
                    drive_url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    content_hash TEXT,
                    source_type TEXT,
                    file_id TEXT,
                    mime_type TEXT,
                    size_bytes INTEGER
                )
            """)

            # Create chunks table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    page INTEGER,
                    text TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE
                )
            """)

            # Create chat_sessions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id TEXT PRIMARY KEY,
                    kb_id TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Create chat_messages table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
                )
            """)

            # Create indexes
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_documents_kb_id ON documents(kb_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks(doc_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_sessions_kb_id ON chat_sessions(kb_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_messages_session_id ON chat_messages(session_id)")

            conn.commit()
            logger.info(f"Database schema initialized at {self.db_path}")

    def insert_document(
        self,
        kb_id: str,
        drive_url: str,
        title: str,
        content_hash: Optional[str] = None,
        source_type: Optional[str] = None,
        file_id: Optional[str] = None,
        mime_type: Optional[str] = None,
        size_bytes: Optional[int] = None,
    ) -> int:
        """
        Insert a new document record.

        Returns:
            Document ID
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO documents
                (kb_id, drive_url, title, content_hash, source_type, file_id, mime_type, size_bytes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (kb_id, drive_url, title, content_hash, source_type, file_id, mime_type, size_bytes),
            )
            return cursor.lastrowid

    def update_document_status(self, doc_id: int, status: str) -> None:
        """Update document status."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE documents SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (status, doc_id),
            )

    def insert_chunks(self, chunks: List[Dict[str, Any]]) -> None:
        """
        Insert multiple chunks.

        Args:
            chunks: List of chunk dictionaries with keys: doc_id, chunk_index, page, text
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(
                """
                INSERT INTO chunks (doc_id, chunk_index, page, text)
                VALUES (:doc_id, :chunk_index, :page, :text)
                """,
                chunks,
            )

    def get_document(self, doc_id: int) -> Optional[Dict[str, Any]]:
        """Get document by ID."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM documents WHERE id = ?", (doc_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_chunks_by_doc_id(self, doc_id: int) -> List[Dict[str, Any]]:
        """Get all chunks for a document."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM chunks WHERE doc_id = ? ORDER BY chunk_index",
                (doc_id,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def create_or_get_session(self, session_id: Optional[str], kb_id: str) -> str:
        """
        Create new session or get existing one.

        Args:
            session_id: Optional session ID. If None, generates new one.
            kb_id: Knowledge base ID

        Returns:
            Session ID
        """
        import uuid

        if session_id:
            # Check if exists
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM chat_sessions WHERE id = ?", (session_id,))
                if cursor.fetchone():
                    return session_id

        # Create new session
        new_session_id = session_id or str(uuid.uuid4())
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO chat_sessions (id, kb_id) VALUES (?, ?)",
                (new_session_id, kb_id),
            )
        return new_session_id

    def insert_message(self, session_id: str, role: str, content: str) -> int:
        """
        Insert chat message.

        Args:
            session_id: Session ID
            role: Message role ('user' or 'assistant')
            content: Message content

        Returns:
            Message ID
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO chat_messages (session_id, role, content) VALUES (?, ?, ?)",
                (session_id, role, content),
            )
            # Update session updated_at
            cursor.execute(
                "UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (session_id,),
            )
            return cursor.lastrowid

    def get_session_messages(self, session_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get recent messages for a session.

        Args:
            session_id: Session ID
            limit: Maximum number of messages to retrieve

        Returns:
            List of message dictionaries
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM chat_messages
                WHERE session_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (session_id, limit),
            )
            messages = [dict(row) for row in cursor.fetchall()]
            return list(reversed(messages))  # Return in chronological order

    def check_health(self) -> bool:
        """Check database connectivity."""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
                return True
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False
