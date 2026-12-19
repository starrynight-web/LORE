import os
import sys
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

# Explicitly disable LangSmith tracing and egress (Non-Negotiable Invariant #1)
os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGSMITH_TRACING", "false")
LANGCHAIN_TRACING_V2 = "false"
LANGSMITH_TRACING = "false"

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get('DEBUG', 'True').lower() in ('true', '1', 'yes')

SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'lore-enterprise-dev-secret-key-insecure-only-for-dev'
    else:
        raise ImproperlyConfigured("SECRET_KEY environment variable is required in production.")

raw_allowed_hosts = os.environ.get('ALLOWED_HOSTS', '*')
ALLOWED_HOSTS = [h.strip() for h in raw_allowed_hosts.split(',') if h.strip()] if raw_allowed_hosts != '*' else ['*']

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Third party apps
    'rest_framework',
    'rest_framework.authtoken',
    'corsheaders',
    
    # LORE Enterprise domain apps
    'lore_enterprise.apps.LoreEnterpriseConfig',
    'apps.identity',
    'apps.workspaces',
    'apps.sources',
    'apps.ingestion',
    'apps.knowledge',
    'apps.retrieval',
    'apps.governance',
    'apps.decisions',
    'apps.audit',
    'apps.subscriptions',
    'apps.docs',
    'apps.connect',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'lore_enterprise.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'lore_enterprise.wsgi.application'
ASGI_APPLICATION = 'lore_enterprise.asgi.application'

from typing import Any

# Database: PostgreSQL with fallback to SQLite for local standalone development
_sqlite_default = os.environ.get('LORE_SQLITE_DB_PATH') or str(BASE_DIR / 'db.sqlite3')
DATABASE_URL = os.environ.get('DATABASE_URL', '')
if DATABASE_URL.startswith('sqlite:///'):
    _sqlite_default = DATABASE_URL[len('sqlite:///'):]

DATABASES: dict[str, Any] = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': _sqlite_default,
        'OPTIONS': {
            'timeout': 30,
        },
    }
}

if DATABASE_URL and DATABASE_URL.startswith('postgres'):
    import dj_database_url
    DATABASES['default'] = dj_database_url.parse(DATABASE_URL)

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = Path(os.environ.get('LORE_MEDIA_ROOT', str(BASE_DIR / 'media')))

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# REST Framework & Authentication Boundaries (Requirement 10)
# In development (DEBUG=True), GUEST_MODE defaults to True for sandbox exploration.
# In production (DEBUG=False), GUEST_MODE defaults strictly to False to eliminate unauthorized admin elevation.
if DEBUG:
    GUEST_MODE_ENABLED = os.environ.get('GUEST_MODE_ENABLED', 'True').lower() in ('true', '1', 'yes')
else:
    GUEST_MODE_ENABLED = os.environ.get('GUEST_MODE_ENABLED', 'False').lower() in ('true', '1', 'yes')
    if GUEST_MODE_ENABLED:
        raise ImproperlyConfigured("GUEST_MODE_ENABLED cannot be True in production (DEBUG=False). Authentication shortcut is prohibited.")

DEFAULT_AUTH_CLASSES = [
    'rest_framework.authentication.TokenAuthentication',
    'rest_framework.authentication.SessionAuthentication',
]
if GUEST_MODE_ENABLED:
    DEFAULT_AUTH_CLASSES.append('apps.identity.authentication.GuestModeAuthentication')

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': DEFAULT_AUTH_CLASSES,
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '60/minute',
        'user': '1200/minute',
    },
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
}

# CORS Configuration
raw_cors = os.environ.get('CORS_ALLOWED_ORIGINS')
if raw_cors:
    CORS_ALLOWED_ORIGINS = [o.strip() for o in raw_cors.split(',') if o.strip()]
    CORS_ALLOW_ALL_ORIGINS = False
else:
    if DEBUG:
        CORS_ALLOW_ALL_ORIGINS = True  # Safe dev fallback
    else:
        CORS_ALLOW_ALL_ORIGINS = False
        raise ImproperlyConfigured("CORS_ALLOWED_ORIGINS must be explicitly configured when running in production (DEBUG=False).")
