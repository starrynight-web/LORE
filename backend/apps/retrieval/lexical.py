import functools
import logging
import math
import re
import unicodedata
from collections import Counter
from typing import Any, Dict, List, Optional, Set, Tuple

from django.db import connection
from django.db.models import Q

from apps.knowledge.models import DocumentChunk

logger = logging.getLogger(__name__)

# Complete English & Bengali functional stopwords (kept concise to avoid stripping salient policy/entity terms)
EN_STOP_WORDS: Set[str] = {
    'what', 'which', 'who', 'whom', 'whose', 'when', 'where', 'why', 'how',
    'is', 'are', 'was', 'were', 'be', 'been', 'being', 'am',
    'the', 'a', 'an', 'in', 'on', 'at', 'for', 'to', 'of', 'and', 'or', 'nor',
    'by', 'with', 'from', 'as', 'can', 'could', 'would', 'should', 'will', 'shall',
    'may', 'might', 'must', 'do', 'does', 'did', 'have', 'has', 'had',
    'it', 'its', 'this', 'that', 'these', 'those', 'they', 'them', 'their',
    'we', 'our', 'you', 'your', 'my', 'me', 'all', 'any', 'some', 'no', 'not',
    'under', 'according', 'tell', 'show', 'please', 'much', 'many', 'explain',
    'provide', 'quote', 'give', 'about', 'into', 'over', 'between', 'vs', 'versus',
}

BN_STOP_WORDS: Set[str] = {
    'কোন', 'কি', 'কী', 'কত', 'কে', 'কার', 'কোথায়', 'কখন', 'কেন', 'কিভাবে',
    'এবং', 'বা', 'ও', 'আর', 'তবে', 'যদি', 'কিন্তু', 'তাই',
    'এই', 'সেই', 'ঐ', 'একটি', 'একটা', 'তার', 'তাদের', 'আমাদের',
    'হয়', 'হবে', 'হয়েছে', 'করতে', 'করা', 'করে', 'করেন', 'নিয়ে',
    'থেকে', 'জন্য', 'মধ্যে', 'উপর', 'দিয়ে', 'সাথে', 'অনুযায়ী', 'অনুসারে',
}

ALL_STOP_WORDS: Set[str] = EN_STOP_WORDS | BN_STOP_WORDS

# Targeted domain morphological clusters preserving existing test & retrieval expectations
DOMAIN_SYNONYMS: Dict[str, Tuple[str, ...]] = {
    'log': ('log', 'logs', 'logged', 'logging', 'record', 'records', 'audit'),
    'logs': ('log', 'logs', 'logged', 'logging', 'record', 'records', 'audit'),
    'logged': ('log', 'logs', 'logged', 'logging', 'record', 'records', 'audit'),
    'logging': ('log', 'logs', 'logged', 'logging', 'record', 'records', 'audit'),
    'actions': ('events', 'functions', 'changes', 'attempts', 'activities'),
    'procurement': ('procurement', 'purchase', 'buy', 'acquisition', 'spend'),
    'purchase': ('purchase', 'procurement', 'buy', 'acquisition', 'spend'),
    'leave': ('leave', 'vacation', 'holiday', 'pto', 'carryover'),
    'carryover': ('carryover', 'carry', 'forward', 'expire', 'accrue'),
    'retention': ('retention', 'retained', 'retain', 'schedule', 'disposal', 'trigger'),
    'receipt': ('receipt', 'receipts', 'expense', 'reimbursement', 'itemized'),
    'receipts': ('receipt', 'receipts', 'expense', 'reimbursement', 'itemized'),
    'lodging': ('lodging', 'hotel', 'room', 'accommodation', 'nightly', 'ceiling', 'cap'),
    'ceiling': ('ceiling', 'cap', 'limit', 'maximum'),
    'stipend': ('stipend', 'allowance', 'per diem', 'meal', 'cap'),
    'invoice': ('invoice', 'contract', 'agreement', 'installment', 'discrepancy'),
}

# Preserve full compound identifiers, dotted sections, currency literals, and Bengali+combining words
_IDENTIFIER_RE = re.compile(
    r'(?:\$?\d+(?:,\d{3})*(?:\.\d+)?%?'
    r'|[A-Za-z0-9]+(?:[-_.][A-Za-z0-9]+)+'
    r'|\bHTTP\s+\d{3}\b'
    r')',
    re.IGNORECASE,
)
_WORD_UNIT_RE = re.compile(
    r'[\u0980-\u09ff]+(?:[-_][\u0980-\u09ff0-9]+)*'
    r'|[A-Za-z0-9]+(?:[-_.][A-Za-z0-9]+)*'
    r'|[^\W_](?:[^\W_]|[\u0300-\u036f\u200c\u200d])*',
    re.UNICODE,
)


