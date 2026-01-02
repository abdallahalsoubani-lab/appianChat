"""Google Cloud Document AI OCR service."""
import logging
from typing import Tuple, Optional, Dict, List
from google.cloud import documentai_v1 as documentai
from google.api_core.client_options import ClientOptions

logger = logging.getLogger(__name__)


class DocumentAIOCR:
    """Google Cloud Document AI OCR processor."""

    def __init__(
        self,
        project_id: str,
        location: str,
        processor_id: str,
    ):
        """
        Initialize Document AI client.

        Args:
            project_id: GCP project ID
            location: Processor location (e.g., 'us', 'eu')
            processor_id: Document AI processor ID
        """
        self.project_id = project_id
        self.location = location
        self.processor_id = processor_id

        # Initialize client
        opts = ClientOptions(api_endpoint=f"{location}-documentai.googleapis.com")
        self.client = documentai.DocumentProcessorServiceClient(client_options=opts)

        # Build processor name
        self.processor_name = self.client.processor_path(
            project_id, location, processor_id
        )

        logger.info(f"Initialized Document AI OCR with processor: {self.processor_name}")

    def process_document(
        self, content: bytes, mime_type: str
    ) -> Tuple[str, Optional[Dict[int, str]]]:
        """
        Process document with Document AI OCR.

        Args:
            content: Document bytes
            mime_type: MIME type of document (e.g., 'application/pdf', 'image/png')

        Returns:
            Tuple of (extracted_text, page_mapping)
            - extracted_text: Full text extracted from document
            - page_mapping: Optional dict mapping page numbers to text content

        Raises:
            Exception: If OCR processing fails
        """
        try:
            # Create raw document
            raw_document = documentai.RawDocument(content=content, mime_type=mime_type)

            # Create request
            request = documentai.ProcessRequest(
                name=self.processor_name, raw_document=raw_document
            )

            # Process document
            logger.info(f"Processing document with Document AI ({len(content)} bytes, {mime_type})")
            result = self.client.process_document(request=request)

            document = result.document

            # Extract full text
            full_text = document.text

            # Extract page-level text if available
            page_mapping = {}
            if document.pages:
                for page_num, page in enumerate(document.pages, start=1):
                    # Get text segments for this page
                    page_text = self._extract_page_text(document.text, page)
                    page_mapping[page_num] = page_text

                logger.info(
                    f"Document AI processed {len(document.pages)} pages, "
                    f"extracted {len(full_text)} characters"
                )
            else:
                logger.info(f"Document AI extracted {len(full_text)} characters")

            return full_text, page_mapping if page_mapping else None

        except Exception as e:
            logger.error(f"Document AI processing failed: {e}")
            raise Exception(f"OCR processing failed: {str(e)}")

    def _extract_page_text(self, full_text: str, page: documentai.Document.Page) -> str:
        """
        Extract text for a specific page using text anchors.

        Args:
            full_text: Full document text
            page: Page object from Document AI

        Returns:
            Text content for the page
        """
        page_text_parts = []

        # Try to get text from layout blocks/paragraphs
        if hasattr(page, 'paragraphs') and page.paragraphs:
            for paragraph in page.paragraphs:
                if paragraph.layout and paragraph.layout.text_anchor:
                    text_segment = self._get_text_from_anchor(
                        full_text, paragraph.layout.text_anchor
                    )
                    if text_segment:
                        page_text_parts.append(text_segment)

        # Fallback to lines
        elif hasattr(page, 'lines') and page.lines:
            for line in page.lines:
                if line.layout and line.layout.text_anchor:
                    text_segment = self._get_text_from_anchor(
                        full_text, line.layout.text_anchor
                    )
                    if text_segment:
                        page_text_parts.append(text_segment)

        # Fallback to tokens
        elif hasattr(page, 'tokens') and page.tokens:
            for token in page.tokens:
                if token.layout and token.layout.text_anchor:
                    text_segment = self._get_text_from_anchor(
                        full_text, token.layout.text_anchor
                    )
                    if text_segment:
                        page_text_parts.append(text_segment)

        return "\n".join(page_text_parts) if page_text_parts else ""

    def _get_text_from_anchor(
        self, full_text: str, text_anchor: documentai.Document.TextAnchor
    ) -> str:
        """
        Extract text using text anchor indices.

        Args:
            full_text: Full document text
            text_anchor: TextAnchor with text segments

        Returns:
            Extracted text segment
        """
        if not text_anchor.text_segments:
            return ""

        text_parts = []
        for segment in text_anchor.text_segments:
            start_index = int(segment.start_index) if segment.start_index else 0
            end_index = int(segment.end_index) if segment.end_index else len(full_text)
            text_parts.append(full_text[start_index:end_index])

        return "".join(text_parts)


def normalize_text(text: str) -> str:
    """
    Normalize extracted text.

    Args:
        text: Raw extracted text

    Returns:
        Normalized text
    """
    # Remove null bytes
    text = text.replace("\x00", "")

    # Normalize line breaks
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # Remove excessive whitespace while preserving structure
    lines = text.split("\n")
    normalized_lines = []

    for line in lines:
        # Normalize spaces within line (but keep Arabic text intact)
        line = " ".join(line.split())
        normalized_lines.append(line)

    # Remove excessive blank lines (max 2 consecutive)
    result_lines = []
    blank_count = 0

    for line in normalized_lines:
        if line.strip():
            result_lines.append(line)
            blank_count = 0
        else:
            blank_count += 1
            if blank_count <= 2:
                result_lines.append(line)

    return "\n".join(result_lines).strip()