from corsheaders.defaults import default_headers

CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = list(default_headers) + [
    'x-judge-passkey',
    'x-admin-key',
    'x-workspace-id',
    'x-organization-id',
    'x-ingestion-llm-key',
]

# Production Security Headers & Cookies (Requirement 10)
if not DEBUG:
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SECURE = True
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'

# Embedding & Retrieval Engine Configuration
# Providers: 'sentence-transformers' (default local semantic), 'openai', 'test-projection'
EMBEDDING_PROVIDER = os.environ.get('EMBEDDING_PROVIDER', 'sentence-transformers')
EMBEDDING_MODEL_NAME = os.environ.get('EMBEDDING_MODEL_NAME', 'all-MiniLM-L6-v2')
EMBEDDING_MODEL_REVISION = os.environ.get('EMBEDDING_MODEL_REVISION', '')
EMBEDDING_DEVICE = os.environ.get('EMBEDDING_DEVICE', 'auto')
EMBEDDING_BATCH_SIZE = max(1, int(os.environ.get('EMBEDDING_BATCH_SIZE', '32')))
EMBEDDING_CACHE_MAX_SIZE = max(0, int(os.environ.get('EMBEDDING_CACHE_MAX_SIZE', '1024')))
ALLOW_HASH_PROJECTION_FALLBACK = os.environ.get('ALLOW_HASH_PROJECTION_FALLBACK', 'False').lower() in ('true', '1', 'yes')
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY', '')
OPENAI_BASE_URL = os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1')
OLLAMA_BASE_URL = os.environ.get('OLLAMA_BASE_URL', 'http://localhost:11434')

# SaaS Subscriptions & Billing Configuration
STRIPE_SECRET_KEY = os.environ.get('STRIPE_SECRET_KEY', '')
STRIPE_WEBHOOK_SECRET = os.environ.get('STRIPE_WEBHOOK_SECRET', '')
STRIPE_PUBLISHABLE_KEY = os.environ.get('STRIPE_PUBLISHABLE_KEY', '')
BILLING_ENABLED = os.environ.get('BILLING_ENABLED', 'False').lower() in ('true', '1', 'yes')

# Celery Configuration
CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', 'redis://localhost:6379/0')
CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = 'UTC'

_IS_EXPLICIT_TEST_RUNTIME = (
    'pytest' in sys.modules
    or bool(os.environ.get('PYTEST_CURRENT_TEST'))
    or any(arg == 'test' or 'pytest' in str(arg).lower() for arg in sys.argv[:3])
)
_RAW_CELERY_EAGER = os.environ.get('CELERY_ALWAYS_EAGER')
if not DEBUG and not _IS_EXPLICIT_TEST_RUNTIME:
    if _RAW_CELERY_EAGER is not None and _RAW_CELERY_EAGER.lower() in ('true', '1', 'yes'):
        raise ImproperlyConfigured(
            "CELERY_ALWAYS_EAGER cannot be True in production (DEBUG=False). "
            "Configure Redis and Celery workers for asynchronous ingestion."
        )
    CELERY_TASK_ALWAYS_EAGER = False
elif _RAW_CELERY_EAGER is not None:
    CELERY_TASK_ALWAYS_EAGER = _RAW_CELERY_EAGER.lower() in ('true', '1', 'yes')
else:
    # Default to eager ONLY in explicit test runs; normal runtime uses async Celery dispatch
    CELERY_TASK_ALWAYS_EAGER = bool(_IS_EXPLICIT_TEST_RUNTIME)
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_TIME_LIMIT = int(os.environ.get('CELERY_TASK_TIME_LIMIT', '2100'))
CELERY_TASK_SOFT_TIME_LIMIT = int(os.environ.get('CELERY_TASK_SOFT_TIME_LIMIT', '1800'))
CELERY_WORKER_PREFETCH_MULTIPLIER = int(os.environ.get('CELERY_WORKER_PREFETCH_MULTIPLIER', '1'))