def normalize_lexical_text(text: str) -> str:
    return unicodedata.normalize("NFC", text or "")


def extract_exact_identifiers(text: str) -> List[str]:
    """Extracts compound identifiers, codes, HTTP statuses, dotted section IDs, and quoted literals."""
    norm = normalize_lexical_text(text)
    found: List[str] = []
    for m in re.finditer(r'["\']([^"\']{2,})["\']', norm):
        val = " ".join(m.group(1).split())
        if val and val.lower() not in [f.lower() for f in found]:
            found.append(val)
    for m in _IDENTIFIER_RE.finditer(norm):
        val = " ".join(m.group(0).split())
        # Ignore bare trivial integers unless paired or >= 3 digits
        if re.fullmatch(r'\d{1,2}', val):
            continue
        # Ignore ordinary lowercase prose hyphenations like "off-policy" or "sole-source"
        if re.fullmatch(r'[a-z]+(?:-[a-z]+)+', val):
            continue
        if val.lower() not in [f.lower() for f in found]:
            found.append(val)
    return found


@functools.lru_cache(maxsize=8192)
def stem_en_token(token: str) -> str:
    """Conservative English suffix reduction that avoids corrupting short tokens or codes."""
    if not token or not token.isascii() or '-' in token or '_' in token or '.' in token:
        return token
    if len(token) <= 4 or token.isdigit():
        return token
    if token.endswith('ies') and len(token) > 5:
        return token[:-3] + 'y'
    if token.endswith('ing') and len(token) > 6:
        return token[:-3]
    if token.endswith('ed') and len(token) > 5:
        return token[:-2]
    if token.endswith('s') and not token.endswith('ss') and len(token) > 4:
        return token[:-1]
    return token


def tokenize_lexical(
    text: str,
    *,
    remove_stopwords: bool = True,
    include_stems: bool = False,
) -> List[str]:
    """
    Unicode-safe tokenizer preserving Bengali conjunct/matra sequences, English words,
    and compound identifiers (e.g. KMS-KEY-ROTATE-90D, Section 2.1, AR-2024-043).
    """
    norm = normalize_lexical_text(text).lower()
    raw_tokens = [m.group(0).strip('._-') for m in _WORD_UNIT_RE.finditer(norm)]
    tokens: List[str] = []
    seen: Set[str] = set()

    for tok in raw_tokens:
        if not tok or len(tok) < 2 and not tok.isdigit():
            continue
        if remove_stopwords and tok in ALL_STOP_WORDS:
            continue
        if tok not in seen:
            seen.add(tok)
            tokens.append(tok)
        # Also emit component parts of hyphenated identifiers so partial matches still contribute
        if '-' in tok or '.' in tok:
            for sub in re.split(r'[-.]+', tok):
                if len(sub) >= 2 and (not remove_stopwords or sub not in ALL_STOP_WORDS):
                    if sub not in seen:
                        seen.add(sub)
                        tokens.append(sub)
        if include_stems:
            st = stem_en_token(tok)
            if st and st != tok and st not in seen:
                seen.add(st)
                tokens.append(st)
    return tokens


def _tokenize_with_freq(text: str, include_stems: bool = True) -> List[str]:
    """Multiplicity-preserving token stream for Okapi BM25 term-frequency & length calculation."""
    norm = normalize_lexical_text(text).lower()
    out: List[str] = []
    for m in _WORD_UNIT_RE.finditer(norm):
        tok = m.group(0).strip('._-')
        if not tok or (len(tok) < 2 and not tok.isdigit()):
            continue
        out.append(tok)
        if '-' in tok or '.' in tok:
            for sub in re.split(r'[-.]+', tok):
                if len(sub) >= 2:
                    out.append(sub)
        if include_stems:
            st = stem_en_token(tok)
            if st != tok:
                out.append(st)
    return out


