"""
LORE Enterprise — Neural Cross-Encoder Reranker
Implements BaseReranker using cross-encoder architectures (e.g. BAAI/bge-reranker-v2-m3,
cross-encoder/ms-marco-MiniLM-L-6-v2, cross-encoder/mmarco-mMiniLMv2-L12-H384-v1).
Jointly encodes query-document pairs to produce fine-grained semantic relevance scores.

Operational Guarantees:
- Lazy loading and thread-safe singleton caching across requests.
- HuggingFace Transformers / PyTorch (with optional CPU dynamic INT8 quantization) and ONNX Runtime.
- Sliding-window scoring with max-pooling for long candidate passages (never naively drops tail facts).
- Duplicate candidate identity deduplication prior to scoring.
- Bounded inference concurrency, configurable candidate caps, batching, and timeout enforcement.
- Preserves original retrieval scores, candidate ranks, metadata, provenance, and permissions.
- Never applies arbitrary uncalibrated thresholds blindly or confuses relevance with authority.
"""

import logging
import math
import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from .base import (
    BaseReranker,
    ModelUnavailableError,
    RerankerDiagnostics,
    RerankingTimeoutError,
    resolve_model_calibration_profile,
)

logger = logging.getLogger(__name__)


def _safe_sigmoid(logit: float) -> float:
    """Numerically stable sigmoid mapping raw logits into (0, 1)."""
    clamped = max(-50.0, min(50.0, float(logit)))
    return 1.0 / (1.0 + math.exp(-clamped))


def _extract_candidate_id(item: Any) -> str:
    if isinstance(item, tuple) and len(item) >= 2:
        return str(getattr(item[1], "id", "") or getattr(item[1], "chunk_id", ""))
    if isinstance(item, dict):
        return str(item.get("chunk_id") or item.get("id") or "")
    return ""


def _extract_original_score(item: Any) -> float:
    if isinstance(item, tuple) and len(item) >= 1:
        return float(item[0] or 0.0)
    if isinstance(item, dict):
        return float(item.get("rrf_score", item.get("score", 0.0)) or 0.0)
    return 0.0


def _build_passage_windows(
    full_passage: str,
    header_prefix: str,
    max_chars_per_window: int,
    max_windows: int,
) -> List[str]:
    """
    Splits long candidate passages into overlapping windows with the header prefix
    retained on every window so tail evidence in long chunks is still evaluated.
    """
    clean = (full_passage or "").strip()
    if len(clean) <= max_chars_per_window or max_windows <= 1:
        return [clean[:max_chars_per_window]] if clean else [""]

    prefix = f"{header_prefix.strip()}\n" if header_prefix.strip() else ""
    body_budget = max(256, max_chars_per_window - len(prefix))
    stride = max(128, int(body_budget * 0.7))

    windows: List[str] = []
    pos = 0
    while pos < len(clean) and len(windows) < max_windows:
        slice_txt = clean[pos : pos + body_budget]
        window_txt = f"{prefix}{slice_txt}".strip() if (pos > 0 and prefix and not slice_txt.startswith(prefix.strip())) else slice_txt
        windows.append(window_txt[:max_chars_per_window])
        if pos + body_budget >= len(clean):
            break
        pos += stride
    return windows or [clean[:max_chars_per_window]]


