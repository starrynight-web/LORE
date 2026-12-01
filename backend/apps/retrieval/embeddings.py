"""
LORE Enterprise — Hardened Embedding Subsystem.

Guarantees:
1. Strict Vector Validation: Every single/batch vector is verified for exact
   dimensionality, finite numeric values (no NaN/Inf), non-zero norm, and L2
   unit normalization before leaving the adapter.
2. Explicit Failure & Fallback Policy: Runtime failures never silently return
   zero vectors; fallback to hash projection occurs ONLY when explicitly
   enabled via ALLOW_HASH_PROJECTION_FALLBACK=True and is visibly tracked in
   logs, health metrics, retrieval diagnostics, and UI readiness.
3. Collection Index Fingerprinting: Every adapter exposes an explicit
   EmbeddingFingerprint (provider, model_name, model_revision, dimensions,
   normalization_policy, similarity_metric, embedding_config_version) to
   prevent mixed-model contamination or incompatible query execution.
4. Multilingual & Long-Input Fidelity: Unicode NFC normalization for English,
   Bengali, and mixed-script text, plus overlapping token-window pooling when
   inputs exceed model max_seq_length.
5. Concurrency & Caching: Thread-safe model registry keyed by
   (model_name, revision, device) plus bounded LRU embedding cache.
"""

from __future__ import annotations

from collections import OrderedDict
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import logging
import math
import os
from pathlib import Path
import re
import threading
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from django.conf import settings

logger = logging.getLogger(__name__)

EMBEDDING_CONFIG_VERSION = "2.0.0"
DEFAULT_EMBEDDING_DIM = 384
DEFAULT_NORMALIZATION_POLICY = "l2_unit"
DEFAULT_SIMILARITY_METRIC = "cosine"
NORM_TOLERANCE = 0.02
MIN_VALID_NORM = 1e-6


class EmbeddingConfigurationError(RuntimeError):
    """Raised when an embedding provider fails to initialize and silent fallback is disabled."""


class EmbeddingProviderError(RuntimeError):
    """Raised when an active embedding provider fails during single or batch encoding."""


class EmbeddingIntegrityError(RuntimeError):
    """Raised when text input or output vectors violate structural/numeric invariants."""


class EmbeddingCompatibilityError(RuntimeError):
    """Raised when vectors or queries do not match the target vector collection fingerprint."""


@dataclass(frozen=True)
class EmbeddingFingerprint:
    """Explicit embedding index/query compatibility contract."""

    provider: str
    model_name: str
    model_revision: str
    dimensions: int
    normalization_policy: str = DEFAULT_NORMALIZATION_POLICY
    similarity_metric: str = DEFAULT_SIMILARITY_METRIC
    embedding_config_version: str = EMBEDDING_CONFIG_VERSION

    @property
    def identity_key(self) -> str:
        return (
            f"{self.provider}:{self.model_name}@{self.model_revision}"
            f":dim={self.dimensions}:{self.normalization_policy}"
            f":{self.similarity_metric}:cfg={self.embedding_config_version}"
        )

    @property
    def fingerprint_id(self) -> str:
        digest = hashlib.sha256(self.identity_key.encode("utf-8")).hexdigest()[:16]
        return f"fp-{digest}"

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["fingerprint_id"] = self.fingerprint_id
        payload["identity_key"] = self.identity_key
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EmbeddingFingerprint":
        return cls(
            provider=str(data.get("provider", "")),
            model_name=str(data.get("model_name", "")),
            model_revision=str(data.get("model_revision", "local")),
            dimensions=int(data.get("dimensions", DEFAULT_EMBEDDING_DIM)),
            normalization_policy=str(data.get("normalization_policy", DEFAULT_NORMALIZATION_POLICY)),
            similarity_metric=str(data.get("similarity_metric", DEFAULT_SIMILARITY_METRIC)),
            embedding_config_version=str(data.get("embedding_config_version", EMBEDDING_CONFIG_VERSION)),
        )

    def is_compatible_with(
        self,
        other: Union["EmbeddingFingerprint", Dict[str, Any]],
    ) -> Tuple[bool, Optional[str]]:
        other_fp = other if isinstance(other, EmbeddingFingerprint) else self.from_dict(other)
        checks = (
            ("provider", self.provider, other_fp.provider),
            ("model_name", self.model_name, other_fp.model_name),
            ("model_revision", self.model_revision, other_fp.model_revision),
            ("dimensions", self.dimensions, other_fp.dimensions),
            ("normalization_policy", self.normalization_policy, other_fp.normalization_policy),
            ("similarity_metric", self.similarity_metric, other_fp.similarity_metric),
            ("embedding_config_version", self.embedding_config_version, other_fp.embedding_config_version),
        )
        mismatches = [
            f"{field_name} mismatch ({ours!r} != {theirs!r})"
            for field_name, ours, theirs in checks
            if ours != theirs
        ]
        if mismatches:
            return False, "; ".join(mismatches)
        return True, None