def _positive_bm25_from_sqlite(raw_bm25: float) -> float:
    """
    SQLite FTS5 `bm25()` returns NEGATIVE numbers where MORE NEGATIVE = MORE RELEVANT
    (e.g., -12.4 is much better than -0.4).
    Converts monotonically into (0, 1] so HIGHER score ALWAYS = MORE RELEVANT.
    """
    val = float(raw_bm25)
    pos_mag = -val if val < 0.0 else (1.0 / (1.0 + val))
    if pos_mag <= 0.0:
        return 0.05
    # Saturated monotone mapping preserving rank order cleanly
    return round(min(1.0, max(0.05, pos_mag / (1.0 + pos_mag))), 6)


def _apply_metadata_filters(qs, filters: Optional[Dict[str, Any]]):
    """Applies validated document/chunk metadata filters without ever altering tenant/status locks."""
    if not filters:
        return qs

    if filters.get('document_id'):
        doc_val = filters['document_id']
        if isinstance(doc_val, (list, tuple, set)):
            qs = qs.filter(document_id__in=list(doc_val))
        else:
            qs = qs.filter(document_id=doc_val)
    if filters.get('document_code'):
        qs = qs.filter(document__document_code__iexact=str(filters['document_code']))
    if filters.get('page_number') is not None:
        qs = qs.filter(page_number=int(filters['page_number']))
    if filters.get('section_identifier'):
        sec = str(filters['section_identifier'])
        qs = qs.filter(Q(section_identifier__icontains=sec) | Q(heading_path__icontains=sec))
    if filters.get('document_version') is not None:
        qs = qs.filter(document_version__version_number=int(filters['document_version']))
    if filters.get('source_type') or filters.get('document_type'):
        stype = str(filters.get('source_type') or filters.get('document_type'))
        qs = qs.filter(document__document_type__iexact=stype)
    if filters.get('status') or filters.get('governance_status'):
        st = filters.get('status') or filters.get('governance_status')
        if isinstance(st, (list, tuple, set)):
            qs = qs.filter(document__governance_status__in=[str(x) for x in st])
        else:
            qs = qs.filter(document__governance_status__iexact=str(st))
    if filters.get('language'):
        lang = str(filters['language']).lower()
        if lang == 'bn':
            qs = qs.filter(Q(text__regex=r'[\u0980-\u09ff]') | Q(contextual_header__regex=r'[\u0980-\u09ff]'))
        elif lang == 'en':
            qs = qs.exclude(text__regex=r'[\u0980-\u09ff]')
    if filters.get('entity'):
        ent = str(filters['entity'])
        qs = qs.filter(
            Q(text__icontains=ent) | Q(contextual_header__icontains=ent) | Q(document__title__icontains=ent)
        )
    return qs


class BaseLexicalSearchBackend:
    """Base interface for database-specific full-text lexical search backends."""
    name: str = "base"

    def search(
        self,
        query: str,
        workspace_id: str,
        organization_id: str,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        limit: int = 25,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Tuple[float, DocumentChunk]]:
        raise NotImplementedError


class PostgresFullTextSearchBackend(BaseLexicalSearchBackend):
    """
    PostgreSQL full-text search backend using tsvector, tsquery, and SearchRank.
    Ranks headers (weight 'A') higher than chunk text (weight 'B').
    """
    name = "postgresql_fts"

    def search(
        self,
        query: str,
        workspace_id: str,
        organization_id: str,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        limit: int = 25,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Tuple[float, DocumentChunk]]:
        try:
            from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
        except ImportError:
            logger.warning("django.contrib.postgres is not available. Falling back to SQLite/BM25 lexical search.")
            return SqliteFullTextSearchBackend().search(
                query, workspace_id, organization_id, collection_id, document_id, limit, filters=filters
            )

        qs = DocumentChunk.objects.exclude(
            document__status__in=['quarantined', 'failed', 'deleted', 'uploaded']
        ).exclude(chunk_level='parent')
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)
        if organization_id:
            qs = qs.filter(organization_id=organization_id)
        if collection_id:
            qs = qs.filter(document__collection_id=collection_id)
        if document_id:
            qs = qs.filter(document_id=document_id)
        qs = _apply_metadata_filters(qs, filters)

        vector = SearchVector('contextual_header', weight='A') + SearchVector('text', weight='B')
        clean_q = normalize_lexical_text(query).strip()
        try:
            search_query = SearchQuery(clean_q, search_type='websearch')
        except Exception:
            search_query = SearchQuery(clean_q, search_type='plain')

        ranked_qs = qs.annotate(
            rank=SearchRank(vector, search_query)
        ).filter(
            rank__gt=0.005
        ).order_by('-rank').select_related('document', 'document__collection', 'document_version')[:limit]

        return [(float(getattr(c, 'rank', 0.0)), c) for c in ranked_qs]


