"""RAG (Retrieval-Augmented Generation) service for chat."""
import logging
from typing import List, Dict, Any, Tuple
import openai
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class RAGService:
    """RAG service combining retrieval and generation."""

    SYSTEM_PROMPT = """You are a helpful AI assistant. Answer questions ONLY using the provided sources below.

Rules:
1. If the sources contain relevant information, provide a clear and accurate answer
2. If the sources do NOT contain enough information to answer the question, say "I don't have enough information in the provided sources to answer this question."
3. You can answer in Arabic if the user's question is in Arabic
4. Always base your answer on the sources provided
5. Be concise and helpful

Sources are numbered [1], [2], etc. You can reference them in your answer if helpful."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        timeout: int = 60,
        max_tokens: int = 1000,
    ):
        """
        Initialize RAG service.

        Args:
            api_key: OpenAI API key
            model: Chat model name
            timeout: Request timeout in seconds
            max_tokens: Maximum tokens in response
        """
        self.client = openai.OpenAI(api_key=api_key, timeout=timeout)
        self.model = model
        self.max_tokens = max_tokens
        logger.info(f"Initialized RAG service with model: {model}")

    def build_prompt_with_sources(
        self, query: str, sources: List[Dict[str, Any]]
    ) -> str:
        """
        Build prompt with numbered sources.

        Args:
            query: User query
            sources: List of retrieved source chunks

        Returns:
            Formatted prompt with sources
        """
        if not sources:
            return query

        # Build sources section
        sources_text = "Sources:\n\n"
        for i, source in enumerate(sources, start=1):
            title = source.get("title", "Unknown")
            page = source.get("page")
            text = source.get("text", "")

            page_info = f", Page {page}" if page else ""
            sources_text += f"[{i}] {title}{page_info}:\n{text}\n\n"

        # Combine sources with query
        prompt = f"{sources_text}---\n\nQuestion: {query}"
        return prompt

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def generate_answer(
        self, query: str, sources: List[Dict[str, Any]], conversation_history: List[Dict[str, str]] = None
    ) -> str:
        """
        Generate answer using OpenAI Chat Completions.

        Args:
            query: User query
            sources: Retrieved source chunks
            conversation_history: Optional conversation history (list of {role, content} dicts)

        Returns:
            Generated answer

        Raises:
            Exception: If generation fails
        """
        # Build messages
        messages = [{"role": "system", "content": self.SYSTEM_PROMPT}]

        # Add conversation history if provided (limit to recent messages)
        if conversation_history:
            # Take last 6 messages (3 exchanges) to keep context manageable
            recent_history = conversation_history[-6:]
            for msg in recent_history:
                messages.append({"role": msg["role"], "content": msg["content"]})

        # Add current query with sources
        prompt = self.build_prompt_with_sources(query, sources)
        messages.append({"role": "user", "content": prompt})

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=self.max_tokens,
                temperature=0.3,  # Lower temperature for more focused answers
            )

            answer = response.choices[0].message.content
            logger.info(f"Generated answer ({len(answer)} chars)")
            return answer

        except Exception as e:
            logger.error(f"Failed to generate answer: {e}")
            raise

    def process_chat(
        self,
        query: str,
        retrieved_sources: List[Dict[str, Any]],
        conversation_history: List[Dict[str, str]] = None,
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Process chat query with RAG.

        Args:
            query: User query
            retrieved_sources: Retrieved source chunks from vector store
            conversation_history: Optional conversation history

        Returns:
            Tuple of (answer, formatted_sources)
            - answer: Generated answer text
            - formatted_sources: List of source dicts for API response
        """
        # Generate answer
        answer = self.generate_answer(query, retrieved_sources, conversation_history)

        # Format sources for response
        formatted_sources = []
        for source in retrieved_sources:
            formatted_source = {
                "doc_id": source.get("doc_id"),
                "title": source.get("title", ""),
                "page": source.get("page"),
                "chunk_index": source.get("chunk_index"),
                "snippet": self._truncate_text(source.get("text", ""), max_length=200),
                "drive_url": source.get("drive_url", ""),
            }
            formatted_sources.append(formatted_source)

        return answer, formatted_sources

    def _truncate_text(self, text: str, max_length: int = 200) -> str:
        """
        Truncate text to max length with ellipsis.

        Args:
            text: Text to truncate
            max_length: Maximum length

        Returns:
            Truncated text
        """
        if len(text) <= max_length:
            return text

        return text[: max_length - 3] + "..."