# Ingestion Batch & Workload Queue Separation
INGESTION_MAX_BATCH_FILES = int(os.environ.get('INGESTION_MAX_BATCH_FILES', '100'))
INGESTION_MAX_FILE_SIZE_BYTES = int(os.environ.get('INGESTION_MAX_FILE_SIZE_BYTES', str(50 * 1024 * 1024)))
DATA_UPLOAD_MAX_NUMBER_FILES = max(INGESTION_MAX_BATCH_FILES + 25, int(os.environ.get('DATA_UPLOAD_MAX_NUMBER_FILES', '128')))
DATA_UPLOAD_MAX_MEMORY_SIZE = int(os.environ.get('DATA_UPLOAD_MAX_MEMORY_SIZE', str(200 * 1024 * 1024)))  # 200 MB
FILE_UPLOAD_MAX_MEMORY_SIZE = int(os.environ.get('FILE_UPLOAD_MAX_MEMORY_SIZE', str(200 * 1024 * 1024)))   # 200 MB
INGESTION_VISUAL_QUEUE = os.environ.get('INGESTION_VISUAL_QUEUE', 'ingestion_visual')
INGESTION_LIGHTWEIGHT_QUEUE = os.environ.get('INGESTION_LIGHTWEIGHT_QUEUE', 'ingestion_light')
# Conservative visual worker concurrency default (1) for 16 GB RAM CPU-only deployment;
# benchmark workloads before raising INGESTION_VISUAL_MAX_CONCURRENCY.
INGESTION_VISUAL_MAX_CONCURRENCY = max(1, int(os.environ.get('INGESTION_VISUAL_MAX_CONCURRENCY', '1')))
INGESTION_LIGHTWEIGHT_MAX_CONCURRENCY = max(1, int(os.environ.get('INGESTION_LIGHTWEIGHT_MAX_CONCURRENCY', '8')))
INGESTION_STALE_JOB_TIMEOUT_SECONDS = max(30, int(os.environ.get('INGESTION_STALE_JOB_TIMEOUT_SECONDS', '300')))

# Visual Extraction CPU-Only / 16 GB RAM Resource Bounds
VISUAL_PDF_DPI = max(72, min(600, int(os.environ.get('VISUAL_PDF_DPI', '300'))))
VISUAL_MAX_RENDER_PIXELS = max(250_000, int(os.environ.get('VISUAL_MAX_RENDER_PIXELS', '12000000')))
VISUAL_CPU_THREADS = max(1, int(os.environ.get('VISUAL_CPU_THREADS', '2')))
OPENCV_CPU_THREADS = max(0, int(os.environ.get('OPENCV_CPU_THREADS', '2')))
TESSERACT_OMP_THREAD_LIMIT = max(1, int(os.environ.get('TESSERACT_OMP_THREAD_LIMIT', '1')))
CELERY_TASK_DEFAULT_QUEUE = INGESTION_LIGHTWEIGHT_QUEUE
CELERY_TASK_ROUTES = {
    'apps.ingestion.tasks.process_visual_document_job': {'queue': INGESTION_VISUAL_QUEUE},
    'apps.ingestion.tasks.process_lightweight_document_job': {'queue': INGESTION_LIGHTWEIGHT_QUEUE},
    'apps.ingestion.tasks.dispatch_ingestion_batch_task': {'queue': INGESTION_LIGHTWEIGHT_QUEUE},
    'apps.ingestion.tasks.recover_stalled_ingestion_jobs_task': {'queue': INGESTION_LIGHTWEIGHT_QUEUE},
}

# Qdrant Vector Engine Configuration
QDRANT_URL = os.environ.get('QDRANT_URL', '')
QDRANT_API_KEY = os.environ.get('QDRANT_API_KEY', '')
QDRANT_LOCAL_PATH = os.environ.get('QDRANT_LOCAL_PATH', str(BASE_DIR / 'qdrant_storage'))
LORE_LOCAL_QDRANT_BRIDGE_URL = os.environ.get('LORE_LOCAL_QDRANT_BRIDGE_URL', '')
LORE_LOCAL_QDRANT_BRIDGE_TOKEN = os.environ.get('LORE_LOCAL_QDRANT_BRIDGE_TOKEN', '')

