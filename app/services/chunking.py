"""Text chunking service for document processing."""
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)


class TextChunker:
    """Chunk text into overlapping segments for embedding."""

    def __init__(
        self,
        min_chunk_size: int = 800,
        max_chunk_size: int = 1200,
        overlap: int = 150,
    ):
        """
        Initialize text chunker.

        Args:
            min_chunk_size: Minimum characters per chunk
            max_chunk_size: Maximum characters per chunk
            overlap: Number of overlapping characters between chunks
        """
        self.min_chunk_size = min_chunk_size
        self.max_chunk_size = max_chunk_size
        self.overlap = overlap

    def chunk_text(
        self,
        text: str,
        page_mapping: Optional[Dict[int, str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Chunk text into overlapping segments.

        Args:
            text: Full text to chunk
            page_mapping: Optional mapping of page numbers to text content

        Returns:
            List of chunk dictionaries with keys: text, chunk_index, page
        """
        if page_mapping:
            # Chunk by pages if page mapping available
            return self._chunk_with_pages(page_mapping)
        else:
            # Chunk full text
            return self._chunk_full_text(text)

    def _chunk_full_text(self, text: str) -> List[Dict[str, Any]]:
        """
        Chunk text without page information.

        Args:
            text: Text to chunk

        Returns:
            List of chunk dictionaries
        """
        chunks = []
        chunk_index = 0
        start = 0
        text_length = len(text)

        while start < text_length:
            # Determine chunk end
            end = start + self.max_chunk_size

            # If this is not the last chunk, try to break at sentence/paragraph boundary
            if end < text_length:
                # Look for paragraph break first
                paragraph_break = text.rfind("\n\n", start + self.min_chunk_size, end)
                if paragraph_break != -1:
                    end = paragraph_break + 2  # Include the line breaks

                # Look for sentence break
                else:
                    # Try to find sentence ending punctuation
                    for punct in [".", "!", "?", "؟", "."]:  # Include Arabic question mark
                        sentence_break = text.rfind(punct, start + self.min_chunk_size, end)
                        if sentence_break != -1:
                            end = sentence_break + 1
                            break

            # Extract chunk
            chunk_text = text[start:end].strip()

            if chunk_text:
                chunks.append({
                    "text": chunk_text,
                    "chunk_index": chunk_index,
                    "page": None,
                })
                chunk_index += 1

            # Move start position with overlap
            start = end - self.overlap if end < text_length else end

            # Prevent infinite loop
            if start <= chunks[-1]["text"][:self.overlap].__len__() if chunks else 0:
                start = end

        logger.info(f"Created {len(chunks)} chunks from text ({len(text)} characters)")
        return chunks

    def _chunk_with_pages(self, page_mapping: Dict[int, str]) -> List[Dict[str, Any]]:
        """
        Chunk text with page information.

        Args:
            page_mapping: Dictionary mapping page numbers to text content

        Returns:
            List of chunk dictionaries
        """
        chunks = []
        chunk_index = 0

        for page_num in sorted(page_mapping.keys()):
            page_text = page_mapping[page_num].strip()

            if not page_text:
                continue

            # If page is smaller than max chunk size, keep as single chunk
            if len(page_text) <= self.max_chunk_size:
                chunks.append({
                    "text": page_text,
                    "chunk_index": chunk_index,
                    "page": page_num,
                })
                chunk_index += 1

            # Otherwise, chunk the page
            else:
                page_chunks = self._chunk_page_text(page_text, page_num, chunk_index)
                chunks.extend(page_chunks)
                chunk_index += len(page_chunks)

        logger.info(
            f"Created {len(chunks)} chunks from {len(page_mapping)} pages"
        )
        return chunks

    def _chunk_page_text(
        self, text: str, page_num: int, start_index: int
    ) -> List[Dict[str, Any]]:
        """
        Chunk text from a single page.

        Args:
            text: Page text
            page_num: Page number
            start_index: Starting chunk index

        Returns:
            List of chunk dictionaries for this page
        """
        chunks = []
        chunk_index = start_index
        start = 0
        text_length = len(text)

        while start < text_length:
            end = start + self.max_chunk_size

            if end < text_length:
                # Look for sentence break
                paragraph_break = text.rfind("\n\n", start + self.min_chunk_size, end)
                if paragraph_break != -1:
                    end = paragraph_break + 2

                else:
                    for punct in [".", "!", "?", "؟", "."]:
                        sentence_break = text.rfind(punct, start + self.min_chunk_size, end)
                        if sentence_break != -1:
                            end = sentence_break + 1
                            break

            chunk_text = text[start:end].strip()

            if chunk_text:
                chunks.append({
                    "text": chunk_text,
                    "chunk_index": chunk_index,
                    "page": page_num,
                })
                chunk_index += 1

            start = end - self.overlap if end < text_length else end

        return chunks
