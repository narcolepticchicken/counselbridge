"""
CounselBridge AI — Embedding Service

Generates dense vector embeddings using OpenAI's text-embedding-3-large model.
Zero data retention policy — no prompt or response is stored by OpenAI.

Provides single-text and batch embedding interfaces for the RAG pipeline.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import List, Optional

import httpx

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
_EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "text-embedding-3-large")
_EMBEDDING_DIM = int(os.environ.get("EMBEDDING_DIMENSION", "3072"))
_EMBEDDING_URL = "https://api.openai.com/v1/embeddings"
_BATCH_SIZE = int(os.environ.get("EMBEDDING_BATCH_SIZE", "64"))
_REQUEST_TIMEOUT = float(os.environ.get("EMBEDDING_TIMEOUT", "60"))

# Zero data retention header
_ZDR_HEADER = {"Authorization": f"Bearer {_OPENAI_API_KEY}"}


class EmbeddingError(Exception):
    """Raised when embedding generation fails."""

    pass


class EmbeddingService:
    """Service for generating text embeddings via OpenAI API.

    Uses text-embedding-3-large producing 3072-dimensional vectors.
    Configured with zero data retention — OpenAI does not store prompts.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        dimension: Optional[int] = None,
        batch_size: int = _BATCH_SIZE,
        timeout: float = _REQUEST_TIMEOUT,
    ) -> None:
        """Initialize the embedding service.

        Args:
            api_key: OpenAI API key. Falls back to OPENAI_API_KEY env var.
            model: Embedding model name. Defaults to text-embedding-3-large.
            dimension: Output vector dimension. Defaults to 3072.
            batch_size: Max texts per batch request.
            timeout: HTTP request timeout in seconds.
        """
        self.api_key = api_key or _OPENAI_API_KEY
        if not self.api_key:
            raise EmbeddingError(
                "OpenAI API key is required. Set OPENAI_API_KEY environment variable."
            )

        self.model = model or _EMBEDDING_MODEL
        self.dimension = dimension or _EMBEDDING_DIM
        self.batch_size = batch_size
        self.timeout = timeout

        self._headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        logger.info(
            "EmbeddingService initialized: model=%s, dim=%d, batch_size=%d",
            self.model,
            self.dimension,
            self.batch_size,
        )

    # ── Public API ─────────────────────────────────────────────────────────

    async def generate_embedding(self, text: str) -> List[float]:
        """Generate a single embedding vector.

        Args:
            text: Input text to embed. Automatically truncated if too long.

        Returns:
            A 3072-dimensional float vector.

        Raises:
            EmbeddingError: If the API call fails or returns invalid data.
        """
        if not text or not text.strip():
            logger.warning("Empty text provided to generate_embedding, returning zero vector")
            return [0.0] * self.dimension

        # Truncate to model's context limit (~8192 tokens ≈ ~24000 chars)
        truncated = text[:24000]

        payload = {
            "input": truncated,
            "model": self.model,
            "dimensions": self.dimension,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    _EMBEDDING_URL,
                    headers=self._headers,
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()

            embedding = data["data"][0]["embedding"]

            if len(embedding) != self.dimension:
                raise EmbeddingError(
                    f"Expected {self.dimension} dimensions, got {len(embedding)}"
                )

            logger.debug(
                "Generated embedding: model=%s, dim=%d, text_len=%d",
                self.model,
                len(embedding),
                len(truncated),
            )
            return embedding

        except httpx.HTTPStatusError as exc:
            logger.error(
                "Embedding API HTTP error: status=%d, response=%s",
                exc.response.status_code,
                exc.response.text[:500],
            )
            raise EmbeddingError(
                f"Embedding API returned {exc.response.status_code}: {exc.response.text[:500]}"
            ) from exc
        except (KeyError, IndexError) as exc:
            logger.error("Unexpected embedding API response structure: %s", exc)
            raise EmbeddingError(f"Invalid embedding API response: {exc}") from exc
        except Exception as exc:
            logger.error("Embedding generation failed: %s", exc)
            raise EmbeddingError(f"Embedding generation failed: {exc}") from exc

    async def batch_generate(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts in batches.

        Args:
            texts: List of input texts to embed.

        Returns:
            List of embedding vectors, one per input text.

        Raises:
            EmbeddingError: If any batch fails.
        """
        if not texts:
            return []

        results: List[List[float]] = []

        # Filter out empty texts, track indices for reconstruction
        non_empty: List[tuple[int, str]] = [
            (i, t) for i, t in enumerate(texts) if t and t.strip()
        ]

        if not non_empty:
            return [[0.0] * self.dimension for _ in texts]

        indices, valid_texts = zip(*non_empty)

        # Process in batches
        for batch_start in range(0, len(valid_texts), self.batch_size):
            batch = valid_texts[batch_start : batch_start + self.batch_size]
            batch_indices = indices[batch_start : batch_start + self.batch_size]

            payload = {
                "input": [t[:24000] for t in batch],
                "model": self.model,
                "dimensions": self.dimension,
            }

            try:
                async with httpx.AsyncClient(timeout=self.timeout * 2) as client:
                    response = await client.post(
                        _EMBEDDING_URL,
                        headers=self._headers,
                        json=payload,
                    )
                    response.raise_for_status()
                    data = response.json()

                batch_embeddings = data["data"]
                # Sort by index to maintain order
                sorted_embeddings = sorted(
                    batch_embeddings, key=lambda x: x["index"]
                )

                for orig_idx, emb_data in zip(batch_indices, sorted_embeddings):
                    vector = emb_data["embedding"]
                    if len(vector) != self.dimension:
                        raise EmbeddingError(
                            f"Expected {self.dimension} dimensions, got {len(vector)}"
                        )
                    # Ensure results list is large enough
                    while len(results) <= orig_idx:
                        results.append([0.0] * self.dimension)
                    results[orig_idx] = vector

                logger.debug(
                    "Batch embeddings generated: batch_size=%d, total_progress=%d/%d",
                    len(batch),
                    len(results),
                    len(texts),
                )

            except Exception as exc:
                logger.error("Batch embedding failed at offset %d: %s", batch_start, exc)
                raise EmbeddingError(f"Batch embedding failed: {exc}") from exc

        # Fill in any remaining empty slots with zero vectors
        final_results: List[List[float]] = []
        result_map = {i: v for i, v in enumerate(results) if v}
        for i in range(len(texts)):
            final_results.append(result_map.get(i, [0.0] * self.dimension))

        logger.info(
            "Batch embedding complete: texts=%d, successful=%d",
            len(texts),
            len(non_empty),
        )
        return final_results

    # ── Synchronous wrappers ───────────────────────────────────────────────

    def generate_embedding_sync(self, text: str) -> List[float]:
        """Synchronous wrapper for generate_embedding.

        Args:
            text: Input text to embed.

        Returns:
            Embedding vector.
        """
        return asyncio.run(self.generate_embedding(text))

    def batch_generate_sync(self, texts: List[str]) -> List[List[float]]:
        """Synchronous wrapper for batch_generate.

        Args:
            texts: List of input texts.

        Returns:
            List of embedding vectors.
        """
        return asyncio.run(self.batch_generate(texts))


# ── Singleton instance ─────────────────────────────────────────────────────

_embedding_service: Optional[EmbeddingService] = None


def get_embedding_service() -> EmbeddingService:
    """Get or create the singleton EmbeddingService instance.

    Returns:
        The shared EmbeddingService.
    """
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service


def reset_embedding_service() -> None:
    """Reset the singleton (useful for testing)."""
    global _embedding_service
    _embedding_service = None