# OCR & Tesseract Binary Auto-detection
TESSERACT_CMD = os.environ.get('TESSERACT_CMD', '')
if not TESSERACT_CMD:
    possible_paths = [
        r'C:\Program Files\Tesseract-OCR\tesseract.exe',
        r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
        '/usr/bin/tesseract',
        '/usr/local/bin/tesseract',
    ]
    for p in possible_paths:
        if os.path.exists(p):
            TESSERACT_CMD = p
            break

# Execution Strategy & Model-Minimal Operation
# Modes: 'local_only', 'deterministic_first', 'approved_remote'
EXECUTION_MODE = os.environ.get('EXECUTION_MODE', 'deterministic_first').lower()
ALLOW_REMOTE_MODELS = os.environ.get('ALLOW_REMOTE_MODELS', 'False').lower() in ('true', '1', 'yes')
REMOTE_CALL_TIMEOUT_SECONDS = int(os.environ.get('REMOTE_CALL_TIMEOUT_SECONDS', '15'))
REMOTE_CALL_MAX_RETRIES = int(os.environ.get('REMOTE_CALL_MAX_RETRIES', '2'))
REMOTE_CALL_MAX_CONCURRENCY = int(os.environ.get('REMOTE_CALL_MAX_CONCURRENCY', '5'))
MASTER_SYSTEM_PROMPT_PATH = os.environ.get('MASTER_SYSTEM_PROMPT_PATH', str(BASE_DIR.parent / 'system-prompt.md'))

# Retrieval & Embeddings Fallback Configuration
ALLOW_HASH_PROJECTION_FALLBACK = os.environ.get('ALLOW_HASH_PROJECTION_FALLBACK', 'False').lower() in ('true', '1', 'yes')

# Reranking & Retrieval Optimization Configuration (Phase 4)
# Default is 'neural' on GPU or 'heuristic' (<15ms) on CPU when device is auto unless RERANKER_FORCE_CPU_NEURAL=True
RERANKER_DEVICE = os.environ.get('RERANKER_DEVICE', 'auto')
RERANKER_FORCE_CPU_NEURAL = os.environ.get('RERANKER_FORCE_CPU_NEURAL', 'False').lower() in ('true', '1', 'yes')

_default_reranker_backend = 'neural'
if os.environ.get('RERANKER_BACKEND') is None:
    if RERANKER_DEVICE == 'auto' and not RERANKER_FORCE_CPU_NEURAL:
        try:
            import torch
            if not torch.cuda.is_available():
                _default_reranker_backend = 'heuristic'
        except Exception:
            _default_reranker_backend = 'heuristic'

RERANKER_BACKEND = os.environ.get('RERANKER_BACKEND', _default_reranker_backend).lower()
if RERANKER_BACKEND not in ('heuristic', 'neural'):
    raise ImproperlyConfigured(f"Invalid RERANKER_BACKEND '{RERANKER_BACKEND}'. Must be 'heuristic' or 'neural'.")

RERANKER_FALLBACK = os.environ.get('RERANKER_FALLBACK', 'heuristic').lower()
if RERANKER_FALLBACK not in ('heuristic', 'fail'):
    raise ImproperlyConfigured(f"Invalid RERANKER_FALLBACK '{RERANKER_FALLBACK}'. Must be 'heuristic' or 'fail'.")

