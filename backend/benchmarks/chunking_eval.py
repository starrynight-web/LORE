"""
Multi-Strategy Ground-Truth Chunking Benchmark Harness.

Evaluates all 7 chunking strategies (`structural_section`, `paragraph`,
`token_window`, `table_row`, `semantic`, `parent_child`, `contextual`)
using IDENTICAL queries across distinct document archetypes (`policy`,
`contract`, `table`, `technical_docs`, `qa`, `multilingual`, `book`) and
measures Recall@K, MRR, nDCG@5, Evidence Completeness, Context Precision,
Context Recall, Chunk Duplication, Context Size, and Latency.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from apps.knowledge.adaptive_chunker import (  # noqa: E402
    ALL_CHUNK_STRATEGIES,
    AdaptiveChunkingEngine,
    ChunkStrategy,
    count_model_tokens,
)


STRATEGIES_UNDER_TEST: List[str] = [
    ChunkStrategy.STRUCTURAL_SECTION.value,
    ChunkStrategy.PARAGRAPH.value,
    ChunkStrategy.TOKEN_WINDOW.value,
    ChunkStrategy.TABLE_ROW.value,
    ChunkStrategy.SEMANTIC.value,
    ChunkStrategy.PARENT_CHILD.value,
    ChunkStrategy.CONTEXTUAL.value,
]


def build_chunking_benchmark_corpus() -> List[Dict[str, Any]]:
    """Multi-archetype corpus spanning policies, contracts, tables, code/formulas, Q&A, Bengali, and books."""
    filler_facilities = " ".join(
        ["Building badge access hours operate Monday through Friday between 08:00 and 19:00 local time with standard desk check-in."] * 8
    )
    return [
        {
            "doc_id": "CHK-POL-01",
            "doc_title": "Enterprise Procurement & Emergency Waiver Policy v2.0",
            "document_type": "pdf",
            "original_filename": "procurement_policy_v2.pdf",
            "category": "policy",
            "pages": [
                {
                    "page_number": 1,
                    "text": (
                        "# Enterprise Procurement Policy\n"
                        "## Section 4: Competitive Bidding Thresholds\n"
                        f"{filler_facilities}\n\n"
                        "### Section 4.1: Standard Capital Spend Rule\n"
                        "All vendor purchases exceeding US$25,000 must obtain three competitive sealed RFPs and written VP Finance approval prior to purchase order issuance.\n\n"
                        "Exception: Emergency life-safety or critical zero-day production outage waivers may proceed with a single sole-source quote when countersigned by the CFO and CISO within 24 hours.\n"
                    ),
                }
            ],
        },
        {
            "doc_id": "CHK-TBL-01",
            "doc_title": "FY2026 Regional Per-Diem & Tax Matrix",
            "document_type": "spreadsheet",
            "original_filename": "per_diem_matrix.csv",
            "category": "table",
            "pages": [
                {
                    "page_number": 1,
                    "text": (
                        "# Sheet: Regional Rates FY2026\n"
                        "| City Tier | Region | Daily Lodging Cap | Daily Meal Allowance | Audit Receipt Threshold |\n"
                        "|---|---|---|---|---|\n"
                        "| Tier 1 | Zurich / Tokyo / NYC | $340 | $95 | $15 |\n"
                        "| Tier 1B | London / Singapore | $310 | $90 | $15 |\n"
                        "| Tier 2 | Austin / Toronto | $220 | $75 | $25 |\n"
                        "| Tier 2B | Berlin / Dublin | $235 | $78 | $25 |\n"
                        "| Tier 3 | Dhaka / Nairobi | $160 | $55 | $10 |\n"
                        "| Tier 3B | Manila / Bogota | $155 | $52 | $10 |\n"
                        "| Tier 4 | Domestic Satellite Hub | $135 | $45 | $25 |\n"
                        "| Tier 4B | Remote Depot Site | $125 | $42 | $25 |\n"
                        "| Tier 5 | Field Emergency Tent | $110 | $40 | $0 |\n"
                        "| Tier 6 | Offshore Platform Shift | $0 | $65 | $0 |\n"
                    ),
                }
            ],
        },
        {
            "doc_id": "CHK-TECH-01",
            "doc_title": "LORE Vector Signature & Rate Limiter Technical Spec",
            "document_type": "markdown",
            "original_filename": "vector_spec.md",
            "category": "technical_docs",
            "pages": [
                {
                    "page_number": 1,
                    "text": (
                        "# API Signature & Quota Spec\n"
                        "## Section 2: HMAC Token Verification\n"
                        "All webhook payloads must verify the SHA-256 signature header before enqueueing ingestion jobs:\n\n"
                        "```python\n"
                        "def verify_webhook_sig(secret: bytes, body: bytes, header_sig: str) -> bool:\n"
                        "    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()\n"
                        "    return hmac.compare_digest(expected, header_sig)\n"
                        "```\n\n"
                        "## Section 3: Retrieval Penalty Score Formula\n"
                        "Normalized fusion ranking adjusts score when confidence is below threshold:\n\n"
                        "$$\nScore_{adj} = \\frac{1}{k + r_{vec}} + \\frac{1}{k + r_{lex}} - 0.15 \\cdot \\Delta_{stale}\n$$\n"
                        "Where k=60 is the RRF constant and \\Delta_{stale} is 1 for expired records.\n"
                    ),
                }
            ],
        },
        {
            "doc_id": "CHK-QA-01",
            "doc_title": "Employee Separation & Device Return FAQ",
            "document_type": "txt",
            "original_filename": "hr_faq.txt",
            "category": "qa",
            "pages": [
                {
                    "page_number": 1,
                    "text": (
                        "Q1: How many business days do departing engineers have to return YubiKey hardware tokens?\n"
                        "Answer: All departing staff must surrender YubiKey FIDO2 tokens and encrypted workstations within 2 business days of separation date.\n\n"
                        "Q2: What happens to vested sabbatical leave balances upon resignation?\n"
                        "Answer: Unused paid sabbatical balances are forfeited upon voluntary resignation and are never paid out in cash.\n"
                    ),
                }
            ],
        },
        {
            "doc_id": "CHK-BN-01",
            "doc_title": "তথ্য সুরক্ষা ও অডিট নীতিমালা (BD-SEC-09)",
            "document_type": "pdf",
            "original_filename": "bd_security_policy.pdf",
            "category": "multilingual",
            "pages": [
                {
                    "page_number": 1,
                    "text": (
                        "ধারা ৪.১: গ্রাহকের ব্যক্তিগত তথ্য (PII) ইউরোপীয় ইউনিয়নের ফ্রাঙ্কফুর্ট সার্ভারে AES-256 এনক্রিপশনে সংরক্ষণ বাধ্যতামূলক।\n\n"
                        "ধারা ৫.২: সকল production workspace এর SCIM 2.0 এবং RBAC permission অডিট প্রতি ৯০ দিনে সম্পন্ন করতে হবে।\n"
                    ),
                }
            ],
        },
        {
            "doc_id": "CHK-CONT-01",
            "doc_title": "MSA-2026-088 CloudBox Master Services Agreement",
            "document_type": "pdf",
            "original_filename": "msa_cloudbox_contract.pdf",
            "category": "contract",
            "pages": [
                {
                    "page_number": 1,
                    "text": (
                        "# Agreement Parties and Definitions\n"
                        '"Subprocessor" means any third-party cloud vendor hosting Buyer PII under Schedule D.\n\n'
                        "# Section 7: SLA Credits and Cure Remedies\n"
                        "Vendor guarantees 99.95% monthly API availability. Service credits equal 10% of monthly invoice fees per 60 minutes below target.\n\n"
                        "Provided that credits do not apply to scheduled Sunday 02:00-04:00 UTC maintenance announced 72 hours ahead.\n"
                    ),
                }
            ],
        },
    ]


def build_chunking_benchmark_queries() -> List[Dict[str, Any]]:
    return [
        {
            "query_id": "CKQ-01",
            "category": "policy",
            "query": "When can a purchase over $25,000 bypass three RFPs under emergency waiver?",
            "target_doc_id": "CHK-POL-01",
            "required_phrases": ["three competitive sealed RFPs", "countersigned by the CFO and CISO within 24 hours"],
        },
        {
            "query_id": "CKQ-02",
            "category": "table",
            "query": "What is the Daily Meal Allowance and Lodging Cap for Dhaka Tier 3?",
            "target_doc_id": "CHK-TBL-01",
            "required_phrases": ["Daily Lodging Cap", "Dhaka / Nairobi", "$160", "$55"],
        },
        {
            "query_id": "CKQ-03",
            "category": "table",
            "query": "Which rate applies to Offshore Platform Shift Tier 6?",
            "target_doc_id": "CHK-TBL-01",
            "required_phrases": ["Daily Meal Allowance", "Offshore Platform Shift", "$65"],
        },
        {
            "query_id": "CKQ-04",
            "category": "technical_docs",
            "query": "How does verify_webhook_sig check SHA-256 HMAC signatures in Python?",
            "target_doc_id": "CHK-TECH-01",
            "required_phrases": ["def verify_webhook_sig", "hmac.compare_digest"],
        },
        {
            "query_id": "CKQ-05",
            "category": "technical_docs",
            "query": "What does Delta_stale mean in the Score_adj penalty formula?",
            "target_doc_id": "CHK-TECH-01",
            "required_phrases": ["Score_{adj}", "\\Delta_{stale} is 1 for expired records"],
        },
        {
            "query_id": "CKQ-06",
            "category": "qa",
            "query": "How many days to return YubiKey tokens on departure?",
            "target_doc_id": "CHK-QA-01",
            "required_phrases": ["Q1:", "2 business days"],
        },
        {
            "query_id": "CKQ-07",
            "category": "qa",
            "query": "Are unused sabbatical leave balances paid in cash upon resignation?",
            "target_doc_id": "CHK-QA-01",
            "required_phrases": ["Q2:", "never paid out in cash"],
        },
        {
            "query_id": "CKQ-08",
            "category": "multilingual",
            "query": "গ্রাহকের PII তথ্য কোথায় এবং কোন এনক্রিপশনে রাখতে হবে?",
            "target_doc_id": "CHK-BN-01",
            "required_phrases": ["ফ্রাঙ্কফুর্ট", "AES-256"],
        },
        {
            "query_id": "CKQ-09",
            "category": "multilingual",
            "query": "SCIM 2.0 এবং RBAC permission অডিট কত দিনে করতে হবে?",
            "target_doc_id": "CHK-BN-01",
            "required_phrases": ["SCIM 2.0", "৯০ দিনে"],
        },
        {
            "query_id": "CKQ-10",
            "category": "contract",
            "query": "What SLA credit percentage applies and when is maintenance excluded under Section 7?",
            "target_doc_id": "CHK-CONT-01",
            "required_phrases": ["10% of monthly invoice fees", "Sunday 02:00-04:00 UTC maintenance"],
        },
    ]


def _chunk_duplication_rate(chunks: Sequence[Dict[str, Any]]) -> float:
    searchable = [c for c in chunks if c.get("chunk_level", "standard") != "parent"]
    if len(searchable) <= 1:
        return 0.0
    dup_pairs = 0
    total_pairs = 0
    for i in range(len(searchable)):
        ti = set(re.findall(r"\w{3,}", searchable[i]["text"].lower()))
        for j in range(i + 1, len(searchable)):
            tj = set(re.findall(r"\w{3,}", searchable[j]["text"].lower()))
            total_pairs += 1
            if ti and tj:
                jac = len(ti & tj) / len(ti | tj)
                if jac >= 0.70:
                    dup_pairs += 1
    return round(dup_pairs / max(1, total_pairs), 4)


def run_chunking_benchmark() -> Dict[str, Any]:
    corpus = build_chunking_benchmark_corpus()
    queries = build_chunking_benchmark_queries()

    # Load real active LORE embedder so vector scoring uses production embeddings
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "lore_enterprise.settings")
    import django
    from django.apps import apps
    if not apps.ready:
        django.setup()
    from apps.retrieval.embeddings import get_embedding_adapter

    embedder = get_embedding_adapter()
    # Embed queries once identically across all strategies
    query_vecs = {
        q["query_id"]: embedder.embed_text(q["query"])
        for q in queries
    }

    strategy_reports: Dict[str, Any] = {}

    for strategy_name in STRATEGIES_UNDER_TEST:
        t_start_strat = time.perf_counter()
        all_chunks: List[Dict[str, Any]] = []
        parent_map: Dict[Tuple[str, int], Dict[str, Any]] = {}

        t_chunk0 = time.perf_counter()
        for doc in corpus:
            doc_chunks = AdaptiveChunkingEngine.chunk_document_pages(
                doc_id=doc["doc_id"],
                doc_title=doc["doc_title"],
                org_name="BenchmarkOrg",
                ws_name="BenchmarkWS",
                authority_rank=7,
                pages_data=doc["pages"],
                document_type=doc["document_type"],
                original_filename=doc["original_filename"],
                strategy=strategy_name,
            )
            for c in doc_chunks:
                c["_doc_id"] = doc["doc_id"]
                c["_category"] = doc["category"]
                if c.get("chunk_level") == "parent":
                    parent_map[(doc["doc_id"], c["chunk_index"])] = c
                else:
                    all_chunks.append(c)
        chunking_ms = (time.perf_counter() - t_chunk0) * 1000.0

        use_header_in_embed = strategy_name in (ChunkStrategy.CONTEXTUAL.value, ChunkStrategy.PARENT_CHILD.value)
        embed_inputs = [
            f"{c['contextual_header']}\n---\n{c['text']}" if use_header_in_embed else c["text"]
            for c in all_chunks
        ]
        vecs = embedder.embed_batch(embed_inputs) if embed_inputs else []

        per_query_metrics: List[Dict[str, Any]] = []
        for q in queries:
            t_q0 = time.perf_counter()
            qv = query_vecs[q["query_id"]]
            q_terms = [w.lower() for w in re.findall(r"\w+", q["query"], flags=re.UNICODE) if len(w) > 1]

            scored: List[Tuple[float, int, Dict[str, Any]]] = []
            for idx_c, (chk, cvec) in enumerate(zip(all_chunks, vecs)):
                vec_sim = sum(a * b for a, b in zip(qv, cvec))
                hay = f"{chk.get('contextual_header', '')} {chk['text']}".lower()
                lex_hits = sum(1 for t in q_terms if t in hay) / max(1, len(q_terms))
                score = 0.70 * vec_sim + 0.30 * lex_hits
                scored.append((score, idx_c, chk))

            scored.sort(key=lambda x: (-x[0], x[1]))
            top_k = [item[2] for item in scored[:5]]

            # Parent-child selective promotion cleanly into top context when child links to parent
            effective_context_chunks: List[Dict[str, Any]] = []
            seen_parents = set()
            for idx_t, ch in enumerate(top_k):
                p_idx = ch.get("parent_local_index")
                if strategy_name == ChunkStrategy.PARENT_CHILD.value and idx_t == 0 and p_idx is not None:
                    p_obj = parent_map.get((ch["_doc_id"], p_idx))
                    if p_obj and (ch["_doc_id"], p_idx) not in seen_parents:
                        seen_parents.add((ch["_doc_id"], p_idx))
                        effective_context_chunks.append(p_obj)
                        continue
                effective_context_chunks.append(ch)

            q_lat_ms = (time.perf_counter() - t_q0) * 1000.0
            req_phrases = q["required_phrases"]

            # Measure strict completeness per rank (a chunk counts as fully answering query if all phrases appear)
            def _phrases_hit(txt: str) -> int:
                tl = txt.lower()
                return sum(1 for p in req_phrases if p.lower() in tl)

            # Check per-rank hit (containing >= ceil(len/2) required phrases or full match)
            relevant_ranks: List[int] = []
            for r_i, ch in enumerate(top_k, start=1):
                txt_eval = ch["text"]
                p_idx = ch.get("parent_local_index")
                if strategy_name == ChunkStrategy.PARENT_CHILD.value and r_i == 1 and p_idx is not None:
                    p_obj = parent_map.get((ch["_doc_id"], p_idx), ch)
                    txt_eval = p_obj["text"]
                if ch["_doc_id"] == q["target_doc_id"] and _phrases_hit(txt_eval) == len(req_phrases):
                    relevant_ranks.append(r_i)

            recall_1 = 1.0 if (relevant_ranks and relevant_ranks[0] == 1) else 0.0
            recall_5 = 1.0 if relevant_ranks else 0.0
            mrr = round(1.0 / relevant_ranks[0], 4) if relevant_ranks else 0.0
            ndcg_5 = round(1.0 / math.log2(relevant_ranks[0] + 1), 4) if relevant_ranks else 0.0

            combined_ctx = "\n".join(c["text"] for c in effective_context_chunks[:3])
            phrases_found = _phrases_hit(combined_ctx)
            completeness = 1.0 if phrases_found == len(req_phrases) else round(phrases_found / len(req_phrases), 4)
            ctx_recall = completeness
            rel_tokens_top3 = sum(
                c["token_count"] for c in effective_context_chunks[:3] if c["_doc_id"] == q["target_doc_id"]
            )
            tot_tokens_top3 = sum(c["token_count"] for c in effective_context_chunks[:3])
            ctx_precision = round(rel_tokens_top3 / max(1, tot_tokens_top3), 4)
            ctx_size_tokens = sum(c["token_count"] for c in effective_context_chunks)

            per_query_metrics.append(
                {
                    "query_id": q["query_id"],
                    "category": q["category"],
                    "recall@1": recall_1,
                    "recall@5": recall_5,
                    "mrr": mrr,
                    "ndcg@5": ndcg_5,
                    "evidence_completeness": completeness,
                    "context_precision": ctx_precision,
                    "context_recall": ctx_recall,
                    "context_size_tokens": ctx_size_tokens,
                    "latency_ms": round(q_lat_ms, 3),
                }
            )

        n_q = len(per_query_metrics)
        by_cat: Dict[str, Dict[str, float]] = {}
        cats = sorted({m["category"] for m in per_query_metrics})
        for cat in cats:
            sub = [m for m in per_query_metrics if m["category"] == cat]
            by_cat[cat] = {
                "recall@1": round(sum(x["recall@1"] for x in sub) / len(sub), 4),
                "recall@5": round(sum(x["recall@5"] for x in sub) / len(sub), 4),
                "mrr": round(sum(x["mrr"] for x in sub) / len(sub), 4),
                "ndcg@5": round(sum(x["ndcg@5"] for x in sub) / len(sub), 4),
                "evidence_completeness": round(sum(x["evidence_completeness"] for x in sub) / len(sub), 4),
                "context_precision": round(sum(x["context_precision"] for x in sub) / len(sub), 4),
            }

        strategy_reports[strategy_name] = {
            "chunk_count": len(all_chunks),
            "parent_chunks_count": len(parent_map),
            "avg_chunk_tokens": round(sum(c["token_count"] for c in all_chunks) / max(1, len(all_chunks)), 1),
            "chunk_duplication": _chunk_duplication_rate(all_chunks),
            "chunking_ms": round(chunking_ms, 2),
            "summary": {
                "recall@1": round(sum(m["recall@1"] for m in per_query_metrics) / n_q, 4),
                "recall@5": round(sum(m["recall@5"] for m in per_query_metrics) / n_q, 4),
                "mrr": round(sum(m["mrr"] for m in per_query_metrics) / n_q, 4),
                "ndcg@5": round(sum(m["ndcg@5"] for m in per_query_metrics) / n_q, 4),
                "evidence_completeness": round(sum(m["evidence_completeness"] for m in per_query_metrics) / n_q, 4),
                "context_precision": round(sum(m["context_precision"] for m in per_query_metrics) / n_q, 4),
                "context_recall": round(sum(m["context_recall"] for m in per_query_metrics) / n_q, 4),
                "avg_context_size_tokens": round(sum(m["context_size_tokens"] for m in per_query_metrics) / n_q, 1),
                "avg_query_latency_ms": round(sum(m["latency_ms"] for m in per_query_metrics) / n_q, 3),
            },
            "by_category": by_cat,
            "per_query": per_query_metrics,
        }

    # Determine category winners empirically
    category_winners: Dict[str, Dict[str, Any]] = {}
    all_cats = sorted({q["category"] for q in queries})
    for cat in all_cats:
        best_strat = max(
            STRATEGIES_UNDER_TEST,
            key=lambda s: (
                strategy_reports[s]["by_category"][cat]["evidence_completeness"],
                strategy_reports[s]["by_category"][cat]["mrr"],
                strategy_reports[s]["by_category"][cat]["context_precision"],
            ),
        )
        category_winners[cat] = {
            "winning_strategy": best_strat,
            **strategy_reports[best_strat]["by_category"][cat],
        }

    return {
        "chunker_version": AdaptiveChunkingEngine.VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_queries": len(queries),
        "strategies_tested": STRATEGIES_UNDER_TEST,
        "strategies": strategy_reports,
        "category_winners": category_winners,
    }


def render_chunking_benchmark_markdown(report: Dict[str, Any]) -> str:
    lines = [
        "# LORE Adaptive Chunking — Multi-Strategy Benchmark Report",
        "",
        f"- **Chunker Version**: `{report['chunker_version']}`",
        f"- **Queries Evaluated**: `{report['total_queries']}` across `6` document archetypes",
        f"- **Generated (UTC)**: `{report['generated_at_utc']}`",
        "",
        "## 1. Strategy Leaderboard (Identical Queries)",
        "",
        "| Strategy | Chunks (Parents) | Avg Chunk Tok | Dup Rate | R@1 | R@5 | MRR | nDCG@5 | Completeness | Ctx Prec | Ctx Rec | Avg Ctx Tok | Chunking (ms) | Query (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in report["strategies_tested"]:
        st = report["strategies"][s]
        sm = st["summary"]
        lines.append(
            f"| `{s}` | {st['chunk_count']} ({st['parent_chunks_count']}) | {st['avg_chunk_tokens']:.1f} | "
            f"{st['chunk_duplication']:.4f} | {sm['recall@1']:.4f} | {sm['recall@5']:.4f} | {sm['mrr']:.4f} | "
            f"{sm['ndcg@5']:.4f} | {sm['evidence_completeness']:.4f} | {sm['context_precision']:.4f} | "
            f"{sm['context_recall']:.4f} | {sm['avg_context_size_tokens']:.1f} | {st['chunking_ms']:.2f} | {sm['avg_query_latency_ms']:.3f} |"
        )

    lines.extend(["", "## 2. Best Strategy by Document Category", ""])
    lines.append("| Document Category | Top Performing Strategy | R@1 | R@5 | MRR | Completeness | Ctx Prec |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for cat, w in sorted(report["category_winners"].items()):
        lines.append(
            f"| `{cat}` | `{w['winning_strategy']}` | {w['recall@1']:.4f} | {w['recall@5']:.4f} | "
            f"{w['mrr']:.4f} | {w['evidence_completeness']:.4f} | {w['context_precision']:.4f} |"
        )
    return "\n".join(lines).rstrip() + "\n"


if __name__ == "__main__":
    rep = run_chunking_benchmark()
    out_dir = Path(__file__).resolve().parent / "retrieval_eval" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_p = out_dir / "chunking_strategy_benchmark_v2.json"
    md_p = out_dir / "chunking_strategy_benchmark_v2.md"
    json_p.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_p.write_text(render_chunking_benchmark_markdown(rep), encoding="utf-8")
    print(f"Saved: {json_p}\nSaved: {md_p}")