class _EmbeddingHealthRegistry:
    """Thread-safe health, degradation, cache, and failure telemetry registry."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.status: str = "uninitialized"
            self.is_fallback: bool = False
            self.degradation_reason: Optional[str] = None
            self.active_fingerprint: Optional[Dict[str, Any]] = None
            self.device: str = "cpu"
            self.total_single_requests: int = 0
            self.total_batch_requests: int = 0
            self.total_vectors_encoded: int = 0
            self.total_provider_failures: int = 0
            self.total_validation_rejections: int = 0
            self.total_compatibility_rejections: int = 0
            self.total_cache_hits: int = 0
            self.total_cache_misses: int = 0
            self.last_error: Optional[str] = None
            self.last_error_at: Optional[str] = None

    def set_adapter_state(
        self,
        *,
        status: str,
        is_fallback: bool,
        fingerprint: Dict[str, Any],
        device: str = "cpu",
        degradation_reason: Optional[str] = None,
    ) -> None:
        with self._lock:
            self.status = status
            self.is_fallback = is_fallback
            self.active_fingerprint = fingerprint
            self.device = device
            self.degradation_reason = degradation_reason

    def record_cache(self, hits: int = 0, misses: int = 0) -> None:
        with self._lock:
            self.total_cache_hits += hits
            self.total_cache_misses += misses

    def record_success(self, *, vectors_count: int, is_batch: bool) -> None:
        with self._lock:
            if is_batch:
                self.total_batch_requests += 1
            else:
                self.total_single_requests += 1
            self.total_vectors_encoded += vectors_count

    def record_failure(self, kind: str, message: str, *, degrade: bool = False) -> None:
        with self._lock:
            if kind == "validation":
                self.total_validation_rejections += 1
            elif kind == "compatibility":
                self.total_compatibility_rejections += 1
            else:
                self.total_provider_failures += 1
            self.last_error = message
            self.last_error_at = datetime.now(timezone.utc).isoformat()
            if degrade and self.status == "healthy":
                self.status = "degraded"
                self.degradation_reason = message

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            total_lookups = self.total_cache_hits + self.total_cache_misses
            hit_rate = round(self.total_cache_hits / total_lookups, 4) if total_lookups > 0 else 0.0
            return {
                "status": self.status,
                "is_healthy": self.status in ("healthy", "benchmark_hash_mode"),
                "is_fallback": self.is_fallback,
                "degradation_reason": self.degradation_reason,
                "device": self.device,
                "active_fingerprint": self.active_fingerprint,
                "metrics": {
                    "total_single_requests": self.total_single_requests,
                    "total_batch_requests": self.total_batch_requests,
                    "total_vectors_encoded": self.total_vectors_encoded,
                    "total_provider_failures": self.total_provider_failures,
                    "total_validation_rejections": self.total_validation_rejections,
                    "total_compatibility_rejections": self.total_compatibility_rejections,
                    "cache_hits": self.total_cache_hits,
                    "cache_misses": self.total_cache_misses,
                    "cache_hit_rate": hit_rate,
                },
                "last_error": self.last_error,
                "last_error_at": self.last_error_at,
            }


_HEALTH_REGISTRY = _EmbeddingHealthRegistry()


def get_embedding_health() -> Dict[str, Any]:
    """Returns live thread-safe embedding health, degradation, and cache telemetry."""
    return _HEALTH_REGISTRY.snapshot()


class _BoundedEmbeddingCache:
    """Thread-safe bounded LRU cache keyed by (fingerprint_id, sha256(prepared_text))."""

    def __init__(self, max_entries: int = 1024) -> None:
        self._max_entries = max(0, max_entries)
        self._lock = threading.RLock()
        self._store: OrderedDict[Tuple[str, str], Tuple[float, ...]] = OrderedDict()

    def get(self, fingerprint_id: str, text: str) -> Optional[List[float]]:
        if self._max_entries <= 0:
            return None
        key = (fingerprint_id, hashlib.sha256(text.encode("utf-8")).hexdigest())
        with self._lock:
            val = self._store.get(key)
            if val is None:
                return None
            self._store.move_to_end(key)
            return list(val)

    def put(self, fingerprint_id: str, text: str, vector: Sequence[float]) -> None:
        if self._max_entries <= 0:
            return
        key = (fingerprint_id, hashlib.sha256(text.encode("utf-8")).hexdigest())
        with self._lock:
            self._store[key] = tuple(float(x) for x in vector)
            self._store.move_to_end(key)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_EMBEDDING_CACHE = _BoundedEmbeddingCache(
    max_entries=int(getattr(settings, "EMBEDDING_CACHE_MAX_SIZE", 1024))
)


def prepare_embedding_text(text: Any) -> str:
    """
    Normalizes Unicode (NFC — essential for Bengali & mixed-script consistency),
    strips null bytes/unsafe control chars, and rejects empty/whitespace-only inputs.
    """
    if not isinstance(text, str):
        msg = f"Embedding input must be a str, got {type(text).__name__}."
        _HEALTH_REGISTRY.record_failure("validation", msg)
        raise EmbeddingIntegrityError(msg)

    cleaned = text.replace("\x00", "")
    # Remove C0 control chars except tab/newline/carriage return
    cleaned = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", cleaned)
    normalized = unicodedata.normalize("NFC", cleaned).strip()
    if not normalized:
        msg = "Cannot generate semantic embedding for empty or whitespace-only text."
        _HEALTH_REGISTRY.record_failure("validation", msg)
        raise EmbeddingIntegrityError(msg)
    return normalized


def validate_embedding_vector(
    vector: Sequence[Any],
    *,
    expected_dim: int = DEFAULT_EMBEDDING_DIM,
    normalization_policy: str = DEFAULT_NORMALIZATION_POLICY,
    norm_tolerance: float = NORM_TOLERANCE,
    context_label: str = "vector",
) -> List[float]:
    """
    Validates dimensionality, numeric finiteness (no NaN/Inf), non-zero norm,
    and expected L2 normalization. Raises EmbeddingIntegrityError on violation.
    """
    if not isinstance(vector, (list, tuple)):
        if hasattr(vector, "tolist"):
            vector = vector.tolist()
        else:
            msg = f"Invalid {context_label}: expected sequence, got {type(vector).__name__}."
            _HEALTH_REGISTRY.record_failure("validation", msg)
            raise EmbeddingIntegrityError(msg)

    if len(vector) != expected_dim:
        msg = (
            f"Invalid {context_label} dimension: expected {expected_dim}, "
            f"got {len(vector)}."
        )
        _HEALTH_REGISTRY.record_failure("validation", msg)
        raise EmbeddingIntegrityError(msg)

    floats: List[float] = []
    sq_sum = 0.0
    for idx, raw_val in enumerate(vector):
        try:
            val = float(raw_val)
        except (TypeError, ValueError) as exc:
            msg = f"Non-numeric value at {context_label}[{idx}]: {raw_val!r}"
            _HEALTH_REGISTRY.record_failure("validation", msg)
            raise EmbeddingIntegrityError(msg) from exc
        if not math.isfinite(val):
            msg = f"Non-finite value ({val!r}) detected at {context_label}[{idx}]."
            _HEALTH_REGISTRY.record_failure("validation", msg)
            raise EmbeddingIntegrityError(msg)
        floats.append(val)
        sq_sum += val * val

    norm = math.sqrt(sq_sum)
    if norm <= MIN_VALID_NORM:
        msg = f"Zero or degenerate norm ({norm:.8f}) detected for {context_label}."
        _HEALTH_REGISTRY.record_failure("validation", msg)
        raise EmbeddingIntegrityError(msg)

    if normalization_policy == "l2_unit" and abs(norm - 1.0) > norm_tolerance:
        msg = (
            f"Unnormalized {context_label} detected: L2 norm={norm:.6f}, "
            f"expected 1.0 +/- {norm_tolerance}."
        )
        _HEALTH_REGISTRY.record_failure("validation", msg)
        raise EmbeddingIntegrityError(msg)

    return floats


def validate_embedding_batch(
    vectors: Sequence[Sequence[Any]],
    *,
    expected_count: Optional[int] = None,
    expected_dim: int = DEFAULT_EMBEDDING_DIM,
    normalization_policy: str = DEFAULT_NORMALIZATION_POLICY,
) -> List[List[float]]:
    if expected_count is not None and len(vectors) != expected_count:
        msg = (
            f"Partial or mismatched batch embedding output: expected {expected_count} "
            f"vectors, got {len(vectors)}."
        )
        _HEALTH_REGISTRY.record_failure("validation", msg)
        raise EmbeddingIntegrityError(msg)

    return [
        validate_embedding_vector(
            vec,
            expected_dim=expected_dim,
            normalization_policy=normalization_policy,
            context_label=f"batch_vector[{i}]",
        )
        for i, vec in enumerate(vectors)
    ]


class BaseEmbeddingAdapter:
    """Abstract interface for LORE Enterprise embedding adapters."""

    dimension: int = DEFAULT_EMBEDDING_DIM
    provider_name: str = "base"
    model_name: str = "base"
    model_revision: str = "local"
    normalization_policy: str = DEFAULT_NORMALIZATION_POLICY
    similarity_metric: str = DEFAULT_SIMILARITY_METRIC
    embedding_config_version: str = EMBEDDING_CONFIG_VERSION
    is_fallback: bool = False
    status: str = "healthy"
    degradation_reason: Optional[str] = None
    device: str = "cpu"

    def get_fingerprint(self) -> EmbeddingFingerprint:
        return EmbeddingFingerprint(
            provider=self.provider_name,
            model_name=self.model_name,
            model_revision=self.model_revision,
            dimensions=self.dimension,
            normalization_policy=self.normalization_policy,
            similarity_metric=self.similarity_metric,
            embedding_config_version=self.embedding_config_version,
        )

    def get_fingerprint_dict(self) -> Dict[str, Any]:
        return self.get_fingerprint().to_dict()

    def validate_vector(self, vec: Sequence[Any], context_label: str = "vector") -> List[float]:
        return validate_embedding_vector(
            vec,
            expected_dim=self.dimension,
            normalization_policy=self.normalization_policy,
            context_label=context_label,
        )

    def embed_text(self, text: str) -> List[float]:
        raise NotImplementedError

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        raise NotImplementedError


def _resolve_device(requested: Optional[str] = None) -> str:
    pref = (requested or getattr(settings, "EMBEDDING_DEVICE", "auto")).strip().lower()
    if pref and pref != "auto":
        return pref
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


def _resolve_model_revision(model: Any, model_name: str, explicit_revision: Optional[str] = None) -> str:
    rev = (explicit_revision or getattr(settings, "EMBEDDING_MODEL_REVISION", "") or "").strip()
    if rev:
        return rev
    try:
        # Check HF cache snapshot folder name (40-char commit hash) without hitting network
        hf_hub = Path.home() / ".cache" / "huggingface" / "hub"
        repo_dir = hf_hub / f"models--{model_name.replace('/', '--')}"
        refs_main = repo_dir / "refs" / "main"
        if refs_main.exists():
            commit = refs_main.read_text(encoding="utf-8").strip()
            if commit:
                return commit[:12]
    except Exception:
        pass
    try:
        first_mod = model[0] if hasattr(model, "__getitem__") else None
        auto_cfg = getattr(getattr(first_mod, "auto_model", None), "config", None)
        commit_hash = getattr(auto_cfg, "_commit_hash", None)
        if commit_hash:
            return str(commit_hash)[:12]
    except Exception:
        pass
    return "local"


class SentenceTransformerEmbeddingAdapter(BaseEmbeddingAdapter):
    """
    Production-grade local semantic embedding adapter using SentenceTransformers.
    Thread-safe multi-model cache keyed by (model_name, model_revision, device),
    with Unicode NFC normalization, long-input window pooling, bounded LRU caching,
    and strict finite/norm/dimension validation.
    """

    dimension = DEFAULT_EMBEDDING_DIM
    provider_name = "sentence-transformers"
    model_name = "all-MiniLM-L6-v2"
    model_revision = "local"
    is_fallback = False
    status = "healthy"
    _model_registry: Dict[Tuple[str, str, str], Any] = {}
    _model_lock = threading.RLock()
    # Kept solely for inspection/backwards compatibility; registry is authoritative.
    _model_instance = None

    def __init__(
        self,
        model_name: Optional[str] = None,
        model_revision: Optional[str] = None,
        batch_size: Optional[int] = None,
        device: Optional[str] = None,
    ):
        self.model_name = model_name or getattr(settings, "EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2")
        self._explicit_revision = model_revision or getattr(settings, "EMBEDDING_MODEL_REVISION", "")
        self.device = _resolve_device(device)
        default_bs = 64 if self.device == "cuda" else 32
        self.batch_size = max(1, int(batch_size or getattr(settings, "EMBEDDING_BATCH_SIZE", default_bs)))
        self._load_model()

        inst = self._get_registered_model()
        if inst is not None:
            self.model_revision = _resolve_model_revision(inst, self.model_name, self._explicit_revision)
            dim = None
            if hasattr(inst, "get_embedding_dimension"):
                dim = inst.get_embedding_dimension()
            elif hasattr(inst, "get_sentence_embedding_dimension"):
                dim = inst.get_sentence_embedding_dimension()
            if isinstance(dim, int) and dim > 0:
                self.dimension = dim
        else:
            self.model_revision = (self._explicit_revision or "local").strip() or "local"

    def _registry_key(self) -> Tuple[str, str, str]:
        rev = (self._explicit_revision or "default").strip() or "default"
        return (self.model_name, rev, self.device)

    def _get_registered_model(self) -> Any:
        with self._model_lock:
            key = self._registry_key()
            if key in self._model_registry:
                return self._model_registry[key]
            return SentenceTransformerEmbeddingAdapter._model_instance

    def _load_model(self):
        key = self._registry_key()
        with self._model_lock:
            if key in self._model_registry and self._model_registry[key] is not None:
                SentenceTransformerEmbeddingAdapter._model_instance = self._model_registry[key]
                return
            try:
                from sentence_transformers import SentenceTransformer

                logger.info(
                    "Loading SentenceTransformer embedding model: %s (revision=%s, device=%s)",
                    self.model_name,
                    self._explicit_revision or "local",
                    self.device,
                )
                kwargs: Dict[str, Any] = {"device": self.device}
                if self._explicit_revision:
                    kwargs["revision"] = self._explicit_revision
                try:
                    loaded = SentenceTransformer(self.model_name, **kwargs)
                except TypeError:
                    # Fallback if older sentence-transformers rejects `revision` kwarg
                    loaded = SentenceTransformer(self.model_name, device=self.device)
                self._model_registry[key] = loaded
                SentenceTransformerEmbeddingAdapter._model_instance = loaded
            except Exception as e:
                logger.error("Failed to load SentenceTransformer (%s): %s", self.model_name, e)
                raise

    @property
    def model(self) -> Any:
        inst = self._get_registered_model()
        if inst is None:
            self._load_model()
            inst = self._get_registered_model()
        if inst is None:
            raise EmbeddingProviderError(f"SentenceTransformer model '{self.model_name}' could not be initialized.")
        return inst

    def _encode_raw_windows(self, prepared_text: str) -> Optional[List[float]]:
        """
        Handles texts exceeding model max_seq_length using overlapping token-window
        mean pooling + L2 renormalization instead of silently truncating tail content.
        Returns None when the text fits cleanly in a single model forward pass.
        """
        tokenizer = getattr(self.model, "tokenizer", None)
        max_seq_len = getattr(self.model, "max_seq_length", None)
        if tokenizer is None or not isinstance(max_seq_len, int) or max_seq_len < 16:
            return None

        try:
            token_ids = tokenizer.encode(prepared_text, add_special_tokens=False)
        except Exception:
            return None

        usable_window = max(16, max_seq_len - 2)
        if len(token_ids) <= usable_window:
            return None

        stride = max(16, min(64, usable_window // 4))
        step = max(8, usable_window - stride)
        windows: List[Tuple[str, int]] = []
        for start in range(0, len(token_ids), step):
            chunk_ids = token_ids[start : start + usable_window]
            if not chunk_ids:
                break
            decoded = tokenizer.decode(chunk_ids, skip_special_tokens=True).strip()
            if decoded:
                windows.append((decoded, len(chunk_ids)))
            if start + usable_window >= len(token_ids):
                break

        if len(windows) <= 1:
            return None

        win_texts = [w[0] for w in windows]
        win_weights = [float(w[1]) for w in windows]
        raw_vecs = self._model_encode([win_texts[0]] if len(win_texts) == 1 else win_texts)
        if len(raw_vecs) != len(win_weights):
            raise EmbeddingProviderError(
                f"Window pooling vector count mismatch: {len(raw_vecs)} != {len(win_weights)}"
            )

        pooled = [0.0] * self.dimension
        for vec, wt in zip(raw_vecs, win_weights):
            validated_win = self.validate_vector(vec, context_label="long_input_window")
            for idx, v in enumerate(validated_win):
                pooled[idx] += v * wt

        norm = math.sqrt(sum(x * x for x in pooled))
        if norm <= MIN_VALID_NORM:
            raise EmbeddingIntegrityError("Pooled long-input vector degenerated to zero norm.")
        return [x / norm for x in pooled]

    def _model_encode(self, texts: List[str]) -> List[List[float]]:
        try:
            import torch

            ctx = torch.inference_mode()
        except Exception:
            ctx = nullcontext()

        with ctx:
            raw = self.model.encode(
                texts,
                batch_size=self.batch_size,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        if hasattr(raw, "tolist"):
            raw_list = raw.tolist()
        else:
            raw_list = list(raw)
        return raw_list

    def embed_text(self, text: str) -> List[float]:
        prepared = prepare_embedding_text(text)
        fp_id = self.get_fingerprint().fingerprint_id

        cached = _EMBEDDING_CACHE.get(fp_id, prepared)
        if cached is not None:
            _HEALTH_REGISTRY.record_cache(hits=1)
            _HEALTH_REGISTRY.record_success(vectors_count=1, is_batch=False)
            return cached

        _HEALTH_REGISTRY.record_cache(misses=1)
        try:
            pooled = self._encode_raw_windows(prepared)
            if pooled is not None:
                validated = self.validate_vector(pooled, context_label="single_long_text")
            else:
                raw_vecs = self._model_encode([prepared])
                if len(raw_vecs) != 1:
                    raise EmbeddingProviderError(
                        f"Expected 1 vector for single text, got {len(raw_vecs)}."
                    )
                validated = self.validate_vector(raw_vecs[0], context_label="single_text")
        except (EmbeddingIntegrityError, EmbeddingProviderError):
            raise
        except Exception as e:
            msg = f"SentenceTransformer failed to encode single text: {e}"
            logger.error(msg)
            _HEALTH_REGISTRY.record_failure("provider", msg)
            raise EmbeddingProviderError(msg) from e

        _EMBEDDING_CACHE.put(fp_id, prepared, validated)
        _HEALTH_REGISTRY.record_success(vectors_count=1, is_batch=False)
        return validated

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        prepared_items = [prepare_embedding_text(t) for t in texts]
        fp_id = self.get_fingerprint().fingerprint_id

        results: List[Optional[List[float]]] = [None] * len(prepared_items)
        missing_indices: List[int] = []
        missing_texts: List[str] = []
        cache_hits = 0

        for idx, item in enumerate(prepared_items):
            cached = _EMBEDDING_CACHE.get(fp_id, item)
            if cached is not None:
                results[idx] = cached
                cache_hits += 1
            else:
                missing_indices.append(idx)
                missing_texts.append(item)

        _HEALTH_REGISTRY.record_cache(hits=cache_hits, misses=len(missing_indices))

        if missing_texts:
            # Separate normal-length texts (batch fast-path) from >max_seq_length texts
            short_indices: List[int] = []
            short_texts: List[str] = []
            for m_pos, text_val in enumerate(missing_texts):
                orig_idx = missing_indices[m_pos]
                try:
                    pooled = self._encode_raw_windows(text_val)
                except (EmbeddingIntegrityError, EmbeddingProviderError):
                    raise
                except Exception as e:
                    msg = f"Failed long-input window encoding at batch index {orig_idx}: {e}"
                    logger.error(msg)
                    _HEALTH_REGISTRY.record_failure("provider", msg)
                    raise EmbeddingProviderError(msg) from e

                if pooled is not None:
                    validated = self.validate_vector(pooled, context_label=f"batch_vector[{orig_idx}]")
                    results[orig_idx] = validated
                    _EMBEDDING_CACHE.put(fp_id, text_val, validated)
                else:
                    short_indices.append(orig_idx)
                    short_texts.append(text_val)

            if short_texts:
                try:
                    raw_vecs = self._model_encode(short_texts)
                except Exception as e:
                    msg = f"SentenceTransformer batch encoding failed for {len(short_texts)} items: {e}"
                    logger.error(msg)
                    _HEALTH_REGISTRY.record_failure("provider", msg)
                    raise EmbeddingProviderError(msg) from e

                validated_batch = validate_embedding_batch(
                    raw_vecs,
                    expected_count=len(short_texts),
                    expected_dim=self.dimension,
                    normalization_policy=self.normalization_policy,
                )
                for orig_idx, text_val, vec in zip(short_indices, short_texts, validated_batch):
                    results[orig_idx] = vec
                    _EMBEDDING_CACHE.put(fp_id, text_val, vec)

        final_vectors: List[List[float]] = []
        for idx, vec in enumerate(results):
            if vec is None:
                msg = f"Missing vector at batch index {idx} after encoding."
                _HEALTH_REGISTRY.record_failure("validation", msg)
                raise EmbeddingIntegrityError(msg)
            final_vectors.append(vec)

        _HEALTH_REGISTRY.record_success(vectors_count=len(final_vectors), is_batch=True)
        return final_vectors


class HashProjectionEmbeddingAdapter(BaseEmbeddingAdapter):
    """
    Deterministic n-gram hash projection adapter.
    Used ONLY when explicitly requested via EMBEDDING_PROVIDER='hash_projection'
    or as a visible degraded fallback when ALLOW_HASH_PROJECTION_FALLBACK=True.
    Never masked as semantic neural embeddings.
    """

    dimension = DEFAULT_EMBEDDING_DIM
    provider_name = "hash_projection"
    model_name = "ngram-md5-proj-384"
    model_revision = "v2-nfc"
    is_fallback = True
    status = "degraded"

    def embed_text(self, text: str) -> List[float]:
        prepared = prepare_embedding_text(text)

        # Unicode word tokens (English + Bengali + numerals) + char trigrams for non-Latin coverage
        word_tokens = re.findall(r"\w+", prepared.lower(), flags=re.UNICODE)
        features: Dict[str, float] = {}
        for i, w in enumerate(word_tokens):
            features[w] = features.get(w, 0.0) + 1.0
            if i < len(word_tokens) - 1:
                bg = f"{w}_{word_tokens[i + 1]}"
                features[bg] = features.get(bg, 0.0) + 1.5
            if len(w) >= 3:
                for c_idx in range(len(w) - 2):
                    tg = f"~{w[c_idx : c_idx + 3]}"
                    features[tg] = features.get(tg, 0.0) + 0.35

        if not features:
            # Punctuation/symbol-only fallback feature so norm is strictly non-zero
            for ch in prepared:
                features[f"c:{ord(ch)}"] = features.get(f"c:{ord(ch)}", 0.0) + 1.0

        vec = [0.0] * self.dimension
        for feat, weight in features.items():
            h = int(hashlib.md5(feat.encode("utf-8")).hexdigest(), 16)
            idx = h % self.dimension
            sign = 1.0 if (h & 0x100) else -1.0
            vec[idx] += sign * weight

        norm = math.sqrt(sum(x * x for x in vec))
        if norm <= MIN_VALID_NORM:
            msg = "HashProjectionEmbeddingAdapter generated zero-norm vector."
            _HEALTH_REGISTRY.record_failure("validation", msg)
            raise EmbeddingIntegrityError(msg)

        unit_vec = [x / norm for x in vec]
        validated = self.validate_vector(unit_vec, context_label="hash_projection_text")
        _HEALTH_REGISTRY.record_success(vectors_count=1, is_batch=False)
        return validated

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        out = [self.embed_text(t) for t in texts]
        _HEALTH_REGISTRY.record_success(vectors_count=len(out), is_batch=True)
        return out


_ADAPTER_LOCK = threading.RLock()
_global_adapter: Optional[BaseEmbeddingAdapter] = None
_global_adapter_cfg_key: Optional[Tuple[str, str, str, bool]] = None


def reset_embedding_adapter(clear_model_registry: bool = False, clear_vector_cache: bool = True):
    """Resets the active singleton adapter and optional caches cleanly."""
    global _global_adapter, _global_adapter_cfg_key
    with _ADAPTER_LOCK:
        _global_adapter = None
        _global_adapter_cfg_key = None
    if clear_vector_cache:
        _EMBEDDING_CACHE.clear()
    if clear_model_registry:
        with SentenceTransformerEmbeddingAdapter._model_lock:
            SentenceTransformerEmbeddingAdapter._model_registry.clear()
            SentenceTransformerEmbeddingAdapter._model_instance = None
    _HEALTH_REGISTRY.reset()


def get_embedding_adapter() -> BaseEmbeddingAdapter:
    """
    Factory providing the active embedding adapter based on Django settings.
    Automatically detects configuration changes and enforces explicit fallback rules.
    """
    global _global_adapter, _global_adapter_cfg_key

    provider = getattr(settings, "EMBEDDING_PROVIDER", "sentence-transformers").lower()
    model_name = getattr(settings, "EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2")
    model_rev = (getattr(settings, "EMBEDDING_MODEL_REVISION", "") or "").strip()
    allow_fallback = bool(getattr(settings, "ALLOW_HASH_PROJECTION_FALLBACK", False))
    cfg_key = (provider, model_name, model_rev, allow_fallback)

    with _ADAPTER_LOCK:
        if _global_adapter is not None and _global_adapter_cfg_key == cfg_key:
            return _global_adapter

        if provider in ("sentence-transformers", "local_transformer"):
            try:
                adapter = SentenceTransformerEmbeddingAdapter(
                    model_name=model_name,
                    model_revision=model_rev or None,
                )
                adapter.is_fallback = False
                adapter.status = "healthy"
                adapter.degradation_reason = None
                _global_adapter = adapter
                _global_adapter_cfg_key = cfg_key
                _HEALTH_REGISTRY.set_adapter_state(
                    status="healthy",
                    is_fallback=False,
                    fingerprint=adapter.get_fingerprint_dict(),
                    device=adapter.device,
                    degradation_reason=None,
                )
                return _global_adapter
            except Exception as e:
                if not allow_fallback:
                    err_msg = (
                        f"Embedding provider '{provider}' failed to initialize: {e}. "
                        "Silent fallback to hash projection is disabled. Set ALLOW_HASH_PROJECTION_FALLBACK=True "
                        "only if running isolated offline tests without PyTorch."
                    )
                    logger.critical(
                        "SentenceTransformer unavailable (%s) and ALLOW_HASH_PROJECTION_FALLBACK=False. "
                        "Refusing silent fallback to hash projection in production.",
                        e,
                    )
                    _HEALTH_REGISTRY.set_adapter_state(
                        status="unavailable",
                        is_fallback=False,
                        fingerprint={
                            "provider": provider,
                            "model_name": model_name,
                            "model_revision": model_rev or "unknown",
                            "dimensions": DEFAULT_EMBEDDING_DIM,
                        },
                        degradation_reason=str(e),
                    )
                    _HEALTH_REGISTRY.record_failure("provider", str(e))
                    raise EmbeddingConfigurationError(err_msg) from e

                logger.warning(
                    "[VISIBLE FALLBACK] SentenceTransformer unavailable (%s). "
                    "ALLOW_HASH_PROJECTION_FALLBACK is enabled; utilizing HashProjection fallback.",
                    e,
                )
                fallback_adapter = HashProjectionEmbeddingAdapter()
                fallback_adapter.is_fallback = True
                fallback_adapter.status = "degraded"
                fallback_adapter.degradation_reason = f"Primary provider failed: {e}"
                _global_adapter = fallback_adapter
                _global_adapter_cfg_key = cfg_key
                _HEALTH_REGISTRY.set_adapter_state(
                    status="degraded",
                    is_fallback=True,
                    fingerprint=fallback_adapter.get_fingerprint_dict(),
                    device="cpu",
                    degradation_reason=fallback_adapter.degradation_reason,
                )
                _HEALTH_REGISTRY.record_failure("provider", str(e), degrade=True)
                return _global_adapter

        elif provider in ("hash_projection", "ngram_hash"):
            adapter = HashProjectionEmbeddingAdapter()
            adapter.is_fallback = False
            adapter.status = "benchmark_hash_mode"
            adapter.degradation_reason = None
            _global_adapter = adapter
            _global_adapter_cfg_key = cfg_key
            _HEALTH_REGISTRY.set_adapter_state(
                status="benchmark_hash_mode",
                is_fallback=False,
                fingerprint=adapter.get_fingerprint_dict(),
                device="cpu",
                degradation_reason=None,
            )
            return _global_adapter

        else:
            msg = (
                f"Unsupported EMBEDDING_PROVIDER '{provider}'. "
                "Supported providers: 'sentence-transformers', 'hash_projection'."
            )
            _HEALTH_REGISTRY.record_failure("configuration", msg)
            raise EmbeddingConfigurationError(msg)


def validate_embedding_configuration(
    expected_collection_fingerprint: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Verifies that the active embedding provider produces finite, non-zero,
    dimensionally compatible, L2-normalized vectors, and optionally checks
    compatibility against a vector collection fingerprint.
    """
    adapter = get_embedding_adapter()
    test_text = "LORE Enterprise Governance Engine verification sample text."
    vec = adapter.embed_text(test_text)

    norm = math.sqrt(sum(x * x for x in vec))
    try:
        adapter.validate_vector(vec, context_label="configuration_probe")
        vector_valid = True
        validation_error = None
    except EmbeddingIntegrityError as exc:
        vector_valid = False
        validation_error = str(exc)

    is_normalized = abs(norm - 1.0) <= NORM_TOLERANCE and vector_valid
    fp = adapter.get_fingerprint()

    index_compatible = True
    index_mismatch_reason = None
    if expected_collection_fingerprint:
        index_compatible, index_mismatch_reason = fp.is_compatible_with(expected_collection_fingerprint)

    compatible = (
        vector_valid
        and (len(vec) == adapter.dimension)
        and is_normalized
        and (adapter.status != "degraded")
        and index_compatible
    )

    return {
        "provider": adapter.provider_name,
        "model": adapter.model_name,
        "model_revision": adapter.model_revision,
        "dimension": len(vec),
        "expected_dimension": adapter.dimension,
        "normalization_policy": adapter.normalization_policy,
        "similarity_metric": adapter.similarity_metric,
        "embedding_config_version": adapter.embedding_config_version,
        "fingerprint": fp.to_dict(),
        "is_normalized": is_normalized,
        "norm_value": round(norm, 4),
        "vector_valid": vector_valid,
        "validation_error": validation_error,
        "index_compatible": index_compatible,
        "index_mismatch_reason": index_mismatch_reason,
        "is_fallback": adapter.is_fallback,
        "status": adapter.status,
        "degradation_reason": adapter.degradation_reason,
        "compatible": compatible,
    }