RERANKER_MODEL = os.environ.get('RERANKER_MODEL', 'BAAI/bge-reranker-v2-m3')
RERANKER_MODEL_NAME = os.environ.get('RERANKER_MODEL_NAME', RERANKER_MODEL)
RERANKER_MODEL_REVISION = os.environ.get('RERANKER_MODEL_REVISION', 'main')
RERANKER_BATCH_SIZE = int(os.environ.get('RERANKER_BATCH_SIZE', '16'))
RERANKER_MAX_LENGTH = int(os.environ.get('RERANKER_MAX_LENGTH', '512'))
RERANKER_TIMEOUT_SECONDS = float(os.environ.get('RERANKER_TIMEOUT_SECONDS', '5.0'))
RERANKER_MIN_RELEVANCE = float(os.environ.get('RERANKER_MIN_RELEVANCE', '0.05'))
RERANKER_CPU_INT8 = os.environ.get('RERANKER_CPU_INT8', 'True').lower() in ('true', '1', 'yes')
RERANKER_MAX_CONCURRENCY = int(os.environ.get('RERANKER_MAX_CONCURRENCY', '2'))
RERANKER_MAX_CANDIDATES_CPU = int(os.environ.get('RERANKER_MAX_CANDIDATES_CPU', '12'))
RERANKER_MAX_CANDIDATES_GPU = int(os.environ.get('RERANKER_MAX_CANDIDATES_GPU', '32'))
RERANKER_SCORE_CALIBRATION = os.environ.get('RERANKER_SCORE_CALIBRATION', '')

# Candidate Retrieval Budget Configuration (Phase 5)
RERANKER_CANDIDATE_MULTIPLIER = int(os.environ.get('RERANKER_CANDIDATE_MULTIPLIER', '3'))
RERANKER_CANDIDATE_FLOOR = int(os.environ.get('RERANKER_CANDIDATE_FLOOR', '24'))
RERANKER_MAX_CANDIDATES = int(os.environ.get('RERANKER_MAX_CANDIDATES', '100'))

# Shadow Mode Evaluation (Phase 10)
RERANKER_SHADOW_MODE = os.environ.get('RERANKER_SHADOW_MODE', 'False').lower() in ('true', '1', 'yes')

# Optional CPU Document Layout Detection (PP-DocLayout-S via PaddleOCR >=3.0.0)
PP_DOCLAYOUT_MODEL_NAME = os.environ.get('PP_DOCLAYOUT_MODEL_NAME', 'PP-DocLayout-S')
PP_DOCLAYOUT_MODEL_DIR = os.environ.get('PP_DOCLAYOUT_MODEL_DIR', '')
PP_DOCLAYOUT_CPU_THREADS = max(1, int(os.environ.get('PP_DOCLAYOUT_CPU_THREADS', '4')))
PP_DOCLAYOUT_ENABLE_MKLDNN = os.environ.get('PP_DOCLAYOUT_ENABLE_MKLDNN', 'True').lower() in ('true', '1', 'yes')
PP_DOCLAYOUT_THRESHOLD = float(os.environ.get('PP_DOCLAYOUT_THRESHOLD', '0.5'))
PP_DOCLAYOUT_NMS = os.environ.get('PP_DOCLAYOUT_NMS', 'True').lower() in ('true', '1', 'yes')
PP_DOCLAYOUT_LOCAL_FILES_ONLY = os.environ.get('PP_DOCLAYOUT_LOCAL_FILES_ONLY', 'False').lower() in ('true', '1', 'yes')

# Optional CPU Table Structure Recognition (SLANet_plus via PaddleOCR >=3.0.0)
SLANET_PLUS_MODEL_NAME = os.environ.get('SLANET_PLUS_MODEL_NAME', 'SLANet_plus')
SLANET_PLUS_MODEL_DIR = os.environ.get('SLANET_PLUS_MODEL_DIR', '')
SLANET_PLUS_CPU_THREADS = max(1, int(os.environ.get('SLANET_PLUS_CPU_THREADS', '4')))
SLANET_PLUS_ENABLE_MKLDNN = os.environ.get('SLANET_PLUS_ENABLE_MKLDNN', 'True').lower() in ('true', '1', 'yes')
SLANET_PLUS_MIN_STRUCTURE_SCORE = float(os.environ.get('SLANET_PLUS_MIN_STRUCTURE_SCORE', '0.60'))
SLANET_PLUS_MIN_CELL_OCR_CONFIDENCE = float(os.environ.get('SLANET_PLUS_MIN_CELL_OCR_CONFIDENCE', '0.45'))
SLANET_PLUS_LOCAL_FILES_ONLY = os.environ.get('SLANET_PLUS_LOCAL_FILES_ONLY', 'False').lower() in ('true', '1', 'yes')

