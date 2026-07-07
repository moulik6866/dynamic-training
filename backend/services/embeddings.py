"""Embedding service — generates vector embeddings via Google Gemini REST API.

Uses gemini-embedding-001 by default (768 dimensions via outputDimensionality).
Calls the REST API directly via httpx — no SDK dependency.
Falls back gracefully if the API key is not configured.
"""

import logging
import os
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = os.getenv("GOOGLE_EMBEDDING_MODEL", "gemini-embedding-001")
EMBEDDING_DIMENSIONS = int(os.getenv("GOOGLE_EMBEDDING_DIMENSIONS", "768"))
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

# Default httpx client with a short timeout to avoid hanging on slow networks
_DEFAULT_HTTPX = httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0))


class EmbeddingService:
    """Generates vector embeddings using Google's Gemini REST API.

    Calls the REST API directly — bypasses the google-genai SDK which has
    import hangs on some Windows environments.

    Supports outputDimensionality to control vector size.
    Default model: gemini-embedding-001, default dims: 768.

    Usage:
        svc = EmbeddingService()
        vector = svc.embed("What is feature importance?")
        vectors = svc.embed_batch(["question1", "question2"])
    """

    def __init__(self):
        self._available = bool(GOOGLE_API_KEY)
        self.model = EMBEDDING_MODEL
        self.dimensions = EMBEDDING_DIMENSIONS

        if self._available:
            logger.info(
                "EmbeddingService initialized — model=%s dims=%d (Google Gemini)",
                self.model,
                self.dimensions,
            )
        else:
            logger.warning(
                "GOOGLE_API_KEY not set — embeddings will be disabled. "
                "RAG features will not work."
            )

    @property
    def available(self) -> bool:
        return self._available

    def _make_payload(self, text: str) -> dict:
        """Build the request payload with outputDimensionality."""
        payload: dict = {
            "model": f"models/{self.model}",
            "content": {"parts": [{"text": text}]},
        }
        # Request reduced dimensionality if the model supports it
        if self.dimensions:
            payload["outputDimensionality"] = self.dimensions
        return payload

    def embed(self, text: str) -> Optional[list[float]]:
        """Generate an embedding vector for a single text string.

        Returns None if the service is not configured or on error.
        """
        if not self._available:
            return None

        if not text or not text.strip():
            return None

        try:
            resp = _DEFAULT_HTTPX.post(
                f"{_BASE_URL}/models/{self.model}:embedContent",
                params={"key": GOOGLE_API_KEY},
                json=self._make_payload(text),
            )
            resp.raise_for_status()
            data = resp.json()
            return data["embedding"]["values"]
        except Exception as e:
            logger.exception("Embedding failed for text (len=%d): %s", len(text), e)
            return None

    def embed_batch(self, texts: list[str]) -> list[Optional[list[float]]]:
        """Generate embeddings for a batch of texts.

        Uses the batchEmbedContents endpoint for efficiency.
        Returns a list parallel to the input; failed items are None.
        """
        if not self._available:
            return [None] * len(texts)

        valid_texts = [t for t in texts if t and t.strip()]
        if not valid_texts:
            return [None] * len(texts)

        requests_payload = [self._make_payload(t) for t in valid_texts]

        try:
            resp = _DEFAULT_HTTPX.post(
                f"{_BASE_URL}/models/{self.model}:batchEmbedContents",
                params={"key": GOOGLE_API_KEY},
                json={"requests": requests_payload},
            )
            resp.raise_for_status()
            data = resp.json()
            embeddings_data = data.get("embeddings", [])

            # Map results back to the original order
            results: list[Optional[list[float]]] = []
            embed_idx = 0
            for t in texts:
                if t and t.strip():
                    if embed_idx < len(embeddings_data):
                        results.append(embeddings_data[embed_idx]["values"])
                    else:
                        results.append(None)
                    embed_idx += 1
                else:
                    results.append(None)
            return results
        except Exception as e:
            logger.exception(
                "Batch embedding failed for %d texts: %s", len(texts), e
            )
            return [None] * len(texts)


# ── Singleton ──────────────────────────────────────────────────────────────────

_instance: Optional[EmbeddingService] = None


def get_embedding_service() -> EmbeddingService:
    """Return a singleton EmbeddingService instance."""
    global _instance
    if _instance is None:
        _instance = EmbeddingService()
    return _instance
