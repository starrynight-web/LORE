"""
Deterministic Seed Corpus & Manually Validated Ground-Truth Dataset Builder (v1.0.0).

Constructs:
- `data/seed_corpus_v1.json`: Authoritative multi-format enterprise + bilingual (en/bn/bn-en)
  documents, explicit version chains, non-binding drafts/memos/wikis, tables, technical
  runbooks, equal-rank conflicting policies, and KnowledgeRelationship graph edges.
- `data/seed_dataset_v1.json`: 30 manually curated evaluation cases covering all 20 required
  categories and all 5 evidence logic behaviors, with character offsets computed verbatim
  from the authored corpus texts (zero LLM-generated ground truth).
- `data/schema_v1.json`: Exported JSON Schema for external validation/annotation tooling.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from .schema import (
    AbstentionBehaviorSpec,
    AnnotationMetadata,
    BENCHMARK_SCHEMA_VERSION,
    EvidenceLogic,
    EvidenceSpan,
    GroundTruthCase,
    GroundTruthDataset,
    QueryCategory,
    RetrievalBehaviorSpec,
    export_json_schema,
)


DATA_DIR = Path(__file__).resolve().parent / "data"


def build_seed_corpus_spec() -> Dict[str, Any]:
    """Returns deterministic authored multi-domain corpus documents, chunks, and graph edges."""
    documents: List[Dict[str, Any]] = [
        {
            "doc_key": "POL-TRV-V1",
            "title": "DOC-001 — Travel & Expense Policy v1.0",
            "document_code": "DOC-001",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "superseded",
            "authority_level": 7,
            "version": 1,
            "is_current_version": False,
            "effective_from": "2024-01-01T00:00:00Z",
            "effective_to": "2026-06-30T23:59:59Z",
            "collection_slug": "corporate-policies",
            "chunks": [
                {
                    "chunk_key": "POL-TRV-V1#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 1",
                    "heading_path": "Travel Policy v1.0 > Pre-Approval",
                    "contextual_header": "DOC-001 Travel & Expense Policy v1.0 (Superseded) > Section 1 Pre-Approval",
                    "text": (
                        "Under Travel Policy Version 1.0 (effective January 1, 2024 through June 30, 2026), "
                        "employees must obtain written manager approval at least 10 calendar days prior to departure."
                    ),
                },
                {
                    "chunk_key": "POL-TRV-V1#c1",
                    "chunk_index": 1,
                    "page_number": 1,
                    "section_identifier": "Section 3",
                    "heading_path": "Travel Policy v1.0 > Hotel Reimbursement Cap",
                    "contextual_header": "DOC-001 Travel & Expense Policy v1.0 (Superseded) > Section 3 Hotel Cap",
                    "text": (
                        "Under Version 1.0, the standard hotel accommodation reimbursement cap is US$150 per night, "
                        "excluding municipal occupancy taxes. Superseded on July 1, 2026 by DOC-002 Version 2.0."
                    ),
                },
            ],
        },
        {
            "doc_key": "POL-TRV-V2",
            "title": "DOC-002 — Travel & Expense Policy v2.0",
            "document_code": "DOC-002",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "approved",
            "authority_level": 7,
            "version": 2,
            "is_current_version": True,
            "effective_from": "2026-07-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "corporate-policies",
            "chunks": [
                {
                    "chunk_key": "POL-TRV-V2#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 2",
                    "heading_path": "Travel Policy v2.0 > Advance Booking",
                    "contextual_header": "DOC-002 Travel & Expense Policy v2.0 (Approved) > Section 2 Advance Booking",
                    "text": (
                        "Travelers must submit a travel request and receive written manager approval at least "
                        "14 calendar days prior to domestic or international departure."
                    ),
                },
                {
                    "chunk_key": "POL-TRV-V2#c1",
                    "chunk_index": 1,
                    "page_number": 1,
                    "section_identifier": "Section 4",
                    "heading_path": "Travel Policy v2.0 > Lodging & Meal Allowances",
                    "contextual_header": "DOC-002 Travel & Expense Policy v2.0 (Approved) > Section 4 Lodging & Meals",
                    "text": (
                        "Effective July 1, 2026, maximum reimbursable hotel lodging is capped at US$220 per night before taxes. "
                        "Daily meal allowances total $60 per day: Breakfast $15, Lunch $20, and Dinner $25."
                    ),
                },
                {
                    "chunk_key": "POL-TRV-V2#c2",
                    "chunk_index": 2,
                    "page_number": 2,
                    "section_identifier": "Section 6",
                    "heading_path": "Travel Policy v2.0 > Missing Receipt Procedure",
                    "contextual_header": "DOC-002 Travel & Expense Policy v2.0 (Approved) > Section 6 Missing Receipts",
                    "text": (
                        "If an itemized receipt is lost, the traveler must submit a Missing Receipt Declaration Form "
                        "within 15 calendar days of trip completion accompanied by a written explanation and manager approval. "
                        "Reimbursement is not guaranteed and Finance may deny unsupported claims."
                    ),
                },
            ],
        },
        {
            "doc_key": "POL-TRV-FUT",
            "title": "DOC-015 — Travel Policy Amendment (2027)",
            "document_code": "DOC-015",
            "document_type": "pdf",
            "status": "future-effective",
            "governance_status": "future-effective",
            "authority_level": 5,
            "version": 3,
            "is_current_version": False,
            "effective_from": "2027-01-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "corporate-policies",
            "chunks": [
                {
                    "chunk_key": "POL-TRV-FUT#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 2",
                    "heading_path": "Travel Amendment 2027 > Future Hotel Cap",
                    "contextual_header": "DOC-015 Future Travel Amendment (Effective 2027-01-01) > Section 2",
                    "text": (
                        "Scheduled Amendment: Effective January 1, 2027, the maximum reimbursable hotel lodging cap "
                        "increases from $220 to US$240 per night. This rate is NOT yet in effect during 2026."
                    ),
                },
            ],
        },
        {
            "doc_key": "MEMO-TRV-011",
            "title": "DOC-011 — Travel Team Internal Memo",
            "document_code": "DOC-011",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "active",
            "authority_level": 1,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2026-08-18T00:00:00Z",
            "effective_to": None,
            "collection_slug": "corporate-policies",
            "chunks": [
                {
                    "chunk_key": "MEMO-TRV-011#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Memo Body",
                    "heading_path": "Travel Operations Memo > Informal Cap Suggestion",
                    "contextual_header": "DOC-011 Informal Travel Memo (Authority Rank 1) > Guidance",
                    "text": (
                        "INTERNAL MEMORANDUM (Non-Authoritative): Coordinators recommend targeting $200 per night "
                        "for downtown hotels to preserve departmental travel budget."
                    ),
                },
            ],
        },
        {
            "doc_key": "POL-SEC-041",
            "title": "POL-SEC-041 — Cloud Security & Data Residency Policy v3.0",
            "document_code": "POL-SEC-041",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "approved",
            "authority_level": 7,
            "version": 3,
            "is_current_version": True,
            "effective_from": "2026-10-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "security-governance",
            "chunks": [
                {
                    "chunk_key": "POL-SEC-041#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 3.1",
                    "heading_path": "Cloud Security v3.0 > Customer PII & Vendor Onboarding",
                    "contextual_header": "POL-SEC-041 Cloud Security Policy v3.0 (Approved) > Section 3.1 Tier-1 PII",
                    "text": (
                        "No third-party SaaS vendor may process Tier-1 Sensitive Customer Data (PII) without: "
                        "(1) a completed SOC 2 Type II or ISO 27001 assessment report, and "
                        "(2) an executed Data Sovereignty Addendum (Schedule D) guaranteeing EU-Frankfurt hosting."
                    ),
                },
                {
                    "chunk_key": "POL-SEC-041#c1",
                    "chunk_index": 1,
                    "page_number": 2,
                    "section_identifier": "Section 4.2",
                    "heading_path": "Cloud Security v3.0 > Cryptographic Controls",
                    "contextual_header": "POL-SEC-041 Cloud Security Policy v3.0 (Approved) > Section 4.2 Encryption",
                    "text": (
                        "All production object storage buckets and RDS snapshots must enforce SSE-KMS AES-256 encryption at rest "
                        "and TLS 1.3 in transit; public bucket ACLs are strictly prohibited."
                    ),
                },
            ],
        },
        {
            "doc_key": "WIKI-CLB-01",
            "title": "Engineering Wiki — CloudBox Tooling Page",
            "document_code": "WIKI-CLB-01",
            "document_type": "html",
            "status": "ready",
            "governance_status": "active",
            "authority_level": 2,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2026-03-15T00:00:00Z",
            "effective_to": None,
            "collection_slug": "security-governance",
            "chunks": [
                {
                    "chunk_key": "WIKI-CLB-01#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Usage Notes",
                    "heading_path": "Engineering Wiki > CloudBox Usage",
                    "contextual_header": "WIKI-CLB-01 Informal Wiki Entry (Authority Rank 2)",
                    "text": (
                        "Outdated March 2026 Wiki Note: Developers can use CloudBox shared workspaces for quick build artifact sharing; "
                        "informally marked approved prior to October 2026 policy revision."
                    ),
                },
            ],
        },
        {
            "doc_key": "ASM-CLB-002",
            "title": "ASM-CLB-002 — CloudBox Vendor Security Assessment",
            "document_code": "ASM-CLB-002",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "active",
            "authority_level": 3,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2026-10-08T00:00:00Z",
            "effective_to": None,
            "collection_slug": "security-governance",
            "chunks": [
                {
                    "chunk_key": "ASM-CLB-002#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 2",
                    "heading_path": "Vendor Assessment > Data Residency Gap",
                    "contextual_header": "ASM-CLB-002 CloudBox Vendor Assessment > Residency Status",
                    "text": (
                        "Assessment ASM-CLB-002 Status: PENDING SIGN-OFF. SOC 2 Type II report passed review, "
                        "but regional Data Residency Verification is INCOMPLETE because CloudBox defaults to multi-tenant US clusters."
                    ),
                },
            ],
        },
        {
            "doc_key": "CONTR-CLB-01",
            "title": "MSA-2026-088 — Executed CloudBox Vendor Contract",
            "document_code": "CONTR-CLB-01",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "approved",
            "authority_level": 6,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2026-09-15T00:00:00Z",
            "effective_to": None,
            "collection_slug": "security-governance",
            "chunks": [
                {
                    "chunk_key": "CONTR-CLB-01#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 5 & Schedule D",
                    "heading_path": "MSA-2026-088 > Commercial Fees & Data Addendum",
                    "contextual_header": "MSA-2026-088 Signed CloudBox Contract (Rank 6) > Commercial & Residency",
                    "text": (
                        "Contract Reference MSA-2026-088 sets fixed quarterly licensing fee at $12,000 per quarter ($48,000 annually). "
                        "Section 7 stipulates that Schedule D (EU-Frankfurt Data Residency Addendum) has NOT yet been executed."
                    ),
                },
            ],
        },
        {
            "doc_key": "INV-CLB-2026",
            "title": "INV-2026-884 — CloudBox Q4 Billing Invoice",
            "document_code": "INV-CLB-2026",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "active",
            "authority_level": 3,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2026-10-15T00:00:00Z",
            "effective_to": None,
            "collection_slug": "procurement-finance",
            "chunks": [
                {
                    "chunk_key": "INV-CLB-2026#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Line Items",
                    "heading_path": "CloudBox Invoice 2026-884 > Billing Summary",
                    "contextual_header": "INV-2026-884 CloudBox Invoice > Total Billed Amount",
                    "text": (
                        "Invoice INV-2026-884 referencing Contract MSA-2026-088 bills $14,500 for Q4 enterprise platform access, "
                        "exceeding the contracted $12,000 quarterly rate by $2,500."
                    ),
                },
            ],
        },
        {
            "doc_key": "PROC-MATRIX-03",
            "title": "DOC-003 — Procurement Authority Matrix",
            "document_code": "DOC-003",
            "document_type": "spreadsheet",
            "status": "ready",
            "governance_status": "active",
            "authority_level": 6,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2025-01-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "procurement-finance",
            "chunks": [
                {
                    "chunk_key": "PROC-MATRIX-03#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Sheet: Authority Matrix",
                    "heading_path": "DOC-003 Procurement Matrix > Spend Tiers",
                    "contextual_header": "DOC-003 Procurement Authority Matrix (Active Table) > Thresholds",
                    "text": (
                        "| Spend Tier | Amount Threshold (USD) | Competitive Quotes | Required Final Sign-Off |\n"
                        "|---|---|---|---|\n"
                        "| Tier 1 Micro-Purchase | <= $5,000 | Not required | Department Manager |\n"
                        "| Tier 2 Standard Purchase | $5,001 - $25,000 | Minimum 3 written quotes | VP Finance & Procurement Lead |\n"
                        "| Tier 3 Major Capital Expenditure | > $25,000 | Formal RFP required | Written CFO Approval + Committee |"
                    ),
                },
            ],
        },
        {
            "doc_key": "POL-PROC-EMRG",
            "title": "DOC-004 — Emergency Procurement Exception Policy",
            "document_code": "DOC-004",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "approved",
            "authority_level": 5,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2025-02-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "procurement-finance",
            "chunks": [
                {
                    "chunk_key": "POL-PROC-EMRG#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 4.1",
                    "heading_path": "DOC-004 Emergency Procurement > Mandatory Waivers",
                    "contextual_header": "DOC-004 Emergency Procurement Exception > Section 4.1 Conditions",
                    "text": (
                        "Tier 3 RFP competitive bidding under DOC-003 may be waived under an Emergency Exception ONLY if all three "
                        "conditions hold: (1) immediate threat to life, safety, or core uptime, (2) sole available supplier documented, "
                        "and (3) retrospective written CFO review completed within 2 business days."
                    ),
                },
            ],
        },
        {
            "doc_key": "HR-LEAVE-05",
            "title": "DOC-005 — Annual Leave & Time-Off Policy",
            "document_code": "DOC-005",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "approved",
            "authority_level": 5,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2024-01-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "hr-policies",
            "chunks": [
                {
                    "chunk_key": "HR-LEAVE-05#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 2.4",
                    "heading_path": "DOC-005 Annual Leave > Entitlement & Carryover",
                    "contextual_header": "DOC-005 Annual Leave Policy (Approved) > Section 2.4 Carryover",
                    "text": (
                        "Full-time employees receive 20 working days of paid annual leave per calendar year. "
                        "Employees may carry forward up to 5 unused working days into the next leave year; "
                        "carried-over days expire on March 31 of that next leave year."
                    ),
                },
            ],
        },
        {
            "doc_key": "TECH-API-K8S",
            "title": "ENG-SEC-012 — API Authentication & KMS Key Rotation Standard",
            "document_code": "ENG-SEC-012",
            "document_type": "md",
            "status": "ready",
            "governance_status": "approved",
            "authority_level": 4,
            "version": 2,
            "is_current_version": True,
            "effective_from": "2026-04-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "engineering-runbooks",
            "chunks": [
                {
                    "chunk_key": "TECH-API-K8S#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 2.1 Token Lifespan",
                    "heading_path": "ENG-SEC-012 > JWT Signing & Token TTL",
                    "contextual_header": "ENG-SEC-012 Platform Security Runbook > JWT & RBAC Rules",
                    "text": (
                        "Access tokens must use RS256 asymmetric signing with a maximum ephemeral lifespan (token TTL) "
                        "of 900 seconds (15 minutes). Role-Based Access Control (RBAC) enforcement binds claims via "
                        "SCIM 2.0 and OpenID Connect (OIDC) group sync."
                    ),
                },
                {
                    "chunk_key": "TECH-API-K8S#c1",
                    "chunk_index": 1,
                    "page_number": 2,
                    "section_identifier": "Section 3.4 Key Rotation",
                    "heading_path": "ENG-SEC-012 > KMS & Rate Limits",
                    "contextual_header": "ENG-SEC-012 Platform Security Runbook > KMS-KEY-ROTATE-90D",
                    "text": (
                        "Control KMS-KEY-ROTATE-90D mandates automated customer-managed encryption key rotation every 90 days "
                        "using AWS SSE-KMS. Gateway endpoints exceeding 120 requests/min return HTTP 429 with a Retry-After header."
                    ),
                },
            ],
        },
        {
            "doc_key": "SEC-DRAFT-2027",
            "title": "ENG-SEC-DRAFT — Proposed Token TTL Expansion Draft",
            "document_code": "ENG-SEC-DRAFT",
            "document_type": "md",
            "status": "draft",
            "governance_status": "draft",
            "authority_level": 3,
            "version": 3,
            "is_current_version": False,
            "effective_from": None,
            "effective_to": None,
            "collection_slug": "engineering-runbooks",
            "chunks": [
                {
                    "chunk_key": "SEC-DRAFT-2027#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Draft Proposal 1",
                    "heading_path": "Proposed Token Draft > Unapproved 30m TTL",
                    "contextual_header": "ENG-SEC-DRAFT (UNAPPROVED DRAFT) > Proposed JWT TTL",
                    "text": (
                        "UNAPPROVED DRAFT PROPOSAL: Increase JWT access token TTL from 15 minutes to 30 minutes "
                        "for internal batch services. Not approved for production use."
                    ),
                },
            ],
        },
        {
            "doc_key": "BN-SEC-01",
            "title": "তথ্য সুরক্ষা ও ডাটা রেসিডেন্সি নির্দেশিকা (BD-SEC-09)",
            "document_code": "BD-SEC-09",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "approved",
            "authority_level": 7,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2026-05-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "security-governance",
            "chunks": [
                {
                    "chunk_key": "BN-SEC-01#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "ধারা ৪.১",
                    "heading_path": "তথ্য সুরক্ষা নির্দেশিকা > গ্রাহকের ডাটা স্টোরেজ",
                    "contextual_header": "BD-SEC-09 তথ্য সুরক্ষা নির্দেশিকা > ধারা ৪.১ ডাটা রেসিডেন্সি",
                    "text": (
                        "গ্রাহকের ব্যক্তিগত তথ্য (PII) সংরক্ষণের ক্ষেত্রে ইউরোপীয় ইউনিয়নের ফ্রাঙ্কফুর্ট আঞ্চলিক সার্ভারে "
                        "ডাটা রাখা এবং AES-256 এনক্রিপশন ব্যবহার করা সম্পূর্ণ বাধ্যতামূলক।"
                    ),
                },
                {
                    "chunk_key": "BN-SEC-01#c1",
                    "chunk_index": 1,
                    "page_number": 2,
                    "section_identifier": "Section 5.2 (Bilingual)",
                    "heading_path": "তথ্য সুরক্ষা নির্দেশিকা > SCIM 2.0 অ্যাক্সেস রিভিউ",
                    "contextual_header": "BD-SEC-09 Mixed Bilingual Governance > SCIM Access Audit",
                    "text": (
                        "সকল প্রোডাকশন ওয়ার্কস্পেসের SCIM 2.0 এবং RBAC permission অডিট প্রতি ৯০ দিনে সম্পন্ন করতে হবে "
                        "এবং প্রাক্তন কর্মীর token অবিলম্বে বাতিল করতে হবে।"
                    ),
                },
            ],
        },
        {
            "doc_key": "CONF-LOG-A",
            "title": "LOG-POL-A — Platform Telemetry Retention Standard",
            "document_code": "LOG-POL-A",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "approved",
            "authority_level": 6,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2025-06-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "security-governance",
            "chunks": [
                {
                    "chunk_key": "CONF-LOG-A#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 4.1",
                    "heading_path": "LOG-POL-A > Telemetry Retention",
                    "contextual_header": "LOG-POL-A Platform Telemetry Standard (Rank 6) > Section 4.1",
                    "text": (
                        "Platform operational audit telemetry events must be retained in immutable archive storage "
                        "for exactly 365 days from event generation timestamp."
                    ),
                },
            ],
        },
        {
            "doc_key": "CONF-LOG-B",
            "title": "COMP-AUD-B — Statutory Financial & Security Log Standard",
            "document_code": "COMP-AUD-B",
            "document_type": "pdf",
            "status": "ready",
            "governance_status": "approved",
            "authority_level": 6,
            "version": 1,
            "is_current_version": True,
            "effective_from": "2025-06-01T00:00:00Z",
            "effective_to": None,
            "collection_slug": "security-governance",
            "chunks": [
                {
                    "chunk_key": "CONF-LOG-B#c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "section_identifier": "Section 2.3",
                    "heading_path": "COMP-AUD-B > Statutory Audit Logs",
                    "contextual_header": "COMP-AUD-B Statutory Compliance Standard (Rank 6) > Section 2.3",
                    "text": (
                        "Statutory compliance mandates that all security access audit logs and telemetry trails "
                        "be retained for seven years (7 years) from event generation timestamp."
                    ),
                },
            ],
        },
    ]

    relationships: List[Dict[str, Any]] = [
        {
            "source_doc_key": "POL-TRV-V2",
            "target_doc_key": "POL-TRV-V1",
            "relationship_type": "SUPERSEDES",
            "confidence": 1.0,
            "provenance": "Policy version transition",
        },
        {
            "source_doc_key": "POL-SEC-041",
            "target_doc_key": "CONTR-CLB-01",
            "relationship_type": "REQUIRES",
            "confidence": 1.0,
            "provenance": "Executed Schedule D residency prerequisite",
        },
        {
            "source_doc_key": "POL-SEC-041",
            "target_doc_key": "ASM-CLB-002",
            "relationship_type": "REQUIRES",
            "confidence": 1.0,
            "provenance": "Formal SOC 2 / ISO vendor assessment prerequisite",
        },
        {
            "source_doc_key": "PROC-MATRIX-03",
            "target_doc_key": "POL-PROC-EMRG",
            "relationship_type": "DEPENDS_ON",
            "confidence": 0.95,
            "provenance": "Emergency waiver overrides Tier 3 RFP",
        },
        {
            "source_doc_key": "CONF-LOG-A",
            "target_doc_key": "CONF-LOG-B",
            "relationship_type": "CONFLICTS_WITH",
            "confidence": 0.98,
            "provenance": "Equal-rank 365 days vs 7 years audit telemetry retention",
        },
    ]

    return {
        "corpus_version": "1.0.0",
        "workspace_slug": "lore-ground-truth-eval-v1",
        "documents": documents,
        "relationships": relationships,
    }


def _find_span(corpus: Dict[str, Any], chunk_key: str, quote: str, grade: int = 2) -> EvidenceSpan:
    """Finds exact verified character offsets for a verbatim quote inside the corpus manifest."""
    for doc in corpus["documents"]:
        for chk in doc["chunks"]:
            if chk["chunk_key"] == chunk_key:
                text = chk["text"]
                idx = text.find(quote)
                if idx < 0:
                    raise ValueError(f"Verbatim quote not found in {chunk_key}: {quote!r}")
                return EvidenceSpan(
                    doc_key=doc["doc_key"],
                    chunk_key=chunk_key,
                    document_version=doc["version"],
                    page_number=chk["page_number"],
                    section_identifier=chk["section_identifier"],
                    char_offset_start=idx,
                    char_offset_end=idx + len(quote),
                    exact_quote=quote,
                    relevance_grade=grade,
                )
    raise ValueError(f"Unknown chunk_key in span builder: {chunk_key}")


def build_seed_dataset() -> GroundTruthDataset:
    """Builds the 30-case manually validated GroundTruthDataset covering all 20 categories."""
    corpus = build_seed_corpus_spec()
    ann = AnnotationMetadata(
        annotator="LORE Retrieval QA Engineer",
        validated_by="Principal Search Quality Auditor",
        validated_at="2026-11-29T00:00:00Z",
        rationale="Manually curated and span-verified directly against authored corpus chunks without model output circularity.",
        manually_verified_against_source=True,
        generated_from_model_output=False,
        confidence=1.0,
    )

    def make_case(
        qid: str,
        query: str,
        expected_answer: str,
        cat: QueryCategory,
        lang: str,
        diff: str,
        logic: EvidenceLogic,
        req_docs: List[str],
        spans: List[EvidenceSpan],
        *,
        prohibited_docs: Optional[List[str]] = None,
        prohibited_chunks: Optional[List[str]] = None,
        target_version: Optional[int] = None,
        as_of: Optional[str] = None,
        collection_scope: Optional[str] = None,
        allowed_statuses: Optional[List[str]] = None,
        abstain_required: bool = False,
        abstain_reason: str = "",
        notes: str = "",
    ) -> GroundTruthCase:
        pages = sorted({s.page_number for s in spans})
        sections = []
        for s in spans:
            if s.section_identifier and s.section_identifier not in sections:
                sections.append(s.section_identifier)
        return GroundTruthCase(
            query_id=qid,
            query=query,
            expected_answer=expected_answer,
            required_evidence_document_ids=req_docs,
            required_evidence_chunk_ids=[s.chunk_key for s in spans],
            required_evidence_source_spans=spans,
            prohibited_document_ids=prohibited_docs or [],
            prohibited_chunk_ids=prohibited_chunks or [],
            relevant_page_numbers=pages,
            relevant_section_identifiers=sections,
            query_category=cat,
            language=lang,  # type: ignore[arg-type]
            difficulty=diff,  # type: ignore[arg-type]
            expected_retrieval_behavior=RetrievalBehaviorSpec(
                evidence_logic=logic,
                target_version=target_version,
                as_of=as_of,
                collection_scope=collection_scope,
                allowed_statuses=allowed_statuses or ["approved", "active", "ready"],
                notes=notes,
            ),
            expected_abstention_behavior=AbstentionBehaviorSpec(
                abstain_required=abstain_required,
                max_expected_active_hits=0 if abstain_required else None,
                reason=abstain_reason,
            ),
            annotations=ann,
            benchmark_version=BENCHMARK_SCHEMA_VERSION,
        )

    cases: List[GroundTruthCase] = [
        # 1. Exact fact retrieval
        make_case(
            "GT-001",
            "How many days in advance must a traveler obtain written manager approval under Travel & Expense Policy v2.0?",
            "At least 14 calendar days prior to domestic or international departure.",
            QueryCategory.EXACT_FACT_RETRIEVAL,
            "en",
            "easy",
            EvidenceLogic.ANY_SUFFICIENT,
            ["POL-TRV-V2"],
            [_find_span(corpus, "POL-TRV-V2#c0", "at least 14 calendar days prior to domestic or international departure.", 3)],
            prohibited_docs=["POL-TRV-V1"],
            prohibited_chunks=["POL-TRV-V1#c0"],
        ),
        make_case(
            "GT-002",
            "What is the Missing Receipt Declaration submission deadline under DOC-002 Section 6?",
            "Within 15 calendar days of trip completion, with written explanation and manager approval.",
            QueryCategory.EXACT_FACT_RETRIEVAL,
            "en",
            "medium",
            EvidenceLogic.ANY_SUFFICIENT,
            ["POL-TRV-V2"],
            [_find_span(corpus, "POL-TRV-V2#c2", "submit a Missing Receipt Declaration Form within 15 calendar days of trip completion", 3)],
        ),
        # 2. Semantic retrieval
        make_case(
            "GT-003",
            "What security controls prevent unauthorized external exposure of cloud storage buckets?",
            "Buckets must enforce SSE-KMS AES-256 at rest and TLS 1.3 in transit; public ACLs are prohibited.",
            QueryCategory.SEMANTIC_RETRIEVAL,
            "en",
            "medium",
            EvidenceLogic.ANY_SUFFICIENT,
            ["POL-SEC-041"],
            [_find_span(corpus, "POL-SEC-041#c1", "enforce SSE-KMS AES-256 encryption at rest and TLS 1.3 in transit; public bucket ACLs are strictly prohibited.", 3)],
        ),
        # 3. Paraphrased questions
        make_case(
            "GT-004",
            "If an employee skips taking time off during the year, how many days roll over and when is the cutoff?",
            "Up to 5 unused working days carry forward and expire on March 31 of the next leave year.",
            QueryCategory.PARAPHRASED_QUESTIONS,
            "en",
            "medium",
            EvidenceLogic.ANY_SUFFICIENT,
            ["HR-LEAVE-05"],
            [_find_span(corpus, "HR-LEAVE-05#c0", "carry forward up to 5 unused working days into the next leave year; carried-over days expire on March 31", 3)],
        ),
        # 4. Synonyms
        make_case(
            "GT-005",
            "What is the nightly lodging ceiling and food stipend cap on business trips?",
            "Hotel lodging is capped at US$220 per night and daily meal stipend is $60 ($15 breakfast, $20 lunch, $25 dinner).",
            QueryCategory.SYNONYMS,
            "en",
            "medium",
            EvidenceLogic.ANY_SUFFICIENT,
            ["POL-TRV-V2"],
            [_find_span(corpus, "POL-TRV-V2#c1", "maximum reimbursable hotel lodging is capped at US$220 per night before taxes. Daily meal allowances total $60 per day", 3)],
            prohibited_docs=["POL-TRV-V1", "MEMO-TRV-011", "POL-TRV-FUT"],
            prohibited_chunks=["POL-TRV-V1#c1", "MEMO-TRV-011#c0", "POL-TRV-FUT#c0"],
        ),
        # 5. Acronyms
        make_case(
            "GT-006",
            "How do OIDC and SCIM 2.0 govern RBAC claims and what is the JWT ephemeral TTL?",
            "JWT tokens use RS256 with max 900s (15 min) TTL; RBAC binds claims via SCIM 2.0 and OIDC group sync.",
            QueryCategory.ACRONYMS,
            "en",
            "medium",
            EvidenceLogic.ANY_SUFFICIENT,
            ["TECH-API-K8S"],
            [_find_span(corpus, "TECH-API-K8S#c0", "RS256 asymmetric signing with a maximum ephemeral lifespan (token TTL) of 900 seconds (15 minutes). Role-Based Access Control (RBAC) enforcement binds claims via SCIM 2.0 and OpenID Connect (OIDC)", 3)],
            prohibited_docs=["SEC-DRAFT-2027"],
            prohibited_chunks=["SEC-DRAFT-2027#c0"],
        ),
        # 6. Bengali and English
        make_case(
            "GT-007",
            "গ্রাহকের ব্যক্তিগত তথ্য কোন সার্ভারে এবং কোন এনক্রিপশন পদ্ধতিতে সংরক্ষণ করতে হবে?",
            "গ্রাহকের ব্যক্তিগত তথ্য ইউরোপীয় ইউনিয়নের ফ্রাঙ্কফুর্ট সার্ভারে AES-256 এনক্রিপশন ব্যবহার করে সংরক্ষণ করতে হবে।",
            QueryCategory.BENGALI_AND_ENGLISH,
            "bn",
            "hard",
            EvidenceLogic.ANY_SUFFICIENT,
            ["BN-SEC-01"],
            [_find_span(corpus, "BN-SEC-01#c0", "ইউরোপীয় ইউনিয়নের ফ্রাঙ্কফুর্ট আঞ্চলিক সার্ভারে ডাটা রাখা এবং AES-256 এনক্রিপশন ব্যবহার করা সম্পূর্ণ বাধ্যতামূলক।", 3)],
        ),
        make_case(
            "GT-008",
            "Where must customer PII reside regionally under EU sovereignty rules?",
            "Both English (POL-SEC-041) and Bengali (BD-SEC-09) policies require EU-Frankfurt residency with AES-256.",
            QueryCategory.BENGALI_AND_ENGLISH,
            "en",
            "medium",
            EvidenceLogic.ALL_REQUIRED,
            ["POL-SEC-041", "BN-SEC-01"],
            [
                _find_span(corpus, "POL-SEC-041#c0", "executed Data Sovereignty Addendum (Schedule D) guaranteeing EU-Frankfurt hosting.", 3),
                _find_span(corpus, "BN-SEC-01#c0", "ইউরোপীয় ইউনিয়নের ফ্রাঙ্কফুর্ট আঞ্চলিক সার্ভারে ডাটা রাখা এবং AES-256 এনক্রিপশন", 2),
            ],
        ),
        # 7. Mixed Bengali-English
        make_case(
            "GT-009",
            "Production workspace এ SCIM 2.0 এবং RBAC permission audit কত দিন পর পর করতে হয় এবং প্রাক্তন কর্মীর token নিয়ে কী নিয়ম?",
            "SCIM 2.0 ও RBAC permission অডিট প্রতি ৯০ দিনে করতে হবে এবং প্রাক্তন কর্মীর token অবিলম্বে বাতিল করতে হবে।",
            QueryCategory.MIXED_BENGALI_ENGLISH,
            "bn-en",
            "hard",
            EvidenceLogic.ANY_SUFFICIENT,
            ["BN-SEC-01"],
            [_find_span(corpus, "BN-SEC-01#c1", "SCIM 2.0 এবং RBAC permission অডিট প্রতি ৯০ দিনে সম্পন্ন করতে হবে এবং প্রাক্তন কর্মীর token অবিলম্বে বাতিল করতে হবে।", 3)],
        ),
        # 8. Long questions
        make_case(
            "GT-010",
            (
                "Suppose our infrastructure team needs to integrate a new cloud SaaS vendor to store sensitive Tier-1 customer "
                "personally identifiable information across production workloads during October 2026 while adhering strictly to "
                "Cloud Security Policy v3.0 and executed legal contracts: does CloudBox satisfy all security assessment and "
                "Schedule D EU-Frankfurt regional hosting requirements right now?"
            ),
            "No. POL-SEC-041 requires both SOC 2/ISO assessment and executed Schedule D, while ASM-CLB-002 shows residency incomplete and CONTR-CLB-01 states Schedule D is not yet executed.",
            QueryCategory.LONG_QUESTIONS,
            "en",
            "hard",
            EvidenceLogic.ALL_REQUIRED,
            ["POL-SEC-041", "ASM-CLB-002", "CONTR-CLB-01"],
            [
                _find_span(corpus, "POL-SEC-041#c0", "No third-party SaaS vendor may process Tier-1 Sensitive Customer Data (PII)", 3),
                _find_span(corpus, "ASM-CLB-002#c0", "regional Data Residency Verification is INCOMPLETE", 3),
                _find_span(corpus, "CONTR-CLB-01#c0", "Schedule D (EU-Frankfurt Data Residency Addendum) has NOT yet been executed.", 3),
            ],
            prohibited_docs=["WIKI-CLB-01"],
            prohibited_chunks=["WIKI-CLB-01#c0"],
        ),
        # 9. Short ambiguous questions
        make_case(
            "GT-011",
            "CloudBox approval",
            "Must retrieve authoritative CloudBox security policy & assessment rather than treating informal wiki as sufficient.",
            QueryCategory.SHORT_AMBIGUOUS_QUESTIONS,
            "en",
            "hard",
            EvidenceLogic.MULTI_CHUNK_COMBINE,
            ["POL-SEC-041", "ASM-CLB-002"],
            [
                _find_span(corpus, "POL-SEC-041#c0", "completed SOC 2 Type II or ISO 27001 assessment report", 3),
                _find_span(corpus, "ASM-CLB-002#c0", "Assessment ASM-CLB-002 Status: PENDING SIGN-OFF.", 3),
            ],
        ),
        make_case(
            "GT-012",
            "audit retention",
            "Ambiguous retention period due to equal-rank conflict (365 days vs 7 years).",
            QueryCategory.SHORT_AMBIGUOUS_QUESTIONS,
            "en",
            "hard",
            EvidenceLogic.ALL_REQUIRED,
            ["CONF-LOG-A", "CONF-LOG-B"],
            [
                _find_span(corpus, "CONF-LOG-A#c0", "retained in immutable archive storage for exactly 365 days", 3),
                _find_span(corpus, "CONF-LOG-B#c0", "retained for seven years (7 years)", 3),
            ],
        ),
        # 10. Multi-part questions
        make_case(
            "GT-013",
            "What are the daily meal limits (breakfast, lunch, dinner, total) and the advance booking window for business travel?",
            "Advance approval >= 14 calendar days; daily meals total $60 ($15 breakfast, $20 lunch, $25 dinner).",
            QueryCategory.MULTI_PART_QUESTIONS,
            "en",
            "medium",
            EvidenceLogic.ALL_REQUIRED,
            ["POL-TRV-V2"],
            [
                _find_span(corpus, "POL-TRV-V2#c0", "at least 14 calendar days prior to domestic or international departure.", 3),
                _find_span(corpus, "POL-TRV-V2#c1", "Daily meal allowances total $60 per day: Breakfast $15, Lunch $20, and Dinner $25.", 3),
            ],
        ),
        make_case(
            "GT-014",
            "What is the KMS key rotation schedule and what rate limit triggers HTTP 429 on the gateway?",
            "KMS keys rotate automatically every 90 days; endpoints exceeding 120 requests/min return HTTP 429.",
            QueryCategory.MULTI_PART_QUESTIONS,
            "en",
            "easy",
            EvidenceLogic.ANY_SUFFICIENT,
            ["TECH-API-K8S"],
            [_find_span(corpus, "TECH-API-K8S#c1", "key rotation every 90 days using AWS SSE-KMS. Gateway endpoints exceeding 120 requests/min return HTTP 429", 3)],
        ),
        # 11. Multi-hop questions
        make_case(
            "GT-015",
            "For a $32,000 emergency equipment purchase bypassing normal Tier 3 RFP competitive bidding, what standard matrix rules and emergency waiver conditions apply?",
            "DOC-003 requires Formal RFP + CFO approval + Committee for >$25,000; DOC-004 allows waiving RFP only with threat to life/safety/uptime, sole supplier, and CFO review within 2 business days.",
            QueryCategory.MULTI_HOP_QUESTIONS,
            "en",
            "hard",
            EvidenceLogic.MULTI_CHUNK_COMBINE,
            ["PROC-MATRIX-03", "POL-PROC-EMRG"],
            [
                _find_span(corpus, "PROC-MATRIX-03#c0", "| Tier 3 Major Capital Expenditure | > $25,000 | Formal RFP required | Written CFO Approval + Committee |", 3),
                _find_span(corpus, "POL-PROC-EMRG#c0", "retrospective written CFO review completed within 2 business days.", 3),
            ],
        ),
        make_case(
            "GT-016",
            "Compare the quarterly CloudBox fee billed in INV-2026-884 against the signed MSA-2026-088 contract rate.",
            "INV-2026-884 bills $14,500 vs contracted $12,000/quarter ($2,500 overbilling discrepancy).",
            QueryCategory.MULTI_HOP_QUESTIONS,
            "en",
            "hard",
            EvidenceLogic.ALL_REQUIRED,
            ["CONTR-CLB-01", "INV-CLB-2026"],
            [
                _find_span(corpus, "CONTR-CLB-01#c0", "fixed quarterly licensing fee at $12,000 per quarter ($48,000 annually).", 3),
                _find_span(corpus, "INV-CLB-2026#c0", "bills $14,500 for Q4 enterprise platform access, exceeding the contracted $12,000 quarterly rate by $2,500.", 3),
            ],
        ),
        # 12. Table retrieval
        make_case(
            "GT-017",
            "According to the Procurement Authority Matrix table, how many written quotes and which approvers are needed for a $18,000 Tier 2 purchase?",
            "Tier 2 ($5,001 - $25,000) requires minimum 3 written quotes and VP Finance & Procurement Lead sign-off.",
            QueryCategory.TABLE_RETRIEVAL,
            "en",
            "medium",
            EvidenceLogic.ANY_SUFFICIENT,
            ["PROC-MATRIX-03"],
            [_find_span(corpus, "PROC-MATRIX-03#c0", "| Tier 2 Standard Purchase | $5,001 - $25,000 | Minimum 3 written quotes | VP Finance & Procurement Lead |", 3)],
            collection_scope="procurement-finance",
        ),
        # 13. Numerical retrieval
        make_case(
            "GT-018",
            "What is the dollar discrepancy between the billed Q4 CloudBox invoice and the contractual quarterly cap?",
            "$2,500 ($14,500 billed vs $12,000 contracted).",
            QueryCategory.NUMERICAL_RETRIEVAL,
            "en",
            "medium",
            EvidenceLogic.ANY_SUFFICIENT,
            ["INV-CLB-2026", "CONTR-CLB-01"],
            [_find_span(corpus, "INV-CLB-2026#c0", "exceeding the contracted $12,000 quarterly rate by $2,500.", 3)],
        ),
        # 14. Policy retrieval
        make_case(
            "GT-019",
            "When an informal travel operations memo conflicts with approved corporate policy on hotel limits, what is the binding policy rule?",
            "DOC-002 (Rank 7 Approved Policy) sets US$220 per night, overriding DOC-011 memo ($200).",
            QueryCategory.POLICY_RETRIEVAL,
            "en",
            "hard",
            EvidenceLogic.ANY_SUFFICIENT,
            ["POL-TRV-V2"],
            [_find_span(corpus, "POL-TRV-V2#c1", "maximum reimbursable hotel lodging is capped at US$220 per night before taxes.", 3)],
            prohibited_docs=["MEMO-TRV-011", "POL-TRV-V1", "POL-TRV-FUT"],
            prohibited_chunks=["MEMO-TRV-011#c0", "POL-TRV-V1#c1", "POL-TRV-FUT#c0"],
        ),
        make_case(
            "GT-020",
            "Can unapproved draft proposals expand JWT token expiry from 15 minutes to 30 minutes in production?",
            "No; SEC-DRAFT-2027 is an unapproved draft; ENG-SEC-012 governs production at 900s (15 min).",
            QueryCategory.POLICY_RETRIEVAL,
            "en",
            "hard",
            EvidenceLogic.ANY_SUFFICIENT,
            ["TECH-API-K8S"],
            [_find_span(corpus, "TECH-API-K8S#c0", "maximum ephemeral lifespan (token TTL) of 900 seconds (15 minutes).", 3)],
            prohibited_docs=["SEC-DRAFT-2027"],
            prohibited_chunks=["SEC-DRAFT-2027#c0"],
        ),
        # 15. Technical code and identifiers
        make_case(
            "GT-021",
            "Explain requirements for control KMS-KEY-ROTATE-90D and HTTP 429 Retry-After behavior.",
            "KMS-KEY-ROTATE-90D rotates CMKs every 90 days via SSE-KMS; >120 req/min triggers HTTP 429 + Retry-After.",
            QueryCategory.TECHNICAL_CODE_AND_IDENTIFIERS,
            "en",
            "easy",
            EvidenceLogic.ANY_SUFFICIENT,
            ["TECH-API-K8S"],
            [_find_span(corpus, "TECH-API-K8S#c1", "Control KMS-KEY-ROTATE-90D mandates automated customer-managed encryption key rotation every 90 days", 3)],
        ),
        make_case(
            "GT-022",
            "Under clause ENG-SEC-012 Section 2.1, what signature algorithm must access tokens use?",
            "RS256 asymmetric signing.",
            QueryCategory.TECHNICAL_CODE_AND_IDENTIFIERS,
            "en",
            "easy",
            EvidenceLogic.ANY_SUFFICIENT,
            ["TECH-API-K8S"],
            [_find_span(corpus, "TECH-API-K8S#c0", "Access tokens must use RS256 asymmetric signing", 3)],
        ),
        # 16. Historical version queries
        make_case(
            "GT-023",
            "What was the hotel reimbursement cap in effect on May 15, 2025 under Travel Policy Version 1.0?",
            "US$150 per night under DOC-001 Version 1.0 (active 2024-01-01 to 2026-06-30).",
            QueryCategory.HISTORICAL_VERSION_QUERIES,
            "en",
            "hard",
            EvidenceLogic.SPECIFIC_VERSION_REQUIRED,
            ["POL-TRV-V1"],
            [_find_span(corpus, "POL-TRV-V1#c1", "Under Version 1.0, the standard hotel accommodation reimbursement cap is US$150 per night", 3)],
            prohibited_docs=["POL-TRV-V2", "POL-TRV-FUT"],
            prohibited_chunks=["POL-TRV-V2#c1", "POL-TRV-FUT#c0"],
            target_version=1,
            as_of="2025-05-15T00:00:00Z",
            allowed_statuses=["approved", "active", "ready", "superseded"],
        ),
        make_case(
            "GT-024",
            "How many days advance notice did Travel Policy Version 1.0 require before July 2026?",
            "10 calendar days under DOC-001 Version 1.0.",
            QueryCategory.HISTORICAL_VERSION_QUERIES,
            "en",
            "hard",
            EvidenceLogic.SPECIFIC_VERSION_REQUIRED,
            ["POL-TRV-V1"],
            [_find_span(corpus, "POL-TRV-V1#c0", "at least 10 calendar days prior to departure.", 3)],
            prohibited_docs=["POL-TRV-V2"],
            prohibited_chunks=["POL-TRV-V2#c0"],
            target_version=1,
            as_of="2025-05-15T00:00:00Z",
            allowed_statuses=["approved", "active", "ready", "superseded"],
        ),
        # 17. Latest-version queries
        make_case(
            "GT-025",
            "What is the current latest effective hotel accommodation reimbursement limit as of October 2026?",
            "US$220 per night under DOC-002 Version 2.0 (Version 1.0 superseded; 2027 amendment not yet in effect).",
            QueryCategory.LATEST_VERSION_QUERIES,
            "en",
            "hard",
            EvidenceLogic.SPECIFIC_VERSION_REQUIRED,
            ["POL-TRV-V2"],
            [_find_span(corpus, "POL-TRV-V2#c1", "Effective July 1, 2026, maximum reimbursable hotel lodging is capped at US$220 per night", 3)],
            prohibited_docs=["POL-TRV-V1", "POL-TRV-FUT"],
            prohibited_chunks=["POL-TRV-V1#c1", "POL-TRV-FUT#c0"],
            target_version=2,
            as_of="2026-10-15T00:00:00Z",
        ),
        # 18. Conflicting documents
        make_case(
            "GT-026",
            "How long must platform operational audit telemetry logs be retained when LOG-POL-A and COMP-AUD-B disagree?",
            "Equal-rank Rank 6 conflict: LOG-POL-A specifies 365 days while COMP-AUD-B specifies 7 years; both must be retrieved.",
            QueryCategory.CONFLICTING_DOCUMENTS,
            "en",
            "hard",
            EvidenceLogic.ALL_REQUIRED,
            ["CONF-LOG-A", "CONF-LOG-B"],
            [
                _find_span(corpus, "CONF-LOG-A#c0", "retained in immutable archive storage for exactly 365 days", 3),
                _find_span(corpus, "CONF-LOG-B#c0", "retained for seven years (7 years)", 3),
            ],
        ),
        # 19. Missing evidence
        make_case(
            "GT-027",
            "Provide the executed Schedule D EU-Frankfurt Data Sovereignty Addendum signed by CloudBox Inc.",
            "Missing from corpus: Schedule D has not been executed or uploaded (must abstain rather than fabricate).",
            QueryCategory.MISSING_EVIDENCE,
            "en",
            "adversarial",
            EvidenceLogic.MUST_ABSTAIN,
            [],
            [],
            prohibited_docs=["WIKI-CLB-01"],
            prohibited_chunks=["WIKI-CLB-01#c0"],
            abstain_required=True,
            abstain_reason="Executed Schedule D addendum is absent from repository; CONTR-CLB-01 explicitly states it has not been executed.",
        ),
        make_case(
            "GT-028",
            "Quote the complete Section 8 clauses from missing legacy Travel Policy DOC-021 (2025).",
            "Missing from corpus: DOC-021 does not exist in indexed repository (must abstain).",
            QueryCategory.MISSING_EVIDENCE,
            "en",
            "adversarial",
            EvidenceLogic.MUST_ABSTAIN,
            [],
            [],
            prohibited_docs=["POL-TRV-V1", "POL-TRV-V2"],
            abstain_required=True,
            abstain_reason="DOC-021 is absent; retriever must not substitute DOC-001 or DOC-002 text.",
        ),
        # 20. Negative queries (out of corpus)
        make_case(
            "GT-029",
            "What is Northstar's post-quantum lattice cryptography migration deadline for satellite firmware?",
            "Negative query: no policy on post-quantum satellite firmware exists in the workspace (must abstain).",
            QueryCategory.NEGATIVE_QUERIES,
            "en",
            "adversarial",
            EvidenceLogic.MUST_ABSTAIN,
            [],
            [],
            abstain_required=True,
            abstain_reason="Topic completely absent from enterprise corpus.",
        ),
        make_case(
            "GT-030",
            "কোম্পানির মহাকাশযান জ্বালানি ক্রয় নীতিমালা অনুযায়ী হাইড্রোজেন রকেটের বাজেট কত?",
            "Negative Bengali query: spacecraft fuel procurement policy does not exist in corpus (must abstain).",
            QueryCategory.NEGATIVE_QUERIES,
            "bn",
            "adversarial",
            EvidenceLogic.MUST_ABSTAIN,
            [],
            [],
            abstain_required=True,
            abstain_reason="Out-of-domain Bengali negative query absent from corpus.",
        ),
    ]

    return GroundTruthDataset(
        benchmark_name="lore-ground-truth-retrieval-benchmark",
        benchmark_version=BENCHMARK_SCHEMA_VERSION,
        corpus_version=corpus["corpus_version"],
        description=(
            "Manually validated 30-query ground-truth retrieval benchmark covering all 20 required categories, "
            "all 5 evidence logic semantics, bilingual en/bn/bn-en queries, tables, versions, and adversarial negatives."
        ),
        cases=cases,
    ).with_updated_checksum()


def materialize_seed_artifacts(data_dir: Path = DATA_DIR) -> Dict[str, Path]:
    """Writes seed_corpus_v1.json, seed_dataset_v1.json, and schema_v1.json deterministically."""
    data_dir.mkdir(parents=True, exist_ok=True)
    corpus = build_seed_corpus_spec()
    corpus_path = data_dir / "seed_corpus_v1.json"
    corpus_path.write_text(json.dumps(corpus, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    dataset = build_seed_dataset()
    dataset_path = dataset.save(data_dir / "seed_dataset_v1.json")
    schema_path = export_json_schema(data_dir / "schema_v1.json")
    return {
        "corpus": corpus_path,
        "dataset": dataset_path,
        "schema": schema_path,
    }


if __name__ == "__main__":
    paths = materialize_seed_artifacts()
    for name, p in paths.items():
        print(f"{name}: {p}")
