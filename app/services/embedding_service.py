"""Local Sentence Transformers embedding-generation service.

Uses `sentence-transformers/all-MiniLM-L6-v2` by default to produce 384-dimensional
vectors compatible with PostgreSQL pgvector `VECTOR(384)` columns.

Normalization policy:
    L2 normalization is **enabled by default** (`settings.EMBEDDING_NORMALIZE=True`),
    so every generated embedding has unit Euclidean norm (||v||_2 == 1.0). This keeps
    stored vector magnitudes consistent and makes cosine similarity and inner product
    equivalent in downstream phases.

Device policy:
    Defaults to CPU (`settings.EMBEDDING_DEVICE="cpu"`). When `"auto"`, `"cuda"`, or
    `"mps"` is configured, the service checks runtime availability safely and falls
    back to CPU when GPU acceleration is unavailable.

Model caching:
    The pretrained model is loaded lazily and reused as a thread-safe singleton within
    the running process so repeated API requests never reload weights from disk.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Sequence
from typing import Any, Optional

from app.config import settings

logger = logging.getLogger(__name__)

_MODEL_LOCK = threading.Lock()
_model_instance: Any = None
_loaded_model_name: Optional[str] = None
_loaded_device: Optional[str] = None
_model_load_time_seconds: Optional[float] = None


class EmbeddingServiceError(Exception):
    """Base error for embedding-generation failures."""


class EmbeddingModelLoadError(EmbeddingServiceError):
    """Raised when the Sentence Transformers model cannot be loaded."""


class EmbeddingInputError(EmbeddingServiceError):
    """Raised when input text or batch input is invalid or empty."""


class EmbeddingDimensionError(EmbeddingServiceError):
    """Raised when an embedding does not match the expected 384 dimensions or has non-finite values."""


def resolve_device(requested_device: Optional[str] = None) -> str:
    """Resolve the inference device safely, falling back to CPU when unavailable."""
    choice = (requested_device or settings.EMBEDDING_DEVICE or "cpu").strip().lower()
    if choice == "cpu":
        return "cpu"

    try:
        import torch

        cuda_available = bool(torch.cuda.is_available())
        mps_backend = getattr(getattr(torch, "backends", None), "mps", None)
        mps_available = bool(mps_backend is not None and mps_backend.is_available())
    except Exception:
        logger.warning("PyTorch device probe failed; defaulting to CPU.")
        return "cpu"

    if choice == "auto":
        if cuda_available:
            return "cuda"
        if mps_available:
            return "mps"
        return "cpu"

    if choice == "cuda":
        if cuda_available:
            return "cuda"
        logger.warning("CUDA requested but unavailable; falling back to CPU.")
        return "cpu"

    if choice == "mps":
        if mps_available:
            return "mps"
        logger.warning("MPS requested but unavailable; falling back to CPU.")
        return "cpu"

    logger.warning("Unknown EMBEDDING_DEVICE '%s'; falling back to CPU.", choice)
    return "cpu"


def get_embedding_model() -> Any:
    """Return the lazily loaded singleton SentenceTransformer model instance."""
    global _model_instance, _loaded_model_name, _loaded_device, _model_load_time_seconds

    target_model = settings.EMBEDDING_MODEL_NAME
    target_device = resolve_device(settings.EMBEDDING_DEVICE)

    if (
        _model_instance is not None
        and _loaded_model_name == target_model
        and _loaded_device == target_device
    ):
        return _model_instance

    with _MODEL_LOCK:
        # Double-checked locking avoids duplicate loads across concurrent requests.
        if (
            _model_instance is not None
            and _loaded_model_name == target_model
            and _loaded_device == target_device
        ):
            return _model_instance

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingModelLoadError(
                "sentence-transformers is not installed in this environment."
            ) from exc

        logger.info(
            "Loading embedding model (model=%s, device=%s)...",
            target_model,
            target_device,
        )
        t0 = time.perf_counter()
        try:
            model = SentenceTransformer(target_model, device=target_device)
        except Exception as exc:
            logger.error(
                "Failed to load embedding model (%s).",
                type(exc).__name__,
            )
            raise EmbeddingModelLoadError(
                f"Failed to load embedding model '{target_model}' ({type(exc).__name__})."
            ) from exc

        elapsed = time.perf_counter() - t0
        _model_instance = model
        _loaded_model_name = target_model
        _loaded_device = target_device
        _model_load_time_seconds = elapsed

        logger.info(
            "Loaded embedding model (model=%s, device=%s, load_time=%.3fs).",
            target_model,
            target_device,
            elapsed,
        )
        return _model_instance


def is_model_loaded() -> bool:
    """Return True if the embedding model singleton is currently initialized."""
    return _model_instance is not None


def get_model_metadata() -> dict[str, Any]:
    """Return safe runtime metadata about the embedding service configuration."""
    return {
        "model_name": settings.EMBEDDING_MODEL_NAME,
        "embedding_dimension": settings.EMBEDDING_DIMENSION,
        "configured_device": settings.EMBEDDING_DEVICE,
        "active_device": _loaded_device or resolve_device(settings.EMBEDDING_DEVICE),
        "normalized": settings.EMBEDDING_NORMALIZE,
        "model_loaded": _model_instance is not None,
        "model_load_time_seconds": (
            round(_model_load_time_seconds, 4)
            if _model_load_time_seconds is not None
            else None
        ),
    }


def reset_model_cache() -> None:
    """Clear the cached model singleton (primarily for isolated tests)."""
    global _model_instance, _loaded_model_name, _loaded_device, _model_load_time_seconds
    with _MODEL_LOCK:
        _model_instance = None
        _loaded_model_name = None
        _loaded_device = None
        _model_load_time_seconds = None


def _validate_text(text: Any) -> str:
    """Ensure a single input text is a non-empty string."""
    if not isinstance(text, str):
        raise EmbeddingInputError("Embedding input must be a string.")
    cleaned = text.strip()
    if not cleaned:
        raise EmbeddingInputError("Embedding input text cannot be empty or whitespace-only.")
    return cleaned


def _to_pgvector_list(vector: Any, expected_dim: Optional[int] = None) -> list[float]:
    """Convert a model output vector into a validated finite Python list[float]."""
    dim = settings.EMBEDDING_DIMENSION if expected_dim is None else expected_dim

    if hasattr(vector, "tolist"):
        raw = vector.tolist()
    elif isinstance(vector, Sequence) and not isinstance(vector, (str, bytes)):
        raw = list(vector)
    else:
        raise EmbeddingDimensionError("Model output could not be converted to a vector list.")

    if len(raw) != dim:
        raise EmbeddingDimensionError(
            f"Expected {dim}-dimensional embedding, received {len(raw)} dimensions."
        )

    floats: list[float] = []
    for value in raw:
        fval = float(value)
        if not math.isfinite(fval):
            raise EmbeddingDimensionError("Embedding contains non-finite values (NaN or Inf).")
        floats.append(fval)
    return floats


def generate_embedding_with_metrics(
    text: str,
    *,
    normalize: Optional[bool] = None,
) -> tuple[list[float], dict[str, Any]]:
    """Generate a single 384-dimensional embedding along with real latency metrics."""
    cleaned = _validate_text(text)
    use_normalize = settings.EMBEDDING_NORMALIZE if normalize is None else normalize

    model = get_embedding_model()
    t0 = time.perf_counter()
    try:
        raw_output = model.encode(
            cleaned,
            normalize_embeddings=use_normalize,
            show_progress_bar=False,
        )
    except Exception as exc:
        logger.error("Single-text embedding inference failed (%s).", type(exc).__name__)
        raise EmbeddingServiceError(
            f"Embedding inference failed ({type(exc).__name__})."
        ) from exc

    latency_ms = (time.perf_counter() - t0) * 1000.0
    vector = _to_pgvector_list(raw_output, settings.EMBEDDING_DIMENSION)

    metrics: dict[str, Any] = {
        "latency_ms": round(latency_ms, 4),
        "model_load_time_seconds": (
            round(_model_load_time_seconds, 4)
            if _model_load_time_seconds is not None
            else None
        ),
        "dimension": len(vector),
        "device": _loaded_device or resolve_device(settings.EMBEDDING_DEVICE),
        "normalized": use_normalize,
    }
    return vector, metrics


def generate_embedding(
    text: str,
    *,
    normalize: Optional[bool] = None,
) -> list[float]:
    """Generate a single validated 384-dimensional embedding for pgvector storage."""
    vector, _ = generate_embedding_with_metrics(text, normalize=normalize)
    return vector


def generate_embeddings_batch_with_metrics(
    texts: Sequence[str],
    *,
    batch_size: Optional[int] = None,
    normalize: Optional[bool] = None,
) -> tuple[list[list[float]], dict[str, Any]]:
    """Generate validated 384-dimensional embeddings for a batch of texts with metrics."""
    if not isinstance(texts, Sequence) or isinstance(texts, (str, bytes)):
        raise EmbeddingInputError("Batch input must be a sequence of strings.")
    if len(texts) == 0:
        raise EmbeddingInputError("Batch input cannot be empty.")

    cleaned_texts = [_validate_text(item) for item in texts]
    effective_batch_size = settings.EMBEDDING_BATCH_SIZE if batch_size is None else batch_size
    if effective_batch_size < 1:
        raise EmbeddingInputError("batch_size must be at least 1.")

    use_normalize = settings.EMBEDDING_NORMALIZE if normalize is None else normalize
    model = get_embedding_model()

    t0 = time.perf_counter()
    try:
        raw_outputs = model.encode(
            cleaned_texts,
            batch_size=effective_batch_size,
            normalize_embeddings=use_normalize,
            show_progress_bar=False,
        )
    except Exception as exc:
        logger.error("Batch embedding inference failed (%s).", type(exc).__name__)
        raise EmbeddingServiceError(
            f"Batch embedding inference failed ({type(exc).__name__})."
        ) from exc

    elapsed_seconds = time.perf_counter() - t0
    if len(raw_outputs) != len(cleaned_texts):
        raise EmbeddingDimensionError(
            f"Expected {len(cleaned_texts)} embeddings, received {len(raw_outputs)}."
        )

    vectors = [
        _to_pgvector_list(vec, settings.EMBEDDING_DIMENSION) for vec in raw_outputs
    ]
    count = len(vectors)
    total_ms = elapsed_seconds * 1000.0
    avg_ms = total_ms / count if count > 0 else 0.0
    throughput = count / elapsed_seconds if elapsed_seconds > 0 else 0.0

    metrics: dict[str, Any] = {
        "count": count,
        "batch_size": effective_batch_size,
        "total_latency_ms": round(total_ms, 4),
        "avg_latency_ms": round(avg_ms, 4),
        "records_per_second": round(throughput, 2),
        "model_load_time_seconds": (
            round(_model_load_time_seconds, 4)
            if _model_load_time_seconds is not None
            else None
        ),
        "dimension": settings.EMBEDDING_DIMENSION,
        "device": _loaded_device or resolve_device(settings.EMBEDDING_DEVICE),
        "normalized": use_normalize,
    }
    return vectors, metrics


def generate_embeddings_batch(
    texts: Sequence[str],
    *,
    batch_size: Optional[int] = None,
    normalize: Optional[bool] = None,
) -> list[list[float]]:
    """Generate a list of validated 384-dimensional embeddings for pgvector storage."""
    vectors, _ = generate_embeddings_batch_with_metrics(
        texts,
        batch_size=batch_size,
        normalize=normalize,
    )
    return vectors