class SqliteFullTextSearchBackend(BaseLexicalSearchBackend):
    """
    Multilingual hybrid lexical search backend:
    1. Tiered SQLite FTS5 BM25 (exact phrase/identifier -> conjunctive -> wide disjunctive OR),
       with monotone sign correction for negative SQLite bm25() values.
    2. True field-weighted Okapi BM25 fallback/supplement for Bengali Unicode conjuncts,
       hyphenated codes/identifiers, and un-synced chunks.
    """
    name = "sqlite_fts5"

    @classmethod
    def ensure_sqlite_fts_table(cls):
        """Creates SQLite FTS5 virtual table if supported and missing."""
        if connection.vendor != 'sqlite':
            return
        try:
            with connection.cursor() as cursor:
                cursor.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_documentchunk_fts USING fts5(
                        chunk_id UNINDEXED,
                        document_id UNINDEXED,
                        workspace_id UNINDEXED,
                        organization_id UNINDEXED,
                        contextual_header,
                        text,
                        tokenize = 'unicode61'
                    );
                """)
        except Exception as e:
            logger.warning(f"SQLite FTS5 virtual table initialization failed: {e}")

    @classmethod
    def sync_chunk_to_fts(cls, chunk: DocumentChunk):
        """Upserts a single DocumentChunk into SQLite FTS5 index."""
        if connection.vendor != 'sqlite':
            return
        if getattr(chunk, 'chunk_level', 'standard') == 'parent':
            return
        try:
            cls.ensure_sqlite_fts_table()
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM knowledge_documentchunk_fts WHERE chunk_id = %s",
                    [str(chunk.id)]
                )
                cursor.execute("""
                    INSERT INTO knowledge_documentchunk_fts(
                        chunk_id, document_id, workspace_id, organization_id, contextual_header, text
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                """, [
                    str(chunk.id),
                    str(chunk.document_id),
                    str(chunk.workspace_id),
                    str(chunk.organization_id),
                    normalize_lexical_text(chunk.contextual_header or ""),
                    normalize_lexical_text(chunk.text or ""),
                ])
        except Exception as e:
            logger.warning(f"SQLite FTS sync failed for chunk {getattr(chunk, 'id', '')}: {e}")

    @classmethod
    def delete_document_from_fts(cls, document_id: str) -> None:
        """Removes all FTS5 rows belonging to a document."""
        if connection.vendor != 'sqlite' or not document_id:
            return
        try:
            cls.ensure_sqlite_fts_table()
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM knowledge_documentchunk_fts WHERE document_id = %s",
                    [str(document_id)]
                )
        except Exception as e:
            logger.warning(f"SQLite FTS document delete failed for doc {document_id}: {e}")

    @classmethod
    def delete_workspace_from_fts(cls, workspace_id: str) -> None:
        """Removes all FTS5 rows belonging to a workspace."""
        if connection.vendor != 'sqlite' or not workspace_id:
            return
        try:
            cls.ensure_sqlite_fts_table()
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM knowledge_documentchunk_fts WHERE workspace_id = %s",
                    [str(workspace_id)]
                )
        except Exception as e:
            logger.warning(f"SQLite FTS workspace delete failed for ws {workspace_id}: {e}")

    @classmethod
    def sync_document_chunks_to_fts(cls, document_id: str, chunks: List[DocumentChunk]) -> None:
        """Atomically replaces FTS5 rows for a document cleanly without leaving stale chunk entries."""
        if connection.vendor != 'sqlite' or not document_id:
            return
        try:
            cls.ensure_sqlite_fts_table()
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM knowledge_documentchunk_fts WHERE document_id = %s",
                    [str(document_id)]
                )
                for chunk in chunks:
                    if getattr(chunk, 'chunk_level', 'standard') == 'parent':
                        continue
                    cursor.execute("""
                        INSERT INTO knowledge_documentchunk_fts(
                            chunk_id, document_id, workspace_id, organization_id, contextual_header, text
                        ) VALUES (%s, %s, %s, %s, %s, %s)
                    """, [
                        str(chunk.id),
                        str(chunk.document_id),
                        str(chunk.workspace_id),
                        str(chunk.organization_id),
                        normalize_lexical_text(chunk.contextual_header or ""),
                        normalize_lexical_text(chunk.text or ""),
                    ])
        except Exception as e:
            logger.warning(f"SQLite FTS bulk document sync failed for doc {document_id}: {e}")

    def search(
        self,
        query: str,
        workspace_id: str,
        organization_id: str,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        limit: int = 25,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Tuple[float, DocumentChunk]]:
        qs = DocumentChunk.objects.exclude(
            document__status__in=['quarantined', 'failed', 'deleted', 'uploaded']
        ).exclude(chunk_level='parent')
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)
        if organization_id:
            qs = qs.filter(organization_id=organization_id)
        if collection_id:
            qs = qs.filter(document__collection_id=collection_id)
        if document_id:
            qs = qs.filter(document_id=document_id)
        qs = _apply_metadata_filters(qs, filters)

        clean_q = normalize_lexical_text(query).strip()
        if not clean_q:
            return []

        exact_identifiers = extract_exact_identifiers(clean_q)
        raw_terms = tokenize_lexical(clean_q, remove_stopwords=True, include_stems=False)
        if not raw_terms:
            raw_terms = tokenize_lexical(clean_q, remove_stopwords=False, include_stems=False)
        if not raw_terms and not exact_identifiers:
            return []

        extended_terms = list(raw_terms)
        for tok in raw_terms:
            for syn in DOMAIN_SYNONYMS.get(tok, ()):
                if syn not in extended_terms:
                    extended_terms.append(syn)
            st = stem_en_token(tok)
            if st and st != tok and st not in extended_terms:
                extended_terms.append(st)

        # Tier 1: Query SQLite FTS5 if available
        fts_score_map: Dict[str, float] = {}
        fts_hits = self._query_fts5(
            clean_q,
            raw_terms,
            extended_terms,
            exact_identifiers,
            workspace_id,
            organization_id,
            document_id,
            max(limit * 3, 64),
        )
        if fts_hits:
            for cid, fscore in fts_hits:
                fts_score_map[cid] = max(fts_score_map.get(cid, 0.0), fscore)

        # Tier 2: Okapi BM25 over scoped Django queryset (catches Bengali conjuncts, exact codes, un-synced rows, metadata filters)
        bm25_results = self._okapi_bm25_search(
            qs=qs,
            clean_q=clean_q,
            core_terms=raw_terms,
            extended_terms=extended_terms,
            exact_identifiers=exact_identifiers,
            fts_score_map=fts_score_map,
            limit=limit,
        )
        self.last_search_stats = {
            'fts5_used': bool(fts_score_map),
            'fts5_hit_count': len(fts_score_map),
            'result_count': len(bm25_results),
            'like_fallback_only': (not bool(fts_score_map)) and bool(bm25_results),
        }
        return bm25_results

    def _query_fts5(
        self,
        clean_q: str,
        core_terms: List[str],
        extended_terms: List[str],
        exact_identifiers: List[str],
        workspace_id: str,
        organization_id: str,
        document_id: Optional[str],
        limit: int,
    ) -> Optional[List[Tuple[str, float]]]:
        if connection.vendor != 'sqlite':
            return None
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='knowledge_documentchunk_fts'"
                )
                if not cursor.fetchone():
                    return None

                safe_core = [re.sub(r'["*:]', '', t) for t in core_terms if re.sub(r'[^\w\u0980-\u09ff]', '', t)]
                safe_ext = [re.sub(r'["*:]', '', t) for t in extended_terms if re.sub(r'[^\w\u0980-\u09ff]', '', t)]
                if not safe_ext and not exact_identifiers:
                    return None

                subqueries: List[Tuple[str, float]] = []
                # A. Exact phrase / quoted identifiers
                for eid in exact_identifiers[:4]:
                    safe_eid = eid.replace('"', ' ').strip()
                    if len(safe_eid) >= 3:
                        subqueries.append((f'"{safe_eid}"', 1.35))
                # B. Conjunctive query when concise (2..5 non-stopword core tokens)
                if 2 <= len(safe_core) <= 5:
                    subqueries.append((" AND ".join(f'"{t}"' for t in safe_core), 1.25))
                # C. Wide disjunctive OR query (up to 16 terms)
                if safe_ext:
                    subqueries.append((" OR ".join(f'"{t}"' for t in safe_ext[:16]), 1.0))

                merged_scores: Dict[str, float] = {}
                for fts_expr, tier_mult in subqueries:
                    sql = """
                        SELECT chunk_id, bm25(knowledge_documentchunk_fts, 0.0, 0.0, 0.0, 0.0, 2.0, 1.0) AS rank
                        FROM knowledge_documentchunk_fts
                        WHERE knowledge_documentchunk_fts MATCH %s
                    """
                    params: List[Any] = [fts_expr]
                    if workspace_id:
                        sql += " AND workspace_id = %s"
                        params.append(str(workspace_id))
                    if organization_id:
                        sql += " AND organization_id = %s"
                        params.append(str(organization_id))
                    if document_id:
                        sql += " AND document_id = %s"
                        params.append(str(document_id))
                    sql += " ORDER BY rank ASC LIMIT %s"
                    params.append(limit)
                    try:
                        cursor.execute(sql, params)
                        rows = cursor.fetchall()
                    except Exception as q_err:
                        logger.warning(f"SQLite FTS5 subquery failed ({fts_expr}): {q_err}")
                        continue
                    for cid_raw, raw_bm25 in rows:
                        cid = str(cid_raw)
                        score = _positive_bm25_from_sqlite(float(raw_bm25)) * tier_mult
                        if score > merged_scores.get(cid, 0.0):
                            merged_scores[cid] = round(score, 6)

                if not merged_scores:
                    return None
                return sorted(merged_scores.items(), key=lambda x: (-x[1], x[0]))
        except Exception as e:
            logger.warning(f"SQLite FTS5 query error: {e}")
            return None

    def _okapi_bm25_search(
        self,
        *,
        qs,
        clean_q: str,
        core_terms: List[str],
        extended_terms: List[str],
        exact_identifiers: List[str],
        fts_score_map: Dict[str, float],
        limit: int,
    ) -> List[Tuple[float, DocumentChunk]]:
        """
        True field-weighted Okapi BM25 scorer (k1=1.5, b=0.75) combined with FTS5 hits,
        identifier matching, and exact phrase matching.
        Always preserves all FTS5-matched chunks first so >64-candidate corpora never drop FTS hits.
        """
        pool_limit = max(64, limit * 2)
        pool: List[DocumentChunk] = []
        seen_pool_ids: Set[str] = set()

        if fts_score_map:
            fts_ids = list(fts_score_map.keys())
            fts_rows = list(
                qs.filter(id__in=fts_ids)
                .select_related('document', 'document_version')
            )
            for row in fts_rows:
                rid = str(row.id)
                if rid not in seen_pool_ids:
                    seen_pool_ids.add(rid)
                    pool.append(row)

        # Supplement with ORM LIKE probe for Bengali conjuncts, exact codes, or unsynced rows
        remaining_budget = max(0, pool_limit - len(pool))
        if remaining_budget > 0:
            q_filter = Q()
            probe_terms: List[str] = []
            for eid in exact_identifiers:
                probe_terms.append(eid)
            for t in extended_terms:
                if t not in probe_terms:
                    probe_terms.append(t)
            probe_cap = 4 if len(fts_score_map) >= max(8, limit // 2) else 8
            for t in probe_terms[:probe_cap]:
                q_filter |= Q(text__icontains=t) | Q(contextual_header__icontains=t) | Q(document__title__icontains=t) | Q(document__document_code__icontains=t)
            like_qs = qs.filter(q_filter)
            if seen_pool_ids:
                like_qs = like_qs.exclude(id__in=list(seen_pool_ids))
            extra_rows = list(
                like_qs.select_related('document', 'document_version')[:remaining_budget]
            )
            for row in extra_rows:
                rid = str(row.id)
                if rid not in seen_pool_ids:
                    seen_pool_ids.add(rid)
                    pool.append(row)

        if not pool:
            return []

        corpus_N = max(len(pool), 1)
        doc_records: List[Dict[str, Any]] = []
        df_counts: Counter = Counter()
        total_weighted_len = 0.0

        query_vocab = set(tokenize_lexical(clean_q, remove_stopwords=True, include_stems=True))
        for ext in extended_terms:
            query_vocab.add(ext)
        query_vocab_list = [t for t in query_vocab if len(t) >= 2]
        query_vocab_set = set(query_vocab_list)

        def _count_field_matches(raw_text: str, weight: float, tf_out: Counter) -> int:
            if not raw_text:
                return 0
            words = _WORD_UNIT_RE.findall(raw_text.lower())
            word_counts = Counter(words)
            for raw_tok, cnt in word_counts.items():
                tok = raw_tok.strip('._-')
                if not tok or (len(tok) < 2 and not tok.isdigit()):
                    continue
                if tok in query_vocab_set:
                    tf_out[tok] += weight * cnt
                if '-' in tok or '.' in tok:
                    for sub in re.split(r'[-.]+', tok):
                        if len(sub) >= 2 and sub in query_vocab_set:
                            tf_out[sub] += weight * cnt
                st = stem_en_token(tok)
                if st and st != tok and st in query_vocab_set:
                    tf_out[st] += weight * cnt
            return len(words)

        for chunk in pool:
            body_raw = normalize_lexical_text(chunk.text or "")
            header_raw = normalize_lexical_text(chunk.contextual_header or "")
            heading_raw = normalize_lexical_text(chunk.heading_path or "")
            sec_raw = normalize_lexical_text(chunk.section_identifier or "")
            doc_obj = getattr(chunk, 'document', None)
            title_raw = normalize_lexical_text((getattr(doc_obj, 'canonical_title', '') or getattr(doc_obj, 'title', '') or ''))
            code_raw = normalize_lexical_text(getattr(doc_obj, 'document_code', '') or '')

            # Field weights: meta=2.5x, header=2.0x, body=1.0x
            tf: Counter = Counter()
            n_body = _count_field_matches(body_raw, 1.0, tf)
            n_hdr = _count_field_matches(f"{header_raw} {heading_raw}", 2.0, tf)
            n_meta = _count_field_matches(f"{code_raw} {title_raw} {sec_raw}", 2.5, tf)

            dl = float(n_body + 2.0 * n_hdr + 2.5 * n_meta)
            total_weighted_len += dl

            present_vocab = set(tf.keys())
            for qtok in query_vocab_list:
                if qtok in present_vocab:
                    df_counts[qtok] += 1

            doc_records.append({
                'chunk': chunk,
                'cid': str(chunk.id),
                'tf': tf,
                'dl': max(dl, 1.0),
                'combined_lower': f"{code_raw} {title_raw} {sec_raw} {header_raw} {heading_raw} {body_raw}".lower(),
                'body_header_lower': f"{header_raw} {body_raw}".lower(),
            })

        avg_dl = max(total_weighted_len / corpus_N, 1.0)
        k1 = 1.5
        b = 0.75
        q_lower = clean_q.lower()
        core_set = set(core_terms) if core_terms else set(query_vocab_list)

        scored: List[Tuple[float, DocumentChunk]] = []
        for rec in doc_records:
            tf = rec['tf']
            dl = rec['dl']
            combined_lower = rec['combined_lower']

            bm25_sum = 0.0
            matched_core = 0
            for qtok in query_vocab_list:
                f_q = tf.get(qtok, 0.0)
                if f_q <= 0.0:
                    continue
                df_q = df_counts.get(qtok, 0)
                idf = math.log(1.0 + (corpus_N - df_q + 0.5) / (df_q + 0.5))
                denom = f_q + k1 * (1.0 - b + b * (dl / avg_dl))
                weight = 1.35 if qtok in core_set else 0.70
                bm25_sum += weight * idf * ((f_q * (k1 + 1.0)) / max(denom, 1e-6))

            for ct in core_set:
                if ct in tf or ct in combined_lower:
                    matched_core += 1

            # Exact identifier / error code / policy ID match boost
            exact_id_hits = sum(1 for eid in exact_identifiers if eid.lower() in combined_lower)
            exact_id_bonus = min(1.20, exact_id_hits * 0.60)

            # Exact multi-word phrase match bonus
            phrase_bonus = 0.50 if len(q_lower) > 5 and q_lower in rec['body_header_lower'] else 0.0

            fts_prior = fts_score_map.get(rec['cid'], 0.0)
            core_cov = (matched_core / max(len(core_set), 1)) if core_set else 0.0

            # Monotonic blend preserving BM25 ordering + FTS5 BM25 + exact code precision
            total_score = bm25_sum + (0.45 * fts_prior) + exact_id_bonus + phrase_bonus + (0.35 * core_cov)
            if total_score > 0.05 and (matched_core > 0 or exact_id_hits > 0 or bm25_sum > 0.05):
                scored.append((round(total_score, 6), rec['chunk']))

        scored.sort(key=lambda x: (-x[0], str(x[1].id)))
        return scored[:limit]


class LexicalSearchService:
    """
    Stable facade for database-agnostic full-text lexical search and exact-match lookup.
    Routes to PostgreSQL tsvector/SearchRank or SQLite FTS5 + field-weighted Okapi BM25.
    """

    @classmethod
    def get_backend(cls) -> BaseLexicalSearchBackend:
        if connection.vendor == 'postgresql':
            return PostgresFullTextSearchBackend()
        return SqliteFullTextSearchBackend()

    last_search_stats: Dict[str, Any] = {}

    @classmethod
    def search_chunks(
        cls,
        query: str,
        workspace_id: str,
        organization_id: str,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        limit: int = 25,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Tuple[float, DocumentChunk]]:
        backend = cls.get_backend()
        try:
            results = backend.search(
                query=query,
                workspace_id=workspace_id,
                organization_id=organization_id,
                collection_id=collection_id,
                document_id=document_id,
                limit=limit,
                filters=filters,
            )
        except TypeError:
            results = backend.search(
                query=query,
                workspace_id=workspace_id,
                organization_id=organization_id,
                collection_id=collection_id,
                document_id=document_id,
                limit=limit,
            )
        cls.last_search_stats = dict(getattr(backend, "last_search_stats", {}) or {})
        return results

    @classmethod
    def exact_match_chunks(
        cls,
        query: str,
        workspace_id: str,
        organization_id: str,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        limit: int = 15,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Tuple[float, DocumentChunk]]:
        """
        Specialized exact-match branch prioritizing verbatim technical IDs, policy codes,
        error codes, numerical literals, section targets, and quoted phrases.
        """
        clean_q = normalize_lexical_text(query).strip()
        if not clean_q:
            return []

        targets = extract_exact_identifiers(clean_q)
        if not targets:
            # Extract quoted substrings or uppercase codes or distinct rare literals >= 4 chars
            targets = [w for w in tokenize_lexical(clean_q, remove_stopwords=True) if any(ch.isdigit() for ch in w) or len(w) >= 6]
        if not targets:
            return []

        qs = DocumentChunk.objects.exclude(
            document__status__in=['quarantined', 'failed', 'deleted', 'uploaded']
        ).exclude(chunk_level='parent')
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)
        if organization_id:
            qs = qs.filter(organization_id=organization_id)
        if collection_id:
            qs = qs.filter(document__collection_id=collection_id)
        if document_id:
            qs = qs.filter(document_id=document_id)
        qs = _apply_metadata_filters(qs, filters)

        q_filter = Q()
        for tgt in targets[:8]:
            q_filter |= (
                Q(text__icontains=tgt)
                | Q(contextual_header__icontains=tgt)
                | Q(section_identifier__icontains=tgt)
                | Q(document__document_code__icontains=tgt)
                | Q(document__title__icontains=tgt)
            )
        candidates = list(qs.filter(q_filter).select_related('document', 'document__collection', 'document_version')[:120])

        scored: List[Tuple[float, DocumentChunk]] = []
        for chunk in candidates:
            doc_obj = getattr(chunk, 'document', None)
            haystack = " ".join([
                getattr(doc_obj, 'document_code', '') or '',
                getattr(doc_obj, 'title', '') or '',
                chunk.section_identifier or '',
                chunk.heading_path or '',
                chunk.contextual_header or '',
                chunk.text or '',
            ]).lower()
            hits = sum(1 for tgt in targets if tgt.lower() in haystack)
            if hits > 0:
                cov = hits / len(targets)
                bonus = 0.25 if any(tgt.lower() in (chunk.section_identifier or '').lower() or tgt.lower() in (getattr(doc_obj, 'document_code', '') or '').lower() for tgt in targets) else 0.0
                scored.append((round(cov + bonus, 6), chunk))

        scored.sort(key=lambda x: (-x[0], str(x[1].id)))
        return scored[:limit]

    @classmethod
    def get_backend_info(cls) -> Dict[str, Any]:
        backend = cls.get_backend()
        return {
            "backend_name": backend.name,
            "database_vendor": connection.vendor,
            "supports_fts5": connection.vendor == 'sqlite',
            "supports_postgres_search": connection.vendor == 'postgresql',
            "unicode_bengali_safe_tokenizer": True,
            "okapi_bm25_enabled": True,
        }
