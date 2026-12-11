from __future__ import annotations

from uk_statutory_rag.citation_verifier import (
    CitationVerificationResult,
    normalize_whitespace,
    verify_citation_exact_match,
    verify_citations,
)
from uk_statutory_rag.freshness import (
    extract_requested_window_days,
    is_chunk_within_window,
    strip_time_window,
)
from uk_statutory_rag.statutory_parser import (
    FCA_SOURCEBOOKS,
    CitationRelationType,
    StatutoryReference,
    extract_primary_rule_code,
    extract_statutory_references,
    normalize_rule_code,
)
from uk_statutory_rag.table_extraction import (
    MAX_ROWS_PER_HEADER_BLOCK,
    ExtractedTable,
    extract_html_table,
    extract_pdf_page_tables,
    extract_pdf_tables_from_bytes,
    format_self_contained_markdown_table,
    parse_table_metadata_from_chunk_text,
)

__version__ = "0.2.0"

__all__ = [
    "__version__",
    "FCA_SOURCEBOOKS",
    "CitationRelationType",
    "StatutoryReference",
    "normalize_rule_code",
    "extract_primary_rule_code",
    "extract_statutory_references",
    "MAX_ROWS_PER_HEADER_BLOCK",
    "ExtractedTable",
    "format_self_contained_markdown_table",
    "extract_pdf_page_tables",
    "extract_pdf_tables_from_bytes",
    "extract_html_table",
    "parse_table_metadata_from_chunk_text",
    "extract_requested_window_days",
    "strip_time_window",
    "is_chunk_within_window",
    "CitationVerificationResult",
    "normalize_whitespace",
    "verify_citation_exact_match",
    "verify_citations",
]
