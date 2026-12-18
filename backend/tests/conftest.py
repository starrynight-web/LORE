import os
import shutil
import tempfile
from pathlib import Path
import pytest


_SESSION_QDRANT_DIR = None
_SESSION_MEDIA_DIR = None


def pytest_configure(config):
    """
    Runs BEFORE pytest collects or imports test modules so no import-time initialization
    can ever point to live e:/LORE/backend/qdrant_storage or e:/LORE/backend/media.
    """
    global _SESSION_QDRANT_DIR, _SESSION_MEDIA_DIR
    worker_id = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
    _SESSION_QDRANT_DIR = tempfile.mkdtemp(prefix=f"lore_pytest_qdrant_{worker_id}_{os.getpid()}_")
    _SESSION_MEDIA_DIR = tempfile.mkdtemp(prefix=f"lore_pytest_media_{worker_id}_{os.getpid()}_")
    os.environ["QDRANT_LOCAL_PATH"] = _SESSION_QDRANT_DIR
    os.environ["QDRANT_URL"] = ""
    os.environ["ALLOW_HASH_PROJECTION_FALLBACK"] = "True"
    try:
        from django.conf import settings
        settings.QDRANT_LOCAL_PATH = _SESSION_QDRANT_DIR
        settings.QDRANT_URL = ""
        settings.MEDIA_ROOT = Path(_SESSION_MEDIA_DIR)
        settings.ALLOW_HASH_PROJECTION_FALLBACK = True
        from apps.retrieval.vector_store import assert_test_vector_store_isolated
        assert_test_vector_store_isolated(_SESSION_QDRANT_DIR, qdrant_url="")
    except Exception:
        pass


def pytest_unconfigure(config):
    global _SESSION_QDRANT_DIR, _SESSION_MEDIA_DIR
    try:
        from apps.retrieval.vector_store import QdrantVectorStore, _VECTOR_STORE_REGISTRY
        if QdrantVectorStore._shared_client and hasattr(QdrantVectorStore._shared_client, "close"):
            QdrantVectorStore._shared_client.close()
        QdrantVectorStore._shared_client = None
        QdrantVectorStore._shared_client_target = None
        _VECTOR_STORE_REGISTRY.clear()
    except Exception:
        pass
    if _SESSION_QDRANT_DIR:
        shutil.rmtree(_SESSION_QDRANT_DIR, ignore_errors=True)
        _SESSION_QDRANT_DIR = None
    if _SESSION_MEDIA_DIR:
        shutil.rmtree(_SESSION_MEDIA_DIR, ignore_errors=True)
        _SESSION_MEDIA_DIR = None


@pytest.fixture(autouse=True)
def configure_test_environment(settings, tmp_path_factory):
    from apps.retrieval.vector_store import (
        QdrantVectorStore,
        _VECTOR_STORE_REGISTRY,
        assert_test_vector_store_isolated,
    )

    test_qdrant_dir = str(tmp_path_factory.mktemp("qdrant_isolated"))
    test_media_dir = tmp_path_factory.mktemp("media_isolated")
    assert_test_vector_store_isolated(test_qdrant_dir, qdrant_url="")

    settings.ALLOW_HASH_PROJECTION_FALLBACK = True
    os.environ["ALLOW_HASH_PROJECTION_FALLBACK"] = "True"
    settings.QDRANT_URL = ""
    settings.QDRANT_LOCAL_PATH = test_qdrant_dir
    settings.MEDIA_ROOT = test_media_dir
    os.environ["QDRANT_LOCAL_PATH"] = test_qdrant_dir

    # Close any prior client and reset registry so every test starts in clean isolation
    with QdrantVectorStore._client_lock:
        if QdrantVectorStore._shared_client and hasattr(QdrantVectorStore._shared_client, "close"):
            try:
                QdrantVectorStore._shared_client.close()
            except Exception:
                pass
        QdrantVectorStore._shared_client = None
        QdrantVectorStore._shared_client_target = None
        QdrantVectorStore._client_fingerprints.clear()
        QdrantVectorStore._known_collections.clear()
        _VECTOR_STORE_REGISTRY.clear()

    yield

    with QdrantVectorStore._client_lock:
        if QdrantVectorStore._shared_client and hasattr(QdrantVectorStore._shared_client, "close"):
            try:
                QdrantVectorStore._shared_client.close()
            except Exception:
                pass
        QdrantVectorStore._shared_client = None
        QdrantVectorStore._shared_client_target = None
        QdrantVectorStore._client_fingerprints.clear()
        QdrantVectorStore._known_collections.clear()
        _VECTOR_STORE_REGISTRY.clear()
    shutil.rmtree(test_qdrant_dir, ignore_errors=True)
