"""ChromaDB vector store service."""
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
import chromadb
from chromadb.config import Settings

logger = logging.getLogger(__name__)


class VectorStore:
    """ChromaDB-based vector store for document chunks."""

    def __init__(self, persist_directory: str):
        """
        Initialize ChromaDB client.

        Args:
            persist_directory: Directory for persistent storage
        """
        self.persist_directory = persist_directory

        # Ensure directory exists
        Path(persist_directory).mkdir(parents=True, exist_ok=True)

        # Initialize ChromaDB client with persistence
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True,
            ),
        )

        logger.info(f"Initialized ChromaDB at {persist_directory}")

    def get_or_create_collection(self, kb_id: str) -> chromadb.Collection:
        """
        Get or create a collection for a knowledge base.

        Args:
            kb_id: Knowledge base identifier

        Returns:
            ChromaDB collection
        """
        collection_name = f"kb_{kb_id}"

        try:
            collection = self.client.get_or_create_collection(
                name=collection_name,
                metadata={"kb_id": kb_id},
            )
            return collection

        except Exception as e:
            logger.error(f"Failed to get/create collection {collection_name}: {e}")
            raise

    def add_chunks(
        self,
        kb_id: str,
        doc_id: int,
        chunks: List[Dict[str, Any]],
        embeddings: List[List[float]],
        metadata: Dict[str, Any],
    ) -> int:
        """
        Add document chunks to vector store.

        Args:
            kb_id: Knowledge base identifier
            doc_id: Document ID
            chunks: List of chunk dictionaries (text, chunk_index, page)
            embeddings: List of embedding vectors
            metadata: Document metadata (title, drive_url, etc.)

        Returns:
            Number of chunks added
        """
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"Chunks count ({len(chunks)}) must match embeddings count ({len(embeddings)})"
            )

        collection = self.get_or_create_collection(kb_id)

        # Prepare data for ChromaDB
        ids = []
        documents = []
        metadatas = []
        embeddings_list = []

        for i, chunk in enumerate(chunks):
            chunk_id = f"doc_{doc_id}_chunk_{chunk['chunk_index']}"
            ids.append(chunk_id)
            documents.append(chunk["text"])

            # Merge document metadata with chunk metadata
            chunk_metadata = {
                "doc_id": doc_id,
                "chunk_index": chunk["chunk_index"],
                "title": metadata.get("title", ""),
                "drive_url": metadata.get("drive_url", ""),
            }

            # Add page if available
            if chunk.get("page") is not None:
                chunk_metadata["page"] = chunk["page"]

            metadatas.append(chunk_metadata)
            embeddings_list.append(embeddings[i])

        # Add to collection
        try:
            collection.add(
                ids=ids,
                embeddings=embeddings_list,
                documents=documents,
                metadatas=metadatas,
            )

            logger.info(
                f"Added {len(chunks)} chunks for doc_id={doc_id} to collection kb_{kb_id}"
            )
            return len(chunks)

        except Exception as e:
            logger.error(f"Failed to add chunks to vector store: {e}")
            raise

    def search(
        self,
        kb_id: str,
        query_embedding: List[float],
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Search for similar chunks using query embedding.

        Args:
            kb_id: Knowledge base identifier
            query_embedding: Query embedding vector
            top_k: Number of results to return

        Returns:
            List of result dictionaries with keys: doc_id, chunk_index, text, page, title, drive_url, distance
        """
        collection = self.get_or_create_collection(kb_id)

        try:
            results = collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
            )

            # Parse results
            search_results = []

            if results["ids"] and results["ids"][0]:
                for i in range(len(results["ids"][0])):
                    metadata = results["metadatas"][0][i]
                    document = results["documents"][0][i]
                    distance = results["distances"][0][i] if results.get("distances") else None

                    result = {
                        "doc_id": metadata.get("doc_id"),
                        "chunk_index": metadata.get("chunk_index"),
                        "text": document,
                        "page": metadata.get("page"),
                        "title": metadata.get("title", ""),
                        "drive_url": metadata.get("drive_url", ""),
                        "distance": distance,
                    }
                    search_results.append(result)

            logger.info(f"Search returned {len(search_results)} results from kb_{kb_id}")
            return search_results

        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            raise

    def delete_document(self, kb_id: str, doc_id: int) -> int:
        """
        Delete all chunks for a document.

        Args:
            kb_id: Knowledge base identifier
            doc_id: Document ID

        Returns:
            Number of chunks deleted
        """
        collection = self.get_or_create_collection(kb_id)

        try:
            # Get all chunks for this document
            results = collection.get(
                where={"doc_id": doc_id},
            )

            if results["ids"]:
                collection.delete(ids=results["ids"])
                logger.info(f"Deleted {len(results['ids'])} chunks for doc_id={doc_id}")
                return len(results["ids"])

            return 0

        except Exception as e:
            logger.error(f"Failed to delete document chunks: {e}")
            raise

    def check_health(self) -> bool:
        """
        Check vector store health.

        Returns:
            True if healthy, False otherwise
        """
        try:
            # Try to list collections
            self.client.list_collections()
            return True
        except Exception as e:
            logger.error(f"Vector store health check failed: {e}")
            return False
