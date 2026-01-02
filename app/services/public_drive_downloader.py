"""Google Drive/Docs public URL parser and downloader."""
import re
import logging
from typing import Tuple, Optional
from urllib.parse import urlparse, parse_qs
import httpx

logger = logging.getLogger(__name__)


class DriveDownloadError(Exception):
    """Exception raised for Drive download errors."""

    pass


class PublicDriveDownloader:
    """Handle parsing and downloading from public Google Drive/Docs URLs."""

    # URL patterns
    DRIVE_FILE_PATTERN = r"drive\.google\.com/file/d/([a-zA-Z0-9_-]+)"
    DRIVE_OPEN_PATTERN = r"drive\.google\.com/open\?id=([a-zA-Z0-9_-]+)"
    DOCS_PATTERN = r"docs\.google\.com/document/d/([a-zA-Z0-9_-]+)"

    def __init__(self, timeout: int = 120):
        """
        Initialize downloader.

        Args:
            timeout: HTTP request timeout in seconds
        """
        self.timeout = timeout

    def parse_url(self, url: str) -> Tuple[str, str]:
        """
        Parse Google Drive/Docs URL to extract file ID and type.

        Args:
            url: Google Drive or Docs URL

        Returns:
            Tuple of (file_id, source_type) where source_type is 'drive' or 'docs'

        Raises:
            ValueError: If URL format is invalid
        """
        # Try Google Docs pattern
        match = re.search(self.DOCS_PATTERN, url)
        if match:
            return match.group(1), "docs"

        # Try Drive file pattern
        match = re.search(self.DRIVE_FILE_PATTERN, url)
        if match:
            return match.group(1), "drive"

        # Try Drive open pattern
        match = re.search(self.DRIVE_OPEN_PATTERN, url)
        if match:
            return match.group(1), "drive"

        # Try to extract from query parameters
        parsed = urlparse(url)
        if "drive.google.com" in parsed.netloc:
            query_params = parse_qs(parsed.query)
            if "id" in query_params:
                return query_params["id"][0], "drive"

        raise ValueError(
            f"Invalid Google Drive/Docs URL format. "
            f"Expected formats: "
            f"drive.google.com/file/d/FILE_ID, "
            f"drive.google.com/open?id=FILE_ID, or "
            f"docs.google.com/document/d/DOC_ID"
        )

    def download_google_doc(self, doc_id: str) -> Tuple[bytes, str]:
        """
        Download Google Doc as plain text.

        Args:
            doc_id: Google Docs document ID

        Returns:
            Tuple of (content_bytes, mime_type)

        Raises:
            DriveDownloadError: If download fails
        """
        # Try plain text export first
        export_url = f"https://docs.google.com/document/d/{doc_id}/export?format=txt"

        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                response = client.get(export_url)
                response.raise_for_status()

                content = response.content
                if content and len(content) > 0:
                    logger.info(f"Downloaded Google Doc {doc_id} as plain text ({len(content)} bytes)")
                    return content, "text/plain"

        except httpx.HTTPStatusError as e:
            logger.warning(f"Failed to download Google Doc as text: {e}")

        # Fallback to PDF export
        export_url = f"https://docs.google.com/document/d/{doc_id}/export?format=pdf"

        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                response = client.get(export_url)
                response.raise_for_status()

                content = response.content
                if content and len(content) > 0:
                    logger.info(f"Downloaded Google Doc {doc_id} as PDF ({len(content)} bytes)")
                    return content, "application/pdf"

        except Exception as e:
            raise DriveDownloadError(
                f"Failed to download Google Doc {doc_id}. "
                f"Ensure the document is publicly accessible. Error: {str(e)}"
            )

        raise DriveDownloadError(f"Google Doc {doc_id} download resulted in empty content")

    def download_drive_file(self, file_id: str) -> Tuple[bytes, Optional[str]]:
        """
        Download file from Google Drive using public download URL.

        Args:
            file_id: Google Drive file ID

        Returns:
            Tuple of (content_bytes, mime_type)

        Raises:
            DriveDownloadError: If download fails
        """
        download_url = f"https://drive.google.com/uc?export=download&id={file_id}"

        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                response = client.get(download_url)

                # Check if we hit the virus scan warning/confirm page
                if "download_warning" in response.text or "confirm=" in response.text:
                    # Try to extract confirm token
                    confirm_match = re.search(r'confirm=([^&"]+)', response.text)
                    if confirm_match:
                        confirm_token = confirm_match.group(1)
                        download_url = f"https://drive.google.com/uc?export=download&id={file_id}&confirm={confirm_token}"
                        logger.info(f"Retrying with confirm token for file {file_id}")
                        response = client.get(download_url)

                response.raise_for_status()

                content = response.content
                mime_type = response.headers.get("Content-Type")

                if not content or len(content) == 0:
                    raise DriveDownloadError(f"Drive file {file_id} download resulted in empty content")

                # Check if we got HTML instead of file (interstitial page)
                if mime_type and "text/html" in mime_type and len(content) < 100000:
                    if b"Google Drive" in content and b"download" in content.lower():
                        raise DriveDownloadError(
                            f"Drive file {file_id} requires manual download confirmation. "
                            f"The file may be too large or require additional permissions. "
                            f"Please ensure the file is publicly accessible or try a smaller file."
                        )

                logger.info(f"Downloaded Drive file {file_id} ({len(content)} bytes, {mime_type})")
                return content, mime_type

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise DriveDownloadError(
                    f"Drive file {file_id} not found. "
                    f"Ensure the file exists and is publicly accessible (Anyone with the link can view)."
                )
            elif e.response.status_code == 403:
                raise DriveDownloadError(
                    f"Drive file {file_id} access forbidden. "
                    f"Ensure the file sharing is set to 'Anyone with the link can view'."
                )
            else:
                raise DriveDownloadError(f"HTTP error downloading Drive file {file_id}: {e}")

        except httpx.TimeoutException:
            raise DriveDownloadError(
                f"Timeout downloading Drive file {file_id}. The file may be too large."
            )

        except Exception as e:
            raise DriveDownloadError(f"Failed to download Drive file {file_id}: {str(e)}")

    def download(self, url: str) -> Tuple[bytes, Optional[str], str, str]:
        """
        Download file from Google Drive/Docs public URL.

        Args:
            url: Google Drive or Docs URL

        Returns:
            Tuple of (content_bytes, mime_type, file_id, source_type)

        Raises:
            ValueError: If URL format is invalid
            DriveDownloadError: If download fails
        """
        file_id, source_type = self.parse_url(url)

        if source_type == "docs":
            content, mime_type = self.download_google_doc(file_id)
        else:
            content, mime_type = self.download_drive_file(file_id)

        return content, mime_type, file_id, source_type