class NeuralCrossEncoderReranker(BaseReranker):
    """
    Production Neural Cross-Encoder Reranker supporting multilingual & English cross-encoders,
    CPU dynamic INT8 quantization, bounded concurrency, sliding windows, and score preservation.
    """

    _lock = threading.Lock()
    _shared_tokenizer = None
    _shared_model = None
    _shared_onnx_session = None
    _shared_model_key: Optional[Tuple[str, str, bool]] = None
    _semaphores_lock = threading.Lock()
    _concurrency_semaphores: Dict[int, threading.BoundedSemaphore] = {}

    def __init__(
        self,
        model_name_or_path: str = "BAAI/bge-reranker-v2-m3",
        model_revision: Optional[str] = "main",
        device: Optional[str] = None,
        batch_size: int = 16,
        max_length: int = 512,
        timeout_seconds: float = 5.0,
        min_relevance_threshold: float = 0.05,
        engine_override: Optional[Any] = None,
        max_candidates_cpu: int = 16,
        max_candidates_gpu: int = 48,
        enable_cpu_int8: bool = True,
        max_concurrency: int = 2,
        max_windows_per_candidate: int = 3,
        score_calibration: Optional[str] = None,
        drop_below_threshold: Optional[bool] = None,
        hybrid_blend_weight: float = 0.15,
    ):
        self._model_name_or_path = model_name_or_path
        self._model_revision = model_revision or "main"
        self._configured_device = device
        self._batch_size = max(1, int(batch_size))
        self._max_length = min(max(64, int(max_length)), 8192)
        self._timeout_seconds = max(0.1, float(timeout_seconds))
        self.min_relevance_threshold = float(min_relevance_threshold)
        self._engine_override = engine_override
        self._max_candidates_cpu = max(1, int(max_candidates_cpu))
        self._max_candidates_gpu = max(1, int(max_candidates_gpu))
        self._enable_cpu_int8 = bool(enable_cpu_int8)
        self._max_concurrency = max(1, int(max_concurrency))
        self._max_windows_per_candidate = max(1, int(max_windows_per_candidate))
        self._profile = resolve_model_calibration_profile(model_name_or_path)
        self._score_calibration = (score_calibration or self._profile.default_calibration_mode).lower()
        self._drop_below_threshold = drop_below_threshold
        self._hybrid_blend_weight = max(0.0, min(0.5, float(hybrid_blend_weight)))

        self._active_device = "cpu"
        self._cpu_quantized = False
        self._is_loaded = False
        self._load_error: Optional[str] = None
        self._last_diagnostics: Optional[RerankerDiagnostics] = None

        if engine_override is not None:
            self._is_loaded = True
            self._active_device = getattr(engine_override, "device", "cpu")

    @classmethod
    def _get_semaphore(cls, max_concurrency: int) -> threading.BoundedSemaphore:
        with cls._semaphores_lock:
            sem = cls._concurrency_semaphores.get(max_concurrency)
            if sem is None:
                sem = threading.BoundedSemaphore(max_concurrency)
                cls._concurrency_semaphores[max_concurrency] = sem
            return sem

    @property
    def backend_name(self) -> str:
        return "neural"

    @property
    def model_name(self) -> str:
        return self._model_name_or_path

    @property
    def model_revision(self) -> Optional[str]:
        return self._model_revision

    @property
    def device(self) -> str:
        return self._active_device

    def check_health(self) -> Dict[str, Any]:
        """Safe readiness check without leaking internal paths or sensitive data."""
        return {
            "status": "healthy" if (self._is_loaded or self._load_error is None) else "degraded",
            "backend": self.backend_name,
            "model_name": self.model_name,
            "model_revision": self.model_revision,
            "device": self._active_device,
            "cpu_quantized": self._cpu_quantized,
            "supports_multilingual": self._profile.supports_multilingual,
            "calibration_mode": self._score_calibration,
            "ready": self._is_loaded,
            "batch_size": self._batch_size,
            "max_length": self._max_length,
            "max_concurrency": self._max_concurrency,
            "timeout_seconds": self._timeout_seconds,
            "error": self._load_error,
        }

    def _ensure_loaded(self) -> None:
        """Loads tokenizer and neural model into a thread-safe singleton cache."""
        if self._engine_override is not None:
            self._is_loaded = True
            return

        cache_key = (self._model_name_or_path, self._model_revision, self._enable_cpu_int8)
        with NeuralCrossEncoderReranker._lock:
            if (
                (NeuralCrossEncoderReranker._shared_model is not None or NeuralCrossEncoderReranker._shared_onnx_session is not None)
                and NeuralCrossEncoderReranker._shared_model_key == cache_key
            ):
                if NeuralCrossEncoderReranker._shared_model is not None:
                    try:
                        self._active_device = str(next(NeuralCrossEncoderReranker._shared_model.parameters()).device)
                    except Exception:
                        self._active_device = "cpu"
                self._cpu_quantized = self._active_device == "cpu" and self._enable_cpu_int8
                self._is_loaded = True
                return

            try:
                self._load_transformers_model()
                self._is_loaded = True
                self._load_error = None
                NeuralCrossEncoderReranker._shared_model_key = cache_key
                logger.info(
                    "[NeuralReranker] Loaded %s on %s (int8=%s)",
                    self._model_name_or_path,
                    self._active_device,
                    self._cpu_quantized,
                )
            except Exception as e_trans:
                try:
                    self._load_onnx_model()
                    self._is_loaded = True
                    self._load_error = None
                    NeuralCrossEncoderReranker._shared_model_key = cache_key
                    logger.info(
                        "[NeuralReranker] Loaded ONNX session for %s on %s",
                        self._model_name_or_path,
                        self._active_device,
                    )
                except Exception as e_onnx:
                    self._is_loaded = False
                    self._load_error = f"Transformers failed ({e_trans}); ONNX failed ({e_onnx})"
                    logger.warning("[NeuralReranker] Model load failed: %s", self._load_error)
                    raise ModelUnavailableError(
                        f"Failed to load neural reranker '{self._model_name_or_path}' "
                        f"(rev {self._model_revision}): {self._load_error}"
                    ) from e_trans

    def _load_transformers_model(self) -> None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        dev = self._configured_device
        if not dev or dev == "auto":
            dev = "cuda" if torch.cuda.is_available() else "cpu"
        self._active_device = dev

        try:
            tokenizer = AutoTokenizer.from_pretrained(
                self._model_name_or_path,
                revision=self._model_revision,
                use_fast=True,
                local_files_only=True,
            )
            model = AutoModelForSequenceClassification.from_pretrained(
                self._model_name_or_path,
                revision=self._model_revision,
                local_files_only=True,
            )
        except Exception as e_local:
            logger.info("[NeuralReranker] Local cache miss (%s), downloading...", e_local)
            tokenizer = AutoTokenizer.from_pretrained(
                self._model_name_or_path,
                revision=self._model_revision,
                use_fast=True,
                local_files_only=False,
            )
            model = AutoModelForSequenceClassification.from_pretrained(
                self._model_name_or_path,
                revision=self._model_revision,
                local_files_only=False,
            )

        model.to(torch.device(dev))
        model.eval()
        self._cpu_quantized = False
        if dev == "cpu" and self._enable_cpu_int8:
            try:
                model = torch.ao.quantization.quantize_dynamic(
                    model, {torch.nn.Linear}, dtype=torch.qint8
                )
                self._cpu_quantized = True
            except Exception as q_err:
                logger.debug("[NeuralReranker] Dynamic CPU INT8 quantization skipped: %s", q_err)

        NeuralCrossEncoderReranker._shared_tokenizer = tokenizer
        NeuralCrossEncoderReranker._shared_model = model
        NeuralCrossEncoderReranker._shared_onnx_session = None

    def _load_onnx_model(self) -> None:
        import onnxruntime as ort
        from transformers import AutoTokenizer

        providers = ["CPUExecutionProvider"]
        if self._configured_device in ("cuda", "gpu") and "CUDAExecutionProvider" in ort.get_available_providers():
            providers.insert(0, "CUDAExecutionProvider")
            self._active_device = "cuda"
        else:
            self._active_device = "cpu"

        onnx_path = self._model_name_or_path
        if not os.path.exists(onnx_path) or os.path.isdir(onnx_path):
            base_dir = onnx_path if os.path.isdir(onnx_path) else "."
            candidate_paths = [
                os.path.join(base_dir, "model_quantized.onnx"),
                os.path.join(base_dir, "model.onnx"),
                f"{self._model_name_or_path}.onnx",
            ]
            found = next((p for p in candidate_paths if os.path.isfile(p)), None)
            if not found:
                raise FileNotFoundError(f"No ONNX model file found for {self._model_name_or_path}")
            onnx_path = found

        tokenizer = AutoTokenizer.from_pretrained(
            self._model_name_or_path,
            revision=self._model_revision,
            use_fast=True,
        )
        session = ort.InferenceSession(onnx_path, providers=providers)
        NeuralCrossEncoderReranker._shared_tokenizer = tokenizer
        NeuralCrossEncoderReranker._shared_onnx_session = session
        NeuralCrossEncoderReranker._shared_model = None

    def rerank(
        self,
        query: str,
        candidates: List[Any],
        top_k: int = 10,
        min_relevance_threshold: Optional[float] = None,
        **options: Any,
    ) -> List[Any]:
        t_start = time.time()
        thresh = self.min_relevance_threshold if min_relevance_threshold is None else float(min_relevance_threshold)
        eff_cal_mode = str(options.get("score_calibration") or self._score_calibration).lower()

        if not candidates or not query or not query.strip():
            self._last_diagnostics = RerankerDiagnostics(
                backend=self.backend_name,
                model_name=self.model_name,
                model_revision=self.model_revision,
                device=self._active_device,
                inference_duration_ms=(time.time() - t_start) * 1000,
                candidate_count_in=len(candidates) if candidates else 0,
                candidate_count_out=0,
                batch_count=0,
                batch_size=self._batch_size,
                max_length=self._max_length,
                calibration_mode=eff_cal_mode,
                cpu_quantized=self._cpu_quantized,
            )
            return []

        self._ensure_loaded()

        # Deduplicate repeated candidate IDs before scoring (retain strongest prior score)
        deduped_candidates: List[Any] = []
        seen_ids: Dict[str, int] = {}
        for item in candidates:
            cid = _extract_candidate_id(item)
            if cid and cid in seen_ids:
                prev_idx = seen_ids[cid]
                if _extract_original_score(item) > _extract_original_score(deduped_candidates[prev_idx]):
                    deduped_candidates[prev_idx] = item
                continue
            if cid:
                seen_ids[cid] = len(deduped_candidates)
            deduped_candidates.append(item)

        # Cap candidates and sequence length locally per call (never mutate self._max_length)
        eff_cap = (
            int(options["max_candidates"])
            if options.get("max_candidates")
            else (self._max_candidates_cpu if self._active_device == "cpu" else self._max_candidates_gpu)
        )
        scoring_candidates = deduped_candidates[:eff_cap]
        eff_max_len = min(self._max_length, 256) if self._active_device == "cpu" else self._max_length
        max_chars_per_win = max(600, eff_max_len * 4)

        # Build sliding windows for each candidate so long chunks do not lose tail evidence
        q_clean = query.strip()
        pairs: List[Tuple[str, str]] = []
        cand_window_slices: List[Tuple[Any, int, int]] = []
        windowed_count = 0

        for item in scoring_candidates:
            if isinstance(item, tuple):
                chk = item[1]
                text = getattr(chk, "text", "") or ""
                header = getattr(chk, "contextual_header", "") or ""
                doc = getattr(chk, "document", None)
                title = (getattr(doc, "title", "") or "") if doc else ""
            elif isinstance(item, dict):
                text = item.get("text", "") or ""
                header = item.get("contextual_header", "") or item.get("heading", "") or ""
                title = item.get("document_title", "") or ""
            else:
                continue

            header_prefix = f"{title} | {header}".strip(" |") if (title or header) else ""
            full_passage = f"{title}\n{header}\n{text}".strip() if (title or header) else text
            windows = _build_passage_windows(
                full_passage,
                header_prefix=header_prefix,
                max_chars_per_window=max_chars_per_win,
                max_windows=self._max_windows_per_candidate,
            )
            if len(windows) > 1:
                windowed_count += 1
            start_idx = len(pairs)
            for w in windows:
                pairs.append((q_clean, w))
            cand_window_slices.append((item, start_idx, len(pairs)))

        if not pairs:
            return []

        # Bounded concurrency acquisition + batched scoring with timeout check
        sem = self._get_semaphore(self._max_concurrency)
        t_wait_start = time.time()
        acquired = sem.acquire(timeout=min(self._timeout_seconds, 2.0))
        conc_wait_ms = (time.time() - t_wait_start) * 1000.0
        if not acquired:
            raise RerankingTimeoutError(
                f"Neural reranker concurrency limit ({self._max_concurrency}) saturated."
            )

        t_infer_start = time.time()
        try:
            window_logits = self._score_pairs_batched(pairs, t_start=t_start, max_length=eff_max_len)
        finally:
            sem.release()
        infer_duration_ms = (time.time() - t_infer_start) * 1000.0

        if (time.time() - t_start) > self._timeout_seconds:
            raise RerankingTimeoutError(f"Neural inference exceeded timeout ({self._timeout_seconds}s)")

        # Aggregate max window logit per candidate & compute calibration scores
        cand_records: List[Tuple[Any, float, float, float]] = []
        raw_logits: List[float] = []
        orig_scores: List[float] = []
        for item, s_idx, e_idx in cand_window_slices:
            best_logit = max(float(window_logits[i]) for i in range(s_idx, e_idx))
            orig_sc = _extract_original_score(item)
            raw_logits.append(best_logit)
            orig_scores.append(orig_sc)
            cand_records.append((item, best_logit, _safe_sigmoid(best_logit), orig_sc))

        lo_l, hi_l = (min(raw_logits), max(raw_logits)) if raw_logits else (0.0, 1.0)
        max_orig = max(orig_scores) if orig_scores and max(orig_scores) > 0.0 else 1.0

        # Resolve whether threshold pruning should apply based on model calibration profile
        if self._drop_below_threshold is not None:
            allow_drop = bool(self._drop_below_threshold)
        elif options.get("drop_below_threshold") is not None:
            allow_drop = bool(options["drop_below_threshold"])
        else:
            allow_drop = self._profile.allow_threshold_drop and thresh > 0.0

        scored_candidates: List[Any] = []
        for item, raw_logit, sig_score, orig_sc in cand_records:
            minmax_score = 1.0 if hi_l <= lo_l else (raw_logit - lo_l) / (hi_l - lo_l)
            norm_orig = orig_sc / max_orig

            if eff_cal_mode == "min_max":
                primary_score = minmax_score
            elif eff_cal_mode == "hybrid_blend":
                primary_score = (1.0 - self._hybrid_blend_weight) * sig_score + self._hybrid_blend_weight * norm_orig
            else:  # 'sigmoid'
                primary_score = sig_score

            # Threshold checks only apply when explicitly calibrated/enabled and caller passes thresh > 0
            if allow_drop and thresh > 0.0 and sig_score < thresh:
                continue

            score_rounded = round(float(primary_score), 4)
            meta = {
                "relevance_score": score_rounded,
                "neural_score": round(sig_score, 4),
                "calibrated_score": round(minmax_score, 4),
                "model_score": round(raw_logit, 4),
                "raw_logit": round(raw_logit, 4),
                "original_retrieval_score": round(orig_sc, 6),
                "rrf_score": round(orig_sc, 6),
                "calibration_mode": eff_cal_mode,
                "model_name": self.model_name,
                "model_revision": self.model_revision,
                "reranker_backend": self.backend_name,
                "device": self._active_device,
                "cpu_quantized": self._cpu_quantized,
            }

            if isinstance(item, tuple):
                chk = item[1]
                orig_meta = item[2] if len(item) > 2 and isinstance(item[2], dict) else {}
                merged_meta = dict(orig_meta)
                merged_meta.update(meta)
                scored_candidates.append((score_rounded, chk, merged_meta))
            else:
                res_dict = dict(item)
                res_dict["original_retrieval_score"] = orig_sc
                res_dict["score"] = score_rounded
                res_dict["neural_score"] = round(sig_score, 4)
                res_dict["raw_logit"] = round(raw_logit, 4)
                existing_rscores = res_dict.get("reranking_scores") if isinstance(res_dict.get("reranking_scores"), dict) else {}
                res_dict["reranking_scores"] = {**existing_rscores, **meta}
                res_dict.update(meta)
                scored_candidates.append(res_dict)

        # Sort strictly by pure relevance score, breaking exact ties by original retrieval score (NEVER authority)
        if scored_candidates and isinstance(scored_candidates[0], tuple):
            scored_candidates.sort(
                key=lambda x: (x[0], float(x[2].get("original_retrieval_score", 0.0))),
                reverse=True,
            )
        else:
            scored_candidates.sort(
                key=lambda x: (float(x.get("score", 0.0)), float(x.get("original_retrieval_score", 0.0))),
                reverse=True,
            )

        reordered = scored_candidates[:top_k]
        batch_count = math.ceil(len(pairs) / self._batch_size)
        self._last_diagnostics = RerankerDiagnostics(
            backend=self.backend_name,
            model_name=self.model_name,
            model_revision=self.model_revision,
            device=self._active_device,
            inference_duration_ms=infer_duration_ms,
            candidate_count_in=len(candidates),
            candidate_count_out=len(reordered),
            batch_count=batch_count,
            batch_size=self._batch_size,
            max_length=eff_max_len,
            calibration_mode=eff_cal_mode,
            threshold_applied=thresh if allow_drop else None,
            drop_below_threshold=allow_drop,
            cpu_quantized=self._cpu_quantized,
            windowed_passages_count=windowed_count,
            deduplicated_input_count=len(deduped_candidates),
            concurrency_wait_ms=conc_wait_ms,
        )
        return reordered

    def _score_pairs_batched(
        self,
        pairs: List[Tuple[str, str]],
        t_start: Optional[float] = None,
        max_length: Optional[int] = None,
    ) -> List[float]:
        """Scores (query, passage_window) pairs in batches with timeout protection."""
        if self._engine_override is not None:
            return self._engine_override.score_pairs(pairs)

        eff_max_len = max_length or self._max_length
        scores: List[float] = []
        for i in range(0, len(pairs), self._batch_size):
            if t_start is not None and (time.time() - t_start) > self._timeout_seconds:
                raise RerankingTimeoutError(
                    f"Neural inference exceeded timeout ({self._timeout_seconds}s) before batch {i}"
                )
            batch = pairs[i : i + self._batch_size]
            scores.extend(self._score_batch(batch, max_length=eff_max_len))
        return scores

    def _score_batch(self, batch: List[Tuple[str, str]], max_length: Optional[int] = None) -> List[float]:
        """Scores a single batch via PyTorch Transformers or ONNX Runtime."""
        eff_max_len = max_length or self._max_length
        queries = [p[0] for p in batch]
        docs = [p[1] for p in batch]

        if NeuralCrossEncoderReranker._shared_model is not None:
            import torch

            tokenizer = NeuralCrossEncoderReranker._shared_tokenizer
            model = NeuralCrossEncoderReranker._shared_model
            inputs = tokenizer(
                queries,
                docs,
                padding=True,
                truncation=True,
                max_length=eff_max_len,
                return_tensors="pt",
            )
            device = next(model.parameters()).device
            inputs = {k: v.to(device) for k, v in inputs.items()}
            with torch.no_grad():
                logits = model(**inputs).logits
                if logits.dim() == 2 and logits.size(1) == 1:
                    return logits.squeeze(1).tolist()
                if logits.dim() == 2 and logits.size(1) > 1:
                    return logits[:, 1].tolist()
                if logits.dim() == 1:
                    return logits.tolist()
                return [float(row[0]) for row in logits.tolist()]

        if NeuralCrossEncoderReranker._shared_onnx_session is not None:
            session = NeuralCrossEncoderReranker._shared_onnx_session
            tokenizer = NeuralCrossEncoderReranker._shared_tokenizer
            encoded = tokenizer(
                queries,
                docs,
                padding=True,
                truncation=True,
                max_length=eff_max_len,
                return_tensors="np",
            )
            valid_names = {inp.name for inp in session.get_inputs()}
            input_feed = {k: v for k, v in encoded.items() if k in valid_names}
            logits = session.run(None, input_feed)[0]
            if len(logits.shape) == 2 and logits.shape[1] > 1:
                return [float(row[1]) for row in logits]
            if len(logits.shape) == 2:
                return [float(row[0]) for row in logits]
            return [float(x) for x in logits]

        raise ModelUnavailableError("No active model or ONNX session available for inference.")

    @classmethod
    def unload(cls) -> None:
        """Releases cached model, tokenizer, and ONNX session resources."""
        with cls._lock:
            cls._shared_model = None
            cls._shared_tokenizer = None
            cls._shared_onnx_session = None
            cls._shared_model_key = None
            logger.info("[NeuralReranker] Model resources released.")
