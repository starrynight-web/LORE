"""
Comprehensive Tests for Embedding Integrity, Reliability, Compatibility, and Semantic Quality.

Covers every required failure mode & quality guarantee:
- Zero vectors, NaN, Infinity, unnormalized, and dimension mismatches
- Provider unavailable & explicit degraded fallback visibility (logs, health, telemetry, readiness API)
- Partial batch failures
- Model switching & cache invalidation
- Mixed-model index rejection & controlled reindex recovery (QdrantVectorStore + PGVectorStore)
- Bengali, English, mixed-language queries, and NFC Unicode equivalence
- Empty / whitespace-only text rejection
- Very long text (> max_seq_length) window-pooling semantic preservation vs raw truncation
- Bounded LRU cache & multi-threaded concurrency
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import math
from pathlib import Path
import unicodedata
from unittest.mock import patch
import uuid

import pytest
from django.conf import settings
from django.test import override_settings
from rest_framework.test import APIClient

from apps.governance.telemetry import TelemetryService
from apps.identity.models import Organization
from apps.ingestion.quality import DocumentQualityService
from apps.knowledge.models import DocumentChunk
from apps.retrieval.embeddings import (
    DEFAULT_EMBEDDING_DIM,
    EmbeddingCompatibilityError,
    EmbeddingConfigurationError,
    EmbeddingFingerprint,
    EmbeddingIntegrityError,
    EmbeddingProviderError,
    HashProjectionEmbeddingAdapter,
    SentenceTransformerEmbeddingAdapter,
    get_embedding_adapter,
    get_embedding_health,
    prepare_embedding_text,
    reset_embedding_adapter,
    validate_embedding_batch,
    validate_embedding_configuration,
    validate_embedding_vector,
)
from apps.retrieval.resilience import qdrant_circuit_breaker
from apps.retrieval.services import HybridRetrievalService
from apps.retrieval.vector_store import PGVectorStore, QdrantVectorStore
from apps.sources.models import DocumentVersion, SourceDocument
from apps.workspaces.models import Workspace


def _unit_vec(seed_idx: int = 0, dim: int = 384) -> list[float]:
    v = [0.0] * dim
    v[seed_idx % dim] = 1.0
    return v


@pytest.fixture(autouse=True)
def _clean_embedding_state():
    reset_embedding_adapter()
    qdrant_circuit_breaker.reset()
    yield
    reset_embedding_adapter()
    qdrant_circuit_breaker.reset()


def test_rejects_zero_nan_infinity_dimension_and_unnormalized_vectors(tmp_path: Path):
    # 1. Zero vector
    with pytest.raises(EmbeddingIntegrityError, match="Zero or degenerate norm"):
        validate_embedding_vector([0.0] * 384)

    # 2. NaN vector
    nan_vec = [0.0] * 384
    nan_vec[0] = float("nan")
    with pytest.raises(EmbeddingIntegrityError, match="Non-finite"):
        validate_embedding_vector(nan_vec)

    # 3. Infinity / -Infinity vectors
    inf_vec = [0.0] * 384
    inf_vec[5] = float("inf")
    with pytest.raises(EmbeddingIntegrityError, match="Non-finite"):
        validate_embedding_vector(inf_vec)

    ninf_vec = [0.0] * 384
    ninf_vec[5] = float("-inf")
    with pytest.raises(EmbeddingIntegrityError, match="Non-finite"):
        validate_embedding_vector(ninf_vec)

    # 4. Dimension mismatch
    with pytest.raises(EmbeddingIntegrityError, match="dimension: expected 384, got 128"):
        validate_embedding_vector(_unit_vec(0, dim=128), expected_dim=384)

    # 5. Unnormalized vector
    with pytest.raises(EmbeddingIntegrityError, match="Unnormalized"):
        validate_embedding_vector([3.0] + [0.0] * 383, expected_dim=384)

    # 6. Vector store refuses invalid query vectors and upserts cleanly
    orig_shared = QdrantVectorStore._shared_client
    QdrantVectorStore._shared_client = None
    try:
        with override_settings(QDRANT_LOCAL_PATH=str(tmp_path / "qdrant_invalid"), QDRANT_URL=""):
            store = QdrantVectorStore(vector_dim=384)
            try:
                for bad in ([0.0] * 384, nan_vec, inf_vec, _unit_vec(0, dim=64)):
                    with pytest.raises(EmbeddingIntegrityError):
                        store.search("lore_chunks", bad)
                    with pytest.raises(EmbeddingIntegrityError):
                        store.upsert_chunks("lore_chunks", [bad], [{"document_id": "d1"}], [str(uuid.uuid4())])
            finally:
                if store.client:
                    store.client.close()
    finally:
        QdrantVectorStore._shared_client = orig_shared


def test_empty_text_rejected_never_returns_zero_vector():
    for empty_val in ("", "   ", "\n\t  \r", "\x00\x01"):
        with pytest.raises(EmbeddingIntegrityError, match="empty"):
            prepare_embedding_text(empty_val)

    hash_adapter = HashProjectionEmbeddingAdapter()
    with pytest.raises(EmbeddingIntegrityError, match="empty"):
        hash_adapter.embed_text("   \n ")

    adapter = get_embedding_adapter()
    with pytest.raises(EmbeddingIntegrityError, match="empty"):
        adapter.embed_text("")
    with pytest.raises(EmbeddingIntegrityError, match="empty"):
        adapter.embed_batch(["valid sentence", "   "])


def test_runtime_provider_failure_raises_never_returns_zero_vector():
    adapter = get_embedding_adapter()
    with patch.object(adapter, "_model_encode", side_effect=RuntimeError("CUDA out of memory")):
        with pytest.raises(EmbeddingProviderError, match="CUDA out of memory"):
            adapter.embed_text("valid test input that exceeds cache " + uuid.uuid4().hex)

    # Partial batch failure: 3 inputs, mock returns only 2 vectors -> rejected
    with patch.object(adapter, "_model_encode", return_value=[_unit_vec(0), _unit_vec(1)]):
        with pytest.raises(EmbeddingIntegrityError, match="expected 3 vectors, got 2"):
            adapter.embed_batch(
                [f"unique batch item a {uuid.uuid4().hex}", f"unique batch item b {uuid.uuid4().hex}", f"unique batch item c {uuid.uuid4().hex}"]
            )

    # Partial batch failure: item #2 returns NaN -> rejected
    bad_nan = [0.0] * 384
    bad_nan[2] = float("nan")
    with patch.object(adapter, "_model_encode", return_value=[_unit_vec(0), bad_nan]):
        with pytest.raises(EmbeddingIntegrityError, match="Non-finite"):
            adapter.embed_batch([f"clean item {uuid.uuid4().hex}", f"corrupt item {uuid.uuid4().hex}"])

    health = get_embedding_health()
    assert health["metrics"]["total_provider_failures"] >= 1
    assert health["metrics"]["total_validation_rejections"] >= 1


@pytest.mark.django_db
def test_provider_unavailable_fallback_visibility_and_retrieval_degradation(tmp_path: Path):
    # 1. Fail closed when ALLOW_HASH_PROJECTION_FALLBACK=False
    with patch.object(SentenceTransformerEmbeddingAdapter, "_load_model", side_effect=RuntimeError("weights missing")):
        with override_settings(EMBEDDING_PROVIDER="sentence-transformers", ALLOW_HASH_PROJECTION_FALLBACK=False):
            reset_embedding_adapter()
            with pytest.raises(EmbeddingConfigurationError):
                get_embedding_adapter()
            health_unavail = get_embedding_health()
            assert health_unavail["status"] == "unavailable"
            assert health_unavail["is_healthy"] is False

            from rest_framework.test import APIRequestFactory
            from lore_enterprise.urls import readiness_check

            orig_shared = QdrantVectorStore._shared_client
            QdrantVectorStore._shared_client = None
            try:
                with override_settings(QDRANT_LOCAL_PATH=str(tmp_path / "qdrant_unavail"), QDRANT_URL=""):
                    factory = APIRequestFactory()
                    resp = readiness_check(factory.get("/api/v1/health/ready/"))
                    assert resp.status_code == 503
                    assert resp.data["dependencies"]["embedding_service"] == "unavailable"
            finally:
                if QdrantVectorStore._shared_client:
                    try:
                        QdrantVectorStore._shared_client.close()
                    except Exception:
                        pass
                QdrantVectorStore._shared_client = orig_shared

    # 2. Explicit visible degradation when ALLOW_HASH_PROJECTION_FALLBACK=True
    with patch.object(SentenceTransformerEmbeddingAdapter, "_load_model", side_effect=RuntimeError("offline weights")):
        with override_settings(EMBEDDING_PROVIDER="sentence-transformers", ALLOW_HASH_PROJECTION_FALLBACK=True):
            reset_embedding_adapter()
            fb = get_embedding_adapter()
            assert isinstance(fb, HashProjectionEmbeddingAdapter)
            assert fb.is_fallback is True
            assert fb.status == "degraded"

            snap = TelemetryService.get_telemetry_snapshot()
            assert snap["embedding_health"]["status"] == "degraded"
            assert snap["embedding_health"]["is_fallback"] is True
            assert snap["slo_compliance"]["status"] == "DEGRADED"

            orig_shared = QdrantVectorStore._shared_client
            QdrantVectorStore._shared_client = None
            try:
                with override_settings(QDRANT_LOCAL_PATH=str(tmp_path / "qdrant_ready"), QDRANT_URL=""):
                    client = APIClient()
                    ready_resp = client.get("/api/v1/health/ready/")
                    assert ready_resp.status_code == 200
                    data = ready_resp.json()
                    assert data["status"] == "degraded"
                    assert data["dependencies"]["embedding_service"] == "degraded"
            finally:
                QdrantVectorStore._shared_client = orig_shared

    # 3. Runtime retrieval query embedding error degrades cleanly to lexical fallback (never 500 or zero vector)
    reset_embedding_adapter()
    org = Organization.objects.create(name="Embed Org", slug=f"emb-org-{uuid.uuid4().hex[:6]}")
    ws = Workspace.objects.create(organization=org, name="Embed WS", slug=f"emb-ws-{uuid.uuid4().hex[:6]}")
    doc = SourceDocument.objects.create(
        organization=org,
        workspace=ws,
        title="DOC-EMB — Fallback Policy",
        original_filename="doc.txt",
        mime_type="text/plain",
        file_size=120,
        file_hash="abc",
        status="ready",
    )
    ver = DocumentVersion.objects.create(document=doc, version_number=1, file_hash="abc")
    DocumentChunk.objects.create(
        organization=org,
        workspace=ws,
        document=doc,
        document_version=ver,
        chunk_index=0,
        text="Data retention mandate requires 365 days immutable storage in KMS vault.",
        contextual_header="DOC-EMB > Retention",
    )

    orig_shared = QdrantVectorStore._shared_client
    QdrantVectorStore._shared_client = None
    try:
        with override_settings(QDRANT_LOCAL_PATH=str(tmp_path / "qdrant_ret_deg"), QDRANT_URL=""):
            vstore = QdrantVectorStore(vector_dim=384)
            try:
                embedder = get_embedding_adapter()
                service = HybridRetrievalService(vector_store=vstore, embedder=embedder)
                with patch.object(embedder, "embed_text", side_effect=EmbeddingProviderError("encoder crashed")):
                    hits = service.search(
                        query="retention 365 days immutable storage",
                        workspace_id=str(ws.id),
                        organization_id=str(org.id),
                    )
                assert len(hits) == 1
                assert service.last_diagnostics["embedding_degraded"] is True
                assert service.last_diagnostics["embedding_status"] == "degraded"
                assert service.last_diagnostics["retrieval_mode"] == "degraded_lexical_only"
                assert "encoder crashed" in service.last_diagnostics["embedding_degradation_reason"]
            finally:
                if vstore.client:
                    vstore.client.close()
    finally:
        QdrantVectorStore._shared_client = orig_shared


@pytest.mark.django_db
def test_mixed_model_index_rejected_and_reindex_recovers(tmp_path: Path):
    fp_model_a = EmbeddingFingerprint(
        provider="sentence-transformers",
        model_name="all-MiniLM-L6-v2",
        model_revision="rev-a1",
        dimensions=384,
    ).to_dict()
    fp_model_b = EmbeddingFingerprint(
        provider="sentence-transformers",
        model_name="different-384-model",
        model_revision="rev-b2",
        dimensions=384,
    ).to_dict()
    fp_hash = EmbeddingFingerprint(
        provider="hash_projection",
        model_name="ngram-md5-proj-384",
        model_revision="v2-nfc",
        dimensions=384,
    ).to_dict()

    # 1. QdrantVectorStore fingerprint enforcement
    orig_shared = QdrantVectorStore._shared_client
    QdrantVectorStore._shared_client = None
    try:
        with override_settings(QDRANT_LOCAL_PATH=str(tmp_path / "qdrant_fp"), QDRANT_URL=""):
            store = QdrantVectorStore(vector_dim=384)
            try:
                pid = str(uuid.uuid4())
                store.upsert_chunks(
                    "lore_chunks",
                    [_unit_vec(0)],
                    [{"chunk_id": pid, "document_id": "doc-a", "workspace_id": "ws1", "organization_id": "org1"}],
                    [pid],
                    embedding_fingerprint=fp_model_a,
                )
                assert store.get_collection_fingerprint("lore_chunks")["model_name"] == "all-MiniLM-L6-v2"

                # Reject upsert from different model even with identical 384 dimension
                with pytest.raises(EmbeddingCompatibilityError, match="model_name mismatch"):
                    store.upsert_chunks(
                        "lore_chunks",
                        [_unit_vec(1)],
                        [{"chunk_id": pid, "document_id": "doc-b"}],
                        [str(uuid.uuid4())],
                        embedding_fingerprint=fp_model_b,
                    )

                # Reject hash fallback mixing into neural collection
                with pytest.raises(EmbeddingCompatibilityError, match="provider mismatch"):
                    store.search(
                        "lore_chunks",
                        _unit_vec(0),
                        embedding_fingerprint=fp_hash,
                    )

                # HybridRetrievalService handles index mismatch via lexical fallback WITHOUT opening Qdrant breaker
                service = HybridRetrievalService(vector_store=store, embedder=HashProjectionEmbeddingAdapter())
                qdrant_circuit_breaker.reset()
                service.search(
                    query="policy compliance",
                    workspace_id=str(uuid.uuid4()),
                    organization_id=str(uuid.uuid4()),
                )
                assert service.last_diagnostics["embedding_status"] == "incompatible_index"
                assert service.last_diagnostics["embedding_degraded"] is True
                assert qdrant_circuit_breaker.state.value == "CLOSED"

                # Controlled reindex clears & switches collection cleanly
                store.recreate_collection_for_reindex("lore_chunks", vector_dim=384, embedding_fingerprint=fp_model_b)
                pid2 = str(uuid.uuid4())
                store.upsert_chunks(
                    "lore_chunks",
                    [_unit_vec(2)],
                    [{"chunk_id": pid2, "document_id": "doc-b"}],
                    [pid2],
                    embedding_fingerprint=fp_model_b,
                )
                hits = store.search("lore_chunks", _unit_vec(2), embedding_fingerprint=fp_model_b)
                assert len(hits) == 1
                assert hits[0]["payload"]["embedding_model"] == "different-384-model"
            finally:
                if store.client:
                    store.client.close()
    finally:
        QdrantVectorStore._shared_client = orig_shared

    # 2. PGVectorStore parity enforcement
    pg = PGVectorStore(vector_dim=384)
    pg_pid = str(uuid.uuid4())
    pg.upsert_chunks(
        "pg_eval_coll",
        [_unit_vec(3)],
        [{"document_id": "d1", "workspace_id": "w1", "organization_id": "o1"}],
        [pg_pid],
        embedding_fingerprint=fp_model_a,
    )
    with pytest.raises(EmbeddingCompatibilityError, match="model_name mismatch"):
        pg.search("pg_eval_coll", _unit_vec(3), embedding_fingerprint=fp_model_b)


def test_model_switching_and_cache_invalidation():
    # Switching model name/revision in settings must NOT return stale _model_instance
    h1 = DocumentQualityService.compute_chunk_content_hash(
        "Sample text", "Header", "all-MiniLM-L6-v2", 384, provider="sentence-transformers", model_revision="rev1"
    )
    h2 = DocumentQualityService.compute_chunk_content_hash(
        "Sample text", "Header", "all-MiniLM-L6-v2", 384, provider="sentence-transformers", model_revision="rev2"
    )
    h3 = DocumentQualityService.compute_chunk_content_hash(
        "Sample text", "Header", "paraphrase-multilingual-MiniLM-L12-v2", 384, provider="sentence-transformers", model_revision="rev1"
    )
    assert h1 != h2
    assert h1 != h3

    # Verify adapter factory reacts dynamically when configuration changes (no manual reset needed)
    with override_settings(EMBEDDING_PROVIDER="hash_projection"):
        a1 = get_embedding_adapter()
        assert isinstance(a1, HashProjectionEmbeddingAdapter)
    with override_settings(EMBEDDING_PROVIDER="sentence-transformers", EMBEDDING_MODEL_NAME="all-MiniLM-L6-v2"):
        a2 = get_embedding_adapter()
        assert isinstance(a2, SentenceTransformerEmbeddingAdapter)
        diag = validate_embedding_configuration()
        assert diag["compatible"] is True
        assert diag["dimension"] == 384


def test_bengali_english_mixed_unicode_and_long_text_window_pooling():
    adapter = get_embedding_adapter()

    # 1. NFC vs NFD decomposed Bengali produces identical vectors
    bn_nfc = unicodedata.normalize("NFC", "গ্রাহকের ব্যক্তিগত তথ্য ইউরোপীয় ফ্রাঙ্কফুর্ট সার্ভারে AES-256 এনক্রিপশনে সংরক্ষণ বাধ্যতামূলক।")
    bn_nfd = unicodedata.normalize("NFD", bn_nfc)
    assert bn_nfc != bn_nfd  # Distinct raw codepoint sequences before NFC normalization

    v_nfc = adapter.embed_text(bn_nfc)
    v_nfd = adapter.embed_text(bn_nfd)
    assert all(math.isfinite(x) for x in v_nfc)
    assert abs(math.sqrt(sum(x * x for x in v_nfc)) - 1.0) < 0.01
    cos_bn = sum(a * b for a, b in zip(v_nfc, v_nfd))
    assert cos_bn == pytest.approx(1.0, abs=1e-6)

    # 2. Mixed Bengali-English & pure English encode cleanly to unit vectors
    mixed = "সকল production workspace এর SCIM 2.0 এবং RBAC permission অডিট প্রতি ৯০ দিনে সম্পন্ন করতে হবে।"
    en = "TLS 1.3 and SSE-KMS AES-256 encryption are mandatory for customer PII."
    batch_vecs = adapter.embed_batch([bn_nfc, mixed, en])
    assert len(batch_vecs) == 3
    for bv in batch_vecs:
        assert len(bv) == 384
        assert abs(math.sqrt(sum(x * x for x in bv)) - 1.0) < 0.01

    # Hash fallback also handles non-ASCII Bengali safely without collapsing to zero norm
    hash_vecs = HashProjectionEmbeddingAdapter().embed_batch([bn_nfc, mixed, en])
    for hv in hash_vecs:
        assert abs(math.sqrt(sum(x * x for x in hv)) - 1.0) < 0.01

    # 3. Very long text (> max_seq_length=256): overlapping window pooling preserves tail concepts!
    filler = " ".join(["General corporate facilities guidelines cover conference room scheduling and badge printing."] * 40)
    tail_clause = " MANDATORY CRYPTOGRAPHIC OVERRIDE CODE ZEBRA-7749: Cold storage private keys require triple-custody HSM quorum."
    long_doc = filler + tail_clause

    v_long_pooled = adapter.embed_text(long_doc)
    v_tail_query = adapter.embed_text("What requires triple-custody HSM quorum under code ZEBRA-7749?")
    # Compare against un-windowed direct 256-token truncation
    raw_truncated = adapter.model.encode(long_doc, convert_to_numpy=True, normalize_embeddings=True).tolist()

    sim_pooled = sum(a * b for a, b in zip(v_long_pooled, v_tail_query))
    sim_truncated = sum(a * b for a, b in zip(raw_truncated, v_tail_query))
    assert abs(math.sqrt(sum(x * x for x in v_long_pooled)) - 1.0) < 0.01
    assert sim_pooled > sim_truncated


def test_embedding_cache_and_concurrent_threads():
    reset_embedding_adapter()
    adapter = get_embedding_adapter()
    sample = f"Deterministic concurrency probe query {uuid.uuid4().hex}"

    first = adapter.embed_text(sample)
    second = adapter.embed_text(sample)
    assert first == second
    assert get_embedding_health()["metrics"]["cache_hits"] >= 1

    inputs = [f"Concurrent policy clause #{i} security token rotation." for i in range(12)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        vecs = list(pool.map(adapter.embed_text, inputs))
    assert len(vecs) == 12
    for v in vecs:
        assert len(v) == 384
        assert abs(math.sqrt(sum(x * x for x in v)) - 1.0) < 0.01
