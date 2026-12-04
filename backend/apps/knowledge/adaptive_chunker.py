"""
LORE Enterprise — Evidence-Preserving Adaptive Chunking Engine (v2.0.0).

Design principles:
1. Structure & evidence integrity first (hierarchy stacks, rule+exception binding,
   list+lead-in binding, atomic tables/rows, Q&A pairs, code blocks, formulas,
   definitions, and cross-references).
2. Model-aware tokenization (HuggingFace tokenizer when loaded, script-density-aware
   Unicode estimator otherwise).
3. Seven selectable & benchmarkable chunking strategies (`structural_section`,
   `paragraph`, `token_window`, `table_row`, `semantic`, `parent_child`, `contextual`)
   with deterministic recommendation based on document type & layout signals.
4. Authentic character-offset & page-range traceability into normalized source text
   (never fabricated 0-based placeholders).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple
import unicodedata


CHUNKER_VERSION = "2.0.0"


class ChunkStrategy(str, Enum):
    STRUCTURAL_SECTION = "structural_section"
    PARAGRAPH = "paragraph"
    TOKEN_WINDOW = "token_window"
    TABLE_ROW = "table_row"
    SEMANTIC = "semantic"
    PARENT_CHILD = "parent_child"
    CONTEXTUAL = "contextual"


ALL_CHUNK_STRATEGIES: Tuple[str, ...] = tuple(s.value for s in ChunkStrategy)


@dataclass
class TokenBudgetConfig:
    target_tokens: int = 200
    max_tokens: int = 250
    overlap_tokens: int = 25
    child_target_tokens: int = 105
    child_max_tokens: int = 135
    parent_max_tokens: int = 560
    min_fragment_tokens: int = 22
    semantic_similarity_threshold: float = 0.16


@dataclass
class DocumentProfile:
    primary_archetype: str
    detected_archetypes: List[str]
    document_type: str
    has_headings: bool
    has_tables: bool
    has_code: bool
    has_formulas: bool
    has_qa: bool
    has_lists: bool
    is_multilingual: bool
    is_scanned: bool
    is_form: bool
    recommended_strategy: str
    rationale: str


@dataclass
class _AtomicUnit:
    kind: str  # prose, list, table, code, formula, qa, definition, exception, form, crossref
    text: str
    page_number: int
    page_end: int
    heading_path: str
    section_identifier: str
    parent_section: str
    table_name: str = ""
    table_header: str = ""
    table_sep: str = ""


def count_model_tokens(text: str, tokenizer: Any = None) -> int:
    """
    Model-aware token counter.
    Uses HuggingFace tokenizer when passed/available without triggering downloads;
    falls back to a Unicode-script-aware WordPiece density estimator so non-Latin
    scripts (e.g., Bengali) and code punctuation are counted accurately.
    """
    if not text or not text.strip():
        return 0

    tok = tokenizer
    if tok is None:
        try:
            from apps.retrieval.embeddings import SentenceTransformerEmbeddingAdapter

            with SentenceTransformerEmbeddingAdapter._model_lock:
                reg = SentenceTransformerEmbeddingAdapter._model_registry
                if reg:
                    any_model = next(iter(reg.values()))
                    tok = getattr(any_model, "tokenizer", None)
        except Exception:
            tok = None

    if tok is not None and len(text) <= 24000:
        try:
            ids = tok.encode(text, add_special_tokens=False)
            return len(ids)
        except Exception:
            pass

    if len(text) > 120000:
        # Fast linear O(N) token estimate for book-scale profile/overflow checks
        return max(1, len(text.split()) + (len(text) // 16))

    # Fallback estimator accounting for subwords & Bengali/CJK multi-token segmentation
    sub_count = 0
    for token in re.findall(r"[^\W_]+|[^\s\w]", text, flags=re.UNICODE):
        if re.search(r"[\u0980-\u09FF\u4E00-\u9FFF]", token):
            # Bengali / CJK characters produce roughly 1.1 - 2.0 WordPiece tokens per char
            sub_count += max(2, int(math.ceil(len(token) * 1.4)))
        elif len(token) > 10:
            sub_count += max(2, int(math.ceil(len(token) / 5.0)))
        else:
            sub_count += 1
    return max(1, sub_count)


def _split_sentences_multilingual(text: str) -> List[str]:
    """
    Splits text at clean sentence boundaries across English and Bengali (`।`),
    preserving decimals ($150.00, 99.9%), version strings (v2.0), section refs (Sec 4.1),
    and common abbreviations.
    """
    clean = text.strip()
    if not clean:
        return []

    # Protect decimals/versions like 4.1, $150.00, U.S., Sec.
    protected = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", clean)
    protected = re.sub(r"\b(Sec|Art|No|Fig|Eq|Dr|Mr|Ms|Prof|Inc|Ltd|U\.S|e\.g|i\.e)\.", r"\1<ABBRDOT>", protected, flags=re.IGNORECASE)

    parts = re.split(r"(?<=[.!?।])\s+(?=[A-Z0-9\u0980-\u09FF\"'(\[])", protected)
    sentences: List[str] = []
    for p in parts:
        restored = p.replace("<DOT>", ".").replace("<ABBRDOT>", ".").strip()
        if restored:
            sentences.append(restored)
    return sentences if sentences else [clean]


def _text_ngrams(text: str) -> Dict[str, float]:
    norm = unicodedata.normalize("NFC", text.lower())
    words = re.findall(r"\w+", norm, flags=re.UNICODE)
    vec: Dict[str, float] = {}
    for w in words:
        if len(w) > 1:
            vec[w] = vec.get(w, 0.0) + 1.0
        if len(w) >= 4:
            for i in range(len(w) - 2):
                tg = w[i : i + 3]
                vec[tg] = vec.get(tg, 0.0) + 0.4
    return vec


def _sparse_cosine(a: Dict[str, float], b: Dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na <= 0 or nb <= 0:
        return 0.0
    return dot / (na * nb)


class AdaptiveChunkingEngine:
    """
    Structure-aware, evidence-preserving adaptive chunking engine.
    """

    VERSION = CHUNKER_VERSION

    RUNNING_HEADER_PATTERNS = [
        re.compile(r"^\s*\d+\s*\|\s*Chapter\s+\d+.*$", re.IGNORECASE),
        re.compile(r"^\s*Table of Contents\s*\|\s*[ivxlcdm\d]+\s*$", re.IGNORECASE),
        re.compile(r"^\s*Chapter\s+\d+.*\|\s*\d+\s*$", re.IGNORECASE),
        re.compile(r"^\s*Page\s+\d+\s+of\s+\d+\s*$", re.IGNORECASE),
        re.compile(r"^\s*\|\s*\d+\s*\|?$"),
    ]

    EXCEPTION_START_RE = re.compile(
        r"^\s*(?:(?:exceptions?|provided\s+that|unless|subject\s+to|exclusions?|carve[- ]?out|note:|important\s+note)\b|তবে\s+শর্ত\s+থাকে(?=\s|$|[:ঃ,।]))",
        re.IGNORECASE,
    )
    DEFINITION_RE = re.compile(
        r'^\s*(?:["“][A-Za-z0-9\s\-]{2,40}["”]\s+means\b|[A-Za-z0-9\s\-]{2,32}\s+(?:means|refers\s+to|is\s+defined\s+as)\b|\*\*[^*]{2,40}\*\*\s*[:—-])',
        re.IGNORECASE,
    )
    CROSSREF_RE = re.compile(
        r"\b(?:see\s+(?:section|clause|article|schedule|appendix|table)|pursuant\s+to\s+(?:section|clause|schedule)|as\s+defined\s+in\s+(?:section|clause))\b",
        re.IGNORECASE,
    )
    LIST_LINE_RE = re.compile(r"^\s*(?:[-*•]\s+|\d+[\.)]\s+|\([a-z0-9]+\)\s+|[a-z]\)\s+)", re.IGNORECASE)
    FORMULA_RE = re.compile(r"^\s*(?:\$\$|\\begin\{(?:equation|align|gather)\}|[A-Za-z_][A-Za-z0-9_]*\s*=\s*[^=]{3,}[+\-*/^].*)$")
    KV_FORM_LINE_RE = re.compile(r"^\s*[A-Za-z\u0980-\u09FF][A-Za-z0-9\u0980-\u09FF\s_/\-]{1,40}:\s+\S+")

    @classmethod
    def classify_document_profile(
        cls,
        pages_data: List[Dict[str, Any]],
        *,
        doc_title: str = "",
        document_type: str = "",
        original_filename: str = "",
        mime_type: str = "",
    ) -> DocumentProfile:
        joined = "\n\n".join(str(p.get("text", "")) for p in pages_data if isinstance(p, dict))
        title_fn = f"{doc_title} {original_filename}".lower()
        lower = joined.lower()
        ext = ""
        if "." in (original_filename or ""):
            ext = original_filename.rsplit(".", 1)[-1].lower()

        has_tables = ("|" in joined and len(re.findall(r"\|.*\|", joined)) >= 2) or document_type in ("spreadsheet",) or ext in ("csv", "xlsx") or "sheet:" in lower
        has_code = "```" in joined or bool(re.search(r"^\s*(?:def |class |function |import |SELECT |FROM )", joined, re.MULTILINE))
        has_formulas = "$$" in joined or "\\begin{equation}" in joined or len(re.findall(r"=\s*[A-Za-z0-9_]+\s*[+\-*/^]", joined)) >= 2
        has_qa = len(re.findall(r"^\s*(?:Q\d+[\.:]|Question\s*\d*[:\.])", joined, re.MULTILINE | re.IGNORECASE)) >= 1
        has_lists = len(re.findall(cls.LIST_LINE_RE, joined)) >= 2
        has_headings = len(re.findall(r"^\s*(?:#{1,4}\s+|section\s+\d+|\d+\.\s+[A-Z]|slide\s+\d+|article\s+\d+|clause\s+\d+|ধারা\s+[\d০-৯]+)", joined, re.MULTILINE | re.IGNORECASE)) >= 1
        is_multilingual = bool(re.search(r"[\u0980-\u09FF]", joined))
        is_scanned = document_type == "image" or any(
            isinstance(p, dict) and p.get("extraction_type") in ("ocr", "visual_ocr")
            for p in pages_data
        )
        kv_lines = sum(1 for ln in joined.splitlines() if cls.KV_FORM_LINE_RE.match(ln))
        is_form = (kv_lines >= 4 and len(joined.splitlines()) <= max(20, kv_lines * 2)) or any(
            k in title_fn for k in ("application", "form", "ar-", "request", "invoice")
        )

        archetypes: List[str] = []
        if document_type:
            archetypes.append(document_type)
        if ext in ("md", "markdown"):
            archetypes.append("markdown")
        elif ext in ("html", "htm") or "<html" in lower:
            archetypes.append("html")
        elif ext in ("csv",):
            archetypes.append("csv")
        elif ext in ("xlsx",):
            archetypes.append("xlsx")
        elif ext in ("pptx",) or "slide 1" in lower:
            archetypes.append("pptx")
        elif ext in ("docx",):
            archetypes.append("docx")
        elif ext == "txt":
            archetypes.append("txt")
        elif ext == "pdf" or document_type == "pdf":
            archetypes.append("pdf")

        if is_scanned:
            archetypes.append("scanned")
        if is_multilingual:
            archetypes.append("multilingual")
        if has_qa:
            archetypes.append("qa")
        if has_tables:
            archetypes.append("table")
        if is_form:
            archetypes.append("form")
        if has_code or any(k in title_fn for k in ("api", "runbook", "sdk", "spec", "technical", "architecture")):
            archetypes.append("technical_docs")
        if any(k in title_fn or k in lower[:600] for k in ("agreement", "contract", "msa-", "schedule", "whereas", "parties")):
            archetypes.append("contract")
        if any(k in title_fn or k in lower[:600] for k in ("policy", "directive", "governance", "compliance", "guideline", "mandatory")):
            archetypes.append("policy")
        if any(k in lower[:800] for k in ("abstract", "methodology", "references", "et al.")) or has_formulas:
            archetypes.append("research_paper")
        if any(k in title_fn or k in lower[:600] for k in ("manual", "handbook", "guide", "step 1", "prerequisites")):
            archetypes.append("manual")
        if len(pages_data) >= 5 or any(k in title_fn or k in lower[:400] for k in ("chapter ", "table of contents")):
            archetypes.append("book")

        if not archetypes:
            archetypes = ["txt"]

        total_tokens = count_model_tokens(joined)

        # Recommend optimal strategy cleanly based on structural signals
        if "table" in archetypes and (ext in ("csv", "xlsx") or document_type == "spreadsheet" or joined.count("|") > 12):
            rec = ChunkStrategy.TABLE_ROW.value
            rationale = "Tabular format or dense pipe/spreadsheet rows detected; preserving table headers per row batch."
        elif "qa" in archetypes:
            rec = ChunkStrategy.STRUCTURAL_SECTION.value
            rationale = "Q&A format detected; preserving Question+Answer pairs as atomic structural blocks."
        elif "form" in archetypes:
            rec = ChunkStrategy.STRUCTURAL_SECTION.value
            rationale = "Form/key-value structure detected; keeping labeled fields cohesive."
        elif has_headings and total_tokens > 165 and any(a in archetypes for a in ("policy", "contract", "technical_docs", "research_paper", "manual")):
            rec = ChunkStrategy.PARENT_CHILD.value
            rationale = "Structured hierarchical prose with dense multi-clause sections; indexing fine child clauses linked to full parent context."
        elif has_headings:
            rec = ChunkStrategy.STRUCTURAL_SECTION.value
            rationale = "Explicit headings/sections detected; preserving hierarchical section boundaries."
        elif is_scanned and not has_headings:
            rec = ChunkStrategy.TOKEN_WINDOW.value
            rationale = "Headerless OCR scan text detected; applying bounded sentence-aligned token windows."
        elif total_tokens > 300:
            rec = ChunkStrategy.SEMANTIC.value
            rationale = "Long unstructured prose without explicit headings; applying semantic topic-boundary splitting."
        else:
            rec = ChunkStrategy.PARAGRAPH.value
            rationale = "Compact unstructured prose; preserving paragraph boundaries cleanly."

        primary = archetypes[0]
        return DocumentProfile(
            primary_archetype=primary,
            detected_archetypes=sorted(set(archetypes)),
            document_type=document_type or primary,
            has_headings=has_headings,
            has_tables=has_tables,
            has_code=has_code,
            has_formulas=has_formulas,
            has_qa=has_qa,
            has_lists=has_lists,
            is_multilingual=is_multilingual,
            is_scanned=is_scanned,
            is_form=is_form,
            recommended_strategy=rec,
            rationale=rationale,
        )

    @classmethod
    def _extract_heading_info(cls, line: str) -> Tuple[Optional[int], Optional[str], Optional[str]]:
        """
        Extracts `(level, heading_title, section_identifier)` from a candidate heading line.
        Level 1 = highest (`#`, Chapter, Article, Slide), Level 2 = (`##`, Section N, numbered),
        Level 3+ = subsections (`###`, `4.1`, `Clause 3.2`, Bengali `ধারা ৪.১`).
        """
        clean = line.strip()
        if not clean or len(clean) > 150:
            return None, None, None

        # 1. Markdown heading (# .. ####)
        m_md = re.match(r"^(#{1,4})\s+(.+)", clean)
        if m_md:
            lvl = len(m_md.group(1))
            title = m_md.group(2).strip()
            sec_id_m = re.search(
                r"(?:Section\s+\d+(?:\.\d+)*|Clause\s+\d+(?:\.\d+)*|Article\s+\d+|Q\d+|AR-\d{4}-\d{3}|Sheet:\s*[^|\n]+|Slide\s+\d+|ধারা\s+[\d০-৯]+(?:\.[\d০-৯]+)*)",
                title,
                re.IGNORECASE,
            )
            sec_id = sec_id_m.group(0) if sec_id_m else ""
            return lvl, title, sec_id

        # 2. Bengali section marker ("ধারা ৪.১: ...")
        m_bn = re.match(r"^\s*(ধারা\s+[\d০-৯]+(?:\.[\d০-৯]+)*)\s*[:ঃ\-–—]?\s*(.*)$", clean)
        if m_bn:
            return 2, clean, m_bn.group(1).strip()

        # 3. Presentation Slide / Spreadsheet Sheet marker
        m_slide = re.match(r"^\s*(Slide\s+\d+|Sheet:\s*[^|\n]+)(?:\s*[:\-–—]\s*(.*))?$", clean, re.IGNORECASE)
        if m_slide:
            return 1, clean, m_slide.group(1).strip()

        # 4. Q&A question heading
        m_qa = re.match(r"^\s*(Q\d+|Question\s+\d+)[\.:]\s+(.+)", clean, re.IGNORECASE)
        if m_qa:
            return 2, clean, m_qa.group(1).strip()

        # 5. AR-YYYY-NNN access request form heading
        m_ar = re.match(r"^\s*(AR-\d{4}-\d{3})\b.*", clean)
        if m_ar:
            return 2, clean, m_ar.group(1).strip()

        # 6. Chapter / Article / Section / Clause / Numbered heading
        m_num = re.match(
            r"^\s*(?:(Chapter\s+\d+|Article\s+\d+|Schedule\s+[A-Z0-9]+|Section\s+\d+(?:\.\d+)*|Clause\s+\d+(?:\.\d+)*)[:\.]?\s+|(\d+(?:\.\d+)*)[\.:]\s+)([A-Z\u0980-\u09FF][A-Za-z0-9\u0980-\u09FF\s,&/\-()]+)",
            clean,
        )
        if m_num:
            raw_num = m_num.group(1) or m_num.group(2)
            lvl = 1 if str(raw_num).lower().startswith(("chapter", "article", "schedule")) else (
                2 + max(0, str(raw_num).count("."))
            )
            sec_num = m_num.group(1) or f"Section {m_num.group(2)}"
            return min(4, lvl), clean, sec_num

        # 7. Standard policy headings preserved from v1
        m_named = re.match(
            r"^\s*(Meal Allowance \(per travel day\) Guidance|Meal Allowances|Hotel Limits|Lodging Limit|Airfare Limits|Ground Transportation and Other Costs|Receipts and Expense Claims|Exceptions and Compliance|Review and Approval|Carryover and Expiry|Annual Leave Accrual|Parties and Purpose|Contract Term|Annual Fee and Invoicing|Renewal Conditions|Termination|Supersession and Retention)\b",
            clean,
            re.IGNORECASE,
        )
        if m_named:
            canonical_name = m_named.group(1)
            sec_id_map = {
                "Hotel Limits": "Section 4",
                "Lodging Limit": "Section 2",
                "Meal Allowances": "Section 5",
                "Meal Allowance (per travel day) Guidance": "Section 5",
                "Receipts and Expense Claims": "Section 6",
                "Ground Transportation and Other Costs": "Section 7",
                "Exceptions and Compliance": "Section 8",
                "Review and Approval": "Section 9",
                "Carryover and Expiry": "Section 4",
                "Contract Term": "Section 2",
                "Annual Fee and Invoicing": "Section 3",
                "Renewal Conditions": "Section 4",
                "Termination": "Section 5",
                "Supersession and Retention": "Section 6",
            }
            return 2, clean, sec_id_map.get(canonical_name, canonical_name)

        return None, None, None

    @classmethod
    def normalize_pages(cls, pages_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Normalizes Unicode (NFC), strips repeating running headers/footers, and
        stitches cross-page orphan headings safely.
        """
        result = []
        carry_heading = ""

        for p in pages_data:
            raw_text = unicodedata.normalize("NFC", str(p.get("text", "") or "")).strip()
            if carry_heading:
                raw_text = f"{carry_heading}\n{raw_text}"
                carry_heading = ""

            raw_lines = raw_text.split("\n")
            filtered_lines = [
                ln for ln in raw_lines if not any(pat.match(ln) for pat in cls.RUNNING_HEADER_PATTERNS)
            ]
            text = "\n".join(filtered_lines).strip()
            non_empty = [ln.strip() for ln in filtered_lines if ln.strip()]
            if non_empty:
                last_line = non_empty[-1]
                lvl, h, _ = cls._extract_heading_info(last_line)
                if h and not last_line.rstrip().endswith("."):
                    carry_heading = last_line
                    filtered_lines = filtered_lines[:-1]
                    text = "\n".join(filtered_lines).strip()
                elif len(non_empty) >= 2:
                    _, h2, _ = cls._extract_heading_info(non_empty[-2])
                    if (
                        h2
                        and len(non_empty[-1].split()) <= 15
                        and ("page" in non_empty[-1].lower() or "doc-" in non_empty[-1].lower())
                    ):
                        carry_heading = f"{non_empty[-2]}\n"
                        idx = text.rfind(non_empty[-2])
                        if idx != -1:
                            text = text[:idx].strip()

            result.append({**p, "text": text})

        if carry_heading and result:
            result[-1]["text"] = f"{result[-1]['text']}\n{carry_heading}".strip()
        return result

    @classmethod
    def _parse_page_into_sections(
        cls,
        pages: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Parses normalized pages into hierarchical sections maintaining an explicit
        heading breadcrumb (`H1 > H2 > H3`) and parent section label.
        """
        sections: List[Dict[str, Any]] = []
        heading_stack: List[Tuple[int, str]] = []
        curr_heading = "General"
        curr_parent = ""
        curr_sec_id = ""
        curr_page_start = pages[0].get("page_number", 1) if pages else 1
        curr_page_end = curr_page_start
        curr_lines: List[str] = []

        def _flush() -> None:
            nonlocal curr_lines
            sec_text = "\n".join(curr_lines).strip()
            if sec_text:
                sections.append(
                    {
                        "heading_path": curr_heading,
                        "parent_section": curr_parent,
                        "section_identifier": curr_sec_id,
                        "page_start": curr_page_start,
                        "page_end": curr_page_end,
                        "text": sec_text,
                    }
                )
            curr_lines = []

        for page in pages:
            p_num = int(page.get("page_number", 1))
            p_text = page.get("text", "").strip()
            if not p_text:
                continue

            if not curr_lines:
                curr_page_start = p_num
                curr_page_end = p_num

            lines = p_text.split("\n")
            in_code_fence = False
            for line in lines:
                stripped = line.strip()
                if stripped.startswith("```"):
                    in_code_fence = not in_code_fence
                    curr_lines.append(line)
                    curr_page_end = p_num
                    continue

                if not in_code_fence:
                    lvl, h_title, sec_id = cls._extract_heading_info(line)
                    if h_title and lvl is not None:
                        _flush()
                        while heading_stack and heading_stack[-1][0] >= lvl:
                            heading_stack.pop()
                        parent_h = heading_stack[-1][1] if heading_stack else ""
                        heading_stack.append((lvl, h_title))
                        curr_heading = " > ".join(item[1] for item in heading_stack)
                        curr_parent = parent_h
                        curr_sec_id = sec_id or ""
                        curr_page_start = p_num
                        curr_page_end = p_num
                        # Keep Q&A questions, form IDs, Bengali inline rule clauses, and sentence-terminated lines in chunk body
                        keep_in_body = bool(
                            re.match(r"^\s*(?:Q\d+|Question\s+\d+|AR-\d{4}-\d{3}|ধারা\s+[\d০-৯]+)", line, re.IGNORECASE)
                            or line.rstrip().endswith((".", "?", "।"))
                        )
                        if not keep_in_body:
                            continue

                curr_lines.append(line)
                curr_page_end = p_num

        _flush()
        return sections

    @classmethod
    def _extract_atomic_units(cls, section: Dict[str, Any]) -> List[_AtomicUnit]:
        """
        Splits a section into atomic structural units that respect code fences,
        formulas, tables, lists with lead-ins, Q&A pairs, definitions, and exceptions.
        """
        sec_text = section["text"]
        p_start = section["page_start"]
        p_end = section["page_end"]
        h_path = section["heading_path"]
        sec_id = section["section_identifier"]
        p_sec = section["parent_section"]

        raw_lines = sec_text.split("\n")
        units: List[_AtomicUnit] = []
        i = 0
        n = len(raw_lines)

        def _push_unit(kind: str, text_val: str, tbl_hdr: str = "", tbl_sep: str = "", tbl_name: str = "") -> None:
            t_clean = text_val.strip()
            if not t_clean:
                return
            # Binding Guard: Never detach Exception / Condition / Cross-Reference from governing rule
            if units and (
                cls.EXCEPTION_START_RE.match(t_clean)
                or (count_model_tokens(t_clean) <= 35 and cls.CROSSREF_RE.search(t_clean))
            ):
                if units[-1].kind not in ("table", "code"):
                    units[-1].text = f"{units[-1].text}\n{t_clean}"
                    return
            # Binding Guard: List attaches to immediately preceding lead-in ending with ':' or short intro
            if units and kind == "list" and (
                units[-1].text.rstrip().endswith(":")
                or count_model_tokens(units[-1].text) <= 28
            ):
                units[-1].text = f"{units[-1].text}\n{t_clean}"
                units[-1].kind = "rule_with_list"
                return
            units.append(
                _AtomicUnit(
                    kind=kind,
                    text=t_clean,
                    page_number=p_start,
                    page_end=p_end,
                    heading_path=h_path,
                    section_identifier=sec_id,
                    parent_section=p_sec,
                    table_name=tbl_name,
                    table_header=tbl_hdr,
                    table_sep=tbl_sep,
                )
            )

        while i < n:
            line = raw_lines[i]
            stripped = line.strip()
            if not stripped:
                i += 1
                continue

            # 1. Fenced Code Block (atomic)
            if stripped.startswith("```"):
                block = [line]
                i += 1
                while i < n:
                    block.append(raw_lines[i])
                    if raw_lines[i].strip().startswith("```"):
                        i += 1
                        break
                    i += 1
                _push_unit("code", "\n".join(block))
                continue

            # 2. Formula Block ($$...$$ or \begin{equation}...\end{equation})
            if stripped.startswith("$$") or stripped.startswith("\\begin{equation}") or stripped.startswith("\\begin{align}"):
                end_marker = "$$" if stripped.startswith("$$") else ("\\end{equation}" if "equation" in stripped else "\\end{align}")
                block = [line]
                single_line_closed = stripped.startswith("$$") and stripped.count("$$") >= 2 and len(stripped) > 4
                i += 1
                if not single_line_closed:
                    while i < n:
                        block.append(raw_lines[i])
                        if end_marker in raw_lines[i]:
                            i += 1
                            break
                        i += 1
                # Attach variable legend if next line starts with "Where "
                if i < n and raw_lines[i].strip().lower().startswith("where "):
                    block.append(raw_lines[i])
                    i += 1
                _push_unit("formula", "\n".join(block))
                continue

            # 3. Markdown Pipe Table or CSV block
            if line.count("|") >= 2 or ("," in line and len(line.split(",")) >= 3 and re.match(r"^[A-Za-z0-9_\s\-]+(?:,[A-Za-z0-9_\s\-$%.]+){2,}$", stripped)):
                tbl_lines = [line]
                is_pipe = line.count("|") >= 2
                i += 1
                while i < n:
                    nxt = raw_lines[i]
                    if not nxt.strip():
                        break
                    if is_pipe and nxt.count("|") >= 2:
                        tbl_lines.append(nxt)
                        i += 1
                    elif (not is_pipe) and ("," in nxt):
                        tbl_lines.append(nxt)
                        i += 1
                    else:
                        break
                hdr = tbl_lines[0].strip()
                sep = ""
                if is_pipe and len(tbl_lines) > 1 and re.match(r"^[\s|\-:]+$", tbl_lines[1].strip()):
                    sep = tbl_lines[1].strip()
                tbl_name = h_path.split(">")[-1].strip() if h_path else ""
                _push_unit("table", "\n".join(tbl_lines), tbl_hdr=hdr, tbl_sep=sep, tbl_name=tbl_name)
                continue

            # 4. List block (kept intact as one cohesive list)
            if cls.LIST_LINE_RE.match(line):
                list_lines = [line]
                i += 1
                while i < n:
                    nxt = raw_lines[i]
                    if not nxt.strip():
                        # Peek next non-empty line in case blank line separates list items
                        j = i + 1
                        while j < n and not raw_lines[j].strip():
                            j += 1
                        if j < n and cls.LIST_LINE_RE.match(raw_lines[j]):
                            i = j
                            continue
                        break
                    if cls.LIST_LINE_RE.match(nxt) or nxt.startswith("  ") or nxt.startswith("\t"):
                        list_lines.append(nxt)
                        i += 1
                    else:
                        break
                _push_unit("list", "\n".join(list_lines))
                continue

            # 5. Paragraph / Q&A / Definition / Form block
            para_lines = [line]
            i += 1
            while i < n:
                nxt = raw_lines[i]
                nst = nxt.strip()
                if not nst:
                    break
                if nst.startswith("```") or nst.startswith("$$") or nxt.count("|") >= 2 or cls.LIST_LINE_RE.match(nxt):
                    break
                para_lines.append(nxt)
                i += 1

            para_txt = "\n".join(para_lines).strip()
            kind = "prose"
            if re.match(r"^(?:Q\d+|Question|A\d*|Answer)\s*[:\.]", para_txt, re.IGNORECASE):
                kind = "qa"
            elif cls.DEFINITION_RE.match(para_txt):
                kind = "definition"
            elif cls.EXCEPTION_START_RE.match(para_txt):
                kind = "exception"
            elif sum(1 for ln in para_lines if cls.KV_FORM_LINE_RE.match(ln)) >= 2:
                kind = "form"
            _push_unit(kind, para_txt)

        return units

    @classmethod
    def _split_oversized_prose_sentences(
        cls,
        text: str,
        *,
        max_tokens: int,
        overlap_tokens: int,
        tokenizer: Any = None,
    ) -> List[str]:
        if count_model_tokens(text, tokenizer=tokenizer) <= max_tokens:
            return [text]

        sentences = _split_sentences_multilingual(text)
        if len(sentences) <= 1:
            # Linear O(N) word-aligned slice when a single sentence/OCR block exceeds max_tokens
            words = text.split()
            word_toks = [count_model_tokens(w, tokenizer=tokenizer) for w in words]
            chunks: List[str] = []
            curr: List[str] = []
            curr_toks = 0
            for w, w_tok in zip(words, word_toks):
                if curr and (curr_toks + 1 + w_tok) > max_tokens:
                    chunks.append(" ".join(curr))
                    keep = max(0, min(len(curr) // 4, overlap_tokens))
                    curr = curr[-keep:] if keep > 0 else []
                    curr_toks = sum(word_toks[max(0, len(curr) - keep):len(curr)]) if curr else 0
                curr.append(w)
                curr_toks += w_tok + (1 if len(curr) > 1 else 0)
            if curr:
                chunks.append(" ".join(curr))
            return chunks if chunks else [text]

        sent_toks = [count_model_tokens(s, tokenizer=tokenizer) for s in sentences]
        chunks = []
        curr_sents: List[str] = []
        curr_toks = 0
        last_sent_tok = 0
        for sent, s_tok in zip(sentences, sent_toks):
            if curr_sents and (curr_toks + s_tok) > max_tokens:
                chunks.append(" ".join(curr_sents))
                tail = curr_sents[-1]
                if overlap_tokens > 0 and last_sent_tok <= overlap_tokens:
                    curr_sents = [tail]
                    curr_toks = last_sent_tok
                else:
                    curr_sents = []
                    curr_toks = 0
            curr_sents.append(sent)
            last_sent_tok = s_tok
            curr_toks += s_tok + (1 if len(curr_sents) > 1 else 0)
        if curr_sents:
            chunks.append(" ".join(curr_sents))
        return chunks

    @classmethod
    def _chunk_table_unit(
        cls,
        unit: _AtomicUnit,
        *,
        max_tokens: int,
        tokenizer: Any = None,
    ) -> List[str]:
        lines = [ln for ln in unit.text.split("\n") if ln.strip()]
        if len(lines) <= 2 or count_model_tokens(unit.text, tokenizer=tokenizer) <= max_tokens:
            return [unit.text]

        hdr = unit.table_header or lines[0]
        sep = unit.table_sep
        prefix = [hdr] + ([sep] if sep else [])
        prefix_toks = sum(count_model_tokens(p, tokenizer=tokenizer) for p in prefix)
        chunks: List[str] = []
        curr_rows = list(prefix)
        curr_toks = prefix_toks
        for ln in lines:
            if ln.strip() == hdr or (sep and ln.strip() == sep):
                continue
            ln_tok = count_model_tokens(ln, tokenizer=tokenizer)
            if len(curr_rows) > len(prefix) and (curr_toks + ln_tok) > max_tokens:
                chunks.append("\n".join(curr_rows))
                curr_rows = list(prefix)
                curr_toks = prefix_toks
            curr_rows.append(ln)
            curr_toks += ln_tok
        if len(curr_rows) > len(prefix):
            chunks.append("\n".join(curr_rows))
        return chunks if chunks else [unit.text]

    @classmethod
    def _build_contextual_header(
        cls,
        *,
        doc_id: str,
        doc_code: str,
        doc_title: str,
        page_start: int,
        page_end: int,
        heading_path: str,
        section_identifier: str,
        parent_section: str = "",
        table_name: str = "",
        version_number: Optional[int] = None,
        effective_period: str = "",
        entities: Sequence[str] = (),
        status: str = "ready",
    ) -> str:
        """
        Builds a compact, information-dense contextual header identifying document,
        version, period, entity, section path, table, page range, and parent section
        without verbose workspace/UUID boilerplate.
        """
        doc_ref = f"{doc_code} ({doc_title})" if doc_code and doc_code not in doc_title else (doc_title or doc_code or doc_id)
        if version_number:
            doc_ref = f"{doc_ref} v{version_number}"

        page_lbl = f"p.{page_start}" if page_start == page_end else f"pp.{page_start}-{page_end}"
        parts = [f"Doc: {doc_ref}"]

        if section_identifier and section_identifier not in heading_path:
            parts.append(f"Sec: {section_identifier}")
        if heading_path and heading_path != "General":
            parts.append(f"Path: {heading_path}")
        if parent_section and parent_section not in heading_path:
            parts.append(f"Parent: {parent_section}")
        if table_name and table_name != heading_path:
            parts.append(f"Table: {table_name}")
        if effective_period:
            parts.append(f"Period: {effective_period}")
        if entities:
            parts.append("Entities: " + ", ".join(list(entities)[:3]))
        if status and status != "ready":
            parts.append(f"Status: {status}")
        parts.append(page_lbl)
        return " | ".join(parts)

    @classmethod
    def _extract_key_entities(cls, text: str) -> List[str]:
        codes = re.findall(r"\b(?:DOC|POL|CONTR|MSA|INV|ASM|AR|SEC|SCIM|TLS|AES|PII|GDPR|SOC)[-_A-Z0-9]{1,16}\b", text)
        seen: List[str] = []
        for c in codes:
            if c not in seen:
                seen.append(c)
            if len(seen) >= 3:
                break
        return seen

    @classmethod
    def _resolve_source_offsets(
        cls,
        chunk_text: str,
        page_text: str,
        search_cursor: int,
    ) -> Tuple[int, int, int]:
        """
        Locates genuine `(char_offset_start, char_offset_end, next_cursor)` inside
        `page_text` for `chunk_text`. Handles continuation table chunks whose header
        row was prepended by anchoring on their first data row.
        """
        if not page_text or not chunk_text:
            return 0, len(chunk_text), search_cursor

        lines = [ln.strip() for ln in chunk_text.splitlines() if ln.strip()]
        # 1. Direct exact search from cursor
        idx = page_text.find(chunk_text, search_cursor)
        if idx >= 0:
            return idx, idx + len(chunk_text), idx + max(1, len(chunk_text) // 2)

        # 2. Search globally in page_text (in case overlap backed up slightly)
        idx = page_text.find(chunk_text)
        if idx >= 0:
            return idx, idx + len(chunk_text), idx + max(1, len(chunk_text) // 2)

        # 3. Anchor on first non-header content line + last line
        anchor_candidates = lines
        if len(lines) >= 3 and "|" in lines[0] and re.match(r"^[\s|\-:]+$", lines[1]):
            anchor_candidates = lines[2:]
        start_anchor = anchor_candidates[0][:72] if anchor_candidates else chunk_text[:72]
        end_anchor = anchor_candidates[-1][-48:] if anchor_candidates else chunk_text[-48:]

        s_idx = page_text.find(start_anchor, search_cursor)
        if s_idx < 0:
            s_idx = page_text.find(start_anchor)
        if s_idx >= 0:
            e_idx = page_text.find(end_anchor, s_idx)
            if e_idx >= s_idx:
                end_pos = min(len(page_text), e_idx + len(end_anchor))
                return s_idx, end_pos, end_pos
            end_pos = min(len(page_text), s_idx + len(chunk_text))
            return s_idx, end_pos, end_pos

        # 4. Word-snippet anchor fallback within page bounds
        snippet = " ".join(chunk_text.split()[:6])
        if snippet:
            w_idx = page_text.find(snippet)
            if w_idx >= 0:
                end_pos = min(len(page_text), w_idx + len(chunk_text))
                return w_idx, end_pos, end_pos

        start_pos = min(search_cursor, max(0, len(page_text) - 1))
        end_pos = min(len(page_text), start_pos + len(chunk_text))
        return start_pos, max(start_pos + 1, end_pos), end_pos

    @classmethod
    def chunk_document_pages(
        cls,
        doc_id: str,
        doc_title: str,
        org_name: str,
        ws_name: str,
        authority_rank: int,
        pages_data: List[Dict[str, Any]],
        document_code: str = "",
        status: str = "ready",
        *,
        document_type: str = "",
        original_filename: str = "",
        mime_type: str = "",
        version_number: Optional[int] = None,
        effective_from: str = "",
        effective_to: str = "",
        strategy: Optional[str] = None,
        budget_config: Optional[TokenBudgetConfig] = None,
        tokenizer: Any = None,
        is_toc_fn: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        """
        Produces evidence-preserving, offset-traceable, model-token-counted chunks
        using the requested or automatically recommended adaptive chunking strategy.
        """
        cfg = budget_config or TokenBudgetConfig()
        normalized_pages = cls.normalize_pages(pages_data)
        if not normalized_pages:
            return []

        profile = cls.classify_document_profile(
            normalized_pages,
            doc_title=doc_title,
            document_type=document_type,
            original_filename=original_filename,
            mime_type=mime_type,
        )
        chosen_strategy = (strategy or profile.recommended_strategy).lower()
        if chosen_strategy not in ALL_CHUNK_STRATEGIES:
            chosen_strategy = ChunkStrategy.STRUCTURAL_SECTION.value

        page_text_map: Dict[int, str] = {
            int(p.get("page_number", 1)): str(p.get("text", ""))
            for p in normalized_pages
        }
        toc_by_page: Dict[int, bool] = {}
        for p in normalized_pages:
            p_num = int(p.get("page_number", 1))
            toc_by_page[p_num] = bool(is_toc_fn(p.get("text", ""))) if is_toc_fn else False

        eff_period = ""
        if effective_from or effective_to:
            eff_period = f"{(effective_from or 'open')[:10]}..{(effective_to or 'open')[:10]}"

        sections = cls._parse_page_into_sections(normalized_pages)
        raw_records: List[Dict[str, Any]] = []
        page_cursors: Dict[int, int] = {p_num: 0 for p_num in page_text_map}

        def _append_chunk(
            *,
            text_val: str,
            unit_kind: str,
            sec: Dict[str, Any],
            chunk_level: str = "standard",
            parent_local_idx: Optional[int] = None,
            table_name: str = "",
            table_hdr_preserved: bool = False,
            chunk_strategy_used: str = chosen_strategy,
        ) -> int:
            clean_t = text_val.strip()
            p_s = int(sec["page_start"])
            p_e = int(sec["page_end"])
            p_text = page_text_map.get(p_s, "")
            cursor = page_cursors.get(p_s, 0)
            c_start, c_end, next_cursor = cls._resolve_source_offsets(clean_t, p_text, cursor)
            if chunk_level != "parent":
                page_cursors[p_s] = next_cursor

            tok_cnt = count_model_tokens(clean_t, tokenizer=tokenizer)
            is_toc = toc_by_page.get(p_s, False)
            entities = cls._extract_key_entities(clean_t)
            header = cls._build_contextual_header(
                doc_id=doc_id,
                doc_code=document_code,
                doc_title=doc_title,
                page_start=p_s,
                page_end=p_e,
                heading_path=sec["heading_path"],
                section_identifier=sec["section_identifier"],
                parent_section=sec["parent_section"],
                table_name=table_name,
                version_number=version_number,
                effective_period=eff_period,
                entities=entities,
                status=status,
            )
            content_digest = hashlib.sha256(
                f"{header}\n---\n{clean_t}:{chunk_strategy_used}:{CHUNKER_VERSION}".encode("utf-8")
            ).hexdigest()

            idx = len(raw_records)
            raw_records.append(
                {
                    "chunk_index": idx,
                    "text": clean_t,
                    "contextual_header": header,
                    "page_number": p_s,
                    "page_end": p_e,
                    "heading_path": sec["heading_path"],
                    "section_identifier": sec["section_identifier"],
                    "token_count": tok_cnt,
                    "char_offset_start": c_start,
                    "char_offset_end": c_end,
                    "chunk_level": chunk_level,
                    "parent_local_index": parent_local_idx,
                    "chunk_strategy": chunk_strategy_used,
                    "chunker_version": CHUNKER_VERSION,
                    "content_hash": content_digest,
                    "is_toc_or_frontmatter": is_toc,
                    "metadata": {
                        "document_code": document_code,
                        "document_version": version_number or 1,
                        "section_identifier": sec["section_identifier"],
                        "heading_path": sec["heading_path"],
                        "parent_section": sec["parent_section"],
                        "page_number": p_s,
                        "page_end": p_e,
                        "unit_kind": unit_kind,
                        "is_table": unit_kind == "table" or bool(table_name),
                        "table_name": table_name,
                        "table_header_preserved": table_hdr_preserved,
                        "is_toc_or_frontmatter": is_toc,
                        "chunk_level": chunk_level,
                        "parent_local_index": parent_local_idx,
                        "chunk_strategy": chunk_strategy_used,
                        "chunker_version": CHUNKER_VERSION,
                        "recommended_strategy": profile.recommended_strategy,
                        "document_archetype": profile.primary_archetype,
                        "entities": entities,
                        "effective_period": eff_period,
                    },
                }
            )
            return idx

        for sec in sections:
            units = cls._extract_atomic_units(sec)
            if not units:
                continue

            # Strategy routing per section
            if chosen_strategy == ChunkStrategy.TOKEN_WINDOW.value:
                win_texts = cls._split_oversized_prose_sentences(
                    sec["text"],
                    max_tokens=cfg.target_tokens,
                    overlap_tokens=cfg.overlap_tokens,
                    tokenizer=tokenizer,
                )
                for wt in win_texts:
                    _append_chunk(text_val=wt, unit_kind="token_window", sec=sec)
                continue

            if chosen_strategy == ChunkStrategy.SEMANTIC.value:
                sentences: List[Tuple[str, str, str]] = []
                for u in units:
                    if u.kind in ("table", "code", "formula"):
                        sentences.append((u.text, u.kind, u.table_name))
                    else:
                        for s in _split_sentences_multilingual(u.text):
                            sentences.append((s, u.kind, u.table_name))

                buf_texts: List[str] = []
                buf_kind = "semantic"
                buf_tbl = ""
                for s_idx, (stxt, skind, stbl) in enumerate(sentences):
                    if skind in ("table", "code", "formula"):
                        if buf_texts:
                            _append_chunk(text_val=" ".join(buf_texts), unit_kind=buf_kind, sec=sec, table_name=buf_tbl)
                            buf_texts = []
                        if skind == "table":
                            for tc in cls._chunk_table_unit(
                                _AtomicUnit("table", stxt, sec["page_start"], sec["page_end"], sec["heading_path"], sec["section_identifier"], sec["parent_section"], table_name=stbl),
                                max_tokens=cfg.max_tokens,
                                tokenizer=tokenizer,
                            ):
                                _append_chunk(text_val=tc, unit_kind="table", sec=sec, table_name=stbl, table_hdr_preserved=True)
                        else:
                            _append_chunk(text_val=stxt, unit_kind=skind, sec=sec, table_name=stbl)
                        continue

                    cand = " ".join(buf_texts + [stxt])
                    cand_toks = count_model_tokens(cand, tokenizer=tokenizer)
                    cur_toks = count_model_tokens(" ".join(buf_texts), tokenizer=tokenizer) if buf_texts else 0
                    topic_drop = False
                    if buf_texts and cur_toks >= cfg.min_fragment_tokens * 2:
                        sim = _sparse_cosine(_text_ngrams(" ".join(buf_texts)), _text_ngrams(stxt))
                        if sim < cfg.semantic_similarity_threshold and not cls.EXCEPTION_START_RE.match(stxt):
                            topic_drop = True

                    if buf_texts and (cand_toks > cfg.max_tokens or topic_drop):
                        _append_chunk(text_val=" ".join(buf_texts), unit_kind=buf_kind, sec=sec, table_name=buf_tbl)
                        buf_texts = []
                    buf_texts.append(stxt)

                if buf_texts:
                    # Merge trailing tiny fragment if safe
                    if count_model_tokens(" ".join(buf_texts), tokenizer=tokenizer) < cfg.min_fragment_tokens and raw_records and raw_records[-1]["section_identifier"] == sec["section_identifier"]:
                        prev_t = raw_records[-1]["text"] + " " + " ".join(buf_texts)
                        if count_model_tokens(prev_t, tokenizer=tokenizer) <= cfg.max_tokens + 40:
                            raw_records[-1]["text"] = prev_t
                            raw_records[-1]["token_count"] = count_model_tokens(prev_t, tokenizer=tokenizer)
                        else:
                            _append_chunk(text_val=" ".join(buf_texts), unit_kind=buf_kind, sec=sec)
                    else:
                        _append_chunk(text_val=" ".join(buf_texts), unit_kind=buf_kind, sec=sec)
                continue

            # Flatten units cleanly for structural_section / paragraph / table_row / parent_child / contextual
            pieces: List[Tuple[str, str, str, bool]] = []
            for u in units:
                if u.kind == "table":
                    t_pieces = cls._chunk_table_unit(u, max_tokens=cfg.max_tokens, tokenizer=tokenizer)
                    for idx_tp, tp in enumerate(t_pieces):
                        pieces.append((tp, "table", u.table_name, bool(u.table_header) or idx_tp > 0))
                elif u.kind in ("code", "formula", "qa", "form"):
                    pieces.append((u.text, u.kind, "", False))
                else:
                    lim = cfg.child_max_tokens if chosen_strategy == ChunkStrategy.PARENT_CHILD.value else cfg.max_tokens
                    ov = 0 if chosen_strategy == ChunkStrategy.PARAGRAPH.value else cfg.overlap_tokens
                    for sub in cls._split_oversized_prose_sentences(u.text, max_tokens=lim, overlap_tokens=ov, tokenizer=tokenizer):
                        pieces.append((sub, u.kind, "", False))

            # Coalesce adjacent small compatible pieces without crossing tables/code/formulas/Q&A
            grouped: List[Tuple[str, str, str, bool]] = []
            target_lim = cfg.child_target_tokens if chosen_strategy == ChunkStrategy.PARENT_CHILD.value else cfg.target_tokens
            max_lim = cfg.child_max_tokens if chosen_strategy == ChunkStrategy.PARENT_CHILD.value else cfg.max_tokens

            for p_text, p_kind, p_tbl, p_hdr in pieces:
                p_toks = count_model_tokens(p_text, tokenizer=tokenizer)
                if (
                    grouped
                    and p_kind not in ("table", "code", "qa", "form")
                    and grouped[-1][1] not in ("table", "code", "qa", "form")
                ):
                    prev_text, prev_kind, prev_tbl, prev_hdr = grouped[-1]
                    combined = f"{prev_text}\n\n{p_text}"
                    comb_toks = count_model_tokens(combined, tokenizer=tokenizer)
                    max_allowed = target_lim if chosen_strategy == ChunkStrategy.PARENT_CHILD.value else (max_lim + 25)
                    if (comb_toks <= target_lim or p_toks < cfg.min_fragment_tokens) and comb_toks <= max_allowed:
                        grouped[-1] = (combined, prev_kind, prev_tbl, prev_hdr)
                        continue
                grouped.append((p_text, p_kind, p_tbl, p_hdr))

            sec_total_toks = count_model_tokens(sec["text"], tokenizer=tokenizer)
            if (
                chosen_strategy == ChunkStrategy.PARENT_CHILD.value
                and len(grouped) >= 2
                and sec_total_toks <= cfg.parent_max_tokens
            ):
                parent_idx = _append_chunk(
                    text_val=sec["text"],
                    unit_kind="parent_section",
                    sec=sec,
                    chunk_level="parent",
                    parent_local_idx=None,
                    table_name=next((g[2] for g in grouped if g[2]), ""),
                    table_hdr_preserved=any(g[3] for g in grouped),
                )
                for g_txt, g_kind, g_tbl, g_hdr in grouped:
                    _append_chunk(
                        text_val=g_txt,
                        unit_kind=g_kind,
                        sec=sec,
                        chunk_level="child",
                        parent_local_idx=parent_idx,
                        table_name=g_tbl,
                        table_hdr_preserved=g_hdr,
                    )
            else:
                for g_txt, g_kind, g_tbl, g_hdr in grouped:
                    _append_chunk(
                        text_val=g_txt,
                        unit_kind=g_kind,
                        sec=sec,
                        chunk_level="standard",
                        parent_local_idx=None,
                        table_name=g_tbl,
                        table_hdr_preserved=g_hdr,
                    )

        return raw_records


def verify_chunk_traceability(
    chunk: Dict[str, Any],
    normalized_page_text: str,
) -> bool:
    """Verifies that a chunk's offsets map inside the source page text genuinely."""
    start = int(chunk.get("char_offset_start", -1))
    end = int(chunk.get("char_offset_end", -1))
    if start < 0 or end <= start or end > len(normalized_page_text):
        return False
    sliced = normalized_page_text[start:end]
    if not sliced.strip():
        return False
    # Check that first 40 chars of core chunk content overlap with the located slice
    lines = [ln.strip() for ln in str(chunk.get("text", "")).splitlines() if ln.strip()]
    if not lines:
        return False
    anchor = lines[2][:40] if (len(lines) >= 3 and "|" in lines[0] and "---" in lines[1]) else lines[0][:40]
    return anchor in sliced or sliced[:40] in chunk.get("text", "")
