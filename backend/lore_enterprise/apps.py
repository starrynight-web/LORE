import os
import sys
import threading
import logging
from django.apps import AppConfig

logger = logging.getLogger(__name__)


class LoreEnterpriseConfig(AppConfig):
    name = 'lore_enterprise'
    verbose_name = 'LORE Enterprise Core'

    def ready(self):
        # Register system checks
        from . import checks  # noqa: F401

        # Configure SQLite WAL mode and busy timeout for concurrent Celery + Django + MCP access
        from django.db.backends.signals import connection_created

        def _configure_sqlite_pragmas(sender, connection, **kwargs):
            if getattr(connection, 'vendor', None) == 'sqlite':
                db_name = str(connection.settings_dict.get('NAME', '') or '')
                if db_name and db_name != ':memory:' and not db_name.startswith('file::memory:'):
                    try:
                        with connection.cursor() as cursor:
                            cursor.execute('PRAGMA journal_mode=WAL;')
                            cursor.execute('PRAGMA synchronous=NORMAL;')
                            cursor.execute('PRAGMA busy_timeout=30000;')
                    except Exception:
                        pass

        connection_created.connect(_configure_sqlite_pragmas, dispatch_uid='lore_sqlite_wal_pragmas')

        # Skip warming during management commands or helper services (e.g., Qdrant bridge)
        skip_commands = {'makemigrations', 'migrate', 'collectstatic', 'showmigrations', 'sqlmigrate', 'dumpdata', 'loaddata'}
        if (
            any(cmd in sys.argv for cmd in skip_commands)
            or os.environ.get('LORE_DISABLE_PREWARM', '').lower() in ('1', 'true', 'yes')
            or os.environ.get('LORE_LOCAL_QDRANT_BRIDGE_OWNED') == '1'
        ):
            return

        def _prewarm_subsystems():
            try:
                from apps.knowledge.graph_adapters import get_graph_adapter
                get_graph_adapter("kuzu")
                logger.info("[PreWarm] KùzuDB connection pool pre-warmed successfully.")
            except Exception as e:
                logger.debug(f"[PreWarm] KùzuDB pre-warm skipped/handled: {e}")

            try:
                from apps.retrieval.embeddings import get_embedding_adapter
                adapter = get_embedding_adapter()
                if hasattr(adapter, 'embed_text'):
                    adapter.embed_text("LORE warm-up query")
                logger.info("[PreWarm] Local embedding model pre-warmed successfully.")
            except Exception as e:
                logger.debug(f"[PreWarm] Embedding pre-warm skipped/handled: {e}")

            try:
                from django.conf import settings
                if getattr(settings, 'RERANKER_BACKEND', 'heuristic') == 'neural' or getattr(settings, 'RERANKER_FORCE_CPU_NEURAL', False):
                    from apps.retrieval.reranking.neural import NeuralCrossEncoderReranker
                    reranker = NeuralCrossEncoderReranker()
                    reranker._ensure_loaded()
                    logger.info("[PreWarm] Neural cross-encoder reranker pre-warmed successfully.")
            except Exception as e:
                logger.debug(f"[PreWarm] Neural reranker pre-warm skipped/handled: {e}")

        warm_thread = threading.Thread(target=_prewarm_subsystems, daemon=True, name="lore_prewarm_thread")
        warm_thread.start()