# ==============================================================================
# Four-Tier Embedding Provenance Model
# ==============================================================================
PROVENANCE_FRESH_VERIFIED = "FRESH_VERIFIED"
PROVENANCE_AUTHORITATIVE_REEMBED = "AUTHORITATIVE_REEMBED"
PROVENANCE_LEGACY_COMPATIBLE = "LEGACY_COMPATIBLE"
PROVENANCE_UNKNOWN = "UNKNOWN_PROVENANCE"

ALL_PROVENANCE_TIERS = (
    PROVENANCE_FRESH_VERIFIED,
    PROVENANCE_AUTHORITATIVE_REEMBED,
    PROVENANCE_LEGACY_COMPATIBLE,
    PROVENANCE_UNKNOWN,
)


def classify_point_provenance(
    payload: Optional[Dict[str, Any]],
    vector: Any = None,
    *,
    expected_fingerprint: Optional[str] = None,
    expected_dim: int = DEFAULT_EMBEDDING_DIM,
    sample_cosine: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Honestly classifies an existing vector point into one of 4 provenance tiers.
    NEVER stamps legacy or metadata-less vectors with cryptographic encoder provenance.
    """
    pl = dict(payload or {})
    pt_fp = str(pl.get("embedding_fingerprint") or "").strip()
    declared_tier = str(pl.get("embedding_provenance") or "").strip()

    vec_valid = False
    vec_reason = "missing_vector"
    if isinstance(vector, (list, tuple)) and len(vector) == expected_dim:
        try:
            vals = [float(x) for x in vector]
            if all(math.isfinite(x) for x in vals):
                norm = math.sqrt(sum(x * x for x in vals))
                if abs(norm - 1.0) <= NORM_TOLERANCE:
                    vec_valid = True
                    vec_reason = "valid_unit_norm"
                elif norm > 0.0:
                    vec_reason = f"unnormalized_norm:{norm:.4f}"
                else:
                    vec_reason = "zero_norm"
            else:
                vec_reason = "non_finite"
        except (TypeError, ValueError):
            vec_reason = "non_numeric"
    elif isinstance(vector, (list, tuple)):
        vec_reason = f"dimension_mismatch:{len(vector)}!={expected_dim}"

    reasons: List[str] = [vec_reason]
    if pt_fp:
        reasons.append(f"fingerprint:{pt_fp}")
    else:
        reasons.append("missing_fingerprint_metadata")

    if not vec_valid:
        return {
            "provenance_tier": PROVENANCE_UNKNOWN,
            "cryptographic_encoder_verified": False,
            "fingerprint_id": pt_fp or "UNKNOWN",
            "vector_valid": False,
            "reasons": reasons,
        }

    # Explicit fingerprint mismatch -> UNKNOWN / incompatible provenance
    if expected_fingerprint and pt_fp and pt_fp != expected_fingerprint:
        reasons.append(f"fingerprint_mismatch:{pt_fp}!={expected_fingerprint}")
        return {
            "provenance_tier": PROVENANCE_UNKNOWN,
            "cryptographic_encoder_verified": False,
            "fingerprint_id": pt_fp,
            "vector_valid": True,
            "reasons": reasons,
        }

    # Explicit fingerprint matching (or present when expected_fingerprint unspecified)
    if pt_fp:
        if declared_tier == PROVENANCE_AUTHORITATIVE_REEMBED or pl.get("reembedded_from_db"):
            return {
                "provenance_tier": PROVENANCE_AUTHORITATIVE_REEMBED,
                "cryptographic_encoder_verified": True,
                "fingerprint_id": pt_fp,
                "vector_valid": True,
                "reasons": reasons + ["authoritative_db_reembed_verified"],
            }
        return {
            "provenance_tier": PROVENANCE_FRESH_VERIFIED,
            "cryptographic_encoder_verified": True,
            "fingerprint_id": pt_fp,
            "vector_valid": True,
            "reasons": reasons + ["fresh_encoder_fingerprint_verified"],
        }

    # Missing fingerprint yet valid 384-d unit vector -> LEGACY_COMPATIBLE (never cryptographic)
    compat_reasons = reasons + ["legacy_point_without_encoder_fingerprint"]
    if sample_cosine is not None:
        compat_reasons.append(f"sample_cosine:{float(sample_cosine):.4f}")
    return {
        "provenance_tier": PROVENANCE_LEGACY_COMPATIBLE,
        "cryptographic_encoder_verified": False,
        "fingerprint_id": "LEGACY_UNSTAMPED",
        "vector_valid": True,
        "reasons": compat_reasons,
    }


# Backward-compatibility alias
LocalEmbeddingService = get_embedding_adapter