# Chart Extraction (PyMuPDF + OpenCV + Tesseract OCR)
CHART_MIN_RESOLUTION_WIDTH = max(40, int(os.environ.get('CHART_MIN_RESOLUTION_WIDTH', '160')))
CHART_MIN_RESOLUTION_HEIGHT = max(40, int(os.environ.get('CHART_MIN_RESOLUTION_HEIGHT', '120')))
CHART_PRESERVE_CROP_IMAGE = os.environ.get('CHART_PRESERVE_CROP_IMAGE', 'True').lower() in ('true', '1', 'yes')
CHART_CROP_OUTPUT_DIR = os.environ.get('CHART_CROP_OUTPUT_DIR', '')
CHART_MAX_EMBEDDED_CROP_BYTES = max(16384, int(os.environ.get('CHART_MAX_EMBEDDED_CROP_BYTES', '262144')))

# Form Extraction (PyMuPDF + OpenCV + Tesseract OCR + Spatial KV Mapping)
FORM_MIN_OCR_CONFIDENCE = float(os.environ.get('FORM_MIN_OCR_CONFIDENCE', '0.62'))
FORM_MIN_RESOLUTION_WIDTH = max(40, int(os.environ.get('FORM_MIN_RESOLUTION_WIDTH', '160')))
FORM_MIN_RESOLUTION_HEIGHT = max(40, int(os.environ.get('FORM_MIN_RESOLUTION_HEIGHT', '120')))
FORM_PRESERVE_CROP_IMAGE = os.environ.get('FORM_PRESERVE_CROP_IMAGE', 'True').lower() in ('true', '1', 'yes')
FORM_CROP_OUTPUT_DIR = os.environ.get('FORM_CROP_OUTPUT_DIR', '')
FORM_MAX_EMBEDDED_CROP_BYTES = max(16384, int(os.environ.get('FORM_MAX_EMBEDDED_CROP_BYTES', '262144')))

# Multi-Database Enterprise Storage & Graph Configuration
LORE_GRAPH_BACKEND = os.environ.get('LORE_GRAPH_BACKEND', os.environ.get('GRAPH_STORE_BACKEND', 'django_orm')).lower()
GRAPH_STORE_BACKEND = LORE_GRAPH_BACKEND

LORE_VECTOR_BACKEND = os.environ.get('LORE_VECTOR_BACKEND', os.environ.get('VECTOR_STORE_BACKEND', 'qdrant')).lower()
VECTOR_STORE_BACKEND = LORE_VECTOR_BACKEND

NEO4J_URI = os.environ.get('NEO4J_URI', 'bolt://localhost:7687')
NEO4J_USER = os.environ.get('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.environ.get('NEO4J_PASSWORD', '')

KUZU_DB_PATH = os.environ.get('KUZU_DB_PATH', str(BASE_DIR / 'kuzu_storage'))

LORE_ENTERPRISE_ONBOARDING_PATH = os.environ.get(
    'LORE_ENTERPRISE_ONBOARDING_PATH',
    str(BASE_DIR / '.lore' / 'enterprise_onboarding.json'),
)

# Ingestion LLM Extraction (Optional) Configuration
INGESTION_LLM_ENABLED = os.environ.get('INGESTION_LLM_ENABLED', 'False').lower() in ('true', '1', 'yes')
INGESTION_LLM_PROVIDER = os.environ.get('INGESTION_LLM_PROVIDER', 'ollama').lower()
INGESTION_LLM_MODEL = os.environ.get('INGESTION_LLM_MODEL', 'qwen2.5:14b')
INGESTION_GRADER_MODEL = os.environ.get('INGESTION_GRADER_MODEL', 'phi4:14b')
INGESTION_LLM_API_KEY = os.environ.get('INGESTION_LLM_API_KEY', '')
INGESTION_OLLAMA_URL = os.environ.get('INGESTION_OLLAMA_URL', 'http://localhost:11434')


